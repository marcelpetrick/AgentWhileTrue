# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Offline PTY fixture: Space pauses, then p tells every agent tab to stop.

Dashboard(driver=...) supplies an isolated temporary-home argument. The real
interactive loop runs in full-auto against fake Konsole tabs: a selected
Claude tab with an operator draft, an unwatched Codex tab with an empty
composer and an unwatched Claude tab showing a permission box. The driver
asserts that exactly the first two received the hibernate message. Output is
synthetic; no host terminal, process or credential is read or modified.
"""

import sys
from pathlib import Path

from agent_while_true import cli
from agent_while_true.config import Mode
from agent_while_true.fsm import HIBERNATE_MESSAGE, whip_keystrokes
from agent_while_true.lock import SingleInstanceLock
from tests import harness, screens


def main() -> int:
    home = Path(sys.argv[1])
    kit = harness.build(home, mode=Mode.AUTO)
    claude = kit.inspector.add_claude(17101)
    ref = kit.terminal.add(
        "/Sessions/1", shell_pid=100, foreground_pid=17101, screen=list(screens.CLAUDE_DRAFT)
    )
    kit.supervisor.select(ref, claude.identity, "claude", "invented project")
    kit.inspector.add_codex(17202, tty="pts/8")
    kit.terminal.add(
        "/Sessions/2", shell_pid=101, foreground_pid=17202, screen=list(screens.CODEX_ACTIVE)
    )
    kit.inspector.add_claude(17303, start_time=999, tty="pts/9")
    kit.terminal.add(
        "/Sessions/3",
        shell_pid=102,
        foreground_pid=17303,
        screen=list(screens.CLAUDE_APPROVAL_YES_NO),
    )
    args = cli.build_parser().parse_args(["run"])
    lock = SingleInstanceLock.in_directory(home / "runtime")
    lock.acquire()
    try:
        result = cli._loop(kit.supervisor, kit.supervisor.config, args, sys.stdout, lock)
    finally:
        lock.release()
    sent = whip_keystrokes(HIBERNATE_MESSAGE)
    sessions = sorted(session for session, text in kit.sent if text == sent)
    assert sessions == ["/Sessions/1", "/Sessions/2"], sessions
    return result


if __name__ == "__main__":
    raise SystemExit(main())
