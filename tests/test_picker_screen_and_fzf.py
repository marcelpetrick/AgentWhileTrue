# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin the picker's exact screen text, its fzf invocation and how fzf's answer is read."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from agent_while_true import picker
from agent_while_true.picker import (
    PickerState,
    discover,
    fzf_available,
    pick_with_fzf,
    preselected,
    render,
)
from tests import harness as harness_module
from tests.test_picker import _candidates

COMMAND_ROWS = [
    "  <number>  toggle a session",
    "  a         select all detected agents",
    "  n         select none",
    "  r         rescan",
    "  <enter>   start watching the selected sessions",
    "  q         quit",
]


def test_render_shows_numbered_rows_marks_and_the_command_list(tmp_path: Path) -> None:
    candidates = _candidates(tmp_path)
    state = PickerState(candidates, preselected(candidates))
    state.toggle(2)
    assert render(state).split("\n") == [
        "Agent While True - select sessions to watch",
        "",
        " [x] 1   Claude     pts/3    PID 15102    /home/user/project",
        " [ ] 2   Codex      pts/5    PID 15591    /home/user/other",
        " [ ] 3   Shell      pts/4    PID 15201    /home/user   (idle-shell)",
        "",
        *COMMAND_ROWS,
    ]


def test_render_of_an_empty_discovery_says_so() -> None:
    assert render(PickerState([])).split("\n") == [
        "Agent While True - select sessions to watch",
        "",
        "  no Konsole sessions found",
        "",
        *COMMAND_ROWS,
    ]


def test_discovery_continues_past_a_vanished_process(tmp_path: Path) -> None:
    kit = harness_module.build(tmp_path)
    kit.terminal.add("/Sessions/1", shell_pid=1, foreground_pid=4242)  # no such process
    claude = kit.inspector.add_claude(15102)
    kit.terminal.add("/Sessions/2", shell_pid=2, foreground_pid=claude.identity.pid)
    found = discover(kit.terminal, kit.inspector)
    assert [candidate.provider for candidate in found] == ["claude"]


def test_discovery_continues_past_a_process_that_exits_while_classified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness_module.build(tmp_path)
    first = kit.inspector.add_claude(15102)
    second = kit.inspector.add_codex(15591)
    kit.terminal.add("/Sessions/1", shell_pid=1, foreground_pid=first.identity.pid)
    kit.terminal.add("/Sessions/2", shell_pid=2, foreground_pid=second.identity.pid)
    real = picker.classify

    def flaky(info):
        if info.identity.pid == first.identity.pid:
            raise OSError("gone")
        return real(info)

    monkeypatch.setattr(picker, "classify", flaky)
    assert [candidate.provider for candidate in discover(kit.terminal, kit.inspector)] == ["codex"]


def test_fzf_availability_follows_the_search_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert fzf_available() is False
    fzf = tmp_path / "fzf"
    fzf.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    fzf.chmod(0o700)
    assert fzf_available() is True
    (tmp_path / "fzf").unlink()
    upper = tmp_path / "FZF"
    upper.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    upper.chmod(0o700)
    if not (tmp_path / "fzf").exists():  # case-sensitive file system
        assert fzf_available() is False


class _Done:
    def __init__(self, returncode: int, stdout: str) -> None:
        self.returncode = returncode
        self.stdout = stdout


def _fake_fzf(
    monkeypatch: pytest.MonkeyPatch, stdout: str, returncode: int = 0
) -> list[tuple[list[str], dict[str, object]]]:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def run(argv: list[str], **kwargs: object) -> _Done:
        calls.append((argv, kwargs))
        return _Done(returncode, stdout)

    monkeypatch.setattr(picker, "fzf_available", lambda: True)
    monkeypatch.setattr(picker.subprocess, "run", run)
    return calls


def test_fzf_gets_the_exact_command_and_tab_separated_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _fake_fzf(monkeypatch, "")
    pick_with_fzf(_candidates(tmp_path))
    assert calls == [
        (
            ["fzf", "--multi", "--with-nth=2..", "--delimiter=\t"],
            {
                "input": "1\tClaude\tpts/3\t15102\t/home/user/project\n"
                "2\tCodex\tpts/5\t15591\t/home/user/other",
                "capture_output": True,
                "text": True,
                "check": False,
            },
        )
    ]


def test_fzf_answer_lines_are_matched_by_their_leading_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_fzf(monkeypatch, "1\tClaude\tpts/3\t15102\t/a b\n2\tCodex\n0\tnone\n3\tbeyond\n")
    chosen = pick_with_fzf(_candidates(tmp_path))
    assert chosen is not None
    assert [candidate.provider for candidate in chosen] == ["claude", "codex"]


def test_fzf_answer_with_spaces_before_the_tab_is_not_a_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_fzf(monkeypatch, "1 x\tClaude\n")
    assert pick_with_fzf(_candidates(tmp_path)) == []


def test_fzf_is_not_started_without_an_eligible_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _fake_fzf(monkeypatch, "1\n")
    shell_only = [c for c in _candidates(tmp_path) if not c.eligible]
    assert pick_with_fzf(shell_only) is None
    assert calls == []


def test_fzf_unavailable_is_never_started(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_fzf(monkeypatch, "1\n")
    monkeypatch.setattr(picker, "fzf_available", lambda: False)
    assert pick_with_fzf(_candidates(tmp_path)) is None
    assert calls == []
    assert os.environ.get("PATH") is not None
