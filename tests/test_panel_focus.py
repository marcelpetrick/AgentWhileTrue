# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Opening a panel scrolls to that panel, whatever the watched tabs are called."""

import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, Mode
from agent_while_true.lock import SingleInstanceLock
from tests import harness
from tests.test_input_ownership import Terminal

COLUMNS = 100
#: Wraps so that the rest of a tab title starts a row of its own.
FILLER = "x" * (COLUMNS - 4 - len("SESSION: "))


@pytest.mark.parametrize(
    ("keys", "title", "panel"),
    [
        ("h", "Rotate API KEYS", "│ KEYS  "),
        ("h", FILLER + "KEYS and more", "│ KEYS  "),
        ("d", "Show DETAIL view", "│ DETAIL 1/1 "),
        ("d", FILLER + "DETAIL view", "│ DETAIL 1/1 "),
        # The panel repeats the title under a shorter label, below its header.
        ("d", FILLER + "xxDETAIL view", "│ DETAIL 1/1 "),
        ("ee", "Write HISTORY page", "│ HISTORY (last "),
        ("ee", FILLER + "HISTORY page", "│ HISTORY (last "),
    ],
)
@pytest.mark.parametrize("color", [False, True])
def test_a_tab_title_does_not_catch_the_focus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, keys: str, title: str, panel: str, color: bool
) -> None:
    kit = harness.build(tmp_path, config=Config(mode=Mode.OBSERVE, scan_interval=60))
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=4101)
    kit.supervisor.select(ref, info.identity, "claude", title)
    kit.supervisor.log.info("auto_yes_toggled", enabled=True)
    pressed = iter([*keys, "q"])
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(cli.TerminalKeys, "read", lambda self, timeout: next(pressed))
    monkeypatch.setattr(cli.signal, "signal", lambda signum, callback: None)
    monkeypatch.setattr(cli.HealthMonitor, "start", Mock())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        cli.shutil, "get_terminal_size", lambda *args: os.terminal_size((COLUMNS, 9))
    )
    stream = Terminal(True)
    args = cli.build_parser().parse_args(["run", "--observe", *([] if color else ["--no-color"])])
    lock = SingleInstanceLock.in_directory(kit.supervisor.config.resolved_runtime_dir())
    assert cli._loop(kit.supervisor, kit.supervisor.config, args, stream, lock) == cli.EXIT_OK
    last_frame = stream.getvalue().rpartition(cli.CLEAR_SCREEN)[2]
    # The panel's header follows the pinned rows directly.
    assert panel in last_frame.splitlines()[cli.viewport_header_rows(8)]
