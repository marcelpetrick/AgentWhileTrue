# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Codex 0.175.0 limit banners with the passive Visit and Plus hints.

Both wordings come from the 0.175.0 binary strings. They end, like the live
Pro variant, in "try again at <reset>"; the timed continue types only into the
composer and never follows a link.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.quota import Availability
from agent_while_true.states import SessionState
from tests.harness import build

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 10, 14, 0, tzinfo=BERLIN)
COMPOSER = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} "
VISIT = (
    "■ You\u2019ve hit your usage limit. Visit https://chatgpt.com/settings/usage"
    " to purchase more credits or try again at 3:23 PM."
)
PLUS = (
    "■ You\u2019ve hit your usage limit. Upgrade to Plus to continue using Codex"
    " (https://chatgpt.com/explore/plus), or try again at Dec 14th, 2026 9:00 AM."
)
ADMIN = (
    "■ You\u2019ve hit your usage limit. To get more access now, send a request to"
    " your admin or try again at 3:23 PM."
)


@pytest.mark.parametrize("banner", [VISIT, PLUS], ids=["visit-credits", "plus-weekly"])
def test_passive_hint_variants_are_the_exact_limit_composer(banner: str) -> None:
    result = providers.CODEX.recognise([banner, "", COMPOSER], now=NOW)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.retry_prompt
    assert result.reset_at is not None


def test_admin_request_variant_stays_manual() -> None:
    result = providers.CODEX.recognise([ADMIN, "", COMPOSER], now=NOW)

    assert not result.retry_prompt


def test_weekly_reset_with_plus_hint_types_continue_after_its_date(tmp_path) -> None:
    kit = build(
        tmp_path,
        now=NOW,
        config=Config(mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True)),
    )
    info = kit.inspector.add_codex(4243)
    ref = kit.terminal.add(
        "/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=[PLUS, "", COMPOSER]
    )
    kit.supervisor.select(ref, info.identity, "codex", "synthetic")
    kit.quota["codex"].availability = Availability.UNKNOWN
    session = kit.supervisor.sessions[ref.key()]
    kit.supervisor.tick()
    reset = datetime(2026, 12, 14, 9, 0, tzinfo=BERLIN)
    assert session.reset_at == reset

    kit.clock.advance((reset - kit.clock.wall).total_seconds() - 1)
    kit.supervisor.tick()
    assert kit.sent == []
    kit.clock.advance(1 + kit.supervisor.config.retry_schedule[0])
    kit.supervisor.tick()
    assert len(kit.sent) == 1
    assert "continue" in kit.sent[0][1]
    assert timedelta(0) <= kit.clock.wall - reset
