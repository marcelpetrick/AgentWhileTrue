# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The quality gate's own behaviour, with every Python tool stubbed out."""

import os
import shutil
import subprocess
from pathlib import Path

from tests.test_scripts import LOCAL_PIPELINE, QUALITY


def _git(repository: Path, environment: dict[str, str], *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments],
        cwd=repository,
        env=environment,
        text=True,
        capture_output=True,
        check=True,
        timeout=5,
    ).stdout.strip()


def _repository(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    repository = tmp_path / "repository"
    (repository / "scripts").mkdir(parents=True)
    shutil.copy(QUALITY, repository / "scripts")
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("python", "shellcheck"):
        stub = tools / name
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(0o755)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key != "AGENT_WHILE_TRUE_DIFF_BASE"
    }
    environment.update(
        PATH=f"{tools}:{environment['PATH']}",
        PYTHON=str(tools / "python"),
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_AUTHOR_NAME="Test",
        GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_NAME="Test",
        GIT_COMMITTER_EMAIL="test@example.invalid",
    )
    _git(repository, environment, "init", "--quiet")
    (repository / "a.md").write_text("x\n")
    _git(repository, environment, "add", "a.md")
    _git(repository, environment, "commit", "--quiet", "-m", "base")
    return repository, environment


def _gate(repository: Path, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(repository / "scripts/quality.sh"), "--no-cov"],
        env=environment,
        text=True,
        capture_output=True,
        timeout=10,
    )


def test_quality_gate_checks_staged_whitespace(tmp_path: Path) -> None:
    repository, environment = _repository(tmp_path)
    assert _gate(repository, environment).returncode == 0

    (repository / "a.md").write_text("x \n")
    _git(repository, environment, "add", "a.md")
    result = _gate(repository, environment)

    assert result.returncode == 1
    assert "FAILED: git diff --check" in result.stderr


def test_quality_gate_checks_the_given_commit_range(tmp_path: Path) -> None:
    """A clean CI checkout has no diff, only commits."""
    repository, environment = _repository(tmp_path)
    base = _git(repository, environment, "rev-parse", "HEAD")
    (repository / "a.md").write_text("x \n")
    _git(repository, environment, "commit", "--quiet", "-am", "whitespace")

    result = _gate(repository, {**environment, "AGENT_WHILE_TRUE_DIFF_BASE": base})

    assert result.returncode == 1
    assert "FAILED: git diff --check" in result.stderr


def test_quality_gate_reports_an_unavailable_range_base(tmp_path: Path) -> None:
    """A first push names an all-zero predecessor, which no clone holds."""
    repository, environment = _repository(tmp_path)

    result = _gate(repository, {**environment, "AGENT_WHILE_TRUE_DIFF_BASE": "0" * 40})

    assert result.returncode == 0, result.stderr
    assert "commit range not checked" in result.stdout


def test_quality_help_lists_options() -> None:
    result = subprocess.run(
        [str(QUALITY), "--help"], text=True, capture_output=True, check=True, timeout=5
    )

    for text in ("--fix", "--no-cov", "AGENT_WHILE_TRUE_DIFF_BASE"):
        assert text in result.stdout
    assert "SPDX" not in result.stdout
    assert "set -euo pipefail" not in result.stdout


def test_pipeline_hands_its_interpreter_to_the_quality_gate() -> None:
    """A provisioned .venv is useless if quality.sh still reads the old PYTHON."""
    pipeline = LOCAL_PIPELINE.read_text(encoding="utf-8")

    export = pipeline.index('\nexport PYTHON="$PYTHON_BIN"\n')
    assert pipeline.index("\nensure_toolchain\n") < export
    assert export < pipeline.index("\nscripts/quality.sh\n")
    assert "command on PATH" not in pipeline
    assert "on PATH\nor installed" not in pipeline
