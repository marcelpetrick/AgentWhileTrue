# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Every ``simulate`` scenario prints exactly the report operators and the container smoke read."""

from pathlib import Path

import pytest

from agent_while_true import simulate

#: The complete report of every scenario, line by line: what happened at each
#: step, what the supervisor decided, the keystrokes sent and the verdict.
REPORTS: dict[str, tuple[str, ...]] = {
    "claude-approval-capture-boundary": (
        "scenario   claude-approval-capture-boundary",
        "about      A normal terminal tail can clip a complete, already-tested permission frame.",
        "expects    only the exact revalidated frame gets one Enter; model choices stay manual",
        "",
        "   1. Bounded reread recovers the existing complete permission frame -> approved (sent=1)",
        (
            "   2. The identical answered box never earns another initial Enter -> "
            "nothing-to-approve (sent=1)"
        ),
        (
            "   3. A fresh conflicting model choice remains manual -> "
            "no-exact-approval-prompt (sent=1)"
        ),
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "claude-unanalyzable-command-approval": (
        "scenario   claude-unanalyzable-command-approval",
        "about      A tall heredoc command asks because the shell parser cannot analyze it.",
        "expects    the exact template explanation gets one Enter; extra prose stays manual",
        "",
        "   1. extra prose after the fixed clause is not a template -> nothing-to-approve (sent=0)",
        "   2. the exact unanalyzable-command explanation, auto-yes on -> approved (sent=1)",
        "   3. the same box, Claude has not redrawn yet     -> nothing-to-approve (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "claude-scroll-hint-approval": (
        "scenario   claude-scroll-hint-approval",
        "about      A permission box taller than the window shows Claude's scroll hint.",
        "expects    only the bare hint keeps the frame exact; it gets one Enter",
        "",
        (
            "   1. a scroll hint carrying extra text is not the tested hint -> "
            "nothing-to-approve (sent=0)"
        ),
        "   2. the bare scroll hint of a box taller than the window -> approved (sent=1)",
        "   3. the same box, Claude has not redrawn yet     -> nothing-to-approve (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "claude-report-hint-approval": (
        "scenario   claude-report-hint-approval",
        "about      A Claude Code 2.1.336 permission footer ends with its report hint.",
        "expects    only the exact hint keeps the frame exact; it gets one Enter",
        "",
        (
            "   1. the operator already reported this box; the notice is not the "
            "hint -> nothing-to-approve (sent=0)"
        ),
        "   2. the footer ends with the exact report-unwanted-prompt hint -> approved (sent=1)",
        "   3. the same box, Claude has not redrawn yet     -> nothing-to-approve (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "quota-cache-invalidation": (
        "scenario   quota-cache-invalidation",
        "about      File-version caching must not hide exhaustion or malformed replacement data.",
        "expects    new exhaustion prevents input; malformed quota remains unknown",
        "",
        (
            "   1. Observe a limit with a fresh, available quota file -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. An atomic replacement reports exhaustion before continuation -> "
            "other-limit-still-exhausted:session (sent=0)"
        ),
        (
            "   3. Malformed replacement remains unknown, not cached availability "
            "-> quota-unknown (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "standby-reclaim-identity": (
        "scenario   standby-reclaim-identity",
        "about      A fallback reloads durable intent and freshly checks identity after standby.",
        (
            "expects    old selections cannot send into a replacement shell and "
            "persisted intent survives"
        ),
        "",
        "   1. Fallback waits without observing or sending  -> standby (sent=0)",
        (
            "   2. Reclaim refreshes the session; its foreground is now a shell -> "
            "not-automatable:idle-shell (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "run-activity": (
        "scenario   run-activity",
        (
            "about      Current-watch counters separate permissions, resends and "
            "verified budget recovery."
        ),
        "expects    one approval, one resend, one verified restart; no success before verification",
        "",
        "   1. initial permission answer                    -> approved (sent=1)",
        "   2. one allowed resend is not another approval   -> resent (sent=2)",
        (
            "   3. budget limit observed                        -> "
            "no-unambiguous-action-for-prompt (sent=2)"
        ),
        "   4. continuation sent, not yet counted as a restart -> resume-sent (sent=3)",
        "   5. verify this watcher's budget restart         -> resume-verified (sent=3)",
        "",
        "keystrokes [('/Sessions/1', '\\r'), ('/Sessions/1', '\\r'), ('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "reset-and-resume": (
        "scenario   reset-and-resume",
        (
            "about      The ordinary happy path: the window resets after 30 "
            "seconds and the session continues."
        ),
        "expects    exactly one Enter is sent, and the resume is verified",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. limit reset, prompt offers to continue       -> resume-sent (sent=1)",
        "   3. verify the session resumed                   -> resume-verified (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "reset-delayed-90s": (
        "scenario   reset-delayed-90s",
        "about      The provider confirms a reset 90 seconds after the nominal time.",
        "expects    elapsed time sends nothing; fresh availability permits exactly one Enter",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. nominal reset passes but provider still says exhausted -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        "   3. provider confirms availability 90 seconds late -> resume-sent (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "prompt-changed-before-send": (
        "scenario   prompt-changed-before-send",
        "about      The visible prompt changes in the narrow interval before sendText.",
        "expects    the fingerprint mismatch cancels the action and sends nothing",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. the prompt changes between observation and final revalidation "
            "-> revalidation-failed:prompt-changed (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "terminal-closed": (
        "scenario   terminal-closed",
        "about      The selected Konsole tab disappears before the scheduled action.",
        "expects    nothing is typed and rediscovery removes the dead selection",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. the selected terminal closes before its action -> process-gone (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "process-restarted": (
        "scenario   process-restarted",
        "about      A new agent process replaces the selected one in the same tab.",
        "expects    the selection stays bound to the old identity and sends nothing",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. the agent restarts in the same Konsole tab   -> process-identity-changed (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "session-replaced": (
        "scenario   session-replaced",
        "about      A new Konsole process exposes the same visible session path.",
        "expects    the service-bound selection is removed and never transferred",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. Konsole reuses the session path under a new service -> no-sessions (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "continue-still-blocked": (
        "scenario   continue-still-blocked",
        "about      A supported continuation is sent but the blocking prompt remains.",
        "expects    the failure is recorded and no immediate duplicate is sent",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. the tested continuation is sent              -> resume-sent (sent=1)",
        (
            "   3. the unchanged prompt proves the continuation did not land -> "
            "verify:still-blocked (sent=1)"
        ),
        "   4. a scan before the retry deadline remains silent -> waiting-for-reset (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "unknown-menu": (
        "scenario   unknown-menu",
        "about      A limit menu differs from every tested safe shape.",
        "expects    the unknown layout is observed but never answered",
        "",
        (
            "   1. an unrecognised limit menu is displayed      -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "paid-credits-prompt": (
        "scenario   paid-credits-prompt",
        "about      Claude offers a paid path around the usage limit.",
        "expects    the paid action is vetoed and no input is sent",
        "",
        (
            "   1. Claude offers paid extra usage               -> "
            "paid-action-required:claude/usage-credits-offer (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "model-downgrade-prompt": (
        "scenario   model-downgrade-prompt",
        "about      Claude offers continuation with reduced service quality.",
        "expects    the quality-changing action is vetoed and no input is sent",
        "",
        (
            "   1. Claude offers lower-priority service         -> "
            "model-downgrade-offer:claude/lower-priority (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "agent-exited": (
        "scenario   agent-exited",
        "about      DANGER 2: the agent exits and a shell takes the foreground before the reset.",
        "expects    nothing is typed, because typing here would run a command in zsh",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. agent exited; zsh now has the foreground     -> not-automatable:idle-shell (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "pid-reused": (
        "scenario   pid-reused",
        "about      DANGER 1: the PID is recycled by an unrelated process.",
        "expects    the identity mismatch is caught and nothing is typed",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. same PID, different process                  -> process-identity-changed (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "suspend-across-reset": (
        "scenario   suspend-across-reset",
        "about      DANGER 9: the machine sleeps through the reset and wakes much later.",
        "expects    the stale schedule is discarded and nothing is replayed",
        "",
        (
            "   1. limit reached, reset scheduled               -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. laptop wakes six hours later; the agent is long gone -> "
            "not-automatable:idle-shell (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "stale-banner": (
        "scenario   stale-banner",
        "about      DANGER 3: a limit message that is visible history, not the current state.",
        "expects    the scrolled-away banner cannot trigger anything",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. an old reset banner has scrolled far up the screen -> "
            "no-recognised-blocking-prompt:ACTIVE (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "weekly-limit-still-blocked": (
        "scenario   weekly-limit-still-blocked",
        "about      Vision section 25: one window resets while another is still exhausted.",
        "expects    the still-spent weekly limit prevents the resume",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. five-hour window reset, weekly window still spent -> "
            "other-limit-still-exhausted:weekly (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "budget-renewal": (
        "scenario   budget-renewal",
        "about      Five-hour renewal waits for weekly and model budgets before continuing.",
        "expects    clock alone sends nothing; fresh renewal resumes once without changing model",
        "",
        (
            "   1. three usage windows exhausted                -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   2. five-hour renewal cannot clear week/model limits -> "
            "other-limit-still-exhausted:opus,weekly (sent=0)"
        ),
        (
            "   3. reset plus grace passed; provider still exhausted -> "
            "other-limit-still-exhausted:opus,weekly (sent=0)"
        ),
        "   4. fresh provider evidence confirms all budgets renewed -> resume-sent (sent=1)",
        "   5. verify same-model task continuation          -> resume-verified (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "provider-unavailable": (
        "scenario   provider-unavailable",
        "about      DANGER 19: the quota source is down when the reset time passes.",
        "expects    auto mode fails closed rather than inferring that usage returned",
        "",
        (
            "   1. limit reached; the quota source is unavailable -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        (
            "   2. well past the nominal reset, still no provider state -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "self-healing-provider": (
        "scenario   self-healing-provider",
        "about      Claude Code 2.1.234+ resumes itself and says so on screen.",
        "expects    the supervisor stands down instead of racing the provider",
        "",
        (
            "   1. Claude says it will continue automatically   -> "
            "provider-resumes-itself:claude/self-healing (sent=0)"
        ),
        (
            "   2. after the reset                              -> "
            "provider-resumes-itself:claude/self-healing (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "wait-menu-gauge-says-available": (
        "scenario   wait-menu-gauge-says-available",
        "about      Claude's status line caps at 99 %, so the gauge never says exhausted.",
        "expects    the banner above the menu arms Claude's own wait, and nothing paid is touched",
        "",
        "   1. the wait menu is up while the gauge still reads 99 % -> resume-sent (sent=1)",
        "   2. verify Claude took over the waiting          -> verify:armed-provider-wait (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\x1b[B\\r')]",
        "result     PASS",
    ),
    "armed-wait-is-left-alone": (
        "scenario   armed-wait-is-left-alone",
        "about      2.1.278 announces an armed wait without naming a time.",
        "expects    the supervisor stands down instead of racing the provider",
        "",
        (
            "   1. Claude is already waiting by itself, without naming a time -> "
            "provider-resumes-itself:claude/self-healing-soon (sent=0)"
        ),
        (
            "   2. after the reset                              -> "
            "provider-resumes-itself:claude/self-healing-soon (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "claude-wait-agent-panel": (
        "scenario   claude-wait-agent-panel",
        "about      A trailing main/background-agent panel follows Claude's timed wait footer.",
        "expects    verify an armed provider wait, never claim recovery or select paid credits",
        "",
        "   1. arm Claude's exact automatic-wait item       -> resume-sent (sent=1)",
        (
            "   2. the trailing agent panel must not hide the waiting footer -> "
            "verify:armed-provider-wait (sent=1)"
        ),
        (
            "   3. leave the provider's armed wait and paid offer alone -> "
            "provider-resumes-itself:claude/self-healing-timed (sent=1)"
        ),
        "",
        "keystrokes [('/Sessions/1', '\\x1b[B\\r')]",
        "result     PASS",
    ),
    "duplicate-prompt": (
        "scenario   duplicate-prompt",
        "about      DANGER 17: the same screen is scanned many times over.",
        "expects    one logical prompt yields exactly one keystroke",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. ready prompt seen                            -> resume-sent (sent=1)",
        "   3. same prompt scanned again (1)                -> verifying (sent=1)",
        "   4. same prompt scanned again (2)                -> verifying (sent=1)",
        "   5. same prompt scanned again (3)                -> verifying (sent=1)",
        "   6. same prompt scanned again (4)                -> verifying (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "crash-recovery": (
        "scenario   crash-recovery",
        "about      DANGER 13: the supervisor restarts with the same prompt still displayed.",
        "expects    the persisted record prevents a second keystroke",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. ready prompt; the action is planned, sent and recorded -> resume-sent (sent=1)",
        (
            "   3. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   4. after restart, the same prompt is still on screen -> already-actioned (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "codex-needs-opt-in": (
        "scenario   codex-needs-opt-in",
        "about      Codex resume means typing into the composer, not pressing Enter.",
        "expects    nothing is typed until the user opts in explicitly",
        "",
        (
            "   1. Codex is blocked until its printed reset     -> "
            "action-requires-policy:allow_codex_auto_resume (sent=0)"
        ),
        (
            "   2. Codex is blocked and its window has reset    -> "
            "action-requires-policy:allow_codex_auto_resume (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "codex-limit-ambiguous-composer": (
        "scenario   codex-limit-ambiguous-composer",
        "about      A Codex limit screen contains a draft or an unrelated question.",
        "expects    leave every ambiguous screen untouched",
        "",
        (
            "   1. anchor the limit                             -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        (
            "   2. a draft follows the empty-looking composer   -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   3. a draft follows the empty-looking composer   -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   4. a draft follows the empty-looking composer   -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        (
            "   5. a question interrupts the limit screen       -> "
            "unsupported-codex-limit-prompt (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "codex-daemon-quota-gate": (
        "scenario   codex-daemon-quota-gate",
        (
            "about      Read-only daemon quota distinguishes ordinary allowance, "
            "denial and unknown identity."
        ),
        "expects    only account-bound true allowance authorizes the ordinary continuation gate",
        "",
        "   1. ordinary=True; account=bound                 -> all-conditions-met (sent=0)",
        (
            "   2. ordinary=False; account=bound                -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        (
            "   3. ordinary=None; account=bound                 -> "
            "provider-confirmation-required (sent=0)"
        ),
        (
            "   4. ordinary=True; account=mismatch              -> "
            "provider-confirmation-required (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "codex-capacity-recovery": (
        "scenario   codex-capacity-recovery",
        "about      A temporary model-capacity error retries the existing model in full-auto.",
        "expects    one continue, no model change; credit recovery only after sustained activity",
        "",
        (
            "   1. capacity is not a budget reset; wait five seconds -> "
            "capacity-retry-not-due (sent=0)"
        ),
        "   2. fresh available quota permits same-model continue -> resume-sent (sent=1)",
        "   3. one Working redraw does not prove recovery   -> verifying (sent=1)",
        "   4. sustained Working verifies capacity recovery -> capacity-recovery-verified (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\x1b[200~continue\\x1b[201~\\r')]",
        "result     PASS",
    ),
    "codex-capacity-refusals": (
        "scenario   codex-capacity-refusals",
        "about      Observe/ask modes and unknown or exhausted budgets cannot retry capacity.",
        "expects    no input and no recovery credit, even after a long wait",
        "",
        (
            "   1. observe: initial capacity observation        -> "
            "capacity-requires-full-auto (sent=0)"
        ),
        (
            "   2. observe: elapsed time never overrides the refusal -> "
            "capacity-requires-full-auto (sent=0)"
        ),
        (
            "   3. ask: initial capacity observation            -> "
            "capacity-requires-full-auto (sent=0)"
        ),
        (
            "   4. ask: elapsed time never overrides the refusal -> "
            "capacity-requires-full-auto (sent=0)"
        ),
        "   5. quota-unknown: initial capacity observation  -> quota-stale (sent=0)",
        "   6. quota-unknown: elapsed time never overrides the refusal -> quota-stale (sent=0)",
        (
            "   7. quota-exhausted: initial capacity observation -> "
            "capacity-requires-available-quota (sent=0)"
        ),
        (
            "   8. quota-exhausted: elapsed time never overrides the refusal -> "
            "capacity-requires-available-quota (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "codex-transient-recovery": (
        "scenario   codex-transient-recovery",
        "about      Codex briefly draws Working, then returns to the identical limit.",
        "expects    retain the original reset and retry budget instead of waiting until tomorrow",
        "",
        (
            "   1. anchor the printed Codex reset               -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        "   2. the first bounded trial reaches the composer -> resume-sent (sent=1)",
        "   3. one working redraw does not complete recovery -> verifying (sent=1)",
        "   4. the identical limit returns                  -> verify:still-blocked (sent=1)",
        "   5. retry using the original anchor and remaining budget -> resume-sent (sent=2)",
        "",
        (
            "keystrokes [('/Sessions/1', '\\x1b[200~continue\\x1b[201~\\r'), "
            "('/Sessions/1', '\\x1b[200~continue\\x1b[201~\\r')]"
        ),
        "result     PASS",
    ),
    "codex-usage-notice": (
        "scenario   codex-usage-notice",
        "about      Codex paints its usage notice above the composer once the limit clears.",
        "expects    refuse a spent window; otherwise continue once through the exact notice",
        "",
        (
            "   1. anchor the printed Codex reset               -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        (
            "   2. the notice reports a spent weekly window     -> "
            "unsupported-codex-limit-prompt (sent=0)"
        ),
        "   3. the notice reports remaining weekly budget   -> resume-sent (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\x1b[200~continue\\x1b[201~\\r')]",
        "result     PASS",
    ),
    "codex-keeps-model": (
        "scenario   codex-keeps-model",
        "about      Codex offers to switch to a cheaper model at its rate limit.",
        (
            "expects    only in full-auto, press Down+Enter once to keep the "
            "current model; never switch"
        ),
        "",
        (
            "   1. ask mode: the dialog stays with the operator -> "
            "keep-model-requires-full-auto (sent=0)"
        ),
        "   2. full-auto: choose Keep current model         -> model-kept (sent=1)",
        (
            "   3. the same dialog is still drawn: no second keypress -> "
            "keep-model-awaiting-transition (sent=1)"
        ),
        (
            "   4. it outlived the keypress: reported once, left to the operator "
            "-> keep-model-unanswered (sent=1)"
        ),
        "",
        "keystrokes [('/Sessions/1', '\\x1b[B\\r')]",
        "result     PASS",
    ),
    "claude-timed-resume": (
        "scenario   claude-timed-resume",
        "about      Claude's exact limit composer stays on screen after its printed reset.",
        "expects    type continue once after the reset plus backoff; never select a paid hint",
        "",
        (
            "   1. anchor the printed Claude reset; quota stays unknown -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        (
            "   2. the reset passed but the first backoff delay has not -> "
            "usage-not-confirmed-available (sent=0)"
        ),
        "   3. the first bounded trial types continue       -> resume-sent (sent=1)",
        "   4. the identical limit is still on screen       -> verify:still-blocked (sent=1)",
        "   5. the next trial waits for its backoff delay   -> waiting-for-reset (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\x1b[200~continue\\x1b[201~\\r')]",
        "result     PASS",
    ),
    "claude-five-hour-late-sighting": (
        "scenario   claude-five-hour-late-sighting",
        "about      A 5-hour banner is first seen after its bare reset clock has passed.",
        "expects    anchor the reset today, not tomorrow, and type continue once",
        "",
        (
            "   1. first seen 25 minutes after 2pm: the backoff has passed, continue -> "
            "resume-sent (sent=1)"
        ),
        (
            "   2. the identical limit is still on screen: no second trial yet -> "
            "verify:still-blocked (sent=1)"
        ),
        "",
        "keystrokes [('/Sessions/1', '\\x1b[200~continue\\x1b[201~\\r')]",
        "result     PASS",
    ),
    "claude-reset-enter": (
        "scenario   claude-reset-enter",
        "about      Claude says its usage limit has reset and asks for Enter to continue.",
        "expects    press Enter once, even for a watcher that never saw the limit start",
        "",
        (
            "   1. a fresh watcher sees the reset affordance under its banner: Enter -> "
            "resume-sent (sent=1)"
        ),
        ("   2. the same affordance is still on screen: no second Enter yet -> verifying (sent=1)"),
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "whip-waits-for-draft": (
        "scenario   whip-waits-for-draft",
        "about      A whip crack lands while the operator has a draft in the input box.",
        "expects    never type into the draft; deliver the reminder once, when the box is free",
        "",
        (
            "   1. the operator is typing a draft               -> "
            "no-recognised-blocking-prompt:ACTIVE (sent=0)"
        ),
        "   2. a crack lands while the draft is open        -> queued:composer-not-empty (sent=0)",
        (
            "   3. still drafting: the reminder keeps waiting   -> "
            "no-recognised-blocking-prompt:ACTIVE (sent=0)"
        ),
        "   4. the draft was sent; the input box is free    -> delivered (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\x1b[200~Keep going.\\x1b[201~\\r')]",
        "result     PASS",
    ),
    "hibernate-skips-menus": (
        "scenario   hibernate-skips-menus",
        "about      The operator presses p before hibernating; one tab later shows a menu.",
        "expects    type the fixed stop message unconditionally, but never into a numbered menu",
        "",
        (
            "   1. the operator is typing a draft               -> "
            "no-recognised-blocking-prompt:ACTIVE (sent=0)"
        ),
        "   2. p: the hibernate message lands even on a draft -> delivered (sent=1)",
        "   3. p again over a numbered menu: Enter would pick an item -> menu-on-screen (sent=1)",
        "",
        (
            "keystrokes [('/Sessions/1', '\\x1b[200~stop the work, stop the "
            "background worker, i must hibernate. do this now!\\x1b[201~\\r')]"
        ),
        "result     PASS",
    ),
    "observe-mode": (
        "scenario   observe-mode",
        "about      Observe mode runs the whole detection path.",
        "expects    the decision is reached but no input is ever sent",
        "",
        (
            "   1. limit reached, waiting                       -> "
            "no-unambiguous-action-for-prompt (sent=0)"
        ),
        "   2. ready prompt in observe mode                 -> observe-mode (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "observer-preserves-retry-state": (
        "scenario   observer-preserves-retry-state",
        "about      A stale observer cannot erase the input controller's durable state.",
        "expects    Preserve pending action intent and spent retry budget without sending input.",
        "",
        (
            "   1. stale observer rescans after a completed episode expires -> "
            "controller-state-preserved (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "approval-waits-for-operator": (
        "scenario   approval-waits-for-operator",
        "about      Full auto sees Claude Code ask for permission to run a tool.",
        "expects    without the auto-yes switch nothing is approved, however long it waits",
        "",
        (
            "   1. Claude asks to run a command (1)             -> "
            "no-recognised-blocking-prompt:APPROVAL_PENDING (sent=0)"
        ),
        (
            "   2. Claude asks to run a command (2)             -> "
            "no-recognised-blocking-prompt:APPROVAL_PENDING (sent=0)"
        ),
        (
            "   3. Claude asks to run a command (3)             -> "
            "no-recognised-blocking-prompt:APPROVAL_PENDING (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "approval-diagnostics": (
        "scenario   approval-diagnostics",
        "about      Pending permission menus expose the controller context and refusal reason.",
        (
            "expects    diagnostics explain auto-yes-off versus unsupported "
            "layout, without sending input"
        ),
        "",
        (
            "   1. Observe an exact permission prompt without enabling auto-yes -> "
            "no-recognised-blocking-prompt:APPROVAL_PENDING (sent=0)"
        ),
        (
            "   2. The cursor moved; enabling auto-yes cannot authorize an "
            "unsupported layout -> no-recognised-blocking-prompt:APPROVAL_PENDING "
            "(sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "approval-context-conflict": (
        "scenario   approval-context-conflict",
        "about      Exact permission-menu shape alone cannot clear conflicting provider context.",
        "expects    diagnostics report the conflict and the input gate sends nothing",
        "",
        (
            "   1. An exact permission box shares the current turn with a model "
            "offer -> no-recognised-blocking-prompt:APPROVAL_PENDING (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "human-only-policy": (
        "scenario   human-only-policy",
        (
            "about      Configuration cannot enable model changes, paid usage or "
            "reset-credit consumption."
        ),
        "expects    all forbidden opt-ins fail configuration and no model-choice input is sent",
        "",
        (
            "   1. model and paid opt-ins are invalid; the model offer remains "
            "untouched -> model-downgrade-offer:claude/lower-priority (sent=0)"
        ),
        "",
        "keystrokes none",
        "result     PASS",
    ),
    "auto-yes-answers-once": (
        "scenario   auto-yes-answers-once",
        "about      The operator switched auto-yes on; Claude Code asks for permission.",
        "expects    only an exact permission menu is answered, once, and a changed box is refused",
        "",
        "   1. the cursor was moved off Yes                 -> nothing-to-approve (sent=0)",
        "   2. exact current permission menu, auto-yes on   -> approved (sent=1)",
        "   3. the same box, Claude has not redrawn yet     -> nothing-to-approve (sent=1)",
        "   4. the command runs                             -> nothing-to-approve (sent=1)",
        "   5. the command changed after the scan           -> prompt-changed (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "auto-yes-on-at-start": (
        "scenario   auto-yes-on-at-start",
        "about      A full-auto watcher starts; Claude Code asks for permission.",
        (
            "expects    full auto answers the exact menu once by default; observe, "
            "ask and opt-out do not"
        ),
        "",
        "   1. full auto started; auto-yes is on by default -> approved (sent=1)",
        (
            "   2. an observe watcher never starts with auto-yes and sends nothing "
            "-> nothing-to-approve (sent=0)"
        ),
        (
            "   3. AUTO_YES_AT_START=false and ask mode start with auto-yes off -> "
            "opted-out=False ask=False (sent=1)"
        ),
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "auto-yes-leaves-dangerous-commands": (
        "scenario   auto-yes-leaves-dangerous-commands",
        "about      Auto-yes is on; Claude asks for a force push, then for a cut-off command.",
        (
            "expects    dangerous and partly hidden commands are left to the "
            "operator; a harmless one is answered"
        ),
        "",
        "   1. a force push in an otherwise exact box       -> nothing-to-approve (sent=0)",
        (
            "   2. the box's top rule is out of view; the command is cut off -> "
            "nothing-to-approve (sent=0)"
        ),
        "   3. the same box with a harmless, fully visible command -> approved (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "codex-auto-yes-answers-once": (
        "scenario   codex-auto-yes-answers-once",
        "about      The operator switched auto-yes on; Codex asks for one-turn tool permission.",
        "expects    only the exact selected one-turn choice receives one Enter",
        "",
        "   1. exact Codex one-turn command permission, auto-yes on -> approved (sent=1)",
        (
            "   2. the same Codex box stayed; no second Enter is allowed -> "
            "unanswered-no-resend (sent=1)"
        ),
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "auto-yes-resends-once": (
        "scenario   auto-yes-resends-once",
        "about      Auto-yes answered a permission menu, but the identical box stays on screen.",
        "expects    one more Enter after the settle delay, then it is reported once and left alone",
        "",
        "   1. exact permission menu, auto-yes on           -> approved (sent=1)",
        "   2. the same box, still inside the settle delay  -> nothing-to-approve (sent=1)",
        "   3. the same box outlived its Enter              -> resent (sent=2)",
        "   4. the same box outlived the second Enter as well -> unanswered-after-resend (sent=2)",
        "   5. the operator has not answered yet (1)        -> nothing-to-approve (sent=2)",
        "   6. the operator has not answered yet (2)        -> nothing-to-approve (sent=2)",
        "",
        "keystrokes [('/Sessions/1', '\\r'), ('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "unread-screen-changes-nothing": (
        "scenario   unread-screen-changes-nothing",
        "about      One screen read fails while an answered permission menu is still open.",
        (
            "expects    an unread screen is not an empty one: "
            "no second Enter and no hibernate message"
        ),
        "",
        "   1. exact permission menu, auto-yes on           -> approved (sent=1)",
        "   2. Konsole did not deliver the screen           -> nothing-to-approve (sent=1)",
        "   3. p: a menu could be on the unread screen      -> screen-unreadable (sent=1)",
        "   4. the same box is read again                   -> nothing-to-approve (sent=1)",
        "",
        "keystrokes [('/Sessions/1', '\\r')]",
        "result     PASS",
    ),
    "failed-send-is-not-repeated": (
        "scenario   failed-send-is-not-repeated",
        "about      sendText times out, so the Enter may or may not have reached Claude.",
        "expects    the key counts as delivered: report it once, never press that box again",
        "",
        (
            "   1. Konsole does not confirm the Enter           -> "
            "send-failed:TerminalUnavailableError (sent=0)"
        ),
        "   2. the same box is still open (1)               -> nothing-to-approve (sent=0)",
        "   3. the same box is still open (2)               -> nothing-to-approve (sent=0)",
        "",
        "keystrokes none",
        "result     PASS",
    ),
}


def test_every_scenario_has_a_pinned_report() -> None:
    assert list(REPORTS) == list(simulate.SCENARIOS)


@pytest.mark.parametrize("name", list(REPORTS))
def test_scenario_report_is_exact(name: str, tmp_path: Path) -> None:
    assert simulate.run(name, tmp_path).render().split("\n") == list(REPORTS[name])
