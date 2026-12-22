# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Repairing an installed bridge must keep the whole chained command or refuse."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.test_scripts import BRIDGE_INSTALLER


def _install(home: Path) -> subprocess.CompletedProcess[str]:
    # Inherited overrides would point the installer at the real user's files.
    environment = {
        key: value
        for key, value in os.environ.items()
        if key not in {"XDG_DATA_HOME", "CLAUDE_SETTINGS_FILE"}
    }
    environment["HOME"] = str(home)
    return subprocess.run(
        [str(BRIDGE_INSTALLER)], text=True, capture_output=True, env=environment, timeout=5
    )


def _settings(home: Path, command: str, refresh: int = 60) -> Path:
    settings = home / ".claude/settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_text(
        json.dumps({"statusLine": {"command": command, "refreshInterval": refresh}})
    )
    return settings


@pytest.mark.parametrize(
    "original", ["tee /tmp/original", "cat | tr a b; printf '%s' done", "printf 'a\\tb'"]
)
def test_reinstall_keeps_a_spaced_chain(tmp_path: Path, original: str) -> None:
    """The installer writes such chains with %q, so it must read them back."""
    settings = _settings(tmp_path, original)
    assert _install(tmp_path).returncode == 0
    document = json.loads(settings.read_text())
    installed = document["statusLine"]["command"]

    document["statusLine"]["refreshInterval"] = 300
    settings.write_text(json.dumps(document))
    result = _install(tmp_path)

    assert result.returncode == 0, result.stderr
    assert json.loads(settings.read_text())["statusLine"]["command"] == installed


@pytest.mark.parametrize(
    "chain",
    [
        "'tee /tmp/original' /tmp/retired/claude-statusline-proxy.sh",
        '"tee /tmp/original" /tmp/retired/claude-statusline-proxy.sh',
        "tee\\ /tmp/retired/claude-statusline-proxy.sh",
    ],
)
def test_reinstall_refuses_a_chain_it_cannot_read_whole(tmp_path: Path, chain: str) -> None:
    settings = _settings(tmp_path, f"OLD_STATUSLINE_CHAIN={chain}", refresh=300)
    before = settings.read_text()

    result = _install(tmp_path)

    assert result.returncode == 1
    assert "too complex" in result.stderr
    assert settings.read_text() == before
