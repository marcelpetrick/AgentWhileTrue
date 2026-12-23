# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The pipeline repairs its managed toolchain, with every interpreter stubbed out."""

import os
import shutil
import subprocess
from pathlib import Path

from tests.test_scripts import LOCAL_PIPELINE

#: Stops the pipeline right after the toolchain step.
QUALITY_REACHED = 7


def _script(path: Path, body: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}")
    path.chmod(0o755)
    return path


def _pipeline(tmp_path: Path, *, venv_complete: bool) -> tuple[subprocess.CompletedProcess, str]:
    """Run a copy of the pipeline whose system Python lacks the pinned tools."""
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy(LOCAL_PIPELINE, project)
    _script(project / "scripts/quality.sh", f"exit {QUALITY_REACHED}\n")
    system = _script(
        tmp_path / "system/python",
        'case "$*" in\n  *check_toolchain.py*) exit 1 ;;\n  "- "*) echo "ruff==1.0" ;;\nesac\n',
    )
    calls = tmp_path / "calls"
    repaired = tmp_path / "repaired"
    if venv_complete:
        repaired.touch()
    venv = tmp_path / "venv"
    _script(
        venv / "bin/python",
        f'echo "$*" >> "{calls}"\n'
        'case "$*" in\n'
        f'  *"pip install"*) touch "{repaired}" ;;\n'
        f'  *check_toolchain.py*) test -f "{repaired}" ;;\n'
        "esac\n",
    )
    # An earlier run recorded exactly these pins.
    (venv / ".toolchain-requirements").write_text("ruff==1.0\n")
    result = subprocess.run(
        [str(project / "localPipeline.sh"), "--noRun"],
        env={
            **os.environ,
            "PYTHON": str(system),
            "AGENT_WHILE_TRUE_TOOLCHAIN_VENV": str(venv),
            "GIT_CEILING_DIRECTORIES": str(tmp_path),
        },
        text=True,
        capture_output=True,
        timeout=20,
    )
    return result, calls.read_text()


def test_a_tool_changed_inside_the_managed_venv_is_reinstalled(tmp_path: Path) -> None:
    result, calls = _pipeline(tmp_path, venv_complete=False)

    assert "pip install" in calls
    assert "still incomplete" not in result.stderr
    assert result.returncode == QUALITY_REACHED, result.stderr


def test_an_exactly_pinned_venv_is_used_without_the_network(tmp_path: Path) -> None:
    result, calls = _pipeline(tmp_path, venv_complete=True)

    assert "pip install" not in calls
    assert result.returncode == QUALITY_REACHED, result.stderr
