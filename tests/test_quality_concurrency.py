# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Every pushed commit range gets its own quality run."""

from pathlib import Path

WORKFLOW = Path(__file__).parents[1] / ".github/workflows/quality.yml"


def test_only_pull_request_runs_replace_one_another() -> None:
    """A push run checks ``before..head``; dropping one skips those commits."""
    quality = WORKFLOW.read_text(encoding="utf-8")

    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in quality
    # GitHub also replaces a queued run of the same group, cancelling or not.
    assert (
        "group: quality-${{ github.ref }}-${{ github.event_name == 'push' && github.sha || '' }}"
    ) in quality
