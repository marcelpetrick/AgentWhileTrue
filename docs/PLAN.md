<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Agent While True implementation plan

This plan tracks the current implementation and the work that remains. Product
intent and safety requirements live in [vision.md](vision.md); implemented
structure and data flows live in [ARCHITECTURE.md](ARCHITECTURE.md); acceptance
evidence and remaining evidence-dependent work are in [OPEN_ISSUES.md](OPEN_ISSUES.md).

## Current status

### Work plan — 2026-12-22

- [x] A Codex 0.179.0 tab stayed idle from its 02:39 reset until 07:07 although
  its continuation was armed: about two seconds after the reset the refusal
  became `unsupported-codex-limit-prompt`. Codex hides its usage notice while
  a limit is reached and paints it into the gap row above the composer once
  the limit clears and another window is at least 75 % used, so the row
  separated the banner from the composer exactly when the retry fell due. The
  exact notice now reads as the blank row it replaces (fixture
  `CODEX_0_179_LIMIT_USAGE_NOTICE`, simulation `codex-usage-notice`,
  0.83.28). The wording comes from the rust-v0.179.0 source and snapshots;
  confirm it from a live screen at the next opportunity.
- [x] Routine maintenance: every Python pin and GitHub Action is already the
  latest stable release, no Dependabot alert is open, line and branch
  coverage are 100 %. The container base image was left unchecked and local
  mutation testing was left out, both at the maintainer's request.
- [x] The one F10 `footer` refusal since 0.83.23 was a half-drawn frame, not
  the suspected rewording; F10 stays open.

### Work plan — 2026-12-21

- [x] A Codex 0.179.0 tab sat at its usage limit with no continuation armed:
  a new "N background terminals running" row above the composer, blank
  padding around the composer and a status line wrapped before a separator
  pushed the banner out of the eight-row live window, so the screen read as
  active. The exact row is now dropped, the live window is twelve rows and
  the wrapped status line may end in `Main [default]` (fixture
  `CODEX_0_179_LIMIT_BACKGROUND_TERMINALS`, 0.83.26). Codex approval menus
  stay verified against 0.173.0 until a 0.179.0 box is seen live.
- [ ] F10: 21 more Claude `footer` refusals since 2026-12-16, each the tested
  menu above an unknown footer row; Claude Code 2.1.349+ holds only "repeat to
  stop background agents". Refusals now log the footer's hint words
  (`footer=`, 0.83.23). Next occurrence: collect the evidence listed in
  [OPEN_ISSUES.md](OPEN_ISSUES.md#f10-and-f11--collect-evidence-on-the-next-refusal),
  then add the fixture and accept only the observed rewording.
- [ ] F11: capture the next `box-top` refusal the same way before changing
  the 40-row bound.
- [x] README "Project history" chart: `scripts/history_chart.py` measures
  every first-parent commit from Git objects and the pipeline checks it in a
  complete clone (0.83.22).

### Work plan — 2026-12-11

- [x] A Claude tab sat for hours after its 8am reset: Claude Code 2.1.341 did
  not continue its armed wait but printed "∷ Usage limit has reset · enter to
  continue" (no "press") with a reset notice under the composer, which matched
  nothing, so the tab read as limited with no action. The exact line is now
  the Enter affordance (fixture `CLAUDE_2_1_341_RESET_ENTER`, simulation
  `claude-reset-enter`), and Claude's own limit banner in the same turn
  counts as the limit it answers, so a restarted watcher continues it too.
- [x] Routine maintenance: ruff 0.17.7 and the audit job's pip 26.3.1; every
  other pin is current.
- [x] Routine maintenance (2026-12-21): ruff 0.17.8, mypy 2.5.0,
  `softprops/action-gh-release` v3.1.0 and the current `python:3.14-slim`
  digest; ShellCheck 0.12.0's SC2337 pipe race in `fullAutoMode.sh` fixed.
- [x] A permission box in the MPT company tab stayed unanswered: Claude Code had
  been restarted there, and Konsole's cached `foregroundProcessId` still named
  the tab's shell, so the service saw an idle shell and never watched the new
  agent. The adapter now takes the kernel's foreground process-group leader for
  a session-leading shell on the same terminal (0.83.17); the box itself was
  already the exact tested layout.

### Work plan — 2026-12-10

- [x] Claude timed continue never came: Claude Code 2.1.341 prints "You've hit
  your 5-hour limit · resets 2pm (Europe/Berlin) · out of usage credits",
  which matched nothing, so the tab read as working. Fixed in 0.83.8 with a
  live fixture; a five-hour banner first seen after its bare clock passed is
  anchored today, and an unknown limit kind now reads blocked (manual).
- [x] After the deploy the live tab gained a right-aligned "~113k uncached ·
  /clear to start fresh" row and was still refused; accepted exactly in 0.83.10.
- [x] Codex 0.175.0 limit banners with the Visit and Plus purchase hints get
  the same timed continue as the Pro variant; the admin-request banner stays
  manual.

### Work plan — 2026-12-08

- [x] dmo21997 permission boxes refused: Claude Code 2.1.339 reordered the
  footer to end in "Esc to cancel". Fixed in 0.80.5 with a live fixture.
- [x] Confirmation within a second: default scan interval 0.5 s (0.80.6).
- [x] Hibernate key (0.81.0): `p` types "stop the work, stop the background
  worker, i must hibernate. do this now!" into every Claude/Codex tab,
  skipping only numbered menus and permission boxes; pause moved to Space.
- [x] Redact (`x`) shows `claude-dmo`/`codex-dmo` as `claude`/`codex` (0.81.1).
- [x] Coverage raised to 100% statements and branches and enforced (0.81.2):
  tests for the remaining edge paths, three unreachable branches removed.
- [x] Pause moved off Space to `s` (suspend); `p hibernate` and `s suspend`
  lead the key line and the bottom bar at every width so neither is missed.
- [x] Docs cross-checked against the dashboard keys; coverage stays at 100%.
- [x] dmo21997 main-agent permission box refused (`layout=footer`): with no
  header hint, Claude 2.1.339 keeps the report hint in the footer before
  "Esc to cancel". Live fixture, then the narrow footer fix (0.81.6).
- [x] Footer read as a set of known hints in any order (0.82.0), so the next
  reordering by Claude does not block auto-yes.
- [x] Danger veto: auto-yes leaves dangerous and cut-off commands to the
  operator, file edits judged by their target path (0.83.0).

### Work plan — 2026-12-07

- [x] Codex tab not continued after its 03:37 reset: the banner soft-wrapped
  "or try" / "again at", the reset hint carried no text and the retry was
  refused as `retry-state-unreadable`. Fixed in 0.80.2 with a live fixture.
- [x] Claude tabs "needing continue" the same night: no Claude rate limit was
  recorded in any transcript; both tabs had finished their turns (00:02 and
  00:33) and were waiting for the operator. Nothing to resume.

### Work plan — 2026-12-04

Maintainer requests of 2026-12-04, in priority order; checked off as each lands.

- [x] 1. Approvals in the MPT company tab: Claude Code 2.1.336 report hint
  (below), fixed in 0.78.15.
- [x] 1b. Deployed 0.78.15 (tag, pipx reinstall, service restart): the queued
  MPT boxes were answered within seconds of the restart.
- [x] 2. Missing account information (0.79.0). Cause: since v0.76.0 an interactive
  `run` attaches to the background service's view, but the service (headless
  `run --auto --all`) never resolves accounts, so every row reads
  `unavailable`; its systemd PATH also lacks `~/.local/bin`, so the `claude`
  CLI used for the Claude e-mail is not found. Fix: the service resolves the
  display identity once per session as soon as a dashboard has attached (or
  when interactive), backfilling sessions bound earlier; locate `claude` in
  `~/.local/bin` when PATH lacks it. Still display-only, never logged or
  persisted.
- [x] 3. New dashboard column `PROFILE` (0.79.0): the alias/profile a session was started
  from (`claude`, `claude-dmo`, `codex`, `codex-dmo`), read from the session
  process's `CLAUDE_CONFIG_DIR`/`CODEX_HOME` (shell alias names themselves are
  gone after Zsh expands them). Always shown, also without an attached
  dashboard; `ACCOUNT` then holds the e-mail alone.
- [x] 4. Released and deployed 0.79.0; the open dashboard must be reattached
  (`q`, then `agent-while-true run`) only to see the new column.
- [x] 5. 0.79.1: the default `claude` profile still showed no account, because
  the lookup set `CLAUDE_CONFIG_DIR=~/.claude` explicitly; it is now asked
  without the variable, as the session runs. Every tab showed its account.

### Sweep of every tab and profile — 2026-12-06

Requested check over all projects and the `claude`, `claude-dmo`, `codex`
and `codex-dmo` profiles (no `codex` tab was open). Since the 0.79.1 restart
the service answered 278 Claude permission boxes and refused three, each
cleared on a later scan.

- [x] Claude Code 2.1.337 installed: permission strings unchanged from
  2.1.336 and its live queue box read exact; now the verified release.
- [x] New explanation template on a 2.1.337 box, "Reads outside the working
  directories are blocked (...). Add the directory with /add-dir, or remove
  that setting." It passed only because its top rule was visible; a taller box
  would have failed at `explanation`. Accepted exactly
  (`CLAUDE_APPROVAL_ADD_DIR_2_1_337`); its unobserved write-block and
  file-tool siblings stay manual.
- [x] Two one-off `yes-cursor`/`last-item` refusals inside an 18-box queue
  (2026-12-06 23:23-23:24, t2kctrl); the next scans answered the same boxes,
  so they were redraw frames. No change.
- [x] F12, Codex CLI 0.173.0 permission menus: the binary lacked
  "Yes, proceed", but a live capture on 2026-12-07 (throwaway Codex in a
  scratch directory, on-request approval, read-only sandbox, both menus
  declined with Esc) showed the command and file-edit menus unchanged apart
  from a new "Environment: local" row, which the existing recognizer already
  accepts: the text is assembled at runtime. Locked in with live fixtures
  (0.79.3); Codex 0.173.0 is now the verified release.
- [x] F11 recurred once (2026-12-04) and lasts under a second, too short to
  catch by watching. 0.80.0 logs each refused box's text-free row structure
  (`shape=`), so its next appearance (and F10's) can be transcribed from
  the log alone. The recognizer itself stays unchanged until then.
- [x] Raise the enforced test coverage from 98% to 99% (85 behaviour tests
  in three new files; 0.80.1).
- [x] Release and deploy 0.79.2.

### Claude Code 2.1.336 report hint — 2026-12-04

After Claude Code updated to 2.1.336 the MPT company tab left every permission
box to the operator: each refused at the `footer` stage. A read-only capture
showed a subagent queue box ("2 of 6") whose footer ends with the new
" · ctrl+x r to report unwanted prompt" hint. The footer now accepts exactly
that hint as its last segment (fixture `CLAUDE_APPROVAL_REPORT_HINT_2_1_336`,
simulation `claude-report-hint-approval`); its "reported" notice and every
other wording still fail closed. F10, from 2.1.332 whose binary lacks this
hint, remains open.

### Claude Code 2.1.332 permission boxes — 2026-11-28

The MPT company-profile session left about 25 permission prompts to the
operator in one day while some 1,800 others were answered. Logged stages were
`explanation`, `last-item`, `footer` and `box-top`, almost all tall subagent
heredoc commands. Two 2.1.332 changes caused them: a fixed clause ("...; under
the read block (permissions.blockReadsOutsideWorkingDirectories) a command the
shell parser cannot analyze asks the person") after the read-block reason, and
a bare `↑ N more lines` scroll hint written into the blank row above the
footer, or below it, when the box is taller than the window. Both are now
accepted exactly (fixtures `CLAUDE_APPROVAL_SCROLL_HINT_2_1_332` and the
explanation tests); anything else still fails closed. A third family, the
plain no-rule-match reason "This command requires approval" on a tall box, was
captured the same night (`CLAUDE_APPROVAL_NO_RULE_MATCH_2_1_332`). Released as
v0.78.9 and v0.78.11 and deployed to the user service. The service keeps all
all-time whip totals in `whip.json` (v0.78.x).

Paused 2026-11-28 13:00 CET with two open items, both recorded as F10/F11 in
[OPEN_ISSUES.md](OPEN_ISSUES.md): after the v0.78.11 restart about 1,800
prompts were answered and six refused, the last at 03:43. Three read-only
30-minute watches over every Claude tab (11:23-12:53) caught none of them.

- [ ] F10: capture the `footer`-stage box seen five times in the hr-doccontrol
  company tab while Claude's REPL tool ran, add its redacted fixture, then the
  exact fix.
- [ ] F11: decide on the one `box-top` refusal (a 35-line heredoc box whose top
  rule lay beyond the 40-row bound) only after a capture.

### Codex 0.172.0 wraps its status line — 2026-11-24

Whip logs showed one Codex tab refusing every crack as `composer-not-empty` for
20 minutes. Read-only inspection found an idle composer: 0.172.0's full status
line wraps onto a second row, so three rows followed the composer where two
known rows are allowed. The exact observed line, on one row or wrapped once at
a separator, now counts as one status row; every other variation still reads
as a draft. Fixture: `CODEX_0_172_WRAPPED_STATUS`.

### Konsole reads over one session-bus connection — 2026-11-24

Profiling the live service showed qdbus process launches as 65% of its CPU
(12.9% of one core in total). Read-only calls now use a standard-library
D-Bus client on one persistent connection; `sendText` keeps qdbus. Evidence
and hypotheses are in [PERFORMANCE.md](PERFORMANCE.md).

### An attached dashboard survives a slow scan — 2026-11-24

The attached dashboard closed three times in a day with `stopped answering
(... timed out)`. Read-only probing of the live service measured view replies
up to 6.2 s against the viewer's 5 s timeout: the service answered only between
scans, and a 14-tab scan with rediscovery lists Konsole sessions twice at about
2.2 s each (one qdbus subprocess per D-Bus call). The service now answers views
between per-session steps with keys held until the scan ends, and the viewer
rides out 30 s of silence without resending keys.

### More auto-yes coverage and an attaching dashboard — 2026-11-20

About 250 Claude permission prompts since late October were refused as
`unsupported-permission-layout`, rising to 30+ a day in the MPT company
profile. A maintainer screenshot showed the cause for one family: a ~75-row
subagent box whose top rule lay beyond the 40-row bound and whose explanation
rows carry the box border. The border is now stripped and the explanation
accepts Claude's template families (v0.74.5; the rule stays within 40
rows since v0.76.1).
Refusals now log the failing frame stage (v0.74.6). The bigger cause was that
the input-owning service ran headless with auto-yes off and no way to turn it
on; full-auto now starts with auto-yes on (`AUTO_YES_AT_START`, v0.75.0).
Opening the dashboard beside the service started a second watcher; an
interactive `run` now attaches to the service's view socket instead and
steers it, `--standalone` keeps the old behaviour (v0.76.0).

### Whip everywhere — 2026-11-11

At the maintainer's request a whip crack reaches every Claude/Codex tab: tabs
not selected in the dashboard are bound to their identity at the crack, a tab
that is only busy (draft, prompt, exhausted quota, action in flight) keeps one
in-memory reminder for up to 15 minutes and receives it through the full gate
once its input box is free, and Claude visibly running background agents is
asked to pass it on. Drafts and prompts are still never typed into.

### Overnight limit follow-up — 2026-11-11

A Codex CLI 0.167.0 limit hit at 22:52 was never continued after its 2:48 AM
reset: the dated reset, the new `↳ Recap:` block and the extended status row hid
the exact composer (v0.71.8). Timed retries now back off from one minute to
hourly over about six hours (v0.71.9). At the maintainer's request Claude's exact
window-limit composer gets the same bounded timed continuation in full-auto;
paid hints, credit/spend/admin caps, reset credits and model changes stay
manual. The Claude composer shape is assembled from earlier live captures; it
still needs confirmation against a live Claude Code 2.1.322 limit screen.

### Input safety review — 2026-11-05

Codex continuation now requires the exact tested limit frame and a visibly
empty composer even when quota is available. Ambiguous footer and particle
rows remain manual, and ask-mode confirmation cannot replace provider evidence.
Codex approval fingerprints retain the original visible preview. A redacted
live Claude data-disclosure warning is covered as a manual-only regression.
The live scan found no current provider limit screen, so it does not verify
limit layouts for Claude Code 2.1.318 or Codex CLI 0.166.0.

### Dependency review — 2026-11-05

The dependency sweep updated pytest, mypy, reuse, the security workflow's pip,
two release actions and the Python 3.14-slim image digest. The supported Python
minor and empty runtime dependency set remain unchanged.

### v0.71.4 — publish clipped-approval recovery

The requested dependency sweep includes every dev/build, GitHub Actions,
security-job and container/frontend pin. Verified stable upstream on Oct27:
setuptools 84.2.1, Ruff 0.17.3, setup-python v7.1.0, login-action v4.7.0 and
the then-current Python 3.14-slim index (CPython 3.14.10); all other pins were
current at that review. The frontend remained 1.28.0 and Python's minor 3.14.

The maintainer requested push and public release of the verified v0.71.3 fix.
This release-preparation commit aligns the install tag, version and changelog
without rewriting the fix commit. Require the complete local pipeline, green
GitHub quality/security/release workflows and published-image smoke tests, then
install the exact tag and restart the background user service. Leave the open
operator dashboard untouched; it retains its loaded version until restarted.
The dashboard layout is unchanged, so the labeled existing screenshot remains
illustrative. F9 remains open: this release does not claim all seven historical
permission appearances have been reproduced or fixed.

### Approval follow-up — 2026-10-26

Baseline: `28ae17c` (v0.71.2). Current MPT Claude-dmo session recorded seven
unsupported permission appearances despite full-auto/auto-yes being enabled;
the longest observed interval was 10m32s. Supported prompts continue to be
answered. Historical logs do not retain the menu itself.

- [x] Review current controller/switches and correlate MPT provider/AWT logs.
  Claude's native automatic continuation worked after its Oct25 12:00 CET
  reset: auto-continuation at12:01:06, successful tool results from12:01:22,
  and the same main-session model. AWT correctly did not send a second resume.
- [x] Observe the live session read-only: 180 reads showed 177 working screens
  and three exact menus, each cleared about one second later. No new unsupported
  menu was captured, so no new explanation or menu grammar is accepted.
- [x] Demonstrate a separate transport boundary failure before fixing it: an
  existing captured menu with explicitly synthetic preview rows fits the tested
  frame grammar but loses its top rule in a 40-row read.
- [x] Fix the narrow supported layout/transport boundary, preserving one-time
  selection, preview fingerprinting, policy and immediate revalidation.
- [x] Add recognition, lifecycle, simulation and PTY coverage; independently
  review, run the full gate and commit the verified fix.
- [ ] Capture the next actual unsupported menu and add its minimal redacted
  fixture before expanding recognition. The seven historical appearances are
  not proven solved by the transport fix; their rendered layouts were not kept.
  The 2026-11-20 tall subagent box and the 2026-11-28 scroll-hint box were such
  captures; each added only its observed rows.

Provider metadata correlates those seven appearances with four safety-check,
two explicit Ask-rule and one outside-read Bash requests. They were not model
choices or arbitrary task questions, but metadata cannot reconstruct the visible
menu or establish who answered. Release/deployment requires the maintainer's
request; the live controller is unchanged during development.

Arbitrary task questions, paid choices, model changes and unobserved layouts
remain manual. This work must not change provider settings or company policy.

### v0.71.2 — public performance release

The maintainer requested public release and local deployment of the verified
v0.71.1 performance work. This release-preparation commit keeps the install tag,
version and changelog aligned without rewriting the performance commit.
Run the complete gate on this exact source, push both commits and the annotated
tag, require green GitHub workflows, then install the tag and restart the user
service. Leave the operator's dashboard untouched and report its loaded version
separately; it must be restarted to pick up the new code and re-enable A/y.
The dashboard layout is unchanged; the labeled v0.71.0 screenshot remains an
accurate illustration, not a new live performance measurement.

### v0.71.1 — remove repeated polling work

Baseline: `76ffb3c`. Performance improvements must preserve the same prompt,
identity, quota and durable-action gates; no live provider input is a benchmark.

- [x] Profile the service/TUI and separate scan, discovery, quota and rendering
  costs. The main measured targets are archived Claude quota JSON reads,
  qdbus process startup and duplicate fallback-service observations.
- [x] Cache normalized Claude quota records by file version with bounded memory,
  invalidation and current process checks; test new/exhausted/malformed files.
- [x] Suspend redundant headless fallback polling, but keep explicit observers
  active and safely refresh before reclaiming input control.
- [x] Skip unused discovery titles and headless activity-history reads.
- [x] Add deterministic operation-count/takeover tests and a reproducible
  metadata-only benchmark; compare the same workloads before and after.
- [x] Independently review against the baseline, fix findings, run the full gate
  and commit the verified change. Publishing/deployment requires a release request.

The installed and running v0.71.0 release remains unchanged during development.
Its public release and local service/TUI handoff have both been verified.
Measured seven-round warm samples with low-overhead counters: synthetic quota
22.59 → 13.94 ms, live four-agent observation 85.74 → 81.11 ms. Live samples
vary; this is not a whole-app CPU promise. Four paired eight-tab discovery
samples: 282.6 → 240.1 ms and 33 → 25 qdbus launches. Independent review
reproduced and fixed UTF-8 acceptance drift and cache thrashing beyond 512 files.
See [PERFORMANCE.md](PERFORMANCE.md) for scope and reproducible commands.

### v0.71.0 — recover the same model when capacity returns

- [x] Transcribe the reported Codex capacity error into a redacted fixture;
  verify its literal against the native CLI and upstream protocol source.
- [x] Keep capacity separate from quota. Default on only in full-auto; require
  fresh available quota, an exact empty-composer screen and final revalidation.
- [x] Retain a bounded process/session retry budget across redraws and restarts;
  never change models or select a paid alternative.
- [x] Show total unblock actions and verified capacity recoveries in the pinned
  scorecard; retries and inherited actions do not inflate recovery counts.
- [x] Complete lifecycle, simulation and PTY coverage; independent runtime
  review against `c4971d0` found no remaining Code/Architecture findings.
- [x] Publish the verified tag and install that exact version locally; restart
  the service and tell the operator to restart the TUI and re-enable A/y.

The v0.70.0 public release passed GitHub quality, security and release workflows.
Its local installation is superseded by the v0.71.0 delivery below.
The current privacy-safe real Konsole screenshot is
`media/agentWhileTrue_v0.71.0.png`; all sessions and counters are invented.
GitHub About review: retain the existing safety-first description and ten
topics; the new capacity path supports the same narrow tested-prompt claim,
not an assertion that every possible blocker is handled.

### v0.70.0 — show the work, explain the controls

Audience: KDE developers supervising local Claude Code and Codex sessions;
contributors need a separate engineering path, not a longer quick start.

- [x] Audit every Markdown document: clear purpose, audience, valid links,
  short task-first checklists, feature evidence and explicitly historical plans.
- [x] Add process-local dashboard counts for initial permission answers,
  verified budget restarts and armed provider waits. Never count a retry,
  restored historical action, clock reset or observed activity as a new success.
- [x] Translate metadata into understandable activity messages; retain raw
  structured logs for diagnostics and never copy terminal or account contents.
- [x] Add lifecycle, UI, simulation and real PTY tests; independently review
  against `74a7113`, run the full pipeline and validate GitHub presentation.
- [x] Publish and deploy the verified work (superseded locally by v0.71.0);
  verify the installed package,
  service and input-controlling dashboard version and requested A/y switches.

Review scope: all active Markdown pages and the archive index/links; keep dated
incident records and changelog history intact. GitHub's own Markdown renderer
accepts the README, tables and collapsed optional whip section. The new static
preview is explicitly invented data, not live acceptance evidence. Independent
runtime review against `74a7113` found no confirmed defects; its documentation
review requested distinguishable tab IDs in readable logs, now covered by tests.

The v0.70.0 real Konsole capture was `media/agentWhileTrue_v0.70.0.png`, with
invented sessions/counters and `.invalid` accounts only. A single early render
left a stale initial surface; repeated clear/render/flush fixed capture readiness.
The dedicated window's compositor PID/title/UUID matched before and after the
single-window capture. Helper windows and temporary compositor scripts were
closed/unloaded. No live agent screens were captured; no exception is needed.

Agent While True is a working standalone Python 3.14.x package for KDE Konsole
on Linux. It has no third-party runtime dependencies. The package, local gate,
GitHub quality job, release workflow and container intentionally share that one
runtime; older and unreviewed future Python minors are outside the support
contract.

The implemented baseline includes:

- Konsole sessions are discovered through D-Bus and bound to service, session,
  PID, process start time, and TTY.
- Codex and Claude processes are classified through `/proc`; SSH, containers,
  tmux/screen, shells, ambiguity, and replacement processes fail closed.
- Provider prompt adapters recognize only tested prompt shapes and veto paid,
  upgrade, reset-credit, and quality-changing choices.
- Codex quota is read from its local rollout stream and bound to a validated
  account/rate-limit identity. Bounded main/worker-thread child discovery fixes
  the live default/company-profile `no-rollout-file` failure found on 2026-10-16.
  The detached app-server layout uses a bounded read-only quota RPC instead,
  revalidating the selected process/profile/account and explicit usage allowance.
- Claude quota is projected by the owner-only status-line bridge into
  idle-refreshed, hashed-session files bound to PID and process start time.
- Five-hour and weekly usage meters show compact reset countdowns.
- Official Codex API and Claude Code/API status components are polled
  independently on their own `SERVICE_STATUS_INTERVAL` (five minutes by
  default) with bounded, compressed, conditional requests; the dashboard
  re-renders the cached answer without issuing one. OpenAI reads the complete
  components endpoint because its summary omits grouped Codex components.
- Observe, ask, and full-auto modes share the same supervisor and policy gate;
  uppercase `A` deliberately toggles full-auto and back to the previous
  observe or ask mode in the TUI.
- The action lifecycle is persisted as `PLANNED -> SENT -> VERIFIED|FAILED` and
  the TUI retains the latest 50 privacy-preserving history entries.
- Observe-mode rediscovery leaves persisted action and retry state untouched;
  a stale observer cannot prune away the controller's pending intent or spent
  attempts. A two-watcher regression and safety simulation cover this boundary.
  Initial input-lock acquisition reloads state written during session selection.
- Generic and timed Claude automatic-wait confirmations both verify as
  provider-armed waits; current extra-usage, early-reset and lower-priority
  choices are explicit non-automatable vetoes.
- The single-instance lock permits at most one input-capable watcher. An
  interactive `run` attaches to the service's view socket and steers it; only
  a `--standalone` dashboard started beside the holder asks it over an
  owner-only local socket to hand input control over (`Shift+A`), and the
  holder re-arms when that dashboard exits.
- Deterministic simulations, package smoke tests, and a live read-only Konsole
  adapter test are part of the release gate.
- All 18 cases named in vision section 40 map permanently to registered
  simulations, including the 30-second reset, 90-second delay, revalidation
  races, lifecycle failures and every prohibited choice.
- The canonical local and CI gate runs strict mypy over the complete runtime
  package in addition to Ruff, ShellCheck and the test/coverage suite.
- The release pipeline publishes a non-root, multi-architecture GHCR safety
  simulator with SBOM and provenance attestations. Its entrypoint exposes only
  offline simulations/help/version and refuses every host-facing command.
- `doctor` reports the validated Linux distribution family, the optional Codex
  app-server capability and the passive Claude quota bridge; optional provider
  warnings stay isolated and do not globally disable the other provider.
- Resume explanations, saved presentation preferences, day/week operational
  summaries, and a responsive scrolling dashboard are implemented; the ordered
  feature plan and validation notes are in [history/nextFeatures.md](history/nextFeatures.md).
- A non-persistent `x` hotkey masks account e-mails in every dashboard view for
  screenshot-safe sharing without altering provider or supervision data.
- A `w` whip hotkey cracks an ASCII bullwhip over the dashboard and types a
  reminder into every revalidated Claude/Codex tab (watched, or an unwatched
  agent tab bound at the crack) whose fresh observation shows a plain working
  screen, an empty provider composer and quota that is not exhausted; a busy
  tab keeps one in-memory reminder for up to 15 minutes. Five cracks per
  rolling minute, and never any input in observe mode, while paused, or
  without input control.
- Provider tool-permission prompts are the `APPROVAL_PENDING` state, and a
  non-persistent `y` auto-yes switch answers only the selected one-turn first
  item of exact tested Claude or Codex menus, once per appearance, after full
  revalidation; only in full-auto, never in ask or observe mode, while paused
  or without input control. Claude's full-window company-policy
  explanations are exact-matched and their visible previews fingerprinted.
  Codex 0.173.0 command, patch, terminal-input, one-time-network and
  turn-permission overlays are covered but never re-sent; persistent choices,
  MCP elicitation, user verification and arbitrary questions remain manual.
- Codex CLI 0.173.0 is the sole verified Codex release. Its percentage-free
  `model reasoning · directory` composer footer is accepted once, while model
  switches, admin requests, spend-cap increases and free trials remain vetoes.
- Codex recovery survives transient Working redraws and watcher restarts without
  losing its reset anchor or replenishing its bounded retry budget. Positive
  activity is confirmed across two observations; the same returning limit
  keeps its spent attempts, and a later date needs absolute provider evidence.
- Measured performance, coverage, licensing and dual-format SBOM gates are
  recorded in [history/maturityPlan.md](history/maturityPlan.md). The observed
  retry and Claude prompt fixes are tracked in
  [history/retryFixPlan.md](history/retryFixPlan.md).

## Acceptance status

The current maintainer follow-up is tracked below. Natural reset acceptance is
witnessed for Codex on 2026-09-18 and Claude on 2026-10-15
([OPEN_ISSUES.md](OPEN_ISSUES.md) O1). The latter used a provider-confirmed
Enter and verified active transition, not merely an automatic-wait selection.
For subsequent provider changes, repeat the same evidence standard:

1. Leave the current version running in full-auto mode with intended sessions
   selected.
2. Allow a supported session to reach a genuine quota limit and reset without
   manually changing its process, prompt, or quota state.
3. Confirm exactly one continuation occurs after the reset grace period.
4. Inspect `agent-while-true logs -n 50` for the matching
   `PLANNED -> SENT -> VERIFIED` lifecycle, or a truthful `FAILED` result.
5. Confirm the log contains identifiers and pattern IDs only, never terminal
   text, prompt content, credentials, or environment values.

This gate must not be forced with a paid choice, model downgrade, fabricated
provider state, or input to an unrelated live session. Simulated reset tests
remain the deterministic regression mechanism.

## Completed follow-up: exact approvals, renewal and fixed-model policy

Baseline: `b224585` (2026-10-20). Work on the current branch, use atomic green
commits, and review all follow-up changes against that baseline before delivery.
Do not push, tag, restart an operator dashboard or change provider settings
without the corresponding maintainer request.

- [x] Record the maintainer's invariants in `AGENTS.md`: preserve the same model,
  never select paid choices, and continue quota-blocked work only after the
  relevant budget returns through the normal provider/prompt/identity gate.
- [x] Inspect current live Claude/Codex screens read-only and verify current
  binaries; transcribe only genuinely observed new menus into redacted fixtures.
  The Oct 17–20 MPT audit found successful approvals and explicit policy denials,
  not an unsupported menu. EasyAnalyzer has no recent evidence to extrapolate.
  Installed binaries are Claude 2.1.304 and Codex 0.163.0; existing Claude
  sessions retained 2.1.303. No full permission/model-choice menu was visible,
  so this audit does not certify all newer menus or change `VERIFIED_VERSIONS`.
- [x] Add correlated, privacy-preserving controller/version/mode/auto-yes
  diagnostics and an explicit reason for recognized but unsupported permission
  layouts, including visible dashboard details. Never log command or prompt text.
- [x] Audit and test five-hour, weekly and model-specific budget renewal,
  provider-armed waits, grace periods and bounded retries. Fix demonstrated gaps
  without inferring availability or abandoning other exhausted windows.
  Seven new lifecycle contracts and `budget-renewal` confirm the existing
  runtime gate; no quota-runtime defect required a change.
- [x] Enforce fixed-model and human-only paid decisions in every input path,
  including configurations that request otherwise. Prefer an exact tested
  stay/decline choice only when observed; otherwise show `stay with same model`
  and require the operator, rather than typing into an arbitrary question.
  Legacy opt-ins now reject `true`; model labels add veto-only coverage.
  The message is visible policy, not a typed reply. 2026-11-11: Codex 0.167.0's
  rate-limit model-switch dialog was observed live blocking a timed
  continuation; its exact `2. Keep current model` is now selected in full-auto
  (`codex-keeps-model`), and a bare Codex reset clock no longer rolls to
  tomorrow.
- [x] Update usage, architecture and safety documentation; cover behavior with
  unit/lifecycle/dashboard tests, simulations and real offline PTY tests.
- [x] Run the full local pipeline, `/reviewBranch` against `b224585`, fix every
  finding, check `/githubAbout` evidence without changing public metadata, and
  hand off commits, running versions and any evidence-limited manual prompts.
  The review reproduced and fixed a cached diagnostic mismatch for unsettled
  persisted actions after clock-jump schedule invalidation; `PLANNED` and `SENT`
  regressions now match the real approval gate. Final delivery is conditional
  on the canonical gate passing on this exact committed source. Public metadata
  remains unchanged; existing About wording/topics are evidence-backed.
  A subsequent committed-state review also reproduced exact-box diagnostics
  claiming eligibility despite additional paid/model matches. The diagnostic
  singleton-pattern check now mirrors the existing approval gate and reports
  `conflicting-permission-context`; paid/model regressions and a simulation
  prove no input is sent.

Evidence-limited follow-up: a complete live same-model decline dialog and new
affirmative provider-menu layouts were not available. Their automation is not
claimed implemented; capture the actual menu before adding any such action.
The operator's installed service/dashboard is not upgraded as a side effect of
this development task; install the verified version and restart intentionally.

## Public release and local full-auto handoff — 2026-10-20

- [x] Audit 20:05–23:07 Europe/Berlin events and current sessions: 21 successful
  approvals (10 MPT, 11 hr-doccontrol), no failed resends or new unanswered
  permission prompts. Eight shell/exited-process and two paid-credit refusals
  were expected. No current EasyAnalyzer session was present.
- [x] Reproduce Codex `no-rollout-file`: the selected TUI uses a detached/shared
  app-server holding multiple rollouts outside its child tree. A timestamp/cwd
  guess cannot safely bind one of those files to this terminal.
- [x] Verify the existing daemon's read-only `account/rateLimits/read` response
  through its proxy: account matches the selected profile, and the backend
  provides explicit `ordinaryUsageAllowed`. No turn/model/payment RPC was sent.
- [x] Implement bounded proxy transport and profile/account/identity checks,
  strict availability parsing and cache; add fixture-first regressions,
  lifecycle/simulation tests and review. Never manage/start/restart Codex daemons.
- [x] Run the complete local gate, commit/push, publish the annotated verified
  tag and require green quality, security and release jobs plus image smoke tests.
- [x] Install that exact public tag, restart the background user service, and
  replace the old dashboard intentionally under the maintainer's authorization.
  Re-enable `A` and dashboard-only `y` for all selected supported sessions;
  paid/model choices and unknown questions remain manual and switches stay
  non-persistent. Verify the same version and both controls after deployment.

## Maintenance plan

Maintenance is evidence-driven rather than scheduled feature growth.

The follow-up live audit found Claude-dmo active in `hr-doccontrol`, both Codex
profiles active, and no pending approval in those inspected sessions. The
previous MPT agents had exited; an idle shell is not a resumable session. No
additional prompt rule was justified. The audit corrected misleading polling
documentation and recorded discovery latency, bounded retries and manual-only
requests in [USAGE.md](USAGE.md). This is a point-in-time observation, not a
claim to cover every possible provider question.

Overnight monitoring then found a real scoping defect: Claude had successfully
armed its own wait, but the trailing `main` agent panel hid the waiting footer
and verification falsely recorded a resumed turn. An exact-panel-trimmed
candidate is now accepted only for a recognized self-healing wait with no
action; historical actionable menus remain out of scope. Full-screen composer
and permission checks are preserved. A fixture-first recognition regression, persisted lifecycle
test, `claude-wait-agent-panel` simulation and offline PTY dashboard regression
cover the fix. Monitoring completed at 07:00 Europe/Berlin on 2026-10-17.
Claude's wait cleared after its 02:10 reset, with fresh quota and subsequent
usage evidence; no further persistent prompt alert was detected. This does not
prove uninterrupted task progress or expand permission rules or paid choices.
The maintainer requested renewed monitoring later that morning. The repeatable
read-only inspection, evidence, regression and handoff procedure now lives in
`AGENTS.md`; each monitoring period must state its own scope and deadline.

| Trigger | Required response |
| --- | --- |
| Codex or Claude changes a blocking prompt | Capture a real redacted fixture, add a failing recognition test, then update the narrow adapter pattern. |
| Provider quota schema changes | Preserve old valid data until stale, reject malformed/new ambiguity, and add parser fixtures before adapting. |
| Provider status component identity changes | Verify the official public JSON document, update exact IDs, and retain `UNKNOWN` on mismatch. |
| Konsole changes its D-Bus contract | Re-run `doctor` and the opt-in adapter test; do not weaken identity or prompt revalidation. |
| A dependency release is considered | Keep exact development/build pins, verify stable upstream releases, and run the complete pipeline. |
| A live action fails or duplicates | Preserve evidence without terminal contents, add a deterministic lifecycle regression, then fix the smallest responsible layer. |

## Delivery plan for every change

1. Inspect the worktree and preserve unrelated user changes.
2. Make one logical change with tests or evidence proportional to its risk.
3. Bump `src/agent_while_true/version.py` and add the newest matching
   `CHANGELOG.md` section.
4. Before every commit, run `./localPipeline.sh --noRun`, and again before a
   push. The faster checks below are only for the inner loop while developing:

   ```bash
   ruff check .
   ruff format --check .
   shellcheck --severity=style *.sh scripts/*.sh
   python3 -m pytest -q
   git --no-pager diff --check HEAD
   ```

5. Commit with the established conventional subject style.
6. Before tagging, run `./localPipeline.sh`, all CLI diagnostics and
   simulations, and the opt-in live Konsole test when KDE Konsole is available.
7. Build and install the wheel in isolation; smoke-test the canonical command.
8. Push only when requested. Tag only a fully verified release and confirm the
   quality, security and release workflows and the published artifacts.

## Deferred scope

The following remain intentionally outside the current product:

- non-KDE terminal automation;
- nested tmux/screen, SSH, container, or root automation;
- paid credit use, purchases, subscription changes, upgrades, reset credits,
  or automatic model downgrades;
- heuristic interpretation of unknown prompts;
- bypassing provider limits or manufacturing quota availability;
- a network daemon protocol, web service, or remote control plane (the local,
  owner-only lock-handover socket excepted);
- predictive capacity estimates without an official source.

Future terminal or provider support must enter through the existing adapter
boundaries and preserve the same identity, quota, prompt, policy, persistence,
and immediate-revalidation gates.
