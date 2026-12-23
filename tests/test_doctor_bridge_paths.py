# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The doctor looks for the Claude bridge where the installer puts it."""

import json
from pathlib import Path

import pytest

from agent_while_true.doctor import Check, Status, check_claude_bridge

UNKNOWN = "~no-such-user-here"


def _install(home: Path, command_path: str | None = None) -> None:
    target = home / ".local/share/agent-while-true/claude-statusline-proxy.sh"
    target.parent.mkdir(parents=True)
    target.write_text("#!/bin/sh\n", encoding="utf-8")
    target.chmod(0o700)
    status_line = {
        "type": "command",
        "command": f"AGENT_WHILE_TRUE_CLAUDE_PID=$PPID {command_path or target}",
        "refreshInterval": 10,
    }
    settings = home / ".claude/settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({"statusLine": status_line}), encoding="utf-8")


@pytest.fixture(autouse=True)
def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_SETTINGS_FILE", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)


@pytest.mark.parametrize("variable", ["CLAUDE_SETTINGS_FILE", "XDG_DATA_HOME"])
def test_an_empty_variable_means_the_default(tmp_path: Path, monkeypatch, variable: str) -> None:
    _install(tmp_path)
    monkeypatch.setenv(variable, "")
    assert check_claude_bridge() == Check(
        "Claude quota bridge", Status.OK, "configured and process-bound"
    )


@pytest.mark.parametrize("variable", ["CLAUDE_SETTINGS_FILE", "XDG_DATA_HOME"])
def test_a_variable_naming_an_unknown_user_is_reported(
    tmp_path: Path, monkeypatch, variable: str
) -> None:
    _install(tmp_path)
    monkeypatch.setenv(variable, f"{UNKNOWN}/x")
    assert check_claude_bridge() == Check(
        "Claude quota bridge", Status.WARN, "cannot find the home directory of a bridge path"
    )


def test_a_command_naming_an_unknown_user_is_not_the_bridge(tmp_path: Path) -> None:
    _install(tmp_path, f"{UNKNOWN}/claude-statusline-proxy.sh")
    assert check_claude_bridge() == Check(
        "Claude quota bridge", Status.WARN, "proxy command is not configured"
    )
