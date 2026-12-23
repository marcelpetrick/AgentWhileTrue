# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A directory name is any bytes at all; listing it must stay one plain row."""

import io
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent_while_true import cli, picker
from agent_while_true.config import Config
from agent_while_true.picker import Candidate, NumberedPicker, PickerState, pick_with_fzf, render
from agent_while_true.terminal.fake import FakeAdapter
from tests.test_picker import _candidates

ODD = [
    ("/tmp/caf\udce9", "/tmp/caf?"),  # Latin-1 bytes, as /proc hands them over
    ("/tmp/a\n [x] 9   Claude", "/tmp/a [x] 9   Claude"),
    ("/tmp/a\x1b[2J\x1b]0;title\x07b", "/tmp/ab"),
    ("/tmp/a\tb", "/tmp/ab"),
    ("/tmp/größe", "/tmp/größe"),
]


def _in_directory(tmp_path: Path, cwd: str) -> list[Candidate]:
    return [
        replace(candidate, info=replace(candidate.info, cwd=cwd))  # type: ignore[type-var]
        for candidate in _candidates(tmp_path)
    ]


@pytest.mark.parametrize(("cwd", "shown"), ODD)
def test_every_listing_shows_a_plain_encodable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cwd: str, shown: str
) -> None:
    candidates = _in_directory(tmp_path, cwd)
    menu = render(PickerState(candidates))
    assert menu.encode()
    assert menu.split("\n")[2].endswith(f"PID 15102    {shown}")
    assert len(menu.split("\n")) == len(render(PickerState(_candidates(tmp_path))).split("\n"))

    payloads: list[str] = []

    def run(argv: list[str], **kwargs: str) -> SimpleNamespace:
        payloads.append(kwargs["input"])
        return SimpleNamespace(returncode=0, stdout="2\tCodex\n")

    monkeypatch.setattr(picker, "fzf_available", lambda: True)
    monkeypatch.setattr(picker.subprocess, "run", run)
    assert pick_with_fzf(candidates) == [candidates[1]]
    assert payloads[0].encode()
    assert [row.split("\t")[4] for row in payloads[0].split("\n")] == [shown, shown]

    monkeypatch.setattr(cli, "KonsoleAdapter", FakeAdapter)
    monkeypatch.setattr(cli, "discover", lambda *args, **kwargs: candidates)
    stream = io.StringIO()
    assert cli.command_status(Config(), stream) == cli.EXIT_OK
    assert stream.getvalue().encode()
    assert stream.getvalue().count("\n") == len(candidates)


def test_a_line_separator_in_a_directory_does_not_choose_another_tab(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidates = _in_directory(tmp_path, "/tmp/a\u20282")

    def run(argv: list[str], **kwargs: str) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout=kwargs["input"].split("\n")[0] + "\n")

    monkeypatch.setattr(picker, "fzf_available", lambda: True)
    monkeypatch.setattr(picker.subprocess, "run", run)
    assert pick_with_fzf(candidates) == [candidates[0]]


def test_ctrl_c_at_the_picker_selects_nothing(tmp_path: Path) -> None:
    def interrupted(prompt: str) -> str:
        raise KeyboardInterrupt

    chooser = NumberedPicker(read=interrupted, write=lambda text: None)
    assert chooser.run(_candidates(tmp_path)) is None
