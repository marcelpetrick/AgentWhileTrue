# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Workflow settings that decide which commit and which system CI tests."""

import re
from pathlib import Path

WORKFLOWS = Path(__file__).parents[1] / ".github/workflows"


def test_every_job_runs_on_ubuntu_26_04() -> None:
    runners = [
        runner
        for workflow in sorted(WORKFLOWS.glob("*.yml"))
        for runner in re.findall(r"runs-on: (\S+)", workflow.read_text(encoding="utf-8"))
    ]

    assert runners == ["ubuntu-26.04"] * 5


def test_quality_checks_the_branch_head_and_its_commit_range() -> None:
    """A synthetic merge commit changes the commit count the chart records."""
    quality = (WORKFLOWS / "quality.yml").read_text(encoding="utf-8")

    assert "ref: ${{ github.event.pull_request.head.sha }}" in quality
    assert (
        "AGENT_WHILE_TRUE_DIFF_BASE: "
        "${{ github.event.pull_request.base.sha || github.event.before }}"
    ) in quality
