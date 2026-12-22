# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The status-line capture must not import code from the project it renders in."""

import json
import os
import subprocess
from pathlib import Path

import pytest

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


@pytest.mark.parametrize("unusable", ["95", 95, [95], True])
def test_proxy_keeps_an_unusable_window_visible(tmp_path: Path, unusable: object) -> None:
    """Dropped, a limit in a new shape would look like a limit that is absent."""
    with _fake_claude(tmp_path) as claude:
        subprocess.run(
            [str(PROXY)],
            input=json.dumps(
                {
                    "session_id": "s",
                    "rate_limits": {
                        "five_hour": {"used_percentage": 5},
                        "seven_day": unusable,
                        "seven_day_opus": None,
                    },
                }
            ),
            text=True,
            capture_output=True,
            check=True,
            env={
                **os.environ,
                "XDG_STATE_HOME": str(tmp_path),
                "AGENT_WHILE_TRUE_CLAUDE_PID": str(claude.pid),
                "AGENT_WHILE_TRUE_STATUSLINE_CHAIN": "",
            },
            timeout=5,
        )

    (written,) = (tmp_path / "agent-while-true/quota").glob("claude-*.json")
    captured = json.loads(written.read_text())
    assert captured["five_hour"] == {"used_percentage": 5}
    assert captured["seven_day"] == {}
    assert "seven_day_opus" not in captured
