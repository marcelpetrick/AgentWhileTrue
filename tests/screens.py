# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Screen fixtures reproducing what the real CLIs display.

The Claude blocks are transcribed from a screenshot of an actual five-hour limit
event on Claude Code 2.1.261 and from three live 2.1.278 sessions read on
2026-09-20; the wording of the other blocks comes from the strings shipped
inside the Claude Code 2.1.261/2.1.270 and Codex CLI 0.153.2 binaries. Keeping
them here, verbatim, is what makes the recognizer tests meaningful.
"""

CLAUDE_SESSION_LIMIT = [
    "  ⎿  You've hit your session limit · resets 8:10pm (Europe/Berlin)",
    "     /upgrade or /usage-credits to finish what you're working on.",
    "",
    "✳ Crunched for 0s · done 7:31 PM",
    "",
    "❯ ",
]

CLAUDE_LIMIT_MENU = [
    "  Ran 2 shell commands",
    "  └ You've hit your session limit · resets 3:20am (Europe/Berlin)",
    "",
    "* Sautéed for 35m 7s · done 11:07 PM",
    "",
    "   What do you want to do?",
    "",
    "   ❯ 1. Stop and wait for limit to reset",
    "     2. Wait here, then continue automatically at 3:20am",
    "     3. Upgrade your plan",
    "",
    "   Enter to confirm · Esc to cancel",
]

#: Transcribed from three live sessions on 2026-09-20, Claude Code 2.1.278.
#: Item 2 no longer names a time, the banner is indented with U+00A0 after the
#: "⎿" glyph, and a rule separates the transcript from the menu. All three
#: sessions sat on this screen through their 6:50pm reset without being armed.
CLAUDE_LIMIT_MENU_SHORTLY = [
    "  Ran 1 shell command",
    "  ⎿ \xa0You've hit your session limit · resets 6:50pm (Europe/Berlin)",
    "",
    "✻ Worked for 1h 27m 24s · done 6:43 PM",
    "▔" * 138,
    "   What do you want to do?",
    "",
    "   ❯ 1. Stop and wait for limit to reset",
    "     2. Wait here, then continue automatically shortly",
    "     3. Upgrade your plan",
    "",
    "   Enter to confirm · Esc to cancel",
]

#: The same menu while the banner's paid advertisement is still on screen.
#: Live sessions refused this with `paid-action-required:claude/usage-credits-offer`
#: on 2026-09-20, although arrow-down-then-Enter can only reach item 2.
CLAUDE_LIMIT_MENU_WITH_CREDIT_LINKS = [
    "  ⎿ \xa0You've hit your session limit · resets 6:50pm (Europe/Berlin)",
    "     /upgrade or /usage-credits to finish what you're working on.",
    "",
    "✻ Worked for 1h 27m 24s · done 6:43 PM",
    "▔" * 138,
    "   What do you want to do?",
    "",
    "   ❯ 1. Stop and wait for limit to reset",
    "     2. Wait here, then continue automatically shortly",
    "     3. Upgrade your plan",
    "",
    "   Enter to confirm · Esc to cancel",
]

#: The menu with the limit banner scrolled out of the live window. Nothing on
#: screen states that usage is spent, so arming must still fail closed unless a
#: quota source says so.
CLAUDE_LIMIT_MENU_WITHOUT_BANNER = [
    "   What do you want to do?",
    "",
    "   ❯ 1. Stop and wait for limit to reset",
    "     2. Wait here, then continue automatically shortly",
    "     3. Upgrade your plan",
    "",
    "   Enter to confirm · Esc to cancel",
]

#: Claude Code 2.1.278 arms its own wait from `/rate-limit-options` and then
#: says so without naming a time. Read live on 2026-09-20, where the supervisor
#: classified it LIMIT_BLOCKED because neither self-healing wording matched.
CLAUDE_CONTINUING_SHORTLY = [
    "✻ Cooked for 0s · done 6:49 PM",
    "",
    "❯ /rate-limit-options",
    "  ⎿  Claude Code will continue automatically shortly. Keep this session "
    "open; it may still pause for permission prompts. Press esc to",
    "     cancel the wait.",
    "",
    "❯",
    "  ⚠ Usage limit reached · continuing shortly · esc to cancel",
    "  Opus 5 ctx:5%",
]

CLAUDE_READY_TO_RESUME = [
    "  ⎿  You've hit your session limit · resets 8:10pm (Europe/Berlin)",
    "",
    "✳ Crunched for 0s · done 7:31 PM",
    "",
    "● Usage limit has reset · press enter to continue",
    "",
    "❯ ",
]

#: Reconstructed from the 2026-09-18 live false positive: an assistant turn in
#: an unrelated Claude Code session *quoting* the affordance strings. The
#: full-auto service read this as READY_TO_RESUME; only the quoted self-healing
#: sentence, which carries a veto, stopped an Enter. Nothing here is a prompt.
CLAUDE_QUOTED_AFFORDANCES = [
    "● Short answer: yes, it is active. Here is what it does on each dialog:",
    '  - Claude, "usage limit has reset · press enter to continue": presses Enter.',
    '  - Claude already saying "Continuing automatically when your limit resets":',
    "    stands down, because Claude resumes itself.",
    "",
    "❯ ",
]

#: The same quote without the vetoing sentence: the case that would have typed.
CLAUDE_QUOTED_READY_AFFORDANCE = [
    "● Short answer: yes, it is active. Here is what it does on each dialog:",
    '  - Claude, "usage limit has reset · press enter to continue": presses Enter.',
    "",
    "❯ ",
]

CLAUDE_SELF_HEALING = [
    "● Usage limit reached · resets 8:10pm",
    "  Continuing automatically when your limit resets",
    "",
    "❯ ",
]

CLAUDE_WEEKLY_LIMIT = [
    "  ⎿  You've hit your weekly limit · resets Mon 12:00am",
    "",
    "❯ ",
]

CLAUDE_WILL_NOT_SELF_RESUME = [
    "● Usage limit reached · resets in 30h",
    "  the usage limit now resets more than 24 hours out, so this task will not",
    "  resume on its own (/rate-limit-options to wait anyway)",
    "",
    "❯ ",
]

CLAUDE_SPEND_LIMIT = [
    "● You've hit your monthly spend limit. Run /usage-credits to manage your limit",
    "",
    "❯ ",
]

CLAUDE_MODEL_DOWNGRADE = [
    "● You've hit your Opus limit · resets 8:10pm",
    "  Switch to another model to keep going",
    "",
    "❯ ",
]

CLAUDE_EXTRA_USAGE = [
    "● Usage limit reached · resets 8:10pm",
    "  Run /extra-usage to continue now",
    "",
    "❯ ",
]

CLAUDE_SESSION_LIMIT_RESET = [
    "● Usage limit reached · resets 8:10pm",
    "  Reset your session limit now and keep working; once a week, still counts toward your weekly limit",
    "",
    "❯ ",
]

CLAUDE_LOWER_PRIORITY = [
    "● Usage limit reached · resets 8:10pm",
    "  Continue now at lower priority",
    "",
    "❯ ",
]

CLAUDE_ACTIVE = [
    "● Reading src/agent_while_true/policy.py",
    "",
    "❯ ",
    "  Opus 5 ctx:28% 5h:19% reset:4h51m",
]

CODEX_USAGE_LIMIT = [
    "▌ You've hit your usage limit. Try again at 8:10 PM.",
    "",
    "› ",
]

CODEX_APPROACHING = [
    "▌ Approaching rate limits",
    "",
    "› ",
]

CODEX_OUT_OF_CREDITS = [
    "▌ You're out of credits. Your workspace is out of credits. Add credits to continue.",
    "",
    "› ",
]

CODEX_MODEL_DOWNGRADE = [
    "▌ You've hit your usage limit.",
    "  Uses fewer credits for upcoming turns.",
    "  Keep current model",
    "",
    "› ",
]

CODEX_RESET_CREDIT = [
    "▌ Usage limit reached",
    "  Redeem usage limit reset",
    "",
    "› ",
]

#: Codex 0.159 replaced "Redeem usage limit reset" with a reset menu opened by
#: "$". Built from the strings of the 0.159.0 binary, not a live screen: the
#: heading, its subtitle, the confirmation choice and the tip.
CODEX_0_159_RESET_MENU = [
    "  Usage limit resets",
    "  Account usage and resets.",
    "",
    "› 1. Use a usage limit reset",
    "  2. Choose a different reset",
    "",
    "  Tip: press $ to open this list directly",
]
CODEX_0_159_RESETTING = ["  Resetting your usage...", "", "› "]

# Transcribed from media/agentWhileTrue_notWorking.png (Codex CLI 0.153.4).
# The paid paths are passive links in the ordinary limit banner; the composer
# is a separate control below them.
CODEX_USAGE_LIMIT_WITH_PURCHASE_LINKS = [
    "■ You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit",
    "  https://chatgpt.com/codex/settings/usage to purchase more credits or try again at 3:36 PM.",
    "",
    "› Ask Codex to do anything",
]

# Shape observed live on Codex CLI 0.154.0 (2026-09-18, 220 columns): the
# banner is one long line, and the composer rows carry animated Braille
# "particles" that change every frame, on the placeholder row too. Only the
# chrome is transcribed; the particles' positions are illustrative.
CODEX_USAGE_LIMIT_WITH_PARTICLES = [
    "■ You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/codex/settings/usage to purchase more credits or try again at 3:23 PM.",
    "",
    "    ⠈                    ⠄                       ⠐ ⠈    ⠂⡀",
    "› Ask Codex to do anything   ⠈     ⠄    ⠐          ⠈  ⠐⢀⢀          ⠈                    ⢀",
    "       ⠁⠁                                    ⠐ ⠈    ⢀⠈⠐⢀",
    "  gpt-5-codex high · ~/project · 67% used · resets 3:23 PM",
]

# Shape observed live on Codex CLI 0.155.1 (2026-09-20, two blocked sessions):
# the same banner as CODEX_USAGE_LIMIT_WITH_PURCHASE_LINKS, but rendered with a
# typographic apostrophe (U+2019) where 0.154 used an ASCII one. That single
# character stopped `codex/limit-usage` from matching, so no action was proposed
# and the purchase-offer veto could not be suppressed.
CODEX_USAGE_LIMIT_TYPOGRAPHIC = [
    "\u25a0 You\u2019ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit",
    "  https://chatgpt.com/codex/settings/usage to purchase more credits or try again at 3:42 AM.",
    "",
    "\u203a Ask Codex to do anything",
]

# Claude writes the same apostrophe in its own limit banners, so the fold has to
# be provider-independent rather than a Codex special case.
CLAUDE_SESSION_LIMIT_TYPOGRAPHIC = [
    "\u25b8 You\u2019ve hit your session limit \u00b7 resets 2:20 AM",
    "",
    '\u203a Try "continue" to pick up where you left off',
]

CODEX_COMPLETED_TURN_BELOW_OLD_LIMIT = [
    *CODEX_USAGE_LIMIT_WITH_PURCHASE_LINKS,
    "continue",
    "• Explored",
    "  └ Read controller.py",
    "• Ran tests",
    "  └ all checks passed",
    "• Finished the requested work",
    "",
    "› Ask Codex to do anything",
]

# Transcribed from a live Codex CLI 0.173.0 tab (2026-12-07 03:37): at this
# width the banner soft-wraps between "or try" and "again at", so no single row
# carries "try again at". The composer below already holds the operator's
# manual `continue` in the capture; it is shown empty here, as it was at 03:37.
CODEX_USAGE_LIMIT_WRAPPED_0_173_0 = [
    "■ You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), "
    "visit https://chatgpt.com/settings/usage to purchase more credits or try",
    "again at 3:37 AM.",
    "",
    "› Ask Codex to do anything",
]

CODEX_ACTIVE = [
    "• Ran cargo test",
    "",
    "› ",
]

# Transcribed read-only on 2026-11-24 from a live Codex 0.172.0 tab whose
# idle composer refused every whip for 20 minutes as "composer-not-empty".
# The status line no longer fits one row: Codex wraps it at a separator with a
# two-space indent, and the ordinary footer follows as a third row. Project,
# branch, path and session ID are redacted; the layout is verbatim.
CODEX_0_172_WRAPPED_STATUS = [
    "• Ran cargo test",
    "",
    "› Ask a follow-up question",
    "",
    "  GPT-6.2-Sol medium · Context 62% left · ~/repos/project · GPT-6.2-Sol · project"
    " · user/branch · Context 38% used · 5h 90% left ·",
    "  weekly 98% left · 0.172.0 · 475K window · 363K used · 10.1M in · 36.5K out"
    " · 0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d · Standard",
    "  tab to queue message",
]
CODEX_0_172_WRAPPED_STATUS_SHORTCUTS = [
    *CODEX_0_172_WRAPPED_STATUS[:-1],
    "  ← for agents · ? for shortcuts" + " " * 60 + "⚠ 9 warnings · f2 to view",
]

# Redacted from the live Codex CLI 0.179.0 session behind the 2026-12-21
# screenshot (wide terminal). Three changes hid the exact tested limit
# composer: a "N background terminals running" row between banner and
# composer, blank padding rows around the composer that pushed the banner out
# of the old eight-row live window, and a status line that wraps before a
# separator and ends in "Main [default]". The operator's earlier message, the
# path, thread title and session ID are redacted; the banner, indentation,
# blank rows, composer and footers are verbatim.
CODEX_0_179_LIMIT_BACKGROUND_TERMINALS = [
    "› status please",
    "",
    "",
    "■ You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit "
    "https://chatgpt.com/settings/usage to purchase more credits or try again at",
    "4:36 PM.",
    "",
    "  2 background terminals running · /ps to view · /stop to close",
    "",
    "",
    "› Ask Codex to do anything",
    "",
    "  GPT-6.2-Sol medium · Context 25% left · ~/repos/project · GPT-6.2-Sol · project"
    " · main · Context 75% used · 5h 0% left · weekly 37% left · 0.179.0",
    "  · 475K window · 1.3M used · 72.7M in · 138K out"
    " · 0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d · Standard · Main [default]",
    "  ← for agents · ? for shortcuts" + " " * 104 + "⚠ 4 warnings · f2 to view",
]

# Codex 0.179.0 after the five-hour limit cleared while the weekly window is at
# least 75 % used. The banner, padding, composer and footers are the live
# 2026-12-22 screen (path and thread title redacted, 138 columns); the
# right-aligned usage notice in the gap row above the composer is the exact text
# of the rust-v0.179.0 snapshots ``composer_usage_notice`` and
# ``weekly_usage_notice_widths``. Codex hides that row while a limit is reached
# and paints it once the limit clears, which is when the continuation is due.
CODEX_0_179_LIMIT_USAGE_NOTICE = [
    "    ▸ Ran 8 commands",
    "",
    "■ You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit "
    "https://chatgpt.com/settings/usage to purchase more",
    "credits or try again at 10:09 PM.",
    " " * 97 + "⚠ weekly limit: 8% left · /status",
    "",
    "› Ask Codex to do anything",
    "",
    "  GPT-6.2-Sol medium · ~/repos/project · Redacted thread title · Main [default]",
    "  ← for agents · ? for shortcuts" + " " * 80 + "⚠ 4 warnings · f2 to view",
]

# Redacted from the 2026-10-16 16:14 screenshot: repeated failed continuations
# retained the exact same 12:45 banner, with a brief Working redraw between
# retries. The account/project/model status is omitted; the limit and composer
# affordances are verbatim.
CODEX_REPEATED_LIMIT_2026_10_16 = [
    "■ You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), "
    "visit https://chatgpt.com/settings/usage to purchase more credits or try again at 12:45 PM.",
    "",
    "› continue",
    "",
    "■ You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), "
    "visit https://chatgpt.com/settings/usage to purchase more credits or try again at 12:45 PM.",
    "",
    "› Ask Codex to do anything",
]

# Redacted from the live Codex CLI 0.167.0 session behind the 2026-11-11
# screenshot (142 columns). Three changes hid the exact tested limit composer:
# the reset is an absolute "Nov 11th, 2026 2:48 AM" date (Codex prints the
# date when the reset is not today), a model-written "↳ Recap:" block sits
# between banner and composer, and the status row appends the thread title and
# "Main [default]". The recap and thread title are redacted; the banner,
# indentation, blank rows, composer and footers are verbatim.
CODEX_0_167_LIMIT_WITH_RECAP = [
    "• Ran python3 - <<'PY' …",
    "    + Show details",
    " ",
    "■ You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), "
    "visit https://chatgpt.com/settings/usage to purchase more",
    "credits or try again at Nov 11th, 2026 2:48 AM.",
    " ",
    "  ↳ Recap: The goal is to finish the outstanding items, starting with the work that",
    "           blocks the next milestone. Checks identified two remaining problems and a",
    "           candidate fix is being tested.",
    "           Next: Complete the remaining fixes, then run fresh checks.",
    " ",
    " ",
    " ",
    "› Ask Codex to do anything",
    " ",
    "  GPT-6.1-Sol medium · ~/repos/project · Finish remaining repository work · Main [default]",
    "  ← for agents · ? for shortcuts",
]

#: Codex CLI 0.167.0 live screen, 2026-11-11 17:41: its rate-limit model-switch
#: dialog drawn over the usage-limit banner, cursor on the downgrade. Rows above
#: the banner are redacted; banner, dialog rows and spacing are verbatim. The
#: supervisor may only pick "2. Keep current model" here.
CODEX_0_167_KEEP_MODEL_DIALOG = [
    "• Ran git status --short",
    "  └ M docs/notes.md",
    "",
    "■ You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), "
    "visit https://chatgpt.com/settings/usage to purchase more",
    "credits or try again at 2:08 PM.",
    "",
    "",
    "  Approaching rate limits",
    "  Switch to gpt-6-luna for lower credit usage?",
    "",
    "",
    "› 1. Switch to gpt-6-luna                   Fast and affordable model for easier tasks.",
    "  2. Keep current model",
    "  3. Keep current model (never show again)  Hide future rate limit reminders about switching "
    "models",
    "",
    "  enter select · esc back",
]

#: The same tab once "Keep current model" closed the dialog: the limit banner
#: above the empty composer, which the bounded timed continuation handles.
CODEX_0_167_LIMIT_AFTER_KEEP_MODEL = [
    *CODEX_0_167_KEEP_MODEL_DIALOG[:5],
    " ",
    "› Ask Codex to do anything",
    " ",
    "  GPT-6.1-Sol medium · ~/repos/project · Finish remaining repository work · Main [default]",
    "  ← for agents · ? for shortcuts",
]

# Transcribed from Codex CLI 0.162.1's own ratatui approval snapshots. The
# command/reason is illustrative; title, selected item, choice labels, shortcut
# hints and footer are verbatim.
CODEX_APPROVAL_EXEC_0_162_1 = [
    "  Would you like to run the following command?",
    "",
    "  Reason: this is a test reason such as one that would be produced by the model",
    "",
    "  $ echo hello world",
    "",
    "",
    "› 1. Yes, proceed (y)",
    "  2. Yes, and don't ask again for commands that start with `echo hello world` (p)",
    "  3. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]

#: Read live from Codex CLI 0.173.0 on 2026-12-07: a throwaway Codex in a
#: scratch directory, started with on-request approval and a read-only sandbox,
#: asked to run one harmless command; the menu was declined with Esc. 0.173.0
#: adds an "Environment: local" row above the reason. The command and paths are
#: anonymised; title, rows, spacing, items and footer are verbatim.
CODEX_APPROVAL_EXEC_0_173_0 = [
    "• Running touch probe.txt",
    "",
    "  Would you like to run the following command?",
    "",
    "  Environment: local",
    "",
    "  Reason: Allow creating probe.txt in the workspace?",
    "",
    "  $ touch probe.txt",
    "",
    "",
    "› 1. Yes, proceed (y)",
    "  2. Yes, and don't ask again for commands that start with `touch probe.txt` (p)",
    "  3. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]

#: The file-edit menu from the same live Codex CLI 0.173.0 probe, also declined.
CODEX_APPROVAL_PATCH_0_173_0 = [
    "• Added notes.md (+1 -0)",
    "    1 +hello",
    "    + Show details",
    "",
    "  Would you like to make the following edits?",
    "",
    "  Description: Apply proposed file edits",
    "  Destination: /tmp/project/notes.md",
    "",
    "",
    "› 1. Yes, proceed (y)",
    "  2. Yes, and don't ask again for these files (a)",
    "  3. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]

CODEX_APPROVAL_PATCH_0_162_1 = [
    "  Would you like to make the following edits?",
    "",
    "  Description: The model wants to apply changes",
    "  Destination: /tmp/project/README.md",
    "",
    "",
    "› 1. Yes, proceed (y)",
    "  2. Yes, and don't ask again for these files (a)",
    "  3. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]

CODEX_APPROVAL_NETWORK_0_162_1 = [
    '  Do you want to approve network access to "example.com"?',
    "",
    "  Reason: network request blocked",
    "",
    "",
    "",
    "› 1. Yes, just this once (y)",
    "  2. Yes, and allow this host for this conversation (a)",
    "  3. Yes, and allow this host in the future (p)",
    "  4. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]

CODEX_APPROVAL_PERMISSIONS_0_162_1 = [
    "  Would you like to grant these permissions?",
    "",
    "  Reason: need workspace access",
    "",
    "  Permission rule: network; read `/tmp/readme.txt`; write `/tmp/out.txt`",
    "",
    "",
    "› 1. Yes, grant these permissions for this turn (y)",
    "  2. Yes, grant for this turn with strict auto review (r)",
    "  3. Yes, grant these permissions for this session (a)",
    "  4. No, continue without permissions (d)",
    "",
    "  Press enter to confirm or esc to cancel",
]

CODEX_APPROVAL_WRITE_STDIN_0_162_1 = [
    "  Would you like to send input to terminal 42?",
    "",
    '  Input: "confirm\\n"',
    "",
    "",
    "› 1. Yes, proceed (y)",
    "  2. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel",
]

# Codex 0.162.1's upstream 40x10 clipping snapshot. The complete title,
# denial and footer are soft-wrapped, while an exact clipped-content marker
# replaces the command preview.
CODEX_APPROVAL_EXEC_NARROW_0_162_1 = [
    "  Would you like to run the following",
    "  command?",
    "",
    "  $ echo ok",
    "› 1. Yes, proceed (y)",
    "  2. No, and tell Codex what to do",
    "     differently (esc)",
    "  Press enter to confirm or esc to",
    "  cancel",
]

CODEX_APPROVAL_EXEC_CLIPPED_PREVIEW_0_162_1 = [
    "  Would you like to run the following command?",
    "",
    "  Environment: local",
    "",
    "  Reason: A reason requiring review.",
    "  [… 34 lines] ⌃g view all",
    "› 1. Yes, proceed (y)",
    "  2. No, and tell Codex what to do differently (esc)",
    "  Press enter to confirm or esc to cancel",
]

CODEX_APPROVAL_EXEC_CROSS_THREAD_0_162_1 = [
    "  Would you like to run the following command?",
    "",
    "  Thread: Robie [explorer]",
    "",
    "  $ echo hi",
    "",
    "",
    "› 1. Yes, proceed (y)",
    "  2. No, and tell Codex what to do differently (esc)",
    "",
    "  Press enter to confirm or esc to cancel or o to open thread",
]

# At 40x8 the same upstream snapshot has clipped away half the title. Without
# an exact title the overlay deliberately remains manual.
CODEX_APPROVAL_EXEC_CLIPPED_TITLE_0_162_1 = [
    "  Would you like to run the following",
    "  [… 43 lines] ⌃g view all",
    "› 1. Yes, proceed (y)",
    "  2. No, and tell Codex what to do",
    "     differently (esc)",
    "  Press enter to confirm or esc to",
    "  cancel",
]

#: Claude Code's idle composer as read from live 2.x sessions on 2026-09-24: the
#: cursor row sits between two rules, with the status line underneath. Status
#: text is illustrative.
_RULE = "\u2500" * 60
CLAUDE_IDLE_COMPOSER = [
    "● Tests pass; the branch is pushed.",
    "✻ Worked for 33s · done 12:20 PM",
    _RULE,
    "❯ ",
    _RULE,
    "  Opus 5.5 ctx:33% 5h:58% reset:1h17m",
    "  ⏵⏵ bypass permissions on · 2 shells",
]

#: Claude's window-limit banner (CLAUDE_SESSION_LIMIT, a live capture) above
#: the idle composer chrome of CLAUDE_IDLE_COMPOSER: no menu, no armed wait.
#: The 2026-11-10 08:37 live session sat on this shape (refused as
#: `paid-action-required:claude/usage-credits-offer`) until the operator typed.
CLAUDE_LIMIT_COMPOSER = [
    "● Ran the quality gate.",
    "  ⎿  You've hit your session limit · resets 8:10pm (Europe/Berlin)",
    "     /upgrade or /usage-credits to finish what you're working on.",
    "",
    "✳ Crunched for 0s · done 7:31 PM",
    _RULE,
    "❯ ",
    _RULE,
    "  Opus 5.5 ctx:33% 5h:99% reset:38m",
    "  ⏵⏵ bypass permissions on · 2 shells",
]

#: Claude Code 2.1.341, live 2026-12-10 14:03 (Europe/Berlin): the five-hour
#: window is now called "5-hour" and the banner ends in a passive "out of usage
#: credits". Every row was "ACTIVE, nothing matched", so the timed continue
#: never came. Assistant text generalised; rules shortened; NBSPs as captured.
CLAUDE_2_1_341_FIVE_HOUR_LIMIT = [
    "● Wrote the maintenance notes.",
    "  \u23bf \u00a0You've hit your 5-hour limit · resets 2pm (Europe/Berlin) · out of usage credits",
    "  ",
    _RULE,
    "\u276f\u00a0  ",
    _RULE,
    "  Opus 5.5 ctx:28% $1.978",
    "  ⏵⏵ bypass permissions on (shift+tab to cycle)",
]

#: The same tab 35 minutes later: Claude Code 2.1.341 right-aligned a cold-cache
#: hint on the blank row under the banner (padding shortened).
CLAUDE_2_1_341_FIVE_HOUR_LIMIT_CACHE_COLD = [
    *CLAUDE_2_1_341_FIVE_HOUR_LIMIT[:2],
    " " * 120 + "~113k uncached · /clear to start fresh",
    *CLAUDE_2_1_341_FIVE_HOUR_LIMIT[3:],
]

#: Claude Code 2.1.341, live 2026-12-11 10:15 (Europe/Berlin): after an armed 8am
#: wait Claude did not continue by itself but printed its reset affordance as
#: "∷ Usage limit has reset · enter to continue" (no "press") with a reset
#: notice under the composer. The watcher read it as LIMIT_BLOCKED with no
#: action. Agent names, request id and history generalised; padding shortened.
CLAUDE_2_1_341_RESET_ENTER = [
    "● Started a polish round in a background agent.",
    "",
    "  Ran 18 shell commands ",
    "",
    '● Agent "Polish round" failed: Agent terminated early due to an API error:'
    " You've hit your 5-hour limit · resets 8am (Europe/Berlin) · out of",
    "  usage credits (error type rate_limit, HTTP 429, request id req_redacted)",
    "  \u23bf \u00a0You've hit your 5-hour limit · resets 8am (Europe/Berlin) · out of usage credits",
    "",
    "  Ran 18 shell commands ",
    "  \u23bf \u00a0You've hit your 5-hour limit · resets 8am (Europe/Berlin) · out of usage credits",
    "",
    "\u2237 Usage limit has reset · enter to continue",
    " " * 77 + "~127k uncached · /clear to start fresh ✔ Update installed · /restart to apply",
    _RULE,
    "\u276f\u00a0",
    _RULE,
    "  ⚠ Your usage limit has reset",
    "    enter to continue",
    "  Opus 5.5 ctx:32% $68.664",
    "  ⏵⏵ bypass permissions on (shift+tab to cycle)",
]

#: Claude Code 2.1.292 with subagents running: below the status lines it draws
#: a background-agent panel, the main thread first and one row per subagent.
#: Transcribed from a live Konsole tab (descriptions generalised). Each agent
#: pushes the composer one row further up from the bottom of the screen.
CLAUDE_2_1_292_AGENT_PANEL = [
    "● Started the quality gate in a subagent.",
    _RULE,
    "❯\xa0",
    _RULE,
    "  Opus 5.5 ctx:20% 5h:1% reset:4h53m $10.059",
    "  ⏵⏵ auto mode on · 1 shell · ← for agents",
    "",
    "  ● main",
    "  ◯ general-purpose  Running tests with coverage gate",
]

#: The same panel with several subagents, one of them selected with ←.
CLAUDE_2_1_292_AGENT_PANEL_MANY = [
    *CLAUDE_2_1_292_AGENT_PANEL[:-2],
    "  ◯ main",
    "  ● general-purpose  Running tests with coverage gate",
    "  ◯ Explore  Finding the composer recogniser",
    "  ◯ general-purpose  Updating the usage documentation",
    "  ◯ Plan  Designing the panel recognition",
]

#: A multi-line draft that starts with Shift+Enter: the cursor row itself is
#: empty and the text sits on the continuation row inside the frame.
CLAUDE_DRAFT_AFTER_NEWLINE = [
    "● Tests pass; the branch is pushed.",
    _RULE,
    "❯ ",
    "  also rename the helper before you",
    _RULE,
    "  Opus 5.5 ctx:33% 5h:58% reset:1h17m",
]

#: Codex's idle composer above its footer, and the same Shift+Enter draft shape.
CODEX_IDLE_WITH_FOOTER = [
    "• Ran cargo test",
    "",
    "› Ask Codex to do anything",
    "",
    "  gpt-5-codex high · ~/code/tide-mapper · 38% used",
]

CODEX_DRAFT_AFTER_NEWLINE = [
    "• Ran cargo test",
    "",
    "› ",
    "  rename the helper before you",
]

#: The same Shift+Enter draft whose continuation row happens to contain a
#: middle dot, like the footer's separators. The dot alone is not a footer.
CODEX_DRAFT_AFTER_NEWLINE_WITH_DOT = [
    "• Ran cargo test",
    "",
    "› ",
    "  keep the API · but rename the helper",
    "",
    "  gpt-5-codex high · ~/code/tide-mapper · 38% used",
]

#: Codex CLI 0.158.0 read live over D-Bus on 2026-09-28: a working turn above
#: the placeholder composer, then the status line (now "Context N% left") and
#: a key-hint row. Text above the composer is shortened; the rows are verbatim.
CODEX_0_158_WORKING = [
    "• The benchmark blocker is gone. You can hibernate from KDE now.",
    "",
    "• Working (2m 44s • esc to interrupt)",
    "  └ Tip: Use /archive to archive the current session.",
    "",
    " ",
    "› Ask Codex to do anything",
    " ",
    "  GPT-6-Sol high · Context 93% left · ~/repos/codingWithGPT · master · Context 7% used",
    "  ← for agents · ? for shortcuts",
]

#: Codex 0.158 ships a second composer placeholder next to the first one
#: (strings of the 0.158.0 binary), and its status line may end on "N% left".
#: Constructed from those strings, not read from a live screen.
CODEX_0_158_FOLLOW_UP = [
    "• Ran cargo test",
    "",
    "› Ask a follow-up question",
    "",
    "  GPT-6-Sol high · Context 93% left · ~/repos/codingWithGPT",
]
CODEX_0_158_QUEUE_HINT = [
    "• Working (12s • esc to interrupt)",
    "",
    "› Ask Codex to do anything",
    "",
    "  tab to queue message",
]

#: Codex CLI 0.160.0 read live over D-Bus on 2026-10-03. The warning badge is
#: appended far to the right of the key-hint row; requiring ``? for shortcuts``
#: at end of row made this empty composer look like a draft.
CODEX_0_160_WARNING_FOOTER = [
    "• Working (2m 11s • esc to interrupt) · 2 background terminals running · /ps to view · /stop to close",
    "  └ Tip: Use /side to start a side conversation in a temporary fork without polluting the main thread.",
    "",
    " ",
    "› Ask Codex to do anything",
    " ",
    "  GPT-5.6-Sol high · Context 64% left · ~/repos/AgentWhileTrue · GPT-5.6-Sol · AgentWhileTrue · master · Context 36% used · 5h 46% left · …",
    "  ← for agents · ? for shortcuts                                                                                  ⚠ 1 warning · f2 to view",
]

#: Codex CLI 0.160.0's shipped TUI snapshots also prove that Plan mode can be
#: the only recognizable status text below an empty composer. This is upstream
#: evidence rather than a live capture; accepting anything else still fails
#: closed.
CODEX_0_160_PLAN_FOOTER = [
    "› Ask Codex to do anything",
    "",
    "  gpt-test default                              Plan mode (shift+tab to cycle)",
]

#: Limit headlines Claude Code 2.1.283 builds at runtime ("You've hit your
#: ${limit}" plus an optional " · progress saved"), taken from the strings of
#: the 2.1.283 binary on 2026-09-29, not from a live screen.
CLAUDE_2_1_283_WINDOW_LIMITS = {
    "fable": "  ⎿  You've reached your Fable limit · resets 8:10pm (Europe/Berlin)",
    "fable-hit": "  ⎿  You've hit your Fable limit · progress saved · resets 8:10pm",
    "generic": "  ⎿  You've hit your limit · progress saved · resets 8:10pm (Europe/Berlin)",
    "usage": "  ⎿  You've hit your usage limit · resets 8:10pm (Europe/Berlin)",
}
#: The ones that no wait ends: credits, an admin's cap, a seat type.
CLAUDE_2_1_283_ADMIN_LIMITS = {
    "credit-limit": "  ⎿  You've hit your usage credit limit",
    "out-of-credits": "  ⎿  You're out of usage credits. /model to switch models.",
    "out-of-extra": "  ⎿  You're out of extra usage",
    "fable-credits": "  ⎿  Fable 5 requires usage credits.",
    "org-spend": "  ⎿  You've hit your org's monthly spend limit · ask your admin for a higher limit",
    "channel-usage": "  ⎿  You've hit your channel's monthly usage limit",
    "team-budget": "  ⎿  You've hit your team's shared budget. /model to switch models.",
    "individual": "  ⎿  You've hit your individual usage limit · ask your admin for a higher limit",
    "org-out": "  ⎿  Your org is out of usage · add funds to continue",
    "seat": "  ⎿  Your seat type doesn't include usage credits",
    "disabled": "  ⎿  Your usage allocation has been disabled by your admin",
    "zero": "  ⎿  Your group's usage limit is set to $0",
}

#: A person's unsent draft in each composer. Submitting anything here would
#: send their half-written message, so neither composer counts as empty.
CLAUDE_DRAFT = [
    "● Reading src/agent_while_true/policy.py",
    "",
    "❯ also check the lock handling and",
    "  Opus 5 ctx:28% 5h:19% reset:4h51m",
]

CODEX_DRAFT = [
    "• Ran cargo test",
    "",
    "› rename the helper before you",
]


#: Claude Code's tool-permission prompt, transcribed from a live screenshot on
#: 2026-09-28: a subagent's Bash command that cannot be allow-listed, so the
#: menu offers only Yes and No. The command is illustrative; the frame, the
#: menu and the footer are verbatim.
_PROMPT_RULE = "─" * 120
CLAUDE_APPROVAL_YES_NO = [
    "● Release files are ready. Now waiting for the frontend agent, which has items 1, 10.",
    "",
    "✻ Waiting for 1 background agent to finish",
    "",
    _PROMPT_RULE,
    " Bash command · from the general-purpose agent",
    "",
    "   │ cd /home/user/project; PYTHONPATH=src uv run --no-sync pytest -m e2e 2>&1 |",
    "   │ head -30",
    "   Run shell command",
    "",
    " This command requires approval",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend",
]

# Synthetic transport-boundary construction, NOT a new live capture. The
# captured ordinary Yes/No frame has 30 invented preview rows inserted after
# its top rule: the rule remains within the existing grammar's 40-row distance
# above the question, but the complete frame exceeds a 40-row transport tail.
CLAUDE_APPROVAL_CAPTURE_BOUNDARY = [
    *CLAUDE_APPROVAL_YES_NO[:5],
    *[f"   │ synthetic preview row {index}" for index in range(30)],
    *CLAUDE_APPROVAL_YES_NO[5:],
]

#: The same prompt read live from Claude Code 2.1.283 over D-Bus on
#: 2026-09-28. Konsole's getAllDisplayedTextList returned all 88 rows of the
#: window: this content on the top rows, then 53 blank rows of padding below
#: the footer. The command is shortened; the rows and glyphs are verbatim.
CLAUDE_APPROVAL_LIVE_2_1_283 = [
    "● Checking that GitHub access now works from the sandbox:",
    "",
    "● Look for settings that could block GitHub",
    "  ⎿  $ for f in ~/.claude-dmo/settings.json .claude/settings.json; do",
    '     echo "== $f"; cat "$f" 2>&1 | head -60; done',
    "",
    "\u2500" * 100,
    " Bash command",
    "",
    "   │ for f in ~/.claude-dmo/settings.json .claude/settings.json; do",
    '   │ echo "== $f"; cat "$f" 2>&1 | head -60; done',
    "   Look for settings that could block GitHub",
    "",
    " Contains simple_expansion",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend",
]
KONSOLE_PADDING_ROWS = 53

#: A subagent's permission box read live from Claude Code 2.1.285 over D-Bus on
#: 2026-09-30, after auto-yes had already sent its Enter: the box stayed, with
#: the very same fingerprint, and the once-per-appearance guard then left it
#: waiting for good. The window was 281 columns wide; the paths are anonymised,
#: every other row and glyph is verbatim.
CLAUDE_APPROVAL_STAYED_2_1_285 = [
    "✻ Waiting for 7 background agents to finish",
    "",
    "─" * 281,
    " Bash command · from the general-purpose agent",
    "",
    "   │ cd /home/user/project/tests; bash -c 'ls integration/ocr; grep -nE \"^def test|skipif"
    '|fixtures|playtest" integration/ocr/*.py | head -40; sed -n 1,40p e2e/test_e2e_playtest.py'
    ' | head -60; grep -rn "rotat" --include=*.py integration | head -5; grep -rnE "def',
    '   │ test.*(windows|case_insens|reserved)" --include=*.py unit/filesystem invariants'
    ' component | head; grep -rn "OCR_DISAGREEMENT" gui/test_gui_review_workflow.py | head -3\'',
    "   Run shell command",
    "",
    " │ bash names a path that is computed at run time, which cannot be checked against the"
    " read block (permissions.blockReadsOutsideWorkingDirectories)",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend",
]

#: A permission box read live from Claude Code 2.1.292 over D-Bus on
#: 2026-10-07 while background agents ran: the footer gains Claude's hint for
#: stopping them. The command, its description and the preview are replaced;
#: the row structure, rules and glyphs are verbatim.
CLAUDE_APPROVAL_BACKGROUND_AGENTS_2_1_292 = [
    "✻ Waiting for 2 background agents to finish",
    "",
    "─" * 110,
    " Bash command · from the general-purpose agent",
    "   Run shell command",
    "╌" * 110,
    "   │ cd /home/user/project",
    "   │ ./run-tests.sh",
    "╌" * 110,
    "   │ runs the project's test suite",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop background agents",
]

#: A Bash permission prompt read live from Claude Code 2.1.296 on 2026-10-11.
#: The command preview fills the Konsole window, so the box's solid top rule
#: has scrolled away. Claude leaves the dashed separator and three explanation
#: rows before its ordinary two-choice menu. The command itself is replaced;
#: the permission explanation, menu, spacing and footer are verbatim.
CLAUDE_APPROVAL_RULE_OVERRIDE_2_1_296 = [
    *[f"   │ command preview row {number}" for number in range(30)],
    "╌" * 139,
    " Contains brace with quote character (expansion obfuscation)",
    " Ask rule Bash(glab api X-X*) overrides auto mode for this command.",
    " /permissions to let auto mode decide",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend",
]

# Reconstructed from a missed Claude Code 2.1.300 company-profile prompt in
# the retained MPT session plus the exact strings in that installed binary.
# The long command is privacy-redacted; the new two-row classifier explanation
# and the surrounding 2.1.300 frame are preserved.
CLAUDE_APPROVAL_CLASSIFIER_2_1_300 = [
    *[f"   │ command preview row {number}" for number in range(30)],
    "╌" * 139,
    " Auto mode classifier requires confirmation for this command.",
    " Contains brace with quote character (expansion obfuscation)",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend",
]

#: A subagent's Bash permission box from Claude Code 2.1.329 in the MPT company
#: profile, transcribed from the maintainer's screenshot on 2026-11-20. The
#: command preview is about seventy rows tall, so the box's solid top rule sits
#: far above the 40-row box bound, and the two explanation rows carry the box's
#: left border. The proprietary command is replaced by placeholder rows; the
#: header, separators, bordered explanation, menu and footer are verbatim.
CLAUDE_APPROVAL_TALL_BOX_2_1_329 = [
    "─" * 139,
    " Bash command · from the general-purpose agent",
    " Run shell command",
    "╌" * 139,
    *[f" │ command preview row {number}" for number in range(68)],
    "╌" * 139,
    " │ file names a path that is computed at run time, which cannot be checked against"
    " the read block",
    " │ (permissions.blockReadsOutsideWorkingDirectories)",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop background agents",
]

#: The same Claude Code 2.1.329 box after the preview has scrolled its solid top
#: rule away: only the dashed separator and the bordered explanation remain.
CLAUDE_APPROVAL_TALL_BOX_NO_RULE_2_1_329 = CLAUDE_APPROVAL_TALL_BOX_2_1_329[8:]

#: A subagent's heredoc permission box read live from Claude Code 2.1.332 in
#: the MPT company profile on 2026-11-28. The box is taller than the window, so
#: Claude writes its warning-coloured scroll hint into the box's lowest free
#: row, the blank row between the last item and the footer. The command is
#: replaced by placeholder rows; the separator, bordered explanation, menu,
#: hint, trailing blanks and footer are verbatim.
CLAUDE_APPROVAL_SCROLL_HINT_2_1_332 = [
    *[f" │ command preview row {number}" for number in range(36)],
    "╌" * 139,
    " │ grep names a path that is computed at run time, which cannot be checked against the"
    " read block",
    " │ (permissions.blockReadsOutsideWorkingDirectories)",
    "  ",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    " ↑ 39 more lines ",
    " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop background agents" + " " * 39,
]

#: A subagent's tall heredoc box read live from Claude Code 2.1.332 in the MPT
#: company profile on 2026-11-28: no allow rule matched, so the explanation
#: below the dashed separator is Claude's plain no-rule-match reason. The
#: command is replaced by placeholder rows; the separator, explanation, menu
#: and spacing are verbatim, the footer as on every other 2.1.332 box.
CLAUDE_APPROVAL_NO_RULE_MATCH_2_1_332 = [
    *[f" │ command preview row {number}" for number in range(38)],
    "╌" * 139,
    " This command requires approval",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "  ",
    " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop background agents",
]

#: The same component's other placement, from Claude Code 2.1.332's renderer:
#: with no free row inside the box it pads one row below it and draws the hint
#: there, under the footer. Constructed from the capture above and the binary.
CLAUDE_APPROVAL_SCROLL_HINT_BELOW_FOOTER_2_1_332 = [
    *CLAUDE_APPROVAL_SCROLL_HINT_2_1_332[:-2],
    "",
    CLAUDE_APPROVAL_SCROLL_HINT_2_1_332[-1],
    " ↑ 1 more line ",
]

#: A subagent's Bash permission box read live from Claude Code 2.1.336 in the
#: MPT company profile on 2026-12-04, the second of six queued requests. The
#: footer gains Claude's new hint for reporting an unwanted prompt after the
#: stop-agents hint. The command and its description are replaced; the queue
#: header, separators, bordered explanation, menu and footer are verbatim.
CLAUDE_APPROVAL_REPORT_HINT_2_1_336 = [
    "✻ Waiting for 7 background agents to finish",
    "",
    "─" * 156,
    " Bash command · from the general-purpose agent" + " " * 101 + "2 of 6",
    " Read project sources",
    "╌" * 156,
    " │ cd /home/user/project/src && sed -n 240,275p app/session.cpp; echo ===; grep -n",
    ' │ "Window::~Window" -A40 gui/window.cpp | head -60',
    "╌" * 156,
    " │ sed names a path that is computed at run time, which cannot be checked against the"
    " read block (permissions.blockReadsOutsideWorkingDirectories)",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend · ctrl+x ctrl+k twice to stop background agents"
    " · ctrl+x r to report unwanted prompt",
]

#: A queued Bash permission box read live from Claude Code 2.1.337 in the
#: company profile on 2026-12-06 ("13 of 18"). Its explanation is Claude's
#: fixed read-block template with its /add-dir advice, wrapped over two
#: bordered rows. The live box still showed its solid top rule; this fixture
#: drops it, as a taller command preview would, so the explanation must carry
#: the frame. The command is replaced; separators, explanation, menu and
#: footer are verbatim.
CLAUDE_APPROVAL_ADD_DIR_2_1_337 = [
    *[f" │ command preview row {number}" for number in range(36)],
    "╌" * 122,
    " │ Reads outside the working directories are blocked"
    " (permissions.blockReadsOutsideWorkingDirectories). Add the directory",
    " │ with /add-dir, or remove that setting.",
    "",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    "",
    " Esc to cancel · Tab to amend · ctrl+x r to report unwanted prompt",
]

#: Claude Code 2.1.339, live 2026-12-08 (company profile, 146 columns): a
#: background agent's queued permission box. The report hint and the queue
#: position moved into the header row, and the footer now ends with
#: "Esc to cancel". Command text replaced with placeholders.
CLAUDE_APPROVAL_SUBAGENT_QUEUE_2_1_339 = [
    "",
    "\u2500" * 146,
    " Bash command \u00b7 from the code-review agent"
    + " " * 60
    + "ctrl+x r to report unwanted prompt \u00b7 1 of 9",
    " Run shell command",
    "",
    "\u254c" * 146,
    " \u2502 cd '/home/user/project' && grep -rlE \"placeholder\" --include=CMakeLists.txt",
    " \u2502 --include=Makefile . | head",
    "\u254c" * 146,
    "  ",
    " \u2502 grep names a path that is computed at run time, which cannot be checked against"
    " the read block",
    " \u2502 (permissions.blockReadsOutsideWorkingDirectories)",
    "  ",
    " Do you want to proceed?",
    " \u276f 1. Yes",
    "   2. No",
    "  ",
    " Tab to amend \u00b7 ctrl+x ctrl+k twice to stop background agents \u00b7 Esc to cancel"
    + " " * 44,
]

#: Claude Code 2.1.339, live 2026-12-08 17:33 (company profile, 141 columns):
#: the main agent's own permission box. With no "from the ... agent" header row
#: and no background-agent hint, Claude keeps the report hint in the footer,
#: between "Tab to amend" and "Esc to cancel". Command text replaced with
#: placeholders.
CLAUDE_APPROVAL_REPORT_IN_FOOTER_2_1_339 = [
    " ",
    "\u2500" * 141,
    " Bash command",
    " Run shell command",
    " ",
    "\u254c" * 141,
    " \u2502 cd '/tmp/scratch'/mr14 && ls; git log --oneline up/main..HEAD; grep -n"
    ' "placeholder" -A4',
    " \u2502 .gitlab/ci.yml | head",
    "\u254c" * 141,
    "   ",
    " \u2502 ls names a path that is computed at run time, which cannot be checked against"
    " the read block",
    " \u2502 (permissions.blockReadsOutsideWorkingDirectories)",
    " " * 110,
    " Do you want to proceed?",
    " \u276f 1. Yes",
    "   2. No",
    "  ",
    " Tab to amend \u00b7 ctrl+x r to report unwanted prompt \u00b7 Esc to cancel",
]

#: Claude Code 2.1.296 can offer two persistent choices between one-time Yes
#: and No. Enter on item 1 remains the only permitted answer.
CLAUDE_APPROVAL_FOUR_OPTIONS_2_1_296 = [
    *CLAUDE_APPROVAL_YES_NO[:13],
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. Yes, and don't ask again for similar commands in this project",
    "   3. Yes, and switch to auto mode",
    "   4. No",
    "",
    " Esc to cancel · Tab to amend",
]

#: The same background-agent prompt after the first stop chord. Claude changes
#: only "twice" to "again" while the permission box remains unchanged.
CLAUDE_APPROVAL_BACKGROUND_AGENTS_AGAIN_2_1_296 = [
    *CLAUDE_APPROVAL_BACKGROUND_AGENTS_2_1_292[:-1],
    " Esc to cancel · Tab to amend · ctrl+x ctrl+k again to stop background agents",
]

#: File-edit prompts read live from Claude Code 2.1.283 on 2026-09-28. The
#: question names the file, a dashed rule separates it from the preview, and
#: item 2 is a session-scoped "Yes, and ...". File contents are shortened.
_DASHED = "\u254c" * 100
CLAUDE_APPROVAL_OVERWRITE_LIVE = [
    "● Write(.claude/settings.local.json)",
    "",
    "\u2500" * 100,
    " Overwrite file",
    " .claude/settings.local.json",
    _DASHED,
    "   1  {",
    '   2 +  "env": {',
    '   3 +    "GIT_CONFIG_COUNT": "2",',
    "   4 +  },",
    '   5    "sandbox": {',
    _DASHED,
    " Do you want to overwrite settings.local.json?",
    " ❯ 1. Yes" + " " * 100,
    "   2. Yes, and allow Claude to edit files in this project's .claude folder for this session",
    "   3. No",
    "",
    " Esc to cancel · Tab to amend",
]
#: A new file whose preview fills the window: the box's solid top rule has
#: scrolled away and only the dashed rule above the question is on screen.
CLAUDE_APPROVAL_CREATE_LIVE = [
    *[f"  {number}     print(f'line {number}')" for number in range(141, 172)],
    '  172 if __name__ == "__main__":',
    "  173     sys.exit(main())",
    _DASHED,
    " Do you want to create allow_github_in_claude_sandbox.py?",
    " ❯ 1. Yes" + " " * 100,
    "   2. Yes, and switch to accept edits (auto-approve file edits and common file commands)"
    " for this session (shi",
    "   3. No",
    "",
    " Esc to cancel · Tab to amend",
]

#: The common three-option form. Enter on the cursor selects item 1, the
#: one-time "Yes"; item 2, which would write an allow rule, is never reached.
CLAUDE_APPROVAL_DONT_ASK_AGAIN = [
    *CLAUDE_APPROVAL_YES_NO[:13],
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. Yes, and don't ask again for uv run commands in /home/user/project",
    "   3. No, and tell Claude what to do differently (esc)",
    "",
    " Esc to cancel · Tab to amend",
]

#: The exact menu with the operator's cursor moved onto No.
CLAUDE_APPROVAL_CURSOR_ON_NO = [
    *CLAUDE_APPROVAL_YES_NO[:14],
    "   1. Yes",
    " ❯ 2. No",
    "",
    " Esc to cancel · Tab to amend",
]

#: The three-option menu with the operator's cursor on item 2 or item 3.
CLAUDE_APPROVAL_CURSOR_ON_TWO = [
    *CLAUDE_APPROVAL_YES_NO[:14],
    "   1. Yes",
    " ❯ 2. Yes, and don't ask again for uv run commands in /home/user/project",
    "   3. No, and tell Claude what to do differently (esc)",
    "",
    " Esc to cancel · Tab to amend",
]

CLAUDE_APPROVAL_CURSOR_ON_THREE = [
    *CLAUDE_APPROVAL_YES_NO[:14],
    "   1. Yes",
    "   2. Yes, and don't ask again for uv run commands in /home/user/project",
    " ❯ 3. No, and tell Claude what to do differently (esc)",
    "",
    " Esc to cancel · Tab to amend",
]

#: The same words quoted inside an assistant turn are not the prompt.
CLAUDE_APPROVAL_QUOTED = [
    "● Claude Code asks 'Do you want to proceed?' and lists ❯ 1. Yes and 2. No;",
    "  Esc to cancel dismisses it.",
    _RULE,
    "❯ ",
    _RULE,
]


#: Claude's live automatic-wait footer, observed on 2026-10-17. Private task,
#: draft and background-agent names are replaced; provider UI is verbatim.
CLAUDE_AUTO_WAIT_AGENT_PANEL_2026_10_17 = [
    "● Previous task output omitted.",
    "",
    _RULE,
    "❯ operator draft omitted",
    _RULE,
    "⚠ Usage limit reached · limit resets 2:10am",
    "Continuing automatically at 2:10am · esc to cancel · /usage-credits to continue now",
    "",
    "● main",
    "◯ background-worker · 1h 52m 33s",
]


CODEX_MODEL_CAPACITY = [
    # Exact banner from the maintainer's screenshot; literal also verified in
    # Codex CLI 0.163.0. Footer shape re-read live; repo/branch are synthetic.
    "■ Selected model is at capacity. Please try a different model.",
    "",
    "› Ask Codex to do anything",
    "",
    "  GPT-6.1-Sol medium · Context 30% left · ~/repos/example · GPT-6.1-Sol · example · master · Context 70% used · 5h 70% left …",
]


#: A limit banner that has scrolled far up the screen. It must not be able to
#: trigger anything (vision DANGER 3).
def scrolled_away(block: list[str], *, filler_lines: int = 60) -> list[str]:
    return [*block, *[f"  ... build output line {n}" for n in range(filler_lines)], "❯ "]
