# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Provider status-page parsing, transport, and background-cache tests."""

import gzip
import http.client
import io
import json
import threading
import urllib.error
from datetime import UTC, datetime

from agent_while_true import service_health
from agent_while_true.service_health import (
    HealthMonitor,
    HealthState,
    ProviderHealth,
    StatusPageClient,
    parse_summary,
    unknown_health,
)
from tests.status_documents import OPENAI_COMPONENTS, OPENAI_SUMMARY

NOW = datetime(2026, 9, 8, 10, 0, tzinfo=UTC)
LATER = datetime(2026, 9, 8, 10, 0, 1, tzinfo=UTC)


def _component(component_id: str, name: str, status: str) -> dict[str, str]:
    return {"id": component_id, "name": name, "status": status}


def _summary(*components: dict[str, str], indicator: str = "none") -> dict:
    return {"status": {"indicator": indicator}, "components": list(components)}


def test_openai_uses_codex_component_not_generic_overall_status() -> None:
    health = parse_summary(
        "openai",
        _summary(
            _component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API", "operational"),
            _component("other", "Responses", "major_outage"),
            indicator="critical",
        ),
        now=NOW,
    )
    assert health.state is HealthState.ONLINE
    assert health.detail == "Codex API=operational"
    assert health.checked_at == NOW


def test_component_id_survives_display_name_change() -> None:
    health = parse_summary(
        "openai",
        _summary(_component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex CLI/API", "major_outage")),
        now=NOW,
    )
    assert health.state is HealthState.OUTAGE
    assert health.detail == "Codex CLI/API=major_outage"


def test_anthropic_code_or_api_problem_is_degraded() -> None:
    health = parse_summary(
        "anthropic",
        _summary(
            _component("yyzkbfz2thpt", "Claude Code", "degraded_performance"),
            _component("k8w3r06qmzrp", "Claude API (api.anthropic.com)", "operational"),
        ),
        now=NOW,
    )
    assert health.state is HealthState.DEGRADED
    assert "Claude Code=degraded_performance" in health.detail


def test_unique_name_fallback_handles_component_id_migration() -> None:
    health = parse_summary(
        "openai",
        _summary(_component("replacement", "Codex API", "operational")),
        now=NOW,
    )
    assert health.state is HealthState.ONLINE


def test_ambiguous_or_missing_component_fails_closed() -> None:
    duplicated = _summary(
        _component("one", "Codex API", "operational"),
        _component("two", "Codex API", "operational"),
    )
    assert parse_summary("openai", duplicated, now=NOW).state is HealthState.UNKNOWN
    assert parse_summary("openai", _summary(), now=NOW).state is HealthState.UNKNOWN


def test_unknown_component_status_fails_closed() -> None:
    health = parse_summary(
        "openai",
        _summary(_component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API", "new_status")),
        now=NOW,
    )
    assert health.state is HealthState.UNKNOWN
    assert health.detail == "unknown-component-status"


class _Response(io.BytesIO):
    def __init__(self, body: bytes, headers: dict[str, str], *, status: int = 200) -> None:
        super().__init__(body)
        self.headers = headers
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        self.close()


def test_client_uses_gzip_and_etag_conditional_requests() -> None:
    document = _summary(_component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API", "operational"))
    not_modified = urllib.error.HTTPError("url", 304, "Not Modified", {}, None)
    responses: list[object] = [
        _Response(
            gzip.compress(json.dumps(document).encode()),
            {"Content-Encoding": "gzip", "ETag": 'W/"one"'},
        ),
        not_modified,
    ]
    requests = []

    def opener(request, *, timeout):
        assert timeout == 3.0
        requests.append(request)
        response = responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    client = StatusPageClient("openai", opener=opener)
    assert client.fetch(now=NOW).state is HealthState.ONLINE
    cached = client.fetch(now=LATER)

    assert cached.state is HealthState.ONLINE
    assert cached.checked_at == LATER
    assert requests[0].get_header("Accept-encoding") == "gzip"
    assert requests[1].get_header("If-none-match") == 'W/"one"'
    assert not_modified.fp.closed  # an HTTP error carries a response body to release


def test_client_rejects_oversized_or_unsupported_responses() -> None:
    oversized = _Response(b"x" * (128 * 1024 + 1), {})
    client = StatusPageClient("openai", opener=lambda *_args, **_kwargs: oversized)
    assert client.fetch(now=NOW).state is HealthState.UNKNOWN


def test_client_reuses_and_closes_persistent_connection(monkeypatch) -> None:
    document = _summary(_component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API", "operational"))
    connections = []

    class Connection:
        def __init__(self, host, port, *, timeout) -> None:
            assert host == "status.openai.com"
            assert port is None
            assert timeout == 3.0
            self.closed = False
            self.requests = []
            self.responses = [
                _Response(json.dumps(document).encode(), {"ETag": 'W/"one"'}),
                _Response(b"", {}, status=304),
            ]
            connections.append(self)

        def request(self, method, path, *, headers) -> None:
            assert path == "/api/v2/components.json"
            self.requests.append((method, path, headers))

        def getresponse(self):
            return self.responses.pop(0)

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr("agent_while_true.service_health.http.client.HTTPSConnection", Connection)
    client = StatusPageClient("openai")

    assert client.fetch(now=NOW).state is HealthState.ONLINE
    assert client.fetch(now=LATER).state is HealthState.ONLINE
    assert len(connections) == 1
    assert connections[0].requests[1][2]["If-None-Match"] == 'W/"one"'

    client.close()
    assert connections[0].closed


def test_client_reconnects_once_when_the_idle_keepalive_socket_is_dead(monkeypatch) -> None:
    """Live on 2026-09-18: every second five-minute fetch reported the provider
    unreachable, because the reused socket had been closed by the server while
    idle. The next fetch reconnected and succeeded, so the dashboard alternated
    ONLINE / UNKNOWN(status-unreachable) with no incident on the status page."""
    document = _summary(_component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API", "operational"))
    connections = []

    class Connection:
        def __init__(self, host, port, *, timeout) -> None:
            self.closed = False
            self.requests = 0
            connections.append(self)

        def request(self, method, path, *, headers) -> None:
            self.requests += 1
            if self is connections[0] and self.requests == 2:
                raise http.client.RemoteDisconnected("Remote end closed connection")

        def getresponse(self):
            return _Response(json.dumps(document).encode(), {})

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr("agent_while_true.service_health.http.client.HTTPSConnection", Connection)
    client = StatusPageClient("openai")

    assert client.fetch(now=NOW).state is HealthState.ONLINE
    second = client.fetch(now=LATER)

    assert second.state is HealthState.ONLINE
    assert len(connections) == 2, "the dead socket must be replaced, not reported"
    assert connections[0].closed
    assert connections[1].requests == 1


def test_a_dead_fresh_connection_is_unreachable_and_says_when(monkeypatch) -> None:
    """The retry is for a *reused* socket only; a fresh one failing is real."""
    connections = []

    class Connection:
        def __init__(self, host, port, *, timeout) -> None:
            connections.append(self)

        def request(self, method, path, *, headers) -> None:
            raise ConnectionRefusedError("refused")

        def getresponse(self):  # pragma: no cover - never reached
            raise AssertionError

        def close(self) -> None:
            pass

    monkeypatch.setattr("agent_while_true.service_health.http.client.HTTPSConnection", Connection)
    health = StatusPageClient("openai").fetch(now=NOW)

    assert health.state is HealthState.UNKNOWN
    assert health.detail == "status-unreachable"
    assert health.checked_at == NOW, "a failed check is still a check that happened now"
    assert len(connections) == 1


def test_client_preserves_standard_proxy_handling(monkeypatch) -> None:
    sentinel = object()
    monkeypatch.setattr(
        "agent_while_true.service_health.urllib.request.getproxies",
        lambda: {"https": "http://proxy.invalid"},
    )
    monkeypatch.setattr("agent_while_true.service_health.urllib.request.urlopen", sentinel)

    client = StatusPageClient("openai")

    assert client.opener is sentinel


def test_monitor_replaces_each_memory_cache_entry() -> None:
    def fetch(provider: str) -> ProviderHealth:
        return ProviderHealth(provider, HealthState.ONLINE, "ok", NOW)

    monitor = HealthMonitor(fetch=fetch)
    monitor.poll_once()
    assert {item.state for item in monitor.snapshot().values()} == {HealthState.ONLINE}


def test_monitor_polls_again_after_being_stopped_and_restarted() -> None:
    """A stopped monitor must be startable, not silently inert."""
    polled = threading.Event()
    counted: list[str] = []

    def fetch(provider: str) -> ProviderHealth:
        counted.append(provider)
        polled.set()
        return ProviderHealth(provider, HealthState.ONLINE, "ok", NOW)

    monitor = HealthMonitor(interval=3600.0, fetch=fetch)
    monitor.start()
    assert polled.wait(timeout=5)
    monitor.stop()
    first = len(counted)

    polled.clear()
    monitor.start()
    assert polled.wait(timeout=5), "restarted monitor never polled again"
    monitor.stop()

    assert len(counted) > first


def test_monitor_waits_the_configured_interval_between_polls() -> None:
    """The fetch interval is the network cadence, not the dashboard's redraw rate."""
    waits: list[float] = []
    monitor = HealthMonitor(interval=300.0, fetch=lambda provider: unknown_health(provider))
    monitor._stop = _RecordingEvent(waits)
    monitor._run_provider("openai")

    assert waits == [300.0]


class _RecordingEvent:
    """A stop event that records one wait and then ends the loop."""

    def __init__(self, waits: list[float]) -> None:
        self._waits = waits
        self._set = False

    def is_set(self) -> bool:
        return self._set

    def wait(self, timeout: float) -> bool:
        self._waits.append(timeout)
        self._set = True
        return True


def test_stop_keeps_a_thread_that_outlived_its_join(monkeypatch) -> None:
    """A forgotten live thread would let start() spawn a second one per provider.

    join() has a timeout, and a fetch wedged in DNS or TLS can outlast it; the
    stale thread must keep blocking a restart until it really is finished.
    """
    release = threading.Event()
    running = threading.Event()

    def fetch(provider: str) -> ProviderHealth:
        if provider == "openai":
            running.set()
            release.wait(timeout=10)
        return unknown_health(provider)

    # Shrink the join window so the wedged thread is still alive when stop returns.
    monkeypatch.setattr(service_health, "REQUEST_TIMEOUT_SECONDS", 0.0)
    monitor = HealthMonitor(interval=3600.0, fetch=fetch)
    monitor.start()
    assert running.wait(timeout=5)

    monitor.stop()

    assert [thread.name for thread in monitor._threads] == ["provider-health-openai"]
    release.set()
    monitor.stop()
    assert monitor._threads == []


def test_start_forgets_a_kept_thread_once_it_has_finished(monkeypatch) -> None:
    """A thread stop() kept must stop blocking start() once it really ends.

    Otherwise one fetch that outlived its join would leave a dead thread in
    the list forever, and the monitor could never be restarted.
    """
    release = threading.Event()
    running = threading.Event()
    restarted = threading.Event()
    polled_again = threading.Event()

    def fetch(provider: str) -> ProviderHealth:
        if restarted.is_set():
            polled_again.set()
        elif provider == "openai":
            running.set()
            release.wait(timeout=10)
        return unknown_health(provider)

    monkeypatch.setattr(service_health, "REQUEST_TIMEOUT_SECONDS", 0.0)
    monitor = HealthMonitor(interval=3600.0, fetch=fetch)
    monitor.start()
    assert running.wait(timeout=5)
    monitor.stop()
    (kept,) = monitor._threads
    release.set()
    kept.join(timeout=5)
    assert not kept.is_alive()

    restarted.set()
    monitor.start()
    assert polled_again.wait(timeout=5), "monitor stayed inert after its kept thread finished"
    monitor.stop()
    assert monitor._threads == []


def test_live_openai_components_endpoint_includes_grouped_codex() -> None:
    """The summary drops grouped components; the full endpoint must be used."""
    assert parse_summary("openai", OPENAI_SUMMARY, now=NOW).detail == "component-not-found"
    requests = []

    def opener(request, *, timeout):
        requests.append(request.full_url)
        document = (
            OPENAI_COMPONENTS if request.full_url.endswith("/components.json") else OPENAI_SUMMARY
        )
        return _Response(json.dumps(document).encode(), {})

    health = StatusPageClient("openai", opener=opener).fetch(now=NOW)
    assert health.state is HealthState.ONLINE
    assert health.detail == "Codex API=operational"
    assert requests == ["https://status.openai.com/api/v2/components.json"]
