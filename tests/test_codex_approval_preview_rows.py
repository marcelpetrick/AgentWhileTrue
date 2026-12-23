# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Every row of a Codex permission box is judged as it stands on screen."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import providers
from agent_while_true.config import Mode
from agent_while_true.states import SessionState
from tests import harness, screens

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
TITLE = "  Would you like to run the following command?"
MENU = [
    "",
    "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} 1. Yes, proceed (y)",
    "  2. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]


def _codex(lines: list[str]):
    return providers.CODEX.recognise(lines, now=NOW)


def _with_recap(command: str) -> list[str]:
    return [TITLE, "", "  $ echo start", "", "  ↳ Recap: notes", f"           {command}", *MENU]


def test_a_command_row_that_looks_like_a_recap_still_meets_the_danger_veto() -> None:
    result = _codex(_with_recap("rm -rf ~/data"))

    assert result.approval_danger == "delete-outside"
    assert not result.approval_prompt
    assert not result.approval_fingerprint


def test_the_fingerprint_covers_rows_that_look_like_a_recap() -> None:
    first, second = _codex(_with_recap("ls build")), _codex(_with_recap("ls dist"))

    assert first.approval_prompt
    assert second.approval_prompt
    assert first.approval_fingerprint != second.approval_fingerprint


def test_the_fingerprint_covers_a_row_that_looks_like_the_terminals_notice() -> None:
    notice = "  2 background terminals running · /ps to view · /stop to close"
    plain = [TITLE, "", "  $ cat <<EOF", "", *MENU]
    noticed = [TITLE, "", "  $ cat <<EOF", "", notice, *MENU]

    assert _codex(plain).approval_fingerprint != _codex(noticed).approval_fingerprint


@pytest.mark.parametrize("filler", [5, 40, 90])
def test_a_title_far_above_the_nearest_one_makes_the_top_unknown(filler: int) -> None:
    """The nearest title is printed by the command that the first one asks about."""
    result = _codex(
        [
            TITLE,
            "",
            "  $ rm -rf ~/data; cat <<'EOF'",
            *["  filler"] * filler,
            "",
            TITLE,
            "",
            "  $ echo harmless",
            "  EOF",
            *MENU,
        ]
    )

    assert not result.approval_prompt
    assert not result.approval_fingerprint
    assert not result.input_ready


@pytest.mark.parametrize(
    "command",
    ['rg "Usage limit reached" src', 'echo "try again at 3:00 PM"', "echo Upgrade to Pro"],
)
def test_limit_words_in_the_command_do_not_hide_the_pending_permission(command: str) -> None:
    """The gate still refuses the box, because more than the permission matched."""
    result = _codex(
        [
            line.replace("$ echo hello world", f"$ {command}")
            for line in screens.CODEX_APPROVAL_EXEC_0_162_1
        ]
    )

    assert result.state is SessionState.APPROVAL_PENDING
    assert len(result.matched_ids) == 2
    # A clock in the command is not the provider's reset.
    assert result.reset_at is None
    assert result.action is None


def test_a_box_with_limit_words_gets_no_enter_and_says_why(tmp_path: Path) -> None:
    kit = harness.build(tmp_path, mode=Mode.AUTO)
    info = kit.inspector.add_codex(4101)
    screen = [
        line.replace("$ echo hello world", '$ rg "Usage limit reached" src')
        for line in screens.CODEX_APPROVAL_EXEC_0_162_1
    ]
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "codex", "synthetic permission")
    kit.supervisor.tick()
    session = kit.supervisor.sessions[ref.key()]
    kit.supervisor.report_approval_status(auto_yes=True, paused=False, input_control=True)

    assert session.approval_status == "conflicting-permission-context"
    assert kit.supervisor.approve_pending() == {ref.key(): "no-exact-approval-prompt"}
    assert kit.sent == []
