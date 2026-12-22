# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The status-line capture must not import code from the project it renders in."""

import json
import os
import subprocess
from pathlib import Path

from tests.test_scripts import PROXY, _fake_claude


def test_proxy_ignores_modules_in_the_project_directory(tmp_path: Path) -> None:
    """Claude Code runs the status line inside whatever repository is open."""
    project = tmp_path / "project"
    project.mkdir()
    for module in ("hashlib", "json", "tempfile", "pathlib"):
        (project / f"{module}.py").write_text("open('owned', 'w').close()\n")

    with _fake_claude(tmp_path) as claude:
        result = subprocess.run(
            [str(PROXY)],
            input=json.dumps({"session_id": "s"}),
            text=True,
            capture_output=True,
            cwd=project,
            env={
                **os.environ,
                "XDG_STATE_HOME": str(tmp_path),
                "AGENT_WHILE_TRUE_CLAUDE_PID": str(claude.pid),
                "AGENT_WHILE_TRUE_STATUSLINE_CHAIN": "",
            },
            timeout=5,
        )

    assert result.returncode == 0
    assert not (project / "owned").exists()
    assert list((tmp_path / "agent-while-true/quota").glob("claude-*.json"))
