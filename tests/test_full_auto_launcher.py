# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The launcher, run end to end against stand-ins for Python, pipx and the CLI."""

import os
import shutil
import subprocess
from pathlib import Path

from tests.test_scripts import FULL_AUTO


def _stub(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def _launch(tmp_path: Path, doctor: str) -> subprocess.CompletedProcess[str]:
    project = tmp_path / "project"
    project.mkdir()
    shutil.copy(FULL_AUTO, project)
    _stub(project / "localPipeline.sh", "exit 0")
    (project / "dist").mkdir()
    (project / "dist/agent_while_true-1.0.0-py3-none-any.whl").touch()
    # `-m venv --clear <dir>` installs itself as the venv interpreter.
    _stub(
        tmp_path / "bin/python",
        'case "$*" in\n'
        '"-m venv"*) mkdir -p "$4/bin" && cp "$0" "$4/bin/python" ;;\n'
        "-c*) echo 1.0.0 ;;\n"
        "esac",
    )
    _stub(tmp_path / "bin/pipx", "exit 0")
    _stub(
        tmp_path / "apps/agent-while-true",
        f'case "$1" in doctor) {doctor} ;; run) echo "ran $*" ;; esac',
    )
    return subprocess.run(
        [str(project / "fullAutoMode.sh")],
        text=True,
        capture_output=True,
        timeout=10,
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "PYTHON": str(tmp_path / "bin/python"),
            "PIPX_BIN_DIR": str(tmp_path / "apps"),
            "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}",
        },
    )


def test_doctor_report_survives_failure(tmp_path: Path) -> None:
    result = _launch(tmp_path, "echo 'Konsole input  FAIL  disabled'; exit 1")

    assert result.returncode == 1
    assert "Konsole input  FAIL  disabled" in result.stdout
    assert "[5/6]" not in result.stdout


def test_launcher_does_not_promise_auto_mode_to_an_attached_dashboard(tmp_path: Path) -> None:
    """An observe service holds no lock, yet `run --auto` still attaches to it."""
    result = _launch(tmp_path, "echo 'Single instance  OK'")

    assert result.returncode == 0, result.stderr
    assert "ran run --auto --all --no-fzf" in result.stdout
    assert "Opening the full auto-mode dashboard" not in result.stdout
    assert "keeps its own mode" in result.stdout


def test_launcher_help_says_a_service_of_any_mode_is_attached_to() -> None:
    result = subprocess.run(
        [str(FULL_AUTO), "--help"], text=True, capture_output=True, check=True, timeout=5
    )

    assert "keeps its own mode" in result.stdout
