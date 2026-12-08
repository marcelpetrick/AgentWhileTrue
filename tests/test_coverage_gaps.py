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
