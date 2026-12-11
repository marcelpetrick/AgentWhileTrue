# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Konsole's cached foreground PID is corrected from the kernel (live 2026-12-11).

A Claude Code restarted in a background MPT tab was still reported by Konsole's
``foregroundProcessId`` as the tab's shell, so the service classified the tab
as an idle shell and never answered its permission box. The kernel's
foreground process group for the shell's terminal named the new agent.
"""

from pathlib import Path

import pytest

from agent_while_true import proc
from agent_while_true.terminal.base import SessionRef
from agent_while_true.terminal.konsole import KonsoleAdapter
from tests.test_terminal import StubbedKonsole

SHELL, AGENT, TTY = 61578, 61811, 34820


def _stat(root: Path, pid: int, pgrp: int, session: int, tty: int, tpgid: int, comm="zsh"):
    (root / str(pid)).mkdir(exist_ok=True)
    (root / str(pid) / "stat").write_text(
        f"{pid} ({comm}) S 1 {pgrp} {session} {tty} {tpgid} 4194304 0 0\n"
    )


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(proc, "PROC", tmp_path)
    return tmp_path


def test_a_stale_shell_resolves_to_the_kernel_foreground_agent(root: Path) -> None:
    _stat(root, SHELL, SHELL, SHELL, TTY, AGENT)
    _stat(root, AGENT, AGENT, SHELL, TTY, AGENT, comm="claude")

    assert proc.foreground_group_leader(SHELL) == AGENT


@pytest.mark.parametrize(
    ("shell", "leader"),
    [
        pytest.param((SHELL, 1, TTY, AGENT), (AGENT, SHELL, TTY), id="not-a-session-leader"),
        pytest.param((SHELL, SHELL, 0, AGENT), (AGENT, SHELL, TTY), id="no-terminal"),
        pytest.param((SHELL, SHELL, TTY, -1), (AGENT, SHELL, TTY), id="no-foreground-group"),
        pytest.param((SHELL, SHELL, TTY, SHELL), (AGENT, SHELL, TTY), id="shell-is-foreground"),
        pytest.param((SHELL, SHELL, TTY, AGENT), (1, SHELL, TTY), id="leader-not-group-leader"),
        pytest.param((SHELL, SHELL, TTY, AGENT), (AGENT, 1, TTY), id="other-session"),
        pytest.param((SHELL, SHELL, TTY, AGENT), (AGENT, SHELL, 1), id="other-terminal"),
    ],
)
def test_anything_but_an_exact_same_terminal_leader_keeps_konsoles_pid(
    root: Path, shell: tuple[int, int, int, int], leader: tuple[int, int, int]
) -> None:
    _stat(root, SHELL, *shell[1:2], *shell[1:])
    _stat(root, AGENT, *leader, AGENT, comm="claude")

    assert proc.foreground_group_leader(SHELL) == SHELL


def test_a_vanished_leader_keeps_konsoles_pid(root: Path) -> None:
    _stat(root, SHELL, SHELL, SHELL, TTY, AGENT)

    assert proc.foreground_group_leader(SHELL) == SHELL


@pytest.mark.parametrize(
    "text",
    ["61578 zsh S 1", "61578 (zsh) S 1 2 3", "61578 (zsh) S 1 x 61578 34820 61811"],
    ids=["unparseable", "truncated", "not-a-number"],
)
def test_a_malformed_shell_stat_keeps_konsoles_pid(root: Path, text: str) -> None:
    (root / str(SHELL)).mkdir()
    (root / str(SHELL) / "stat").write_text(text)

    assert proc.foreground_group_leader(SHELL) == SHELL


def test_the_adapter_applies_the_kernel_check_to_every_foreground_read() -> None:
    seen: list[int] = []

    def kernel(pid: int) -> int:
        seen.append(pid)
        return 7777

    adapter = StubbedKonsole(qdbus="/usr/bin/qdbus6", kernel_foreground=kernel)
    ref = SessionRef(adapter="konsole", service="org.kde.konsole-4452", session_id="/Sessions/1")

    assert [session.foreground_pid for session in adapter.list_sessions()] == [7777]
    assert adapter.foreground_pid(ref) == 7777
    assert seen == [61811, 61811]


def test_a_failed_foreground_read_is_never_resolved() -> None:
    adapter = StubbedKonsole(
        qdbus="/usr/bin/qdbus6", kernel_foreground=lambda pid: pytest.fail("called")
    )
    ref = SessionRef(adapter="konsole", service="org.kde.konsole-9", session_id="/Sessions/1")

    assert adapter.foreground_pid(ref) == 0


def test_only_the_production_adapter_consults_the_kernel(monkeypatch) -> None:
    monkeypatch.setattr("agent_while_true.terminal.konsole.find_qdbus", lambda: None)

    assert KonsoleAdapter().kernel_foreground is proc.foreground_group_leader
    assert KonsoleAdapter(qdbus=None).kernel_foreground is None
    chosen = proc.read_comm
    assert KonsoleAdapter(kernel_foreground=chosen).kernel_foreground is chosen
