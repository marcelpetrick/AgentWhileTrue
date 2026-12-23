<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Open issues and acceptance work

## Operator triage

**Waiting now?** Use `d` and `logs -n 20` for a readable reason. Report a blocker
with AWT/provider versions and a complete, privacy-redacted prompt;
`logs --raw` supplies lifecycle identifiers without copying terminal contents.
Do not buy capacity, switch models or weaken a gate to clear a warning.

F8, F9, F10 and F11 await real evidence. Acceptance and
incident sections are completed evidence, not instructions to run old releases.
Unsupported questions remain manual.

This is the single authoritative list of unresolved Agent While True work. It
consolidates the former root-level debugging and task documents. Completed
implementation plans remain under `docs/history/` as evidence, not as active
backlogs.

### F10 and F11 — Collect evidence on the next refusal

Both fail closed today: the box is left to the operator. Neither may be
accepted before a real occurrence has been observed and transcribed. Tasks:

- [ ] **F10 evidence.** On the next `layout=footer` refusal, read its
  `footer=` field (logged since 0.83.23; the running service must be 0.83.23
  or newer). It names each footer piece without screen text.
- [ ] **F10 fix.** If `footer=` shows the suspected stop-agents rewording
  (`KEY+KEY+repeat+to+stop+background+agents`), confirm the exact row once
  from a live screen, add it as a privacy-redacted fixture, show the failing
  test, then accept `repeat` beside `twice`/`again` in
  `_FOOTER_STOP_AGENTS`. Any other unknown piece gets the same treatment and
  nothing broader.
- [ ] **F11 evidence.** On the next `layout=box-top` refusal, capture the
  box (it clears within a second, so only a running capture catches it) and
  decide from the real screen whether the 40-row bound or the dashed-separator
  rule is the gap.

Not evidence: the one `footer` refusal logged by 0.83.27 (2026-12-22 10:35:00,
`footer=?+?+to+?,?,esc+to+interrupt`) named the working status row, not a
permission hint. It was a half-drawn frame: the next scan half a second later
read the exact menu and answered it. The suspected rewording is still unseen.

**When it happens next**, collect, without persisting raw screens:

1. The log line: `grep -a "unsupported-permission-layout"
   ~/.local/state/agent-while-true/agent-while-true.log | tail`, keeping its
   time, session, process, `layout=`, `shape=` and `footer=` fields.
2. The provider version: `readlink /proc/<pid>/exe` for the logged process.
3. What the agent was doing: the tool calls at that time in the session's
   `~/.claude*/projects/<repo>/*.jsonl` transcript, especially running
   background tasks or agents (metadata only, no command text).
4. If the box is still on screen: read it through the Konsole adapter
   (`KonsoleAdapter().read_visible_text(ref, 80)`) in memory, and transcribe
   only the question, menu and footer rows, with paths and commands redacted,
   into a fixture in `tests/screens.py`.
5. A live capture for rare boxes: a bounded read-only loop over the Claude
   tabs (foreground `/proc/<pid>/exe` under `claude/versions/`) that prints the
   menu and footer rows only when `recognise(...).state` is
   `APPROVAL_PENDING` and `approval_layout(...)` is not `exact`. It never
   sends input and never writes a screen to disk.

### F9 — Capture remaining MPT permission-layout gaps

On 2026-10-26 the input-owning v0.71.2 dashboard recorded seven unsupported
Claude-dmo permission appearances while full-auto and auto-yes were enabled.
Provider metadata correlates them with ordinary Bash one-time requests: four
safety checks, two explicit Ask rules and one outside-read check. The longest
observed interval before clearing was 10m32s. Logs do not preserve the rendered
menu or identify who answered it.

The bounded transport fix in v0.71.3 recovers an already-tested frame clipped
by the default 40-row read, without expanding permission grammar. Its boundary
fixture is a synthetic construction based on an existing real capture, **not**
a reproduction of all seven historical appearances. Read-only follow-up observed
180 screens and three ordinary exact menus; it did not catch a missed layout.
Capture the next actual unsupported menu before adding any new explanation or
footer rule. The 2026-11-20 capture (a ~75-row subagent box with a bordered
read-block explanation) was such a capture; its fixture added border stripping
and Claude's explanation template families. The 2026-11-28 capture added the
unanalyzable-command clause and the bare scroll hint of a box taller than the
window. Unknown choices, paid/model choices and company denials remain
non-automatable; do not change provider policy to conceal this evidence gap.

## Completed acceptance

### Overnight agent-panel waiting regression — 2026-10-17

At 01:14:37 local time the live Claude process selected its exact automatic-wait
item. At 01:14:42 the watcher incorrectly recorded `result=resumed`, despite
fresh exhausted session quota and a visible timed automatic-wait footer. The
trailing `main` panel was being interpreted as a new assistant turn and hid
that footer. Read-only inspection of the running binary identified Claude
2.1.302; private task, draft and agent names are absent from the regression
fixture.

The fix accepts an exact-panel-trimmed candidate only for a recognized
self-healing wait with no action; it cannot expose a historical actionable
menu or reset prompt. It preserves automatic-wait and paid-credit vetoes,
verifies `armed-provider-wait`, and leaves
the provider's waiting and operator draft alone. Recognition, action lifecycle,
simulation and offline PTY regressions cover this screen. Global provider
version verification remains conservative: this evidence verifies a waiting
layout, not every newer permission menu.

### O1 — Validate one natural provider reset end to end

Status: **accepted for Codex on 2026-09-18 and Claude on 2026-10-15** with
natural resets. Claude evidence was audited from retained structured events
on 2026-10-16, bound to the same session and process `3084890:27701407`:

| Local log time, 2026-10-15 | Claude evidence |
| --- | --- |
| 16:26:23.880 | `ACTIVE -> LIMIT_BLOCKED`; screen fingerprint `c3668e7cbb5a` |
| 16:26:24.027–16:26:29.198 | Automatic-wait selection sent and verified as `armed-provider-wait` |
| 21:09:27.747 | `LIMIT_BLOCKED -> READY_TO_RESUME`; fingerprint `bdc36b6c2541` |
| 21:09:27.803 | `resume_sent action=ENTER authorization=PROVIDER_CONFIRMED` |
| 21:09:28.784 | `ACTIVE`; fingerprint `51069fd19c74` |
| 21:09:32.873 | `resume_verified result=resumed` |

The reset-to-Enter-to-active sequence supplies the Claude acceptance evidence.
An automatic-wait selection alone does not prove a natural resumed turn.

Evidence, build 0.45.9 (commits `ac34510`, `1b51d0c`, `7846733` on top of the
v0.45.6 release), full-auto user service with the Codex opt-in, six sessions
supervised, no fabricated state, no manual input to the chosen session. The
full write-up is [history/0.45.9_resume_trigger_report.md](history/0.45.9_resume_trigger_report.md):

| Time (CEST) | Event |
| --- | --- |
| 14:56:30 | `codex-dmo` (Codex CLI 0.154.0) `LIMIT_BLOCKED`, "try again at 3:23 PM" anchored to `2026-09-18T13:23:00Z` |
| 15:01:36 | retry episode created after the 0.45.8 deploy; attempt 1/11 due `13:23:01Z`; pre-reset refusal `other-limit-still-exhausted:session` from fresh rollout quota |
| 15:23:01.175 | `resume_sent` attempt 1/11, `TEXT_THEN_ENTER`, `TIME_ONLY`; `PLANNED` persisted before the send |
| 15:23:02–15:23:09 | attempts 1–3 `resume_not_verified` → `FAILED still-blocked` (Codex accepted the text, hit the limit again); attempts 2 and 3 re-planned only after the previous one settled |
| 15:23:16.528 | `resume_sent` attempt 4/11 |
| 15:23:17.600 | `resume_verified result=resumed`; episode `completed`, `attempts=4`, no pending key |

`agent-while-true logs` for the window contains provider, session, process,
episode and attempt identifiers, screen fingerprints, pattern IDs and reasons
only — no terminal text, prompt content, credentials, e-mail addresses or
environment values.

Two defects were found by the same run *before* the event and fixed
fixture-first: the 0.45.6 recognizer did not accept the Codex 0.154.0 composer
under its animated particle chrome (no episode would have been created and the
session would have waited past its reset), and an unrelated Claude Code
session quoting the reset affordance was read as `READY_TO_RESUME` (F0). The
accepted build therefore differs from the v0.45.6 release, and was published as
`agentwhiletrue-v0.45.9`.

The later composer safety review now refuses input while those particles are
visible in the current prompt area: they can obscure text or be a draft.
Recognition of a limit remains separate from permission to type.

The original acceptance criteria remain the standard for future provider changes.

The released build must supervise an intended Codex or Claude session through a
real quota exhaustion and reset, without fabricated quota data, process
replacement, unsafe input, or a paid/quality-changing choice. Acceptance needs
all of the following:

- run v0.45.6 or later in full-auto mode with only intended sessions selected;
- observe a supported, exact blocking prompt and a naturally eligible reset;
- confirm the policy-approved continuation is sent, and for the bounded Codex
  schedule that every further attempt is planned only after the previous one
  settled as an honest `FAILED`;
- confirm the lifecycle ends `PLANNED -> SENT -> VERIFIED`, or records an honest
  `FAILED` result without an unsafe duplicate;
- inspect the latest structured events with `agent-while-true logs --raw -n 50` and
  verify they contain identifiers and pattern IDs, never terminal text, prompt
  content, credentials, tokens, email addresses, or environment values.

Correct refusal for stale, unknown, malformed, conflicting, or unsupported
evidence does not satisfy this acceptance item. It remains the correct runtime
behavior and must not be weakened merely to close the test.

## Impact-ordered execution plan

1. **Done — the accepted build is published.** Tagged and released as
   `agentwhiletrue-v0.45.9`; later releases follow the same verified path.
2. **Done — Claude natural continuation witnessed.** The 2026-10-15
   provider-confirmed Enter and verified active transition close the second
   provider's acceptance path; continue read-only observation after updates.
3. **Ongoing — work the fix backlog below in impact order.** F0 (a quoted
   reset affordance authorising an Enter) is closed: the pattern is anchored
   since 0.45.9 and the gate requires a preceding limit since 0.50.1. F1, F3,
   F4, F5, F6 and F7 are fixed in 0.50.2-0.50.7. F2 was not a defect: on
   2026-09-22 `getAllDisplayedTextList` returned 76-80 lines - the displayed
   screen - in each of ten live Konsole sessions with a 1000-line history, and
   `getDisplayedTextList` offsets count from the top of that same buffer, so
   there is no scrollback transfer to bound. F8 waits for a real fixture.

## Fix backlog (evidence from the 2026-09-18 review and v0.45.6 live run)

Ordered by impact. Each is a separate `fix` commit with its own regression test;
none weakens a safety gate.

| ID | Sev | Where | Defect | Evidence |
| --- | --- | --- | --- | --- |
| F10 | LOW | `providers/claude.py` `_approval_frame` | A Claude Code 2.1.332 permission box refused at the `footer` stage, five times on 2026-11-28 in the hr-doccontrol company tab while the REPL tool ran (the operator answered them). Its binary can prefix the footer line with a warning-coloured notice, and "Run a dynamic workflow?" uses a framed terse footer; neither was observed, so nothing is accepted yet. Fails closed. | Service log `layout=footer`, REPL tool calls in the transcript at the same times; no screen captured. Since 0.80.0 each refusal also logs its text-free `shape=`, enough to transcribe the next one. 2026-12-16 to 2026-12-21: 21 more `footer` refusals (Claude Code 2.1.349-2.1.353), every one the tested menu above an unknown footer row, mostly while background tasks ran. Every binary since 2.1.349 holds only "repeat to stop background agents" (no longer "twice"/"again"), the likely new piece; it is not accepted unobserved. Since 0.83.23 a `footer` refusal also logs the row's hint words (`footer=`), enough to confirm or reject that rewording. |
| F11 | LOW | `providers/claude.py` `APPROVAL_BOX_ROWS` | A tall heredoc box refused at `box-top` on 2026-11-28 and once more on 2026-12-04 (Claude Code 2.1.336), each time clearing within a second (top rule beyond the 40-row bound, no dashed separator). Raising the bound would trust a distant rule, so wait for a capture. Fails closed. | Service log `layout=box-top`; no screen captured. Since 0.80.0 each refusal also logs its text-free `shape=`, enough to transcribe the next one. |
| F8 | LOW | `providers/timeparse.py:77` | `_WEEKDAY_RE` matches the words "sat" and "sun"; fails safe (waits longer). Needs a real fixture before the recognizer changes. | Code reading; no live occurrence. |

## Possible future work

Not scheduled; recorded so the question has one answer.

| ID | Idea | Why it is open |
| --- | --- | --- |
| — | None recorded. The former I1 (an attach-only dashboard) shipped in v0.76.0: an interactive `run` attaches to the service's view socket; `--standalone` starts a full second watcher ([USAGE.md §9](USAGE.md#opening-the-dashboard-while-the-service-runs)). | — |

## Known conservative boundaries

These are deliberate limits, not pending implementation bugs:

- A clock-only prompt first observed after its apparent reset cannot be dated
  retroactively unless persisted first-sighting or corroborating absolute quota
  evidence exists. The supervisor refuses instead of guessing a date. Claude's
  five-hour banner is the exception: its window bounds the date
  ([USAGE.md, timed retries](USAGE.md#timed-retries)).
- Claude's "usage limit has reset · (press) enter to continue" authorises input
  only on a process this supervisor instance saw held at a limit, or with
  Claude's own limit banner in the same turn, and never while the framed input
  box shows a draft. The sighting is not persisted,
  so after a restart an affordance whose banner has scrolled out of its turn
  is left to a human rather than trusting a screen the supervisor cannot tie
  to a limit.
- A persisted `PLANNED` action left across an ambiguous crash window is not
  automatically repeated. It needs human inspection because the terminal API
  cannot prove whether input reached the process.
- KDE Konsole exposes no atomic compare-screen-and-send operation. Agent While
  True minimizes the remaining race by making the last external check a fresh
  process-identity read and performing no persistence between it and `sendText`.
- Auto-yes answers only tested permission-menu shapes: Claude's bounded
  `Do you want to ...?` grammar and Codex 0.173.0's complete supported tool
  overlays, always with the cursor on the one-turn first item. A moved cursor,
  unknown/reworded choice, MCP elicitation, user verification or arbitrary
  question stays with the operator until exact evidence is transcribed into a fixture.
- Unsupported terminals, SSH, containers, tmux/screen, unknown prompt shapes,
  purchases, paid credits, upgrades, reset credits, and model downgrades remain
  intentionally outside automation.

## Resolved debugging issues

Codex recovery, 2026-10-16: retained logs show four trials at 12:45, a
one-frame active verification, then the identical banner parsed as tomorrow's
12:45 after the episode anchor was cleared. The same installation displayed
both profiles' quota as unknown because it missed worker-spawned rollout
writers. Regression coverage now binds retry recovery to sustained activity
and preserves the original reset/budget on recurrence; bounded all-thread
discovery restores the missing provider evidence.

Auto-yes, 2026-09-28: the first live run never fired because Konsole returns
every row of the window and a short Claude Code 2.1.283 screen left 53 blank
rows below the prompt, so the 40-row tail held padding only. Fixed in 0.56.1
with a fixture transcribed from that screen; the next run answered two real
prompts (`approval_sent`, then `ACTIVE`).

The former D1–D8 incident report is summarized here so old failures are not
mistaken for current work:

| ID | Resolution in v0.42.x |
| --- | --- |
| D1 | Clock-only resets are anchored to first sighting or corroborated absolute evidence. |
| D2 | The freshest valid windowed quota event is selected across same-profile open Codex rollouts. |
| D3 | Explicitly opted-in Codex sessions may use bounded timed trials after an anchored reset; quota remains unknown/stale when it is unknown/stale. |
| D4 | A printed future reset gates Codex input even when an older quota sample says available. |
| D5 | Waiting sessions continue to be observed so manual recovery becomes visible. |
| D6 | A process-bound eleven-attempt episode budget persists across screen changes and restarts. |
| D7 | Retry lifecycle logs identify provider, session, process, episode, and attempt. |
| D8 | Claude recognition is scoped to the active prompt region and ignores logged paid-pattern identifiers while retaining real paid-choice vetoes. |

Regression coverage includes changed fingerprints, restart recovery, the full
retry budget, final revalidation cancellation, stale/fresh quota conflicts,
Claude process-bound quota files, timed automatic-wait verification, current
paid/quality vetoes, and log-text false positives. Release evidence is recorded
by the v0.45.6 tag workflow; the natural reset remains a separate acceptance
event and cannot be replaced by deterministic tests.

## Maintenance triggers

New issues belong in this file only when evidence makes them actionable:

- changed provider prompt or quota schema: capture a redacted real fixture and
  add the failing regression before changing recognition;
- changed Konsole D-Bus behavior: reproduce with `doctor` and the opt-in live
  adapter test without sending a real continuation;
- failed or duplicate live action: preserve privacy-safe lifecycle identifiers,
  add a deterministic regression, and fix the smallest responsible layer;
- coverage regression: restore the enforced 100% combined floor with meaningful
  failure-path tests, prioritizing process classification and Konsole errors;
- dependency advisory: update the exact development/build pin and run the full
  source, wheel, audit, and SBOM gates.

Remove an item from the open section only when its stated evidence exists. Keep
the resolution in the changelog or history rather than allowing this file to
grow into another archive.
