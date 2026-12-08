# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Edge paths that the behaviour suites reached only by accident or not at all."""

import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import doctor as doctor_module
from agent_while_true.doctor import Status
from agent_while_true.picker import NumberedPicker
from agent_while_true.providers.base import _matched_text
from agent_while_true.providers.codex import PATTERNS as CODEX_PATTERNS
from agent_while_true.providers.codex import CodexAdapter, _approval_block
from agent_while_true.states import SessionState
from agent_while_true.terminal.base import TerminalUnavailableError
from tests import harness as harness_module
from tests import screens
from tests.test_hibernate import _kit as hibernate_kit
from tests.test_picker import _candidates


@pytest.mark.parametrize("state", list(SessionState))
def test_only_the_bottom_states_are_terminal(state: SessionState) -> None:
    bottom = {
        SessionState.UNSAFE,
        SessionState.UNKNOWN,
        SessionState.PROCESS_GONE,
        SessionState.UNSUPPORTED,
    }
    assert state.is_terminal is (state in bottom)


def test_a_pattern_found_nowhere_yields_no_evidence() -> None:
    pattern = replace(CODEX_PATTERNS[0], all_of=(re.compile("never on screen"),))
    assert _matched_text(["one", "two", "three"], pattern) == ("", "")


def test_a_codex_menu_that_skips_a_number_is_not_an_approval() -> None:
    assert _approval_block(list(screens.CODEX_APPROVAL_EXEC_0_173_0)) is not None
    skipped = [
        line.replace("  2. Yes, and", "  3. Yes, and", 1)
        for line in screens.CODEX_APPROVAL_EXEC_0_173_0
    ]
    assert _approval_block(skipped) is None
    recognition = CodexAdapter().recognise(skipped, now=datetime(2026, 12, 8, tzinfo=UTC))
    assert not recognition.approval_prompt


def test_a_non_string_bridge_command_is_reported_as_unconfigured(tmp_path: Path) -> None:
    settings = tmp_path / "settings.json"
    target = tmp_path / "proxy"
    settings.write_text(
        json.dumps({"statusLine": {"type": "command", "command": 7, "refreshInterval": 60}}),
        encoding="utf-8",
    )

    check = doctor_module.check_claude_bridge(settings, target)

    assert check.status is Status.WARN
    assert check.detail == "proxy command is not configured"


def test_picker_ignores_words_between_the_numbers(tmp_path: Path) -> None:
    found = _candidates(tmp_path)
    answers = iter(["n", "please 2", ""])
    picker = NumberedPicker(read=lambda prompt: next(answers), write=lambda text: None)

    chosen = picker.run(found)

    assert chosen is not None
    assert [candidate.provider for candidate in chosen] == ["codex"]


def test_hibernate_skips_a_process_under_a_multiplexer(tmp_path: Path) -> None:
    kit, claude, codex = hibernate_kit(tmp_path)
    info = kit.inspector.processes[4101]
    kit.inspector.processes[4101] = replace(info, environ_keys=frozenset({"HOME", "TMUX"}))

    results = kit.supervisor.hibernate()

    assert results[claude].startswith("not-automatable:")
    assert results[codex] == "delivered"


def test_hibernate_skips_a_screen_it_cannot_reread(tmp_path: Path, monkeypatch) -> None:
    """The menu check needs the screen; a failed read is a refusal, not a pass."""
    kit, claude, codex = hibernate_kit(tmp_path)
    original = kit.terminal.read_visible_text
    reads: dict[str, int] = {}

    def flaky(ref, lines=40):
        reads[ref.session_id] = reads.get(ref.session_id, 0) + 1
        if ref.session_id == "/Sessions/1" and reads[ref.session_id] > 1:
            raise TerminalUnavailableError("gone")
        return original(ref, lines)

    monkeypatch.setattr(kit.terminal, "read_visible_text", flaky)

    assert kit.supervisor.hibernate() == {claude: "screen-unreadable", codex: "delivered"}
    assert [session for session, _ in kit.sent] == ["/Sessions/2"]


def test_harness_builds_cleanly(tmp_path: Path) -> None:
    assert harness_module.build(tmp_path).supervisor.sessions == {}


# -- paths a developer machine reaches by accident but CI does not ----------


def test_a_view_socket_that_cannot_start_is_logged_not_fatal(tmp_path: Path) -> None:
    from agent_while_true import cli
    from agent_while_true.control import ControlError

    class Refusing:
        def start(self) -> None:
            raise ControlError("socket in use")

    kit = harness_module.build(tmp_path)
    cli._start_view(Refusing(), kit.supervisor)  # type: ignore[arg-type]

    log = (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")
    assert "event=view_unavailable" in log


@pytest.mark.parametrize(
    ("desktop", "status"), [("KDE", Status.OK), ("GNOME", Status.WARN), ("", Status.WARN)]
)
def test_the_desktop_check_names_kde(monkeypatch, desktop: str, status: Status) -> None:
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    assert doctor_module.check_desktop().status is status


def test_a_tool_that_cannot_start_reports_no_version(monkeypatch) -> None:
    monkeypatch.setattr(doctor_module.shutil, "which", lambda name: "/usr/bin/" + name)

    def broken(*args, **kwargs):
        raise OSError("exec format error")

    monkeypatch.setattr(doctor_module.subprocess, "run", broken)
    assert doctor_module._tool_version("qdbus6", "--version") == ""


def test_two_statusline_files_from_one_moment_keep_the_first(tmp_path: Path, monkeypatch) -> None:
    """Neither file is newer, so the scan keeps one and still answers."""
    from agent_while_true import quota
    from agent_while_true.quota import Availability, ClaudeStatuslineSource

    monkeypatch.setattr(quota, "read_start_time", lambda pid: 100)
    moment = datetime.now(UTC).isoformat()
    for name in ("claude-a.json", "claude-b.json"):
        (tmp_path / name).write_text(
            json.dumps(
                {
                    "source": "claude",
                    "process": {"pid": 1, "start_time": 100},
                    "updated_at": moment,
                    "five_hour": {"used_percentage": 10},
                }
            ),
            encoding="utf-8",
        )

    snapshot = ClaudeStatuslineSource(tmp_path / "claude.json").snapshot(pid=1)

    assert snapshot.availability is Availability.AVAILABLE


@pytest.mark.parametrize(("stdout", "version"), [("qdbus 6.9\nmore\n", "qdbus 6.9"), ("  \n", "")])
def test_a_tool_version_is_its_first_output_line(monkeypatch, stdout: str, version: str) -> None:
    import subprocess

    monkeypatch.setattr(doctor_module.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(
        doctor_module.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 0, stdout=stdout, stderr=""),
    )
    assert doctor_module._tool_version("qdbus6", "--version") == version
