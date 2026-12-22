# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Edge-path coverage for recognisers, reset parsing, quota, control and helpers.

Every recogniser case below is a variation of a transcribed live screen from
``tests/screens.py``. Unless the code accepts a shape by design (trailing
Konsole padding, an extra blank row above the agent panel), each variation must
fail closed: no approval, no keep-model choice and no retry prompt.
"""

import gzip
import json
import socket
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import control, identity, policy, providers, quota, service_health, simulate
from agent_while_true.classify import Classification, Confidence, ProcessClass
from agent_while_true.config import Config
from agent_while_true.control import ControlServer
from agent_while_true.providers import claude as claude_provider
from agent_while_true.providers import codex as codex_provider
from agent_while_true.providers import timeparse
from agent_while_true.providers.base import PromptKind, ProviderAdapter
from agent_while_true.quota import Availability, ClaudeStatuslineSource, QuotaSnapshot
from agent_while_true.service_health import HealthMonitor, HealthState, StatusPageClient
from agent_while_true.state_store import _parse_episode
from agent_while_true.states import SessionState
from agent_while_true.terminal.dbus import BusError, SessionBus
from tests import screens
from tests.conftest import REAL_VIEW_WAIT
from tests.test_policy import NOW as POLICY_NOW
from tests.test_policy import QUOTA_EXHAUSTED, make_request

BERLIN = ZoneInfo("Europe/Berlin")
CODEX_NOW = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)
CLAUDE_SEEN = datetime(2026, 11, 10, 19, 32, tzinfo=BERLIN)
CODEX_LIMIT_SEEN = datetime(2026, 11, 10, 22, 52, 11, tzinfo=BERLIN)
GLYPH = "\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT}"
RULE = "─" * 60


# -- Codex recogniser -------------------------------------------------------

EXEC = screens.CODEX_APPROVAL_EXEC_0_162_1
EXEC_TITLE, EXEC_REASON, EXEC_COMMAND = EXEC[0], EXEC[2], EXEC[4]
EXEC_YES, EXEC_MIDDLE, EXEC_NO, EXEC_FOOTER = EXEC[7], EXEC[8], EXEC[9], EXEC[11]


def _codex(lines: list[str]):
    return providers.CODEX.recognise(lines, now=CODEX_NOW)


def test_codex_exec_menu_baseline_is_exact() -> None:
    assert _codex(EXEC).approval_prompt


@pytest.mark.parametrize(
    "screen",
    [
        pytest.param(
            [
                EXEC_TITLE,
                "",
                EXEC_REASON,
                "",
                *[f"  $ echo line {number}" for number in range(10)],
                "  1. Yes, proceed (y)",
                EXEC_MIDDLE,
                EXEC_NO,
                "",
                EXEC_FOOTER,
            ],
            id="no-cursor-within-twelve-rows",
        ),
        pytest.param([*EXEC[:8], *EXEC[9:]], id="skipped-item-number"),
        pytest.param(
            [*EXEC[:10], "  5. Yes, and always allow everything (x)", *EXEC[10:]],
            id="fifth-item",
        ),
        pytest.param([EXEC_TITLE, "", EXEC_COMMAND, "", EXEC_YES, "", EXEC_FOOTER], id="one-item"),
        pytest.param([*EXEC[:7], "  0. Previous step", *EXEC[7:]], id="numbered-row-above-cursor"),
    ],
)
def test_codex_approval_variations_fail_closed(screen: list[str]) -> None:
    recognition = _codex(screen)

    assert not recognition.approval_prompt
    assert recognition.approval_fingerprint == ""
    assert codex_provider._approval_block(screen) is None


KEEP = screens.CODEX_0_167_KEEP_MODEL_DIALOG
SUBTITLE = KEEP.index("  Switch to gpt-6-luna for lower credit usage?")


def test_keep_model_dialog_without_blank_row_before_items_stays_manual() -> None:
    screen = [*KEEP[: SUBTITLE + 1], *KEEP[SUBTITLE + 3 :]]

    assert codex_provider._keep_model_dialog(screen) is None
    assert not _codex(screen).keep_model_fingerprint


def test_keep_model_dialog_without_title_row_above_subtitle_stays_manual() -> None:
    # The subtitle on the very first row leaves no room for the title.
    screen = KEEP[SUBTITLE:]

    assert codex_provider._keep_model_dialog(screen) is None
    assert not _codex(screen).keep_model_fingerprint


def test_recap_glued_to_the_banner_is_not_stripped_and_stays_manual() -> None:
    limit = screens.CODEX_0_167_LIMIT_WITH_RECAP
    recap = next(index for index, line in enumerate(limit) if "↳ Recap:" in line)
    screen = [*limit[: recap - 1], *limit[recap:]]  # no blank row above the recap

    assert codex_provider._without_recap(screen) == screen
    result = providers.CODEX.recognise(screen, now=CODEX_LIMIT_SEEN)
    assert not result.retry_prompt


def test_adapters_name_only_their_own_executables() -> None:
    assert providers.CODEX.executable_names() == frozenset({"codex"})
    assert providers.CLAUDE.executable_names() == frozenset({"claude"})


# -- Claude recogniser ------------------------------------------------------


def _claude(lines: list[str]):
    return providers.CLAUDE.recognise(lines, now=CLAUDE_SEEN)


def test_claude_limit_composer_with_konsole_padding_is_still_the_retry_prompt() -> None:
    result = _claude([*screens.CLAUDE_LIMIT_COMPOSER, "", "  "])

    assert result.retry_prompt
    assert result.composer_empty


def test_claude_limit_text_below_the_composer_is_not_a_limit_composer() -> None:
    screen = [
        RULE,
        GLYPH + " ",
        RULE,
        "  ⎿  You've hit your session limit · resets 8:10pm (Europe/Berlin)",
    ]
    result = _claude(screen)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.composer_empty
    assert not result.retry_prompt
    assert "claude/limit-composer" not in result.matched_ids


def test_claude_agent_panel_after_two_blank_rows_is_still_cut() -> None:
    panel = screens.CLAUDE_2_1_292_AGENT_PANEL
    blank = panel.index("")
    result = _claude([*panel[:blank], "", *panel[blank:]])

    assert result.composer_empty
    assert result.background_agents
    assert result.action is None


DONT_ASK = screens.CLAUDE_APPROVAL_DONT_ASK_AGAIN
CREATE = screens.CLAUDE_APPROVAL_CREATE_LIVE
CREATE_QUESTION = next(index for index, line in enumerate(CREATE) if "Do you want" in line)


@pytest.mark.parametrize(
    ("screen", "layout"),
    [
        pytest.param(
            [line.replace("   2. Yes, and", "   3. Yes, and") for line in DONT_ASK],
            "middle-item",
            id="middle-item-misnumbered",
        ),
        pytest.param(
            [
                "  for uv run commands in /home/user/project",
                "   3. No, and tell Claude what to do differently (esc)",
                "",
                " Esc to cancel · Tab to amend",
            ],
            "middle-item",
            id="middle-item-scrolled-off",
        ),
        pytest.param(
            [*CREATE[:CREATE_QUESTION], "  9. earlier item", *CREATE[CREATE_QUESTION:]],
            "explanation",
            id="numbered-row-in-explanation",
        ),
        pytest.param(
            [*CREATE[:CREATE_QUESTION], "  " + GLYPH + " stray cursor", *CREATE[CREATE_QUESTION:]],
            "explanation",
            id="cursor-in-explanation",
        ),
    ],
)
def test_claude_approval_variations_fail_closed(screen: list[str], layout: str) -> None:
    result = _claude(screen)

    assert not result.approval_prompt
    assert result.approval_fingerprint == ""
    assert claude_provider.approval_layout(screen) == layout
    assert claude_provider._approval_block(screen) is None


def test_claude_approval_block_returns_the_exact_frame() -> None:
    block = claude_provider._approval_block(DONT_ASK)

    assert block is not None
    assert block[-1] == DONT_ASK[-1]
    assert _claude(DONT_ASK).approval_prompt


def test_will_not_self_resume_alone_is_waiting_for_reset() -> None:
    match = SimpleNamespace(pattern=SimpleNamespace(kind=PromptKind.WILL_NOT_SELF_RESUME))
    healing = SimpleNamespace(pattern=SimpleNamespace(kind=PromptKind.LIMIT_BLOCKED))

    assert ProviderAdapter._derive_state((match,)) is SessionState.WAITING_FOR_RESET
    assert ProviderAdapter._derive_state((match, healing)) is SessionState.LIMIT_BLOCKED


# -- reset-time parsing -----------------------------------------------------


def test_unresolvable_host_zone_is_no_reason_to_read_a_local_clock_as_utc(monkeypatch) -> None:
    class NoZoneinfoPath:
        def __init__(self, _value: str) -> None:
            pass

        def resolve(self) -> Path:
            return Path("/etc/custom-localtime")

    monkeypatch.setattr(timeparse, "Path", NoZoneinfoPath)
    now = datetime(2026, 9, 5, 18, 0, tzinfo=UTC)

    assert timeparse._local_zone() is None
    # The process's own zone, whatever it is, prints that very wall clock.
    parsed = timeparse.parse_reset("resets 8:10pm", now)
    assert parsed is not None
    assert parsed > now
    assert parsed.astimezone().strftime("%H:%M") == "20:10"


def test_zero_relative_reset_is_no_reset() -> None:
    now = datetime(2026, 9, 5, 18, 0, tzinfo=UTC)

    assert timeparse.parse_relative("resets in 0h 0m", now) is None
    assert timeparse.parse_reset("resets in 0m", now) is None


@pytest.mark.parametrize("text", ["resets Sep 10, 13pm", "resets Sep 10, 9:75 PM"])
def test_dated_reset_with_impossible_clock_is_refused(text: str) -> None:
    assert timeparse.parse_reset(text, datetime(2026, 9, 5, 18, 0, tzinfo=BERLIN)) is None


def test_todays_weekday_already_past_means_next_week() -> None:
    monday = datetime(2026, 9, 7, 10, 0, tzinfo=BERLIN)
    assert monday.weekday() == 0

    assert timeparse.parse_reset("resets Mon 9:00am", monday) == datetime(
        2026, 9, 14, 9, 0, tzinfo=BERLIN
    )


# -- provider status pages --------------------------------------------------


class _Response:
    def __init__(self, body: bytes, headers: dict[str, str], status: int = 200) -> None:
        self._body = body
        self.headers = headers
        self.status = status

    def read(self, size: int = -1) -> bytes:
        return self._body if size < 0 else self._body[:size]

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None


def _summary(*components: tuple[str, str]) -> bytes:
    document = {
        "status": {"indicator": "none"},
        "components": [
            {"id": component_id, "name": name, "status": "operational"}
            for component_id, name in components
        ],
    }
    return json.dumps(document).encode()


DOCUMENTS = {
    "status.openai.com": _summary(("01KMP3KP5MGE23B80K1EK4S8PV", "Codex API")),
    "status.claude.com": _summary(
        ("yyzkbfz2thpt", "Claude Code"), ("k8w3r06qmzrp", "Claude API (api.anthropic.com)")
    ),
}


class _Connection:
    made: ClassVar[list[_Connection]] = []

    def __init__(self, host: str, port, *, timeout: float) -> None:
        self.host = host
        self.paths: list[str] = []
        self.closed = False
        _Connection.made.append(self)

    def request(self, method: str, path: str, *, headers: dict[str, str]) -> None:
        assert method == "GET"
        self.paths.append(path)

    def getresponse(self) -> _Response:
        return _Response(DOCUMENTS[self.host], {})

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def fake_status_connection(monkeypatch) -> type[_Connection]:
    _Connection.made = []
    monkeypatch.setattr(service_health.http.client, "HTTPSConnection", _Connection)
    return _Connection


def test_gzip_bomb_status_response_is_unknown() -> None:
    bomb = gzip.compress(b" " * (service_health.MAX_RESPONSE_BYTES + 10))
    assert len(bomb) < service_health.MAX_RESPONSE_BYTES
    client = StatusPageClient(
        "openai", opener=lambda *_a, **_k: _Response(bomb, {"Content-Encoding": "gzip"})
    )

    health = client.fetch(now=CODEX_NOW)

    assert health.state is HealthState.UNKNOWN
    assert health.detail == "status-unreachable"


def test_status_url_query_is_kept_on_the_persistent_path(
    monkeypatch, fake_status_connection
) -> None:
    monkeypatch.setitem(
        service_health.STATUS_URLS,
        "openai",
        "https://status.openai.com/api/v2/components.json?scope=codex",
    )
    client = StatusPageClient("openai")

    assert client.fetch(now=CODEX_NOW).state is HealthState.ONLINE
    assert fake_status_connection.made[0].paths == ["/api/v2/components.json?scope=codex"]
    client.close()
    assert fake_status_connection.made[0].closed


def test_unknown_parse_is_never_cached_for_conditional_requests() -> None:
    document = json.dumps({"status": {"indicator": "none"}, "components": []}).encode()
    responses = [
        _Response(document, {"ETag": 'W/"empty"'}),
        _Response(b"", {}, status=304),
    ]
    client = StatusPageClient("openai", opener=lambda *_a, **_k: responses.pop(0))

    assert client.fetch(now=CODEX_NOW).state is HealthState.UNKNOWN
    assert client._etag is None
    assert client._cached is None
    assert client.fetch(now=CODEX_NOW).state is HealthState.UNKNOWN


def test_fetch_summary_and_default_monitor_use_the_status_client(fake_status_connection) -> None:
    health = service_health.fetch_summary("openai", now=CODEX_NOW)
    assert health.state is HealthState.ONLINE
    assert health.checked_at == CODEX_NOW

    monitor = HealthMonitor()
    monitor.poll_once()
    snapshot = monitor.snapshot()

    assert {provider: item.state for provider, item in snapshot.items()} == {
        "openai": HealthState.ONLINE,
        "anthropic": HealthState.ONLINE,
    }
    assert {connection.host for connection in fake_status_connection.made} == set(DOCUMENTS)


# -- quota process tree and pruning -----------------------------------------


def test_child_lists_drop_duplicate_and_non_positive_pids(tmp_path: Path, monkeypatch) -> None:
    main = tmp_path / "123/task/123"
    main.mkdir(parents=True)
    (main / "children").write_text("456 0 456 -7 789")
    monkeypatch.setattr(quota, "PROC", tmp_path)

    assert quota._process_children(123) == (456, 789)


def test_rollout_search_visits_a_shared_child_once(tmp_path: Path, monkeypatch) -> None:
    # 123 -> 456, 789 and 456 -> 789: a diamond must not rescan 789.
    tree = {123: (456, 789), 456: (789, 123), 789: ()}
    visited: list[int] = []

    def children(pid: int) -> tuple[int, ...]:
        visited.append(pid)
        return tree[pid]

    monkeypatch.setattr(quota, "PROC", tmp_path)
    monkeypatch.setattr(quota, "_process_children", children)
    monkeypatch.setattr(quota, "_process_codex_home", lambda pid: None)

    assert quota._find_codex_rollouts(123) == ()
    assert visited == [123, 456, 789]


def test_prune_keeps_a_file_it_cannot_remove(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        quota, "read_start_time", lambda pid: (_ for _ in ()).throw(quota.ProcessGoneError(""))
    )
    path = tmp_path / "claude-gone.json"
    path.write_text(
        json.dumps(
            {
                "source": "claude",
                "process": {"pid": 3, "start_time": 100},
                "updated_at": CODEX_NOW.isoformat(),
                "five_hour": {"used_percentage": 10},
            }
        )
    )
    source = ClaudeStatuslineSource(tmp_path / "claude.json")
    original_unlink = Path.unlink

    def refuse(self: Path, missing_ok: bool = False) -> None:
        if self == path:
            raise PermissionError("read-only")
        original_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse)

    assert source.prune_stale(now=path.stat().st_mtime + 3 * 24 * 3600) == 0
    assert path.exists()


# -- control channel --------------------------------------------------------


class _FakeConnection:
    def __init__(self, payload: bytes = b'{"op": "status"}\n', error: bool = False) -> None:
        self.payload = payload
        self.error = error
        self.sent: list[bytes] = []

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        return None

    def settimeout(self, _value: float) -> None:
        return None

    def recv(self, _size: int) -> bytes:
        if self.error:
            raise ConnectionResetError("peer reset")
        payload, self.payload = self.payload, b""
        return payload

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)


def test_poll_serves_at_most_the_per_poll_bound(tmp_path: Path) -> None:
    accepted: list[_FakeConnection] = []

    class Queue:
        def accept(self):
            connection = _FakeConnection()
            accepted.append(connection)
            return connection, None

        def close(self) -> None:
            return None

    server = ControlServer.in_directory(tmp_path)
    server._sock = Queue()  # type: ignore[assignment]
    calls: list[str] = []

    def handler(op: str, _request: dict[str, object]) -> dict[str, object]:
        calls.append(op)
        return {"ok": True}

    assert server.poll(handler) == control._MAX_CONNECTIONS_PER_POLL
    assert len(accepted) == control._MAX_CONNECTIONS_PER_POLL
    assert calls == ["status"] * control._MAX_CONNECTIONS_PER_POLL
    server.close()


def test_a_connection_that_fails_to_read_is_not_served() -> None:
    calls: list[str] = []
    connection = _FakeConnection(error=True)

    served = control._serve_one(connection, lambda op, _r: calls.append(op) or {"ok": True})  # type: ignore[arg-type]

    assert served is False
    assert calls == []
    assert connection.sent == []


def test_real_wait_on_a_closed_socket_reports_no_client(tmp_path: Path) -> None:
    server = ControlServer.in_directory(tmp_path)
    closed = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    closed.close()
    server._sock = closed

    assert REAL_VIEW_WAIT(server, 0.0) is False
    server._sock = None


def test_close_leaves_a_successors_socket_file_alone(tmp_path: Path) -> None:
    server = ControlServer.in_directory(tmp_path)
    server.start()
    server.path.unlink()
    server.path.write_text("successor")  # same path, different inode

    server.close()

    assert server.path.read_text() == "successor"


# -- policy -----------------------------------------------------------------

CODEX_AGENT = Classification(ProcessClass.CODEX, Confidence.HIGH, ("comm=codex",))


def test_capacity_retry_with_unreadable_retry_state_is_refused() -> None:
    recognition = providers.CODEX.recognise(screens.CODEX_MODEL_CAPACITY, now=POLICY_NOW)
    assert recognition.capacity_prompt
    available = QuotaSnapshot("codex", Availability.AVAILABLE, "test", observed_at=POLICY_NOW)
    request = make_request(
        classification=CODEX_AGENT,
        recognition=recognition,
        quota=available,
        retry_state_valid=False,
    )

    decision = policy.evaluate(request)

    assert not decision.allowed
    assert decision.reason == "retry-state-unreadable"


def test_stale_exhausted_quota_neither_vetoes_nor_clears_another_window() -> None:
    fresh = make_request(quota=QUOTA_EXHAUSTED)
    stale = make_request(quota=replace(QUOTA_EXHAUSTED, observed_at=POLICY_NOW - timedelta(days=1)))

    assert policy._check_no_other_limit(fresh) == "other-limit-still-exhausted:session"
    assert stale.quota.is_stale(POLICY_NOW)
    assert policy._check_no_other_limit(stale) is None


# -- small helpers ----------------------------------------------------------


def test_simulated_process_table_identifies_only_known_pids() -> None:
    processes = simulate._Processes()
    info = processes.agent(4242)

    assert processes.identify(4242) == info.identity
    assert processes.identify(1) is None


def test_auto_yes_scenario_fails_when_full_auto_would_not_start_with_auto_yes(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(Config, "starts_auto_yes", property(lambda self: False))

    result = simulate.scenario_auto_yes_on_at_start(tmp_path)

    assert not result.passed
    assert result.sent == []


class _AuthSocket:
    def __init__(self, data: bytes, *, endless: bool = False) -> None:
        self.data = data
        self.endless = endless

    def recv(self, _size: int) -> bytes:
        if self.endless:
            return b"x"
        chunk, self.data = self.data[:1], self.data[1:]
        return chunk


@pytest.mark.parametrize(
    "sock",
    [_AuthSocket(b"OK 1234"), _AuthSocket(b"", endless=True)],
    ids=["closed-early", "never-ending-line"],
)
def test_bus_authentication_line_must_end_in_time(sock: _AuthSocket) -> None:
    bus = SessionBus(path="/nonexistent/bus")

    with pytest.raises(BusError, match="authentication ended early"):
        bus._auth_line(sock)  # type: ignore[arg-type]


def test_bus_authentication_line_is_read_up_to_its_terminator() -> None:
    bus = SessionBus(path="/nonexistent/bus")

    assert bus._auth_line(_AuthSocket(b"OK abc\r\nBEGIN")) == b"OK abc\r\n"  # type: ignore[arg-type]


def test_episode_with_non_text_reset_is_rejected() -> None:
    episode = {
        "key": "k",
        "provider": "codex",
        "session": "konsole|svc|/Sessions/1",
        "process": "1:2:pts/3",
        "prompt_key": "a" * 64,
        "reset_at": "2026-09-05T20:00:00+00:00",
        "first_seen_at": "2026-09-05T19:00:00+00:00",
    }

    assert _parse_episode(episode) is not None
    assert _parse_episode({**episode, "reset_at": 1_757_102_400}) is None
    assert _parse_episode({**episode, "first_seen_at": None}) is None


def test_unknown_provider_account_is_unavailable() -> None:
    account = identity.session_account("gemini", 1234)

    assert account == identity.SessionAccount("gemini", "unavailable")
    assert account.label() == "gemini"


def test_codex_account_lookup_is_dispatched_per_process(monkeypatch) -> None:
    looked_up: list[int] = []

    def codex_account(pid: int) -> identity.SessionAccount:
        looked_up.append(pid)
        return identity.SessionAccount("codex-dmo", "unavailable")

    monkeypatch.setattr(identity, "codex_session_account", codex_account)

    assert identity.session_account("codex", 4321) == identity.SessionAccount(
        "codex-dmo", "unavailable"
    )
    assert looked_up == [4321]
