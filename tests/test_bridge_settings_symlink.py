# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The bridge installer updates linked Claude settings where they are kept."""

import json
import os
import subprocess
from pathlib import Path

from tests.test_scripts import BRIDGE_INSTALLER


def test_bridge_installer_keeps_a_linked_settings_file_linked(tmp_path: Path) -> None:
    """Dotfile managers link the settings; replacing the link detaches them."""
    managed = tmp_path / "dotfiles/claude-settings.json"
    managed.parent.mkdir()
    managed.write_text("{}")
    settings = tmp_path / ".claude/settings.json"
    settings.parent.mkdir()
    settings.symlink_to(Path("../dotfiles/claude-settings.json"))

    result = subprocess.run(
        [str(BRIDGE_INSTALLER)],
        text=True,
        capture_output=True,
        env={**os.environ, "HOME": str(tmp_path), "XDG_DATA_HOME": str(tmp_path / "data")},
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
    assert settings.is_symlink()
    command = json.loads(managed.read_text())["statusLine"]["command"]
    assert "claude-statusline-proxy.sh" in command
    assert list(managed.parent.glob("claude-settings.json.agent-while-true-backup.*"))
    assert str(managed) in result.stdout
