# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Unreadable ``/proc`` data is never proof that nothing blocks automation.

SSH, multiplexers and containers are found through the environment and the
ancestry of a process. When the kernel refuses either read, the supervisor does
not know whether one of them is present, and not knowing must refuse.
"""

import os
from dataclasses import replace
from pathlib import Path

import pytest

from agent_while_true import classify as classify_module
from agent_while_true import proc
from agent_while_true.classify import ProcessClass, classify

#: Captured before the autouse fixture in ``conftest`` replaces it.
_REAL_ANCESTOR_BLOCKER = classify_module._ancestor_blocker

CLAUDE_EXE = "/home/user/.local/share/claude/versions/2.1.261"


def _add_process(root: Path, pid: int, comm: str, ppid: int) -> Path:
    directory = root / str(pid)
    directory.mkdir()
    (directory / "comm").write_text(f"{comm}\n")
    (directory / "status").write_text(f"Name:\t{comm}\nPPid:\t{ppid}\n")
    return directory


def _refuse_reads_of(monkeypatch, name: str, error: type[OSError]) -> None:
    """Fail one ``/proc`` file after it was opened, as an exiting process does."""
    real_read = Path.read_text

    def read_text(self: Path, *args, **kwargs) -> str:
        if self.name == name:
            raise error(name)
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)


@pytest.fixture
def tmux_above_shell(tmp_path: Path, monkeypatch) -> Path:
    """``tmux`` (998) above ``zsh`` (999), the parent of the inspected agent."""
    _add_process(tmp_path, 999, "zsh", 998)
    _add_process(tmp_path, 998, "tmux", 1)
    monkeypatch.setattr(proc, "PROC", tmp_path)
    return tmp_path


def test_a_readable_ancestry_still_names_the_multiplexer(info_factory, tmux_above_shell) -> None:
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=999)) == "nested-terminal-ancestor=tmux"


@pytest.mark.parametrize("name", ["comm", "status"])
@pytest.mark.parametrize("error", [ProcessLookupError, PermissionError])
def test_an_ancestor_that_cannot_be_read_blocks(
    info_factory, tmux_above_shell, monkeypatch, name, error
) -> None:
    _refuse_reads_of(monkeypatch, name, error)
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=999)) == "ancestor-unreadable"


def test_an_ancestor_without_a_name_blocks(info_factory, tmux_above_shell) -> None:
    # The nameless process might be the multiplexer; walking past it hides that.
    (tmux_above_shell / "999" / "comm").write_text("\n")
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=999)) == "ancestor-unreadable"


def test_a_parent_outside_the_pid_namespace_blocks(info_factory, tmp_path, monkeypatch) -> None:
    # The kernel reports parent 0 when the real parent is in an outer namespace.
    _add_process(tmp_path, 999, "zsh", 0)
    monkeypatch.setattr(proc, "PROC", tmp_path)
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=999)) == "ancestor-unreadable"
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=0)) == "ancestor-unreadable"


def test_a_missing_parent_pid_is_not_reported_as_the_top_of_the_tree(tmp_path, monkeypatch) -> None:
    (tmp_path / "7").mkdir()
    (tmp_path / "7" / "status").write_text("Name:\tx\n")
    monkeypatch.setattr(proc, "PROC", tmp_path)
    with pytest.raises(proc.ProcessGoneError):
        proc.read_ppid(7)


@pytest.mark.parametrize("error", [PermissionError, ProcessLookupError])
def test_an_unreadable_environment_is_not_an_empty_one(monkeypatch, error) -> None:
    readable = proc.inspect(os.getpid())
    assert readable.environ_readable

    _refuse_reads_of(monkeypatch, "environ", error)
    refused = proc.inspect(os.getpid())

    assert proc.read_environ_keys(os.getpid()) is None
    assert refused.environ_keys == frozenset()
    assert not refused.environ_readable


def test_the_environment_of_a_vanished_process_is_gone_not_unreadable(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(proc, "PROC", tmp_path)
    with pytest.raises(proc.ProcessGoneError):
        proc.read_environ_keys(7)


def test_an_unreadable_environment_blocks_a_genuine_agent(info_factory) -> None:
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("claude",))
    assert classify(info).automatable

    result = classify(replace(info, environ_keys=frozenset(), environ_readable=False))

    assert result.process_class is ProcessClass.CLAUDE
    assert result.blocker == "environ-unreadable"
    assert not result.automatable


def test_a_known_blocker_outranks_the_unreadable_environment(info_factory, monkeypatch) -> None:
    monkeypatch.setattr(
        classify_module, "_ancestor_blocker", lambda info: "nested-terminal-ancestor=tmux"
    )
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("claude",))
    result = classify(replace(info, environ_keys=frozenset(), environ_readable=False))
    assert result.blocker == "nested-terminal-ancestor=tmux"
