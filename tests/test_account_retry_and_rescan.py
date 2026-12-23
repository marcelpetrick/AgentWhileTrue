# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Accounts, the picker, provider health and Shift+A keep telling the truth.

A failed lookup or check is shown as failed and tried again, a rescan drops a
tab that may no longer be watched, and a refused key press changes nothing.
"""

import inspect
import io
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import ClassVar
from unittest.mock import Mock

import pytest

from agent_while_true import cli, doctor
from agent_while_true.classify import Confidence
from agent_while_true.config import Config, Mode
from agent_while_true.control import OP_YIELD_INPUT, ControlServer
from agent_while_true.identity import SessionAccount
from agent_while_true.lock import SingleInstanceLock
from agent_while_true.picker import Candidate, NumberedPicker, discover
from agent_while_true.service_health import HealthState, StatusPageClient, parse_summary
from agent_while_true.terminal.konsole import KonsoleAdapter
from agent_while_true.ui import account_columns, render_status
from tests import harness

PID = 4101
NOW = datetime(2026, 9, 24, 12, tzinfo=UTC)
FAILED = SessionAccount("claude-dmo", "unavailable")
FOUND = SessionAccount("claude-dmo", "me@work.example.com")


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


# -- accounts ---------------------------------------------------------------


def _claude_tab(tmp_path: Path, mode: Mode = Mode.AUTO) -> harness.Harness:
    kit = harness.build(tmp_path, mode=mode)
    kit.inspector.add_claude(PID)
    kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=PID, title="claude")
    return kit


def _answer_lookups(monkeypatch: pytest.MonkeyPatch, *answers: SessionAccount) -> list[int]:
    """Answer account lookups in this order; returns the PIDs asked about."""
    pending = list(answers)
    lookups: list[int] = []

    def account(provider: str, pid: int) -> SessionAccount:
        lookups.append(pid)
        return pending.pop(0)

    monkeypatch.setattr(cli, "session_profile", lambda provider, pid: "claude-dmo")
    monkeypatch.setattr(cli, "session_account", account)
    return lookups


def test_a_failed_account_lookup_is_repeated_until_it_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = _claude_tab(tmp_path)
    lookups = _answer_lookups(monkeypatch, FAILED, FOUND)
    cli._sync_all_sessions(kit.supervisor)
    (session,) = kit.supervisor.sessions.values()

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    assert not session.account_resolved
    assert account_columns(session.account_label) == ("claude-dmo", "unavailable")

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    assert session.account_resolved
    assert session.account_label == "claude-dmo · me@work.example.com"

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    assert lookups == [PID, PID]


def test_a_newly_selected_session_is_asked_about_once_per_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = _claude_tab(tmp_path)
    lookups = _answer_lookups(monkeypatch, FAILED, FOUND)

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    (session,) = kit.supervisor.sessions.values()
    assert lookups == [PID]
    assert not session.account_resolved

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)
    assert lookups == [PID, PID]
    assert session.account_resolved


def test_an_exited_process_is_not_asked_about_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without its environment it would be labelled with the default login."""
    kit = _claude_tab(tmp_path)
    lookups = _answer_lookups(monkeypatch, FOUND)
    cli._sync_all_sessions(kit.supervisor)
    (session,) = kit.supervisor.sessions.values()
    kit.inspector.remove(PID)

    cli._sync_all_sessions(kit.supervisor, show_accounts=True)

    assert lookups == []
    assert session.account_label == "claude-dmo"


@pytest.mark.parametrize(("answer", "resolved"), [(FAILED, False), (FOUND, True)])
def test_the_first_selection_records_whether_the_account_was_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: SessionAccount, resolved: bool
) -> None:
    kit = _claude_tab(tmp_path, mode=Mode.OBSERVE)
    _answer_lookups(monkeypatch, answer)
    monkeypatch.setattr(cli, "SystemInspector", lambda: kit.inspector)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli, "_loop", lambda *args, **kwargs: cli.EXIT_OK)
    args = cli.build_parser().parse_args(["run", "--observe", "--all"])

    code = cli._supervise(kit.supervisor, kit.supervisor.config, args, Terminal(), Mock())

    assert code == cli.EXIT_OK
    (session,) = kit.supervisor.sessions.values()
    assert session.account_resolved is resolved


def test_a_failed_lookup_reads_unavailable_and_a_pending_one_a_dash() -> None:
    assert account_columns(FAILED.label()) == ("claude-dmo", "unavailable")
    assert account_columns(FAILED.label(), redact=True) == ("claude", "unavailable")
    assert account_columns("claude-dmo") == ("claude-dmo", "-")


# -- picker -----------------------------------------------------------------


def _start_shell(kit: harness.Harness) -> None:
    kit.inspector.add_shell(PID)


def _edit_a_file_named_claude(kit: harness.Harness) -> None:
    info = kit.inspector.add_claude(PID)
    kit.inspector.processes[PID] = replace(
        info,
        identity=replace(info.identity, exe="/usr/bin/vim"),
        comm="vim",
        cmdline=("vim", "/some/path/claude"),
    )


@pytest.mark.parametrize(
    ("change", "provider", "confidence"),
    [(_start_shell, None, None), (_edit_a_file_named_claude, "claude", Confidence.LOW)],
    ids=["idle-shell", "low-confidence"],
)
def test_a_rescan_drops_the_tick_of_a_tab_that_became_ineligible(
    tmp_path: Path,
    change: Callable[[harness.Harness], None],
    provider: str | None,
    confidence: Confidence | None,
) -> None:
    kit = _claude_tab(tmp_path)
    answers = iter(["r", ""])
    screens: list[str] = []

    def rescan() -> list[Candidate]:
        change(kit)
        (candidate,) = found = discover(kit.terminal, kit.inspector)
        assert not candidate.eligible
        assert candidate.provider == provider
        assert confidence in {None, candidate.classification.confidence}
        return found

    picker = NumberedPicker(read=lambda prompt: next(answers), write=screens.append)
    chosen = picker.run(discover(kit.terminal, kit.inspector), rescan=rescan)

    assert chosen == []
    assert "[x] 1" in screens[0]
    assert "[ ] 1" in screens[1]


# -- provider health --------------------------------------------------------

UNUSABLE_DOCUMENTS = [
    ("other", {}, "unsupported-provider"),
    ("openai", [], "malformed-status"),
    ("openai", {}, "missing-components"),
    ("openai", {"components": []}, "component-not-found"),
    (
        "openai",
        {
            "components": [
                {"id": "01KMP3KP5MGE23B80K1EK4S8PV", "name": "Codex API", "status": "new-word"}
            ]
        },
        "unknown-component-status",
    ),
]


@pytest.mark.parametrize(("provider", "document", "detail"), UNUSABLE_DOCUMENTS)
def test_an_unusable_status_document_carries_the_time_of_the_check(
    provider: str, document: object, detail: str
) -> None:
    health = parse_summary(provider, document, now=NOW)
    assert (health.state, health.detail) == (HealthState.UNKNOWN, detail)
    assert health.checked_at == NOW


def test_the_dashboard_says_when_an_unusable_status_was_fetched() -> None:
    class Response(io.BytesIO):
        status = 200
        headers: ClassVar = {}

    body = json.dumps({"components": []}).encode()
    client = StatusPageClient("openai", opener=lambda *args, **kwargs: Response(body))
    health = client.fetch(now=NOW)
    assert health.checked_at == NOW

    text = render_status(
        [],
        now=NOW + timedelta(seconds=3),
        config=Config(),
        service_health={"openai": health},
    )
    assert "UNKNOWN (3s ago; component-not-found)" in text


# -- terminal adapter -------------------------------------------------------


def test_doctor_checks_the_autodetecting_production_adapter() -> None:
    assert inspect.signature(doctor.run).parameters["adapter_factory"].default is KonsoleAdapter


# -- Shift+A ----------------------------------------------------------------


def test_a_refused_shift_a_keeps_the_way_back_to_ask_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, mode=Mode.ASK)
    config = kit.supervisor.config
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    other = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    requests: list[str] = []
    seen: list[tuple[Mode, bool]] = []

    def poll(self: ControlServer, handle: Callable[[str, dict[str, object]], object]) -> None:
        """Deliver a waiting request without needing a real socket."""
        if requests:
            assert handle(requests.pop(), {}) == {"ok": True, "detail": "input control released"}

    def ask_for_the_lock() -> str:
        requests.append(OP_YIELD_INPUT)
        return ""

    def press_a_while_the_other_watcher_is_busy() -> str:
        other.acquire()
        return "A"

    def other_watcher_exits() -> str:
        other.release()
        kit.clock.advance(cli.HANDOVER_GRACE_SECONDS + 1)
        return ""

    steps = iter(
        [
            lambda: "A",
            ask_for_the_lock,
            press_a_while_the_other_watcher_is_busy,
            other_watcher_exits,
            lambda: "A",
            lambda: "q",
        ]
    )

    def read(self: cli.TerminalKeys, timeout: float) -> str:
        seen.append((kit.supervisor.config.mode, lock.held))
        return next(steps)()

    monkeypatch.setattr(cli.signal, "signal", lambda signum, callback: None)
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.TerminalKeys, "read", read)
    monkeypatch.setattr(ControlServer, "poll", poll)
    monkeypatch.setattr(cli, "request_yield_input", lambda runtime: (False, "action-in-flight"))
    args = cli.build_parser().parse_args(["run", "--ask"])
    lock.acquire()
    try:
        assert cli._loop(kit.supervisor, config, args, Terminal(), lock) == cli.EXIT_OK
    finally:
        other.release()
        lock.release()

    yielded = (Mode.OBSERVE, False)
    assert seen == [
        (Mode.ASK, True),
        (Mode.AUTO, True),
        yielded,
        yielded,
        (Mode.AUTO, True),
        (Mode.ASK, True),
    ]
    assert kit.supervisor.config == config
