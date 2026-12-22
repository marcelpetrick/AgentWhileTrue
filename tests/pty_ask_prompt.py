# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Offline PTY fixture: ask mode waits at its real confirmation prompt.

Dashboard(driver=...) supplies an isolated temporary-home argument. The real
interactive loop asks through the built-in ``input`` about one fake Claude tab
at its limit, and the last line reports how often anything was typed there. No
host terminal, process or credential is read or modified.
"""

import sys
from pathlib import Path

from agent_while_true import cli
from agent_while_true.config import Mode
from agent_while_true.lock import SingleInstanceLock
from tests import harness, screens


def main() -> int:
    home = Path(sys.argv[1])
    kit = harness.build(home, mode=Mode.ASK)
    claude = kit.inspector.add_claude(16101)
    ref = kit.terminal.add(
        "/Sessions/1",
        shell_pid=100,
        foreground_pid=16101,
        screen=list(screens.CLAUDE_LIMIT_MENU_SHORTLY),
    )
    kit.supervisor.select(ref, claude.identity, "claude", "invented project")
    kit.supervisor.confirm = cli._confirmer(sys.stdout, input)
    args = cli.build_parser().parse_args(["run", "--ask"])
    lock = SingleInstanceLock.in_directory(home / "runtime")
    lock.acquire()
    try:
        result = cli._loop(kit.supervisor, kit.supervisor.config, args, sys.stdout, lock)
    finally:
        lock.release()
    print(f"typed={len(kit.sent)}")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
