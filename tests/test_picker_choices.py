# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Picker answers that used to be misread: a rescan, an odd digit, a broken fzf."""

import io
from pathlib import Path

import pytest

from agent_while_true import cli
from agent_while_true.config import Mode
from agent_while_true.picker import NumberedPicker, pick_with_fzf
from tests import harness
from tests.test_picker import _candidates, _fzf


def test_rescan_offers_an_agent_that_started_meanwhile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kit = harness.build(tmp_path, mode=Mode.OBSERVE)
    kit.inspector.add_claude(101)
    kit.terminal.add("/Sessions/1", shell_pid=1, foreground_pid=101, title="first")
    monkeypatch.setattr(cli, "_check_privileges", lambda *args: True)
    monkeypatch.setattr(cli, "_build_supervisor", lambda *args: kit.supervisor)
    monkeypatch.setattr(cli, "SystemInspector", lambda: kit.inspector)
    monkeypatch.setattr(cli, "_loop", lambda *args, **kwargs: cli.EXIT_OK)
    answers = iter(["r", "2", ""])

    def reader(prompt: str) -> str:
        answer = next(answers)
        if answer == "r":
            kit.inspector.add_codex(202)
            kit.terminal.add("/Sessions/2", shell_pid=2, foreground_pid=202, title="second")
        return answer

    args = cli.build_parser().parse_args(["run", "--observe", "--no-fzf", "--once"])
    config = cli.replace(kit.supervisor.config, use_fzf=False)
    assert cli.command_run(config, args, io.StringIO(), reader) == cli.EXIT_OK

    watched = {session.identity.pid for session in kit.supervisor.sessions.values()}
    assert watched == {101, 202}


@pytest.mark.parametrize("typed", ["²", "1²", "①"])
def test_a_digit_that_is_not_a_number_is_ignored(tmp_path: Path, typed: str) -> None:
    answers = iter([typed, ""])
    picker = NumberedPicker(read=lambda prompt: next(answers), write=lambda text: None)
    chosen = picker.run(_candidates(tmp_path))
    assert chosen is not None
    assert [candidate.provider for candidate in chosen] == ["claude", "codex"]


@pytest.mark.parametrize("code", [1, 130])
def test_leaving_fzf_without_a_choice_selects_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    _fzf(monkeypatch, code)
    assert pick_with_fzf(_candidates(tmp_path)) == []


@pytest.mark.parametrize("code", [2, 126, 127, -11])
def test_a_failed_fzf_falls_back_to_the_built_in_picker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    _fzf(monkeypatch, code)
    assert pick_with_fzf(_candidates(tmp_path)) is None
