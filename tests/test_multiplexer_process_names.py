# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""tmux renames its processes to ``tmux: server`` and ``tmux: client``."""

import pytest

from agent_while_true import classify as classify_module
from agent_while_true.classify import Classification, Confidence, ProcessClass, classify

#: Captured before the autouse fixture in ``conftest`` replaces it.
_REAL_ANCESTOR_BLOCKER = classify_module._ancestor_blocker


@pytest.mark.parametrize("comm", ["tmux: server", "tmux: client"])
def test_a_tmux_process_in_the_foreground_is_unsupported(info_factory, comm) -> None:
    reason = "tmux-foreground-process"
    expected = Classification(ProcessClass.TMUX, Confidence.HIGH, (reason,), blocker=reason)
    assert classify(info_factory(comm=comm, exe="/usr/bin/tmux", cmdline=("tmux",))) == expected


@pytest.mark.parametrize("comm", ["tmux: server", "tmux: client"])
def test_a_tmux_process_above_the_agent_blocks(info_factory, monkeypatch, comm) -> None:
    chain = {999: ("zsh", 998), 998: (comm, 1)}
    monkeypatch.setattr(classify_module.proc, "exists", lambda pid: pid in chain)
    monkeypatch.setattr(classify_module.proc, "read_comm", lambda pid: chain[pid][0])
    monkeypatch.setattr(classify_module.proc, "read_ppid", lambda pid: chain[pid][1])
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=999)) == f"nested-terminal-ancestor={comm}"
