# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Updating an agent on disk must not make its running process look new.

Linux appends `` (deleted)`` to ``/proc/<pid>/exe`` once the file is unlinked.
A selection lost to that suffix would also lose the record of what was already
answered in that session.
"""

from pathlib import Path

import pytest

from agent_while_true import proc

EXE = "/opt/claude-code/bin/claude"


def _process(root: Path, exe: str) -> None:
    directory = root / "7"
    (directory / "fd").mkdir(parents=True, exist_ok=True)
    fields = " ".join(str(number) for number in range(3, 60))
    (directory / "stat").write_text(f"7 (claude) {fields}\n")
    for link, target in (("exe", exe), ("fd/0", "/dev/pts/3")):
        (directory / link).unlink(missing_ok=True)
        (directory / link).symlink_to(target)


def test_an_updated_binary_keeps_the_identity_of_its_running_process(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(proc, "PROC", tmp_path)
    _process(tmp_path, EXE)
    before = proc.identify(7)
    _process(tmp_path, f"{EXE} (deleted)")
    assert proc.identify(7) == before
    assert before.exe == EXE


@pytest.mark.parametrize("other", ["/usr/bin/zsh", "/usr/bin/zsh (deleted)"])
def test_running_another_program_still_changes_the_identity(tmp_path, monkeypatch, other) -> None:
    monkeypatch.setattr(proc, "PROC", tmp_path)
    _process(tmp_path, EXE)
    before = proc.identify(7)
    _process(tmp_path, other)
    assert proc.identify(7) != before


def test_only_one_trailing_marker_is_removed(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(proc, "PROC", tmp_path)
    _process(tmp_path, "/opt/a (deleted)/tool (deleted) (deleted)")
    assert proc.read_exe(7) == "/opt/a (deleted)/tool (deleted)"
