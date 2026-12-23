# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The bridge writes where the watcher reads, whatever XDG_STATE_HOME holds."""

import os
import subprocess
from pathlib import Path

import pytest

from tests.test_scripts import PROXY


@pytest.mark.parametrize("state_home", ["relative/state", ""])
def test_proxy_ignores_an_unusable_state_home(tmp_path: Path, state_home: str) -> None:
    """A relative value would depend on the project Claude happens to be in."""
    project = tmp_path / "project"
    project.mkdir()
    home = tmp_path / "home"

    result = subprocess.run(
        [str(PROXY)],
        input="{}",
        cwd=project,
        env={**os.environ, "HOME": str(home), "XDG_STATE_HOME": state_home},
        text=True,
        capture_output=True,
        timeout=5,
    )

    assert result.returncode == 0
    assert (home / ".local/state/agent-while-true/quota").is_dir()
    assert not list(project.iterdir())
