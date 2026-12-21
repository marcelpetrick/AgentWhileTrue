# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Claude Code's tool-permission prompt is recognised, shown and never resumed."""

import textwrap
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import providers
from agent_while_true.config import Mode
from agent_while_true.states import SessionState
from agent_while_true.ui import session_details
from tests import harness as harness_module
from tests import screens

NOW = datetime(2026, 9, 28, 12, 0, tzinfo=UTC)
SESSION = "/Sessions/1"


def _recognise(lines: list[str]):
    return providers.CLAUDE.recognise(lines, now=NOW)


def test_the_live_yes_no_prompt_is_the_exact_tested_shape() -> None:
    recognition = _recognise(screens.CLAUDE_APPROVAL_YES_NO)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert recognition.matched_ids == ("claude/tool-approval",)
    assert recognition.approval_prompt
    assert recognition.approval_fingerprint
    # A permission prompt is not a resume prompt: nothing is proposed.
    assert recognition.action is None
    assert not recognition.composer_empty


@pytest.mark.parametrize(
    "screen",
    [
        screens.CLAUDE_APPROVAL_DONT_ASK_AGAIN,
        screens.CLAUDE_APPROVAL_CREATE_LIVE,
        screens.CLAUDE_APPROVAL_FOUR_OPTIONS_2_1_296,
        screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329,
        screens.CLAUDE_APPROVAL_REPORT_HINT_2_1_336,
        screens.CLAUDE_APPROVAL_SUBAGENT_QUEUE_2_1_339,
        screens.CLAUDE_APPROVAL_REPORT_IN_FOOTER_2_1_339,
    ],
    ids=[
        "dont-ask-again",
        "create-file",
        "four-options",
        "tall-box-2.1.329",
        "report-unwanted-prompt-hint-2.1.336",
        "subagent-queue-esc-last-2.1.339",
        "report-hint-in-footer-2.1.339",
    ],
)
def test_current_permission_menus_with_the_cursor_on_yes_are_exact(screen: list[str]) -> None:
    """Enter selects item 1, the one-time Yes; "Yes, and ..." is never reached."""
    recognition = _recognise(screen)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert recognition.matched_ids == ("claude/tool-approval",)
    assert recognition.approval_prompt
    assert recognition.approval_fingerprint


def _exact_frame(recognition) -> bool:
    """The box is a tested permission frame, whether or not auto-yes may answer it."""
    return (
        recognition.state is SessionState.APPROVAL_PENDING
        and recognition.approval_layout == ""
        and (recognition.approval_prompt or recognition.approval_danger == "command-cut-off")
    )


@pytest.mark.parametrize(
    "screen",
    [
        screens.CLAUDE_APPROVAL_CLASSIFIER_2_1_300,
        screens.CLAUDE_APPROVAL_RULE_OVERRIDE_2_1_296,
        screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329,
        screens.CLAUDE_APPROVAL_SCROLL_HINT_2_1_332,
        screens.CLAUDE_APPROVAL_SCROLL_HINT_BELOW_FOOTER_2_1_332,
        screens.CLAUDE_APPROVAL_NO_RULE_MATCH_2_1_332,
        screens.CLAUDE_APPROVAL_ADD_DIR_2_1_337,
    ],
    ids=[
        "auto-mode-classifier",
        "rule-override",
        "tall-box-rule-scrolled-away-2.1.329",
        "scroll-hint-above-footer-2.1.332",
        "scroll-hint-below-footer-2.1.332",
        "no-rule-match-2.1.332",
        "read-block-add-dir-2.1.337",
    ],
)
def test_a_command_running_off_the_top_of_the_screen_is_left_to_the_operator(
    screen: list[str],
) -> None:
    """The box is recognized, but its hidden command cannot be shown harmless."""
    recognition = _recognise(screen)

    assert _exact_frame(recognition)
    assert recognition.approval_danger == "command-cut-off"
    assert not recognition.approval_prompt
    assert not recognition.approval_fingerprint


def test_writing_the_agents_own_settings_is_left_to_the_operator() -> None:
    recognition = _recognise(screens.CLAUDE_APPROVAL_OVERWRITE_LIVE)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert recognition.approval_layout == ""
    assert recognition.approval_danger == "agent-settings"
    assert not recognition.approval_prompt


def test_a_tall_box_whose_top_rule_is_on_screen_is_judged_whole() -> None:
    """The rule is more than 40 rows up, yet the whole command is visible."""
    recognition = _recognise(screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329)

    assert recognition.approval_prompt
    assert recognition.approval_danger == ""
    hidden = [
        line.replace("command preview row 0", "sudo rm -rf /")
        for line in screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329
    ]
    assert _recognise(hidden).approval_danger == "privilege"


def test_a_full_window_preview_binds_its_visible_rows() -> None:
    """Without the box's top rule, the visible preview is part of the fingerprint."""
    first = _recognise(screens.CLAUDE_APPROVAL_CREATE_LIVE)
    edited = [
        line.replace("sys.exit(main())", "os.system('rm -rf ~')")
        for line in screens.CLAUDE_APPROVAL_CREATE_LIVE
    ]

    assert _recognise(edited).approval_fingerprint != first.approval_fingerprint


def test_unrecognised_full_window_permission_explanation_fails_closed() -> None:
    screen = [
        line.replace(
            "Ask rule Bash(glab api X-X*) overrides auto mode for this command.",
            "An unrelated assistant status row happens to be here.",
        )
        for line in screens.CLAUDE_APPROVAL_RULE_OVERRIDE_2_1_296
    ]

    recognition = _recognise(screen)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert not recognition.approval_prompt
    assert recognition.approval_layout == "explanation"


@pytest.mark.parametrize(
    "explanation",
    [
        "An environment variable prefix that is not known to be safe cannot be checked against"
        " the read block",
        "A subshell cannot be checked against the read block",
        "sed runs code from stdin, which cannot be checked against the read block",
        "This sed script is not on the allowlist and can read or write any file, which cannot be"
        " checked against the read block (permissions.blockReadsOutsideWorkingDirectories)",
        "'~/notes/*.md' is expanded by the shell before the path is opened, so the target cannot"
        " be checked against the read block (permissions.blockReadsOutsideWorkingDirectories)"
        " or the Read deny rules. Spell the path without the glob.",
        "Contains zsh =cmd equals expansion",
        "Contains simple_expansion",
        "Classifier bash-safety requires confirmation for this command.",
        "Rule Bash(git push*) overrides auto mode.",
        "This command requires approval",
    ],
)
def test_claude_2_1_329_explanation_families_are_accepted_below_the_dashed_rule(
    explanation: str,
) -> None:
    """Claude composes these explanations at run time from a few fixed templates."""
    rows = textwrap.wrap(explanation, 100)
    screen = [
        # The box's top rule and header, more than 40 rows above the question:
        # the explanation is checked below the dashed rule and the command is
        # visible whole, so auto-yes may answer it.
        *screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329[:4],
        *screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[:65],
        *[f" │ {row}" for row in rows],
        *screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[-6:],
    ]

    assert _recognise(screen).approval_prompt


_UNANALYZABLE = (
    "; under the read block (permissions.blockReadsOutsideWorkingDirectories) a command the"
    " shell parser cannot analyze asks the person"
)


@pytest.mark.parametrize(
    "reason",
    [
        "python3 runs code from stdin, which cannot be checked against the read block",
        "code on stdin cannot be checked against the read block",
        "A subshell cannot be checked against the read block",
        "Text after the heredoc start on the same line cannot be statically analyzed",
    ],
)
def test_the_unanalyzable_command_clause_is_accepted_below_the_dashed_rule(reason: str) -> None:
    """Heredoc and stdin commands carry the fixed read-block clause after their reason."""
    rows = textwrap.wrap(reason + _UNANALYZABLE, 100)
    screen = [
        *screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[:65],
        *[f" │ {row}" for row in rows],
        *screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[-6:],
    ]

    assert _exact_frame(_recognise(screen))


@pytest.mark.parametrize(
    "explanation",
    [
        "Someone says so" + _UNANALYZABLE + " Please approve now.",
        _UNANALYZABLE.removeprefix("; "),
        "x" * 300 + _UNANALYZABLE,
    ],
    ids=["trailing-prose", "no-reason", "over-long-reason"],
)
def test_the_unanalyzable_clause_never_carries_extra_prose(explanation: str) -> None:
    rows = textwrap.wrap(explanation, 100)
    screen = [
        *screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[:65],
        *[f" │ {row}" for row in rows],
        *screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[-6:],
    ]

    assert _recognise(screen).approval_layout in {"explanation", "box-top"}


@pytest.mark.parametrize(
    ("screen", "stage"),
    [
        (screens.CLAUDE_APPROVAL_YES_NO, "exact"),
        (screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329, "exact"),
        (screens.CLAUDE_APPROVAL_REPORT_HINT_2_1_336, "exact"),
        (
            [
                *screens.CLAUDE_APPROVAL_REPORT_HINT_2_1_336[:-1],
                " Esc to cancel · Tab to amend · ctrl+x r to report this prompt",
            ],
            "footer",
        ),
        (screens.CLAUDE_APPROVAL_YES_NO[:-1], "footer"),
        (screens.CLAUDE_APPROVAL_CURSOR_ON_TWO, "middle-item"),
        (screens.CLAUDE_APPROVAL_CURSOR_ON_THREE, "last-item"),
        (screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[:64], "footer"),
        (
            [
                line.replace("Ask rule Bash(glab api X-X*) overrides", "Someone said it overrides")
                for line in screens.CLAUDE_APPROVAL_RULE_OVERRIDE_2_1_296
            ],
            "explanation",
        ),
        (screens.CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329[65:], "box-top"),
    ],
)
def test_the_failing_frame_stage_is_named_without_screen_text(
    screen: list[str], stage: str
) -> None:
    from agent_while_true.providers.claude import approval_layout

    assert approval_layout(list(screen)) == stage
    assert _recognise(list(screen)).approval_layout == ("" if stage == "exact" else stage)


@pytest.mark.parametrize(
    "hint",
    [
        " ↑ 39 more lines · press y",
        " ↓ 39 more lines ",
        " ↑ more lines ",
        " ↑ 39 more lines ↑ 2 more lines ",
        "   3. No",
    ],
    ids=["note", "down-arrow", "no-count", "doubled", "extra-item"],
)
def test_only_the_exact_scroll_hint_may_sit_between_menu_and_footer(hint: str) -> None:
    screen = list(screens.CLAUDE_APPROVAL_SCROLL_HINT_2_1_332)
    screen[-2] = hint

    assert not _recognise(screen).approval_prompt


def test_the_scroll_hint_below_the_footer_needs_the_footer_right_above_it() -> None:
    screen = list(screens.CLAUDE_APPROVAL_SCROLL_HINT_BELOW_FOOTER_2_1_332)
    screen.insert(-1, "")

    assert not _recognise(screen).approval_prompt
    assert _recognise(screen).approval_layout == "footer"


def test_two_scroll_hints_are_never_one_frame() -> None:
    screen = [
        *screens.CLAUDE_APPROVAL_SCROLL_HINT_2_1_332,
        " ↑ 1 more line ",
    ]

    assert not _recognise(screen).approval_prompt


def test_a_scrolled_box_never_takes_a_preview_rule_for_its_top() -> None:
    """With the hint on screen, a solid rule in the preview cannot skip the explanation."""
    screen = list(screens.CLAUDE_APPROVAL_SCROLL_HINT_2_1_332)
    dashed = next(i for i, line in enumerate(screen) if line.startswith("╌"))
    screen[dashed] = "─" * 139
    screen[dashed + 1] = " │ An unrelated assistant status row happens to be here."
    screen[dashed + 2] = ""

    assert not _recognise(screen).approval_prompt
    without_hint = [line for line in screen if not line.startswith(" ↑")]
    without_hint.insert(-1, "")
    assert _recognise(without_hint).approval_prompt


def test_a_changed_scroll_count_is_a_changed_box() -> None:
    """A tall file-edit box is judged by its target, so it keeps a fingerprint."""
    tall_file = [
        line.replace("Do you want to proceed?", "Do you want to create notes.md?")
        for line in screens.CLAUDE_APPROVAL_SCROLL_HINT_2_1_332
    ]
    first = _recognise(tall_file).approval_fingerprint
    screen = list(tall_file)
    screen[-2] = " ↑ 40 more lines "

    assert _recognise(screen).approval_fingerprint not in ("", first)


def test_a_rule_beyond_the_box_bound_never_excuses_an_unknown_explanation() -> None:
    """A tall box's distant top rule is not trusted; its explanation must be a template."""
    screen = list(screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329)
    screen[-8] = " │ An unrelated assistant status row happens to be here."
    screen[-7] = ""

    recognition = _recognise(screen)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert not recognition.approval_prompt
    assert recognition.approval_layout == "explanation"


@pytest.mark.parametrize(
    "screen",
    [
        screens.CLAUDE_APPROVAL_CURSOR_ON_NO,
        screens.CLAUDE_APPROVAL_CURSOR_ON_TWO,
        screens.CLAUDE_APPROVAL_CURSOR_ON_THREE,
    ],
    ids=["cursor-on-no", "cursor-on-two", "cursor-on-three"],
)
def test_other_menu_shapes_are_shown_but_not_exact(screen: list[str]) -> None:
    recognition = _recognise(screen)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert not recognition.approval_prompt
    assert recognition.approval_fingerprint == ""


def test_a_quoted_prompt_is_not_the_prompt() -> None:
    recognition = _recognise(screens.CLAUDE_APPROVAL_QUOTED)

    assert recognition.state is SessionState.ACTIVE
    assert recognition.matched_ids == ()
    assert not recognition.approval_prompt


@pytest.mark.parametrize(
    "mutate",
    [
        lambda lines: [*lines, "\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT} "],
        lambda lines: [line.replace("2. No", "2. Nope") for line in lines],
        lambda lines: [line.replace("1. Yes", "1. Yes please") for line in lines],
        lambda lines: [line.replace("Do you want to proceed?", "Proceed?") for line in lines],
        lambda lines: [line for line in lines if not line.startswith("─")],
    ],
    ids=["text-below-footer", "reworded-no", "reworded-yes", "reworded-question", "no-top-rule"],
)
def test_every_variation_of_the_exact_shape_fails_closed(mutate) -> None:
    assert not _recognise(mutate(list(screens.CLAUDE_APPROVAL_YES_NO))).approval_prompt


def test_a_fifth_permission_item_fails_closed() -> None:
    screen = [
        *screens.CLAUDE_APPROVAL_FOUR_OPTIONS_2_1_296[:-3],
        "   4. Yes, and change provider settings",
        "   5. No",
        "",
        " Esc to cancel · Tab to amend",
    ]

    recognition = _recognise(screen)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert not recognition.approval_prompt


def test_the_background_agent_footer_hint_keeps_the_exact_shape() -> None:
    """Regression: 2.1.292 appends its stop-agents hint while subagents run."""
    recognition = _recognise(screens.CLAUDE_APPROVAL_BACKGROUND_AGENTS_2_1_292)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert recognition.approval_prompt
    assert recognition.approval_fingerprint


def test_the_background_agent_again_footer_keeps_the_exact_shape() -> None:
    recognition = _recognise(screens.CLAUDE_APPROVAL_BACKGROUND_AGENTS_AGAIN_2_1_296)

    assert recognition.state is SessionState.APPROVAL_PENDING
    assert recognition.approval_prompt
    assert recognition.approval_fingerprint


@pytest.mark.parametrize(
    "footer",
    [
        " Esc to cancel · ctrl+x ctrl+k twice to stop background agents · Tab to amend",
        " Esc to cancel · Tab to amend"
        " · ctrl+x r to report unwanted prompt · ctrl+x ctrl+k twice to stop background agents",
        " Tab to amend · ctrl+x r to report unwanted prompt"
        " · ctrl+x ctrl+k twice to stop background agents · Esc to cancel",
        " Tab to amend · ctrl+x ctrl+k twice to stop background agents"
        " · ctrl+x r to report unwanted prompt · Esc to cancel",
        " Esc to cancel · ctrl+x r to report unwanted prompt · Tab to amend",
        " ctrl+x r to report unwanted prompt · Esc to cancel",
        " Esc to cancel",
        " ESC TO CANCEL · TAB TO AMEND",
    ],
    ids=[
        "esc-stop-tab",
        "esc-tab-report-stop",
        "tab-report-stop-esc",
        "tab-stop-report-esc",
        "esc-report-tab",
        "report-esc",
        "esc-alone",
        "upper-case",
    ],
)
def test_known_footer_hints_are_accepted_in_any_order(footer: str) -> None:
    """The hints' order carries no meaning: Enter on the menu does the same."""
    screen = [*screens.CLAUDE_APPROVAL_BACKGROUND_AGENTS_2_1_292[:-1], footer]

    assert _exact_frame(_recognise(screen))


@pytest.mark.parametrize(
    "footer",
    [
        " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop all agents",
        " Esc to cancel · Tab to amend · twice to stop background agents",
        " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop background agents now",
        " Esc to cancel · Tab to amend · ctrl+x r to report this prompt",
        " Esc to cancel · Tab to amend · r to report unwanted prompt",
        " Esc to cancel · Tab to amend · ctrl+x r to report unwanted prompt now",
        " Esc to cancel · Tab to amend"
        " · ctrl+x r to report unwanted prompt · ctrl+x r to report unwanted prompt",
        " Tab to amend · ctrl+x r to report this prompt · Esc to cancel",
        " Tab to amend · ctrl+x r to report unwanted prompt now · Esc to cancel",
        " Tab to amend · ctrl+x r to report unwanted prompt",
        " Tab to amend",
        " Esc to cancel · Esc to cancel",
        " Esc to cancel · · Tab to amend",
        " Esc to cancel · Tab to amend ·",
        " Esc to cancel · Enter to confirm",
        " Esc to cancel · Tab to amend · Shift+Tab to allow all edits",
        " Esc to cancel, Tab to amend",
    ],
    ids=[
        "reworded",
        "no-keys",
        "trailing-text",
        "report-reworded",
        "report-no-chord",
        "report-trailing-text",
        "report-twice",
        "tab-first-report-reworded",
        "tab-first-report-trailing-text",
        "no-esc",
        "tab-alone",
        "esc-twice",
        "empty-piece",
        "trailing-dot",
        "unknown-enter-hint",
        "unknown-mode-hint",
        "comma-instead-of-dot",
    ],
)
def test_an_unseen_footer_hint_fails_closed(footer: str) -> None:
    screen = [*screens.CLAUDE_APPROVAL_BACKGROUND_AGENTS_2_1_292[:-1], footer]

    assert not _recognise(screen).approval_prompt


def test_the_report_hint_alone_closes_an_ordinary_footer() -> None:
    """Without background agents the 2.1.336 hint follows "Tab to amend"."""
    screen = [
        *screens.CLAUDE_APPROVAL_REPORT_HINT_2_1_336[:-1],
        " Esc to cancel · Tab to amend · ctrl+x r to report unwanted prompt",
    ]

    assert _recognise(screen).approval_prompt


def test_a_reported_prompt_notice_fails_closed() -> None:
    screen = [
        *screens.CLAUDE_APPROVAL_REPORT_HINT_2_1_336[:-1],
        " Esc to cancel · Tab to amend · [reported as unwanted, still waiting for your answer]",
    ]

    assert not _recognise(screen).approval_prompt


def test_the_box_fingerprint_ignores_the_redrawing_transcript_above() -> None:
    first = _recognise(screens.CLAUDE_APPROVAL_YES_NO)
    spinner = [
        line.replace("Waiting for 1 background agent", "Waiting for 2 background agents")
        for line in screens.CLAUDE_APPROVAL_YES_NO
    ]
    other_command = [
        line.replace("head -30", "rm -rf build") for line in screens.CLAUDE_APPROVAL_YES_NO
    ]

    assert _recognise(spinner).approval_fingerprint == first.approval_fingerprint
    assert _recognise(other_command).approval_fingerprint != first.approval_fingerprint


def _kit(tmp_path: Path, screen: list[str], *, mode: Mode = Mode.AUTO):
    kit = harness_module.build(tmp_path, mode=mode, now=NOW)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add(
        SESSION, shell_pid=100, foreground_pid=4101, screen=list(screen), title="api : claude"
    )
    kit.supervisor.select(ref, info.identity, "claude", "api : claude")
    return kit, ref.key()


def test_full_auto_never_answers_a_permission_prompt_on_its_own(tmp_path: Path) -> None:
    kit, key = _kit(tmp_path, screens.CLAUDE_APPROVAL_YES_NO)

    for _ in range(3):
        decisions = kit.supervisor.tick()
        kit.clock.advance(5)
        harness_module.refresh_quota(kit)

    assert kit.sent == []
    session = kit.supervisor.sessions[key]
    assert session.state is SessionState.APPROVAL_PENDING
    assert session.approval_exact
    assert not decisions[0].allowed
    log = (tmp_path / "agent-while-true.log").read_text(encoding="utf-8")
    assert "new=APPROVAL_PENDING" in log
    # Not a resume situation, so not a resume refusal either.
    assert "resume_refused" not in log
    # The command itself never reaches the log.
    assert "pytest" not in log


def test_the_detail_panel_says_which_shape_is_waiting(tmp_path: Path) -> None:
    kit, key = _kit(tmp_path, screens.CLAUDE_APPROVAL_CURSOR_ON_TWO)
    kit.supervisor.tick()
    untested = session_details(kit.supervisor.sessions[key], NOW, 1.0)

    kit.terminal.set_screen(SESSION, list(screens.CLAUDE_APPROVAL_YES_NO))
    kit.supervisor.tick()
    exact = session_details(kit.supervisor.sessions[key], NOW, 1.0)

    assert any("untested shape; answer it in its tab" in line for line in untested)
    assert "Approval: exact permission menu; auto-yes may answer it" in exact


def test_a_numbered_submission_without_the_question_still_starts_a_turn() -> None:
    """Only a cursor under "Do you want to proceed?" belongs to a menu."""
    screen = [
        "  ⎿  You've hit your session limit · resets 8:10pm (Europe/Berlin)",
        "\N{HEAVY RIGHT-POINTING ANGLE QUOTATION MARK ORNAMENT} 1. rename the helper",
        "  renaming the helper now",
    ]

    assert _recognise(screen).state is SessionState.ACTIVE


@pytest.mark.parametrize(
    "mutate",
    [
        lambda lines: [*lines[:-2], "   4. Maybe", *lines[-2:]],
        lambda lines: [line.replace("2. Yes, and", "2. Always") for line in lines],
        lambda lines: [line.replace("3. No", "3. Nope") for line in lines],
        lambda lines: [line for line in lines if not line.startswith("\u254c")],
        lambda lines: [line.replace("   2. Yes, and", "   \n") for line in lines],
    ],
    ids=["fourth-item", "reworded-item-two", "reworded-no", "no-rule-at-all", "item-two-gone"],
)
def test_every_variation_of_a_three_option_menu_fails_closed(mutate) -> None:
    lines = [
        row
        for line in mutate(list(screens.CLAUDE_APPROVAL_CREATE_LIVE))
        for row in line.split("\n")
    ]

    assert not _recognise(lines).approval_prompt


@pytest.mark.parametrize(
    "explanation",
    [
        " │ Writes outside the working directories are blocked"
        " (permissions.blockWritesOutsideWorkingDirectories). Add the directory",
        " │ Reads outside the working directories are blocked"
        " (permissions.blockReadsOutsideWorkingDirectories). Add any directory",
    ],
    ids=["unobserved-writes-variant", "reworded-advice"],
)
def test_only_the_observed_add_dir_explanation_is_accepted(explanation: str) -> None:
    screen = list(screens.CLAUDE_APPROVAL_ADD_DIR_2_1_337)
    screen[37] = explanation

    assert not _recognise(screen).approval_prompt


def test_a_refused_box_carries_a_text_free_shape() -> None:
    """F10/F11 vanish within a second; the log must say which rows they had."""
    from agent_while_true.providers.claude import approval_shape

    screen = list(screens.CLAUDE_APPROVAL_YES_NO[:-1])
    shape = _recognise(screen).approval_shape

    assert shape == approval_shape(screen)
    assert shape.endswith("Q1Y1N1")
    assert set(shape) <= set("RDBQYANIHFT_0123456789")
    for line in screen:
        for word in line.split():
            if len(word) > 3:
                assert word not in shape


def test_the_shape_names_each_row_kind_bottom_up_bounded() -> None:
    from agent_while_true.providers.claude import approval_shape

    screen = [
        "transcript text",
        "─" * 40,
        " Bash command",
        "╌" * 40,
        *[f" │ preview {number}" for number in range(70)],
        "╌" * 40,
        " │ explanation",
        "",
        " Do you want to proceed?",
        " \u276f 1. Yes",
        "   2. Yes, and don't ask again",
        "   3. No",
        " ↑ 3 more lines ",
        " Esc to cancel · Tab to amend",
        "",
    ]

    assert approval_shape(screen) == "B51D1B1_1Q1Y1A1N1H1F1"


def test_an_exact_box_has_no_shape() -> None:
    assert _recognise(screens.CLAUDE_APPROVAL_YES_NO).approval_shape == ""


#: The Claude Code 2.1.349+ binary holds only "repeat to stop background
#: agents"; its live footer row was never captured, so this guessed rewording
#: must stay refused and be named, text-free, in the log.
_REPEAT_FOOTER = " Esc to cancel · Tab to amend · ctrl+x ctrl+k repeat to stop background agents"


def _with_footer(footer: str) -> list[str]:
    screen = list(screens.CLAUDE_APPROVAL_YES_NO)
    end = max(index for index, line in enumerate(screen) if line.strip())
    screen[end] = footer
    return screen


def test_an_unobserved_stop_agents_rewording_fails_closed_and_is_named() -> None:
    recognition = _recognise(_with_footer(_REPEAT_FOOTER))

    assert not recognition.approval_prompt
    assert recognition.approval_layout == "footer"
    assert recognition.approval_footer == "esc,tab,KEY+KEY+repeat+to+stop+background+agents"


@pytest.mark.parametrize(
    ("footer", "signature"),
    [
        (" Esc to cancel · Tab to amend · ctrl+e to explain", "esc,tab,KEY+to+explain"),
        (" ⚠ Careful · Esc to cancel", "?+?,esc"),
        (" Esc to cancel · 3 more options", "esc,N+more+options"),
        (" Esc to cancel · Reported, thanks", "esc,?+thanks"),
        (" Esc to cancel ·  · Tab to amend", "esc,-,tab"),
    ],
)
def test_the_footer_signature_keeps_only_hint_words(footer: str, signature: str) -> None:
    from agent_while_true.providers.claude import approval_footer

    assert approval_footer(_with_footer(footer)) == signature


def test_the_footer_signature_never_carries_screen_text() -> None:
    from agent_while_true.providers.claude import approval_footer

    secret = " Esc to cancel · deploy hunter2 to prod-db now"
    signature = approval_footer([*screens.CLAUDE_APPROVAL_YES_NO[:-1], secret])

    assert signature == "esc,?+?+to+?+now"
    for word in ("deploy", "hunter2", "prod-db"):
        assert word not in signature


def test_the_footer_signature_reads_above_the_scroll_hint_and_needs_a_row() -> None:
    from agent_while_true.providers.claude import approval_footer

    assert approval_footer([" Esc to cancel · ctrl+e to explain", " ↑ 3 more lines ", ""]) == (
        "esc,KEY+to+explain"
    )
    assert approval_footer(["", "  "]) == ""


def test_only_a_footer_stage_refusal_carries_a_footer_signature() -> None:
    assert _recognise(screens.CLAUDE_APPROVAL_YES_NO).approval_footer == ""
    assert _recognise(screens.CLAUDE_APPROVAL_CURSOR_ON_TWO).approval_footer == ""
    assert _recognise(list(screens.CLAUDE_IDLE_COMPOSER)).approval_footer == ""
