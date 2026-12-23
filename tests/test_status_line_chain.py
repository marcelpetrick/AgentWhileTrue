# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The chained status line, spaced install paths and the gate's help text."""

import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest

from tests.test_scripts import BRIDGE_INSTALLER, PROXY, ROOT, _run_proxy

# A process that is not Claude: the proxy captures nothing for it.
NOT_CLAUDE = 1


def test_chain_may_read_an_unset_variable(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AWT_UNSET_VAR", raising=False)

    result = _run_proxy(tmp_path, chain='echo "x${AWT_UNSET_VAR}"', claude_pid=NOT_CLAUDE)

    assert result.returncode == 0, result.stderr
    assert result.stdout == "x\n"


def test_chain_keeps_its_own_pipeline_status(tmp_path: Path) -> None:
    result = _run_proxy(tmp_path, chain="false | true", claude_pid=NOT_CLAUDE)

    assert result.returncode == 0


def test_chain_runs_with_the_callers_umask(tmp_path: Path) -> None:
    result = subprocess.run(
        [str(PROXY)],
        input="{}",
        text=True,
        capture_output=True,
        umask=0o027,
        env={
            **os.environ,
            "XDG_STATE_HOME": str(tmp_path),
            "AGENT_WHILE_TRUE_STATUSLINE_CHAIN": "umask",
        },
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "0027\n"


def _environment(tmp_path: Path, data_home: Path) -> dict[str, str]:
    # Every location is named, so no inherited override reaches real files.
    return {
        **os.environ,
        "HOME": str(tmp_path),
        "XDG_DATA_HOME": str(data_home),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "CLAUDE_SETTINGS_FILE": str(tmp_path / "settings.json"),
    }


def _install(environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(BRIDGE_INSTALLER)], text=True, capture_output=True, env=environment, timeout=5
    )


def _write(environment: dict[str, str], command: str, refresh: int = 60) -> None:
    Path(environment["CLAUDE_SETTINGS_FILE"]).write_text(
        json.dumps({"statusLine": {"command": command, "refreshInterval": refresh}})
    )


def _command(environment: dict[str, str]) -> str:
    document = json.loads(Path(environment["CLAUDE_SETTINGS_FILE"]).read_text())
    return document["statusLine"]["command"]


def _installed(data_home: Path) -> str:
    return str(data_home / "agent-while-true/claude-statusline-proxy.sh")


def _render(environment: dict[str, str], command: str) -> str:
    return subprocess.run(
        ["sh", "-c", command],
        input="{}",
        text=True,
        capture_output=True,
        env=environment,
        check=True,
        timeout=5,
    ).stdout


@pytest.mark.parametrize("name", ["My Data", "it's (new) $HOME", "Büro Daten"])
def test_installed_command_runs_from_an_awkward_path(tmp_path: Path, name: str) -> None:
    data_home = tmp_path / name
    environment = {**_environment(tmp_path, data_home), "LC_ALL": "C"}
    _write(environment, "printf ok")

    result = _install(environment)

    assert result.returncode == 0, result.stderr
    command = _command(environment)
    assert shlex.split(command)[-1] == _installed(data_home)
    assert _render(environment, command) == "ok"
    again = _install(environment)
    assert "already configured" in again.stdout
    assert _command(environment) == command


@pytest.mark.parametrize("original", ["", "printf ok"])
def test_reinstall_reads_back_a_spaced_path(tmp_path: Path, original: str) -> None:
    environment = _environment(tmp_path, tmp_path / "My Data")
    _write(environment, original)
    assert _install(environment).returncode == 0
    command = _command(environment)
    assert shlex.split(command)[-1] == _installed(tmp_path / "My Data")
    _write(environment, command, refresh=300)

    result = _install(environment)

    assert result.returncode == 0, result.stderr
    assert _command(environment) == command


def test_reinstall_repairs_an_unquoted_spaced_path(tmp_path: Path) -> None:
    """An earlier installer wrote the path bare; running it again must fix that."""
    data_home = tmp_path / "My Data"
    environment = _environment(tmp_path, data_home)
    _write(environment, f"AGENT_WHILE_TRUE_CLAUDE_PID=$PPID {_installed(data_home)}")

    result = _install(environment)

    assert result.returncode == 0, result.stderr
    assert shlex.split(_command(environment))[-1] == _installed(data_home)


def test_reinstall_refuses_a_chain_before_an_unquoted_spaced_path(tmp_path: Path) -> None:
    data_home = tmp_path / "My Data"
    environment = _environment(tmp_path, data_home)
    broken = f"AGENT_WHILE_TRUE_STATUSLINE_CHAIN=ok {_installed(data_home)}"
    broken = f"AGENT_WHILE_TRUE_CLAUDE_PID=$PPID {broken}"
    _write(environment, broken)

    result = _install(environment)

    assert result.returncode == 1
    assert "too complex" in result.stderr
    assert _command(environment) == broken


def test_installer_refuses_a_path_sh_cannot_read(tmp_path: Path) -> None:
    data_home = tmp_path / "two\nlines"
    environment = _environment(tmp_path, data_home)
    _write(environment, "printf ok")

    result = _install(environment)

    assert result.returncode == 1
    assert "cannot be quoted" in result.stderr
    assert _command(environment) == "printf ok"
    assert not data_home.exists()


def test_quality_help_works_from_the_scripts_directory() -> None:
    result = subprocess.run(
        ["./quality.sh", "--help"],
        cwd=ROOT / "scripts",
        text=True,
        capture_output=True,
        check=True,
        timeout=5,
    )

    assert "--no-cov" in result.stdout
