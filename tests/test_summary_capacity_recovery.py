# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A verified same-model capacity recovery is counted, apart from budget restarts."""

from datetime import UTC, datetime
from pathlib import Path

from agent_while_true.summary import render_summary

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def test_a_capacity_recovery_has_its_own_count(tmp_path: Path) -> None:
    stamp = NOW.astimezone().strftime("%Y-%m-%d %H:%M:%S,000")
    path = tmp_path / "agent-while-true.log"
    path.write_text(
        f"{stamp} INFO event=resume_sent provider=codex\n"
        f"{stamp} INFO event=resume_verified provider=codex result=capacity-recovered\n"
    )
    text = render_summary(path, now=NOW, days=1)
    assert "sent=1 verified=0 provider-wait=0 capacity-recovered=1 failures=0 refusals=0" in text
