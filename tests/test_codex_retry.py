# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regressions for the September 10 live Codex retry investigation."""

from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from agent_while_true import providers
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.quota import Availability, QuotaWindow
from agent_while_true.state_store import StateStore
from agent_while_true.states import SessionState
from tests import screens
from tests.harness import build

#: Wall clock for the recognizer-only tests below.
NOW = datetime(2026, 9, 18, 14, 56, tzinfo=ZoneInfo("Europe/Berlin"))

# The observed banner wording is summarized in docs/OPEN_ISSUES.md. The empty
# composer is the existing tested Codex shape, not a claimed full live capture.
COMPOSER = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} "
TONIGHTS_LIMIT = ["▌ You've hit your usage limit. Try again at 9:52 PM.", "", COMPOSER]
START = datetime(2026, 9, 10, 21, 50, 52, tzinfo=ZoneInfo("Europe/Berlin"))
#: The default delay between an anchored reset and the first trial.
FIRST = int(Config().retry_schedule[0])


def setup_codex(tmp_path, *, availability=Availability.UNKNOWN, config=None):
    kit = build(
        tmp_path,
        now=START,
        config=config or Config(mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True)),
    )
    info = kit.inspector.add_codex(423301)
    ref = kit.terminal.add(
        "/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=TONIGHTS_LIMIT
    )
    kit.supervisor.select(ref, info.identity, "codex", "synthetic")
    kit.quota["codex"].availability = availability
    return kit, kit.supervisor.sessions[ref.key()]


def test_reset_does_not_move_to_tomorrow_and_retry_occurs(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    anchored = session.reset_at
    assert anchored == START.replace(hour=21, minute=52, second=0)
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()
    assert session.reset_at == anchored
    assert len(kit.sent) == 1


def test_transient_working_redraw_does_not_complete_retry_or_move_reset(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    reset = session.reset_at
    episode = session.retry_episode_key
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()
    kit.terminal.set_screen("/Sessions/1", ["• Working (1s · esc to interrupt)", "", COMPOSER])
    kit.clock.advance(1)
    result = kit.supervisor.tick()[0]

    assert not result.allowed
    assert not kit.supervisor.store.get_episode(episode).completed
    kit.terminal.set_screen("/Sessions/1", TONIGHTS_LIMIT)
    kit.clock.advance(3)
    kit.supervisor.tick()
    assert session.reset_at == reset
    assert session.retry_episode_key == episode
    assert not kit.supervisor.store.get_episode(episode).completed
    kit.clock.advance(kit.supervisor.config.retry_schedule[1] - 4)
    kit.supervisor.tick()
    assert len(kit.sent) == 1
    kit.clock.advance(4)
    kit.supervisor.tick()
    assert len(kit.sent) == 2


def test_particle_obscured_working_does_not_verify_retry(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    episode = session.retry_episode_key
    kit.clock.advance(68 + FIRST)
    assert kit.supervisor.tick()[0].allowed
    kit.terminal.set_screen("/Sessions/1", [*TONIGHTS_LIMIT, "● Wor⠁king", COMPOSER])
    for delay in (1, 3):
        kit.clock.advance(delay)
        kit.supervisor.tick()
        assert not kit.supervisor.store.get_episode(episode).completed
        assert kit.supervisor.activity.budget_restarts == 0


def test_reported_repeated_limit_stays_an_exact_retry_prompt() -> None:
    result = providers.CODEX.recognise(screens.CODEX_REPEATED_LIMIT_2026_10_16, now=NOW)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert result.retry_prompt
    assert result.action is not None


def test_resume_into_exact_permission_menu_verifies_then_auto_yes_can_answer(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    kit.clock.advance(68 + FIRST)
    assert kit.supervisor.tick()[0].allowed
    kit.terminal.set_screen("/Sessions/1", screens.CODEX_APPROVAL_EXEC_0_162_1)
    kit.clock.advance(1)
    assert kit.supervisor.tick()[0].reason == "verifying"
    assert kit.supervisor.activity.budget_restarts == 0
    kit.clock.advance(3)
    assert kit.supervisor.tick()[0].reason == "resume-verified"
    assert kit.supervisor.activity.budget_restarts == 1
    assert session.state is SessionState.APPROVAL_PENDING
    assert kit.supervisor.approve_pending() == {session.ref.key(): "approved"}
    assert kit.supervisor.activity.approvals == 1
    assert len(kit.sent) == 2
    assert kit.sent[-1] == ("/Sessions/1", "\r")


def _complete_retry_with_stable_activity(kit, session):
    kit.terminal.set_screen("/Sessions/1", ["• Working", "", COMPOSER])
    kit.clock.advance(1)
    assert kit.supervisor.tick()[0].reason == "verifying"
    kit.clock.advance(3)
    assert kit.supervisor.tick()[0].reason == "resume-verified"
    assert session.retry_episode_key == ""


def _restart_codex(kit, tmp_path):
    restarted = build(tmp_path, now=kit.clock.wall, config=kit.supervisor.config)
    restarted.supervisor.store = StateStore.in_directory(tmp_path).load(now=kit.clock.wall)
    info = restarted.inspector.add_codex(423301)
    ref = restarted.terminal.add(
        "/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=TONIGHTS_LIMIT
    )
    restarted.supervisor.select(ref, info.identity, "codex", "synthetic")
    return restarted, restarted.supervisor.sessions[ref.key()]


def test_completed_retry_reopens_identical_limit_after_restart_with_original_budget(tmp_path):
    kit, session = setup_codex(
        tmp_path,
        config=Config(
            mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True), retry_schedule=(1, 2)
        ),
    )
    kit.supervisor.tick()
    reset, episode_key = session.reset_at, session.retry_episode_key
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()
    _complete_retry_with_stable_activity(kit, session)

    restarted, recovered = _restart_codex(kit, tmp_path)
    assert not restarted.supervisor.tick()[0].allowed
    episode = restarted.supervisor.store.get_episode(episode_key)
    assert recovered.reset_at == reset
    assert recovered.retry_episode_key == episode_key
    assert episode.attempts == 1
    assert not episode.completed
    restarted.clock.advance(2)
    assert restarted.supervisor.tick()[0].allowed
    assert len(restarted.sent) == 1
    assert restarted.supervisor.store.get_episode(episode_key).attempts == 2


def test_completed_last_attempt_cannot_mint_new_budget_for_identical_limit(tmp_path):
    kit, session = setup_codex(
        tmp_path,
        config=Config(
            mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True), retry_schedule=(1,)
        ),
    )
    kit.supervisor.tick()
    episode_key, reset = session.retry_episode_key, session.reset_at
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()
    _complete_retry_with_stable_activity(kit, session)
    kit.terminal.set_screen("/Sessions/1", TONIGHTS_LIMIT)
    kit.clock.advance(1)
    assert kit.supervisor.tick()[0].reason == "retry-budget-exhausted"
    assert session.reset_at == reset
    assert kit.supervisor.store.get_episode(episode_key).attempts == 1
    assert kit.supervisor.store.get_episode(episode_key).exhausted
    kit.clock.advance(86401)
    kit.supervisor.store = StateStore.in_directory(tmp_path).load(now=kit.clock.wall)
    kit.supervisor.select(session.ref, session.identity, "codex", "synthetic")
    assert kit.supervisor.tick()[0].reason == "retry-budget-exhausted"
    assert len(kit.sent) == 1


def test_fresh_absolute_next_day_reset_starts_a_genuine_new_episode(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    old_reset, old_episode = session.reset_at, session.retry_episode_key
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()
    _complete_retry_with_stable_activity(kit, session)
    kit.clock.advance(86400 - 65)
    kit.quota["codex"].availability = Availability.EXHAUSTED
    kit.quota["codex"].observed_at = kit.clock.wall
    kit.quota["codex"].windows = (QuotaWindow("session", 100, old_reset + timedelta(days=1)),)
    kit.terminal.set_screen("/Sessions/1", TONIGHTS_LIMIT)
    assert not kit.supervisor.tick()[0].allowed
    assert session.reset_at == old_reset + timedelta(days=1)
    assert session.retry_episode_key != old_episode
    assert kit.supervisor.store.get_episode(session.retry_episode_key).attempts == 0
    assert kit.supervisor.store.get_episode(session.retry_episode_key).reset_confirmed
    new_episode = session.retry_episode_key
    restarted, recovered = _restart_codex(kit, tmp_path)
    restarted.clock.advance(1)
    restarted.supervisor.tick()
    assert recovered.retry_episode_key == new_episode
    assert recovered.reset_at == old_reset + timedelta(days=1)


def test_migration_ignores_bogus_unstarted_tomorrow_episode(tmp_path):
    kit, session = setup_codex(
        tmp_path,
        config=Config(
            mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True), retry_schedule=(1,)
        ),
    )
    kit.supervisor.tick()
    episode_key, reset = session.retry_episode_key, session.reset_at
    original = kit.supervisor.store.get_episode(episode_key)
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()
    _complete_retry_with_stable_activity(kit, session)
    kit.supervisor.store.ensure_episode(
        "old-controller-bogus-tomorrow",
        provider=original.provider,
        session=original.session,
        process=original.process,
        prompt_key=original.prompt_key,
        reset_at=(reset + timedelta(days=1)).isoformat(),
        first_seen_at=kit.clock.wall.isoformat(),
    )
    restarted, recovered = _restart_codex(kit, tmp_path)
    assert restarted.supervisor.tick()[0].reason == "retry-budget-exhausted"
    assert recovered.reset_at == reset
    assert recovered.retry_episode_key == episode_key
    assert restarted.sent == []


def test_manual_working_redraw_keeps_original_episode_until_activity_is_stable(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    old_reset, episode_key = session.reset_at, session.retry_episode_key
    kit.terminal.set_screen("/Sessions/1", ["• Working", "", COMPOSER])
    kit.clock.advance(1)
    kit.supervisor.tick()
    assert not kit.supervisor.store.get_episode(episode_key).completed
    kit.terminal.set_screen("/Sessions/1", TONIGHTS_LIMIT)
    kit.clock.advance(1)
    kit.supervisor.tick()
    assert session.reset_at == old_reset
    assert session.retry_active_since is None
    assert not kit.supervisor.store.get_episode(episode_key).completed


def test_pre_limit_available_quota_cannot_send_before_printed_reset(tmp_path):
    kit, _ = setup_codex(tmp_path, availability=Availability.AVAILABLE)
    kit.supervisor.tick()
    assert kit.sent == []


def test_manual_recovery_is_observed_while_action_waits(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    kit.terminal.set_screen("/Sessions/1", ["• Working", "", COMPOSER])
    kit.clock.advance(2)
    kit.supervisor.tick()
    assert session.state is SessionState.ACTIVE
    assert kit.sent == []


def test_backoff_is_bounded_across_fingerprint_changes_and_reselection(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    reset = session.reset_at
    kit.clock.advance(68 + FIRST)
    sent_at = []
    for attempt, delay in enumerate(kit.supervisor.config.retry_schedule, 1):
        if attempt > 1:
            kit.clock.advance(delay)
        kit.supervisor.tick()
        sent_at.append(kit.clock.wall)
        assert len(kit.sent) == attempt
        kit.terminal.set_screen("/Sessions/1", [f"retry history {attempt}", *TONIGHTS_LIMIT])
        kit.clock.advance(1)
        kit.supervisor.tick()  # Verification completes before the next delay starts.
        if attempt == 4:
            kit.supervisor.store = StateStore.in_directory(tmp_path).load(now=kit.clock.wall)
            kit.supervisor.select(session.ref, session.identity, "codex", "synthetic")
            session = kit.supervisor.sessions[session.ref.key()]
    assert sent_at[0] == reset + timedelta(seconds=FIRST)
    assert [int((right - left).total_seconds()) for left, right in pairwise(sent_at)] == [
        delay + 1 for delay in kit.supervisor.config.retry_schedule[1:]
    ]
    kit.clock.advance(86400)
    kit.supervisor.tick()
    assert len(kit.sent) == 11
    assert session.last_reason == "retry-budget-exhausted"
    log = (tmp_path / "agent-while-true.log").read_text()
    assert log.count("event=resume_sent ") == 11
    assert log.count("event=resume_gave_up ") == 1
    assert "Try again" not in log


def test_late_start_uses_absolute_window_to_date_old_banner(tmp_path):
    kit, session = setup_codex(tmp_path, availability=Availability.AVAILABLE)
    reset = START.replace(hour=21, minute=52, second=0)
    kit.quota["codex"].windows = (QuotaWindow("session", 99, reset),)
    kit.clock.advance(3600)
    kit.supervisor.tick()
    assert session.reset_at == reset
    assert len(kit.sent) == 1


@pytest.mark.parametrize("mode", [Mode.ASK, Mode.OBSERVE])
def test_retry_episode_not_written_without_auto_lock_workflow(tmp_path, mode):
    kit, _ = setup_codex(
        tmp_path, config=Config(mode=mode, policy=Policy(allow_codex_auto_resume=True))
    )
    kit.supervisor.tick()
    kit.clock.advance(3600)
    kit.supervisor.tick()
    assert kit.sent == []
    assert not (tmp_path / "state.json").exists()


def test_fresh_later_weekly_exhaustion_vetoes_timed_retry(tmp_path):
    kit, session = setup_codex(tmp_path)
    kit.supervisor.tick()
    kit.clock.advance(68 + FIRST)
    kit.quota["codex"].availability = Availability.EXHAUSTED
    kit.quota["codex"].observed_at = kit.clock.wall
    kit.quota["codex"].windows = (QuotaWindow("weekly", 100, kit.clock.wall + timedelta(days=2)),)
    kit.supervisor.tick()
    assert kit.sent == []
    assert "other-limit-still-exhausted" in session.last_reason


def test_config_schedule_must_be_finite_positive_and_bounded():
    for schedule in ((), (0,), (float("inf"),), (1,) * 33):
        with pytest.raises(ValueError, match="RETRY_SCHEDULE"):
            replace(Config(), retry_schedule=schedule)


def test_pre_reset_exhaustion_can_be_trialed_but_post_reset_exhaustion_vetoes(tmp_path):
    kit, session = setup_codex(tmp_path, availability=Availability.EXHAUSTED)
    reset = START.replace(hour=21, minute=52, second=0)
    kit.quota["codex"].windows = (QuotaWindow("session", 100, reset),)
    kit.supervisor.tick()
    assert kit.sent == []
    kit.clock.advance(68 + FIRST)
    assert kit.supervisor.tick()[0].allowed
    assert session.quota.availability is Availability.EXHAUSTED  # No fabricated availability.
    kit.clock.advance(1)
    kit.supervisor.tick()
    kit.quota["codex"].observed_at = kit.clock.wall
    kit.clock.advance(2)
    assert not kit.supervisor.tick()[0].allowed
    assert len(kit.sent) == 1


def test_near_retry_deadlines_wake_loop_without_past_deadline_busy_wait(tmp_path):
    from agent_while_true.cli import _scan_delay

    kit, session = setup_codex(tmp_path)
    assert _scan_delay(kit.supervisor, 2) == 2
    session.next_check_at = kit.clock.wall + timedelta(seconds=1)
    assert _scan_delay(kit.supervisor, 2) == 1
    session.next_check_at = kit.clock.wall - timedelta(seconds=1)
    assert _scan_delay(kit.supervisor, 2) == 2


def test_config_schedule_parses_commas_and_summary_counts_retry_events(tmp_path):
    from agent_while_true.config import load
    from agent_while_true.summary import render_summary

    assert load(
        config_path=tmp_path / "missing", environ={"AGENT_WHILE_TRUE_RETRY_SCHEDULE": "1,2,600"}
    ).retry_schedule == (1, 2, 600)
    events = tmp_path / "events.log"
    stamp = START.astimezone().strftime("%Y-%m-%d %H:%M:%S,000")
    events.write_text(
        f"{stamp} INFO event=resume_retry_scheduled session=s attempt=1/11\n"
        f"{stamp} INFO event=resume_gave_up session=s attempt=11/11\n"
    )
    report = render_summary(events, now=START, days=1)
    assert "scheduled=1 gave-up=1" in report


@pytest.mark.parametrize("tail", [["• Working", COMPOSER], [COMPOSER + "unfinished draft"]])
def test_old_limit_or_nonempty_draft_never_gets_continue(tmp_path, tail):
    kit, _ = setup_codex(tmp_path, availability=Availability.AVAILABLE)
    kit.supervisor.tick()
    kit.clock.advance(68 + FIRST)
    kit.terminal.set_screen("/Sessions/1", [*TONIGHTS_LIMIT[:-1], *tail])
    kit.supervisor.tick()
    assert kit.sent == []


def test_codex_particle_chrome_is_ambiguous_and_refused() -> None:
    """The same particles can be draft text and cannot authorize input."""
    result = providers.CODEX.recognise(screens.CODEX_USAGE_LIMIT_WITH_PARTICLES, now=NOW)

    assert result.state is SessionState.LIMIT_BLOCKED
    assert not result.input_ready
    assert not result.retry_prompt
    assert result.action is None
    assert result.reset_at is not None


def test_codex_particles_do_not_change_the_screen_fingerprint() -> None:
    """The animation must not turn one prompt into a new prompt every frame."""
    frame_a = screens.CODEX_USAGE_LIMIT_WITH_PARTICLES
    frame_b = [line.replace("⠈", "⠂").replace("⢀", "⠄") for line in frame_a]
    assert frame_a != frame_b

    a = providers.CODEX.recognise(frame_a, now=NOW)
    b = providers.CODEX.recognise(frame_b, now=NOW)

    assert a.screen_fingerprint == b.screen_fingerprint


@pytest.mark.parametrize(
    "spacing",
    [
        # A particle beside the space: a double space once removed.
        "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}\N{BRAILLE PATTERN DOTS-4} Ask Codex",
        # A particle *in* the space: the glyph glued to the placeholder once
        # removed. Every other tick on the live 0.154.0 session looked like this.
        "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}\N{BRAILLE PATTERN DOTS-4}Ask Codex",
    ],
)
def test_a_particle_around_the_glyph_is_not_a_safe_composer(spacing: str) -> None:
    glyph = "\N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK}"
    frame = [
        line.replace(f"{glyph} Ask Codex", spacing, 1) if line.startswith(glyph) else line
        for line in screens.CODEX_USAGE_LIMIT_WITH_PARTICLES
    ]
    assert frame != screens.CODEX_USAGE_LIMIT_WITH_PARTICLES

    result = providers.CODEX.recognise(frame, now=NOW)

    assert not result.input_ready
    assert not result.retry_prompt
    assert result.action is None


@pytest.mark.parametrize(
    ("banner", "veto"),
    [
        (
            "▌ You\N{RIGHT SINGLE QUOTATION MARK}ve hit your usage limit for codex_other. "
            "Switch to another model now, or try again at 9:52 PM.",
            "model-downgrade-offer:codex/model-downgrade",
        ),
        (
            "▌ You\N{RIGHT SINGLE QUOTATION MARK}ve hit your usage limit. To get more access now, "
            "send a request to your admin or try again at 9:52 PM.",
            "paid-action-required:codex/limit-increase-request",
        ),
        (
            "▌ You\N{RIGHT SINGLE QUOTATION MARK}ve hit your usage limit. To continue using Codex, "
            "start a free trial of Business today, or try again at 9:52 PM.",
            "paid-action-required:codex/purchase-offer",
        ),
        (
            "▌ You hit your spend cap set in your workspace. Increase your spend cap to continue.",
            "paid-action-required:codex/workspace-credit-limit",
        ),
        (
            "▌ You hit your spend cap set by the owner of your workspace. "
            "Ask an owner to increase your spend cap to continue.",
            "paid-action-required:codex/workspace-credit-limit",
        ),
    ],
    ids=["switch-model", "admin-request", "free-trial", "owner-cap", "member-cap"],
)
def test_codex_0_162_unsafe_limit_paths_are_vetoed(banner: str, veto: str) -> None:
    """Every shipped upgrade/admin/downgrade path stays outside automation."""
    result = providers.CODEX.recognise([banner, "", COMPOSER], now=NOW)

    assert veto in result.vetoes


@pytest.mark.parametrize(
    "banner",
    [
        "▌ You\N{RIGHT SINGLE QUOTATION MARK}ve hit your usage limit for codex_other. "
        "Switch to another model now, or try again at 9:52 PM.",
        "▌ You\N{RIGHT SINGLE QUOTATION MARK}ve hit your usage limit. To get more access now, "
        "send a request to your admin or try again at 9:52 PM.",
    ],
    ids=["switch-model", "admin-request"],
)
def test_codex_0_162_unconditional_vetoes_block_timed_retry(tmp_path, banner: str) -> None:
    kit, session = setup_codex(tmp_path, availability=Availability.AVAILABLE)
    kit.terminal.set_screen("/Sessions/1", [banner, "", COMPOSER])

    kit.supervisor.tick()
    kit.clock.advance(68 + FIRST)
    kit.supervisor.tick()

    assert kit.sent == []
    assert session.last_reason.startswith(("model-downgrade-offer", "paid-action-required"))


def test_soft_wrapped_try_again_at_keeps_its_reset_text() -> None:
    """2026-12-07: "or try" / "again at 3:37 AM." left the reset hint without text."""
    now = datetime(2026, 12, 7, 3, 37, 37, tzinfo=ZoneInfo("Europe/Berlin"))
    result = providers.CODEX.recognise(screens.CODEX_USAGE_LIMIT_WRAPPED_0_173_0, now=now)
    hint = next(match for match in result.matches if match.id == "codex/try-again-at")
    assert "again at 3:37 AM" in hint.line
    assert "again at 3:37 AM" in hint.context


def test_soft_wrapped_limit_first_seen_after_its_reset_is_retried(tmp_path):
    """The live banner appeared in its own reset minute; it must still get `continue`."""
    start = datetime(2026, 12, 7, 3, 37, 37, tzinfo=ZoneInfo("Europe/Berlin"))
    kit = build(
        tmp_path,
        now=start,
        config=Config(mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True)),
    )
    info = kit.inspector.add_codex(423301)
    ref = kit.terminal.add(
        "/Sessions/1",
        shell_pid=100,
        foreground_pid=info.pid,
        screen=screens.CODEX_USAGE_LIMIT_WRAPPED_0_173_0,
    )
    kit.supervisor.select(ref, info.identity, "codex", "synthetic")
    session = kit.supervisor.sessions[ref.key()]
    first = kit.supervisor.tick()[0]
    assert first.reason != "retry-state-unreadable"
    assert session.retry_episode_key
    assert session.reset_at == start.replace(minute=37, second=0)
    kit.clock.advance(FIRST)
    kit.supervisor.tick()
    assert len(kit.sent) == 1
    assert "continue" in kit.sent[0][1]
