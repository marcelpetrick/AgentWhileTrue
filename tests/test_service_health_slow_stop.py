# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Stopping the health monitor leaves a request that is still running alone."""

import json
import threading

from agent_while_true import service_health
from agent_while_true.service_health import HealthMonitor, HealthState
from tests.test_service_health import _component, _Response, _summary


def test_stop_closes_only_the_connections_of_finished_pollers(monkeypatch) -> None:
    entered = threading.Event()
    release = threading.Event()
    crashes: list[object] = []

    class Connection:
        def __init__(self, provider: str) -> None:
            self.provider = provider
            self.closed = False

        def request(self, method, path, *, headers) -> None:
            if self.provider == "openai":
                entered.set()
                assert release.wait(timeout=10)

        def getresponse(self) -> _Response:
            component = _component("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API", "operational")
            return _Response(json.dumps(_summary(component)).encode(), {})

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(threading, "excepthook", crashes.append)
    monkeypatch.setattr(service_health.urllib.request, "getproxies", dict)
    monitor = HealthMonitor(interval=3600.0)
    connections = {provider: Connection(provider) for provider in monitor._clients}
    for provider, client in monitor._clients.items():
        client._connection = connections[provider]  # type: ignore[assignment]
    monitor.start()
    assert entered.wait(timeout=5)
    # Shrink the join window so the wedged thread is still alive when stop returns.
    monkeypatch.setattr(service_health, "REQUEST_TIMEOUT_SECONDS", 0.0)
    monitor.stop()
    (kept,) = monitor._threads
    assert {name: item.closed for name, item in connections.items()} == {
        "openai": False,
        "anthropic": True,
    }

    release.set()
    kept.join(timeout=5)
    assert not kept.is_alive()
    assert crashes == []
    assert monitor.snapshot()["openai"].state is HealthState.ONLINE

    monitor.stop()
    assert connections["openai"].closed
