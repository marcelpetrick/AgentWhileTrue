<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Agent While True usage guide

## Flight card: start, arm, recover

For operators of local KDE Konsole sessions. Start here; use the numbered
sections as a reference rather than reading the whole manual in order.

| Situation | Next action | Confirm before leaving |
| --- | --- | --- |
| First launch | `doctor`, `quota`, then `run --standalone --observe --all` | Intended agents selected; missing quota stays unknown. |
| Ready for continuation | Press `A` if the header is not already in full-auto | Full-auto, input control and intended sessions. |
| Want tool requests answered | In full-auto, check the header shows auto-yes ON; press `y` only if it is off | Exact one-time permissions only; dangerous or cut-off commands stay with you. |
| Something is waiting | Press `d`; read `logs -n 20` | Reason and freshness, not just a reset countdown. |
| Need to stop input | Press `s` to suspend, or return to observe with `A` | Paused/observe indicator. |
| About to hibernate | Press `p` | Every agent tab is told to stop; menus are skipped. |
| Just upgraded | Restart service and dashboard | Loaded version matches release; header shows the intended A/y state (press a key only if one is wrong). |

Unknown questions, paid choices and model switches remain manual.

Everything an operator needs after `pipx install`: enabling Konsole input,
choosing sessions and modes, reading the dashboard, configuring the tool,
wiring the Claude quota bridge, and running it as a background service.
[README.md](../README.md) is the short entry page; the safety reasoning behind
each rule is in [vision.md](vision.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Enable Konsole input once

Konsole disables input-capable D-Bus calls by default on current releases.
Enable the setting once, then restart Konsole before using ask or auto mode:

```bash
kwriteconfig6 --file konsolerc --group KonsoleWindow \
  --key EnableSecuritySensitiveDBusAPI true
```

This permission lets programs running as your desktop user type into Konsole,
which is why Agent While True layers process identity, exact prompt recognition,
policy, idempotency and immediate revalidation on top. `agent-while-true doctor`
probes the permission with an empty string and blocks auto mode if it is off.

The setting is read when a Konsole process starts. Existing windows remain
input-disabled until Konsole is restarted; keep the current sessions open until
their work is safe, then restart Konsole once and require `doctor` to report
both `Konsole input OK` and `Auto mode OK`. Agent While True cannot bypass this
Konsole boundary and intentionally does not kill or replace existing terminal
sessions.

`doctor` also identifies whether the distribution is in the validated Arch
family, probes `codex app-server --help` for the detached-server quota
integration, and checks the Claude status-line quota bridge without executing
its configured command. These capability rows are advisory: an unsupported
app-server or an absent Claude bridge warns for that provider but does not
disable safe operation of the other provider. Malformed bridge settings and
private command contents are never printed.

## 2. See what is running

```bash
agent-while-true status
agent-while-true quota
```

`status` classifies visible Konsole sessions. `quota` is read-only and reports
provider availability, failures, usage percentages, and the reset time for each
known window:

```text
Claude pts/4 PID 769257
  availability: EXHAUSTED
  source:       claude-statusline
  session       100.0%  reset 03:20 (4h)
```

Provider state and terminal state are intentionally separate. A quota may be
available while a terminal is active, or a terminal may show an old limit while
provider data is unavailable. Unknown or stale quota never means available; the
narrow [Codex timed-retry exception](#7-codex-specifics) permits a bounded
trial, not a claim that the provider's quota has refreshed. For Codex, a process
whose rollout stopped updating may use a fresher observation from another live
process only when both rollouts resolve to the same validated local account and
rate-limit identity. Unidentified and different accounts are never combined; the
opaque binding remains in memory and is not logged. A Codex session whose
`auth.json` was written after the session started, including by a token
refresh, uses only its own quota if the watcher first sees it after that write.
When one of several Codex limits was spent and its reset has passed, quota reads
`UNKNOWN` with the note `reset-not-confirmed` until that limit reports again.
This also applies when the limits were reported in different open rollouts of
the same process.
The same-model capacity retry is refused meanwhile; the bounded timed retry is
not.

Codex is launched through a Node.js shim on current installations, so Konsole
may label its tab or foreground command `node`. Agent While True walks the child
process tree, classifies the native Codex process, reads quota from that
process, and presents the session as `Codex`. A Codex child process only
confirms a process that itself looks like a Codex launcher, so Claude Code
running Codex as a tool server stays a Claude session.
Quota discovery also follows children spawned by native runtime worker threads;
both the default and `codex-dmo` profile retain their own quota/account binding.
When the selected process has no rollout file (the detached Codex app-server
layout), AWT uses `codex app-server proxy` for a read-only account quota request.
It does not start a server, log in, submit work, spend reset credits or change
models. `codex` is found in `~/.local/bin` when the service's PATH lacks it. The
response must match the process's private local account identity;
the process start time, profile and account are checked again after the read.
An explicit ordinary-usage allowance and valid windows are required. Missing
allowance, unsupported caps or any binding mismatch fail closed. Any exhausted
window or spending-control denial blocks availability, even after its reset time.
Results are cached for at most 60 seconds (10 seconds for failed reads), without
refreshing their observation timestamp. The request has a five-second deadline
and bounded response size; only its temporary proxy process is cleaned up.
If data still reports `UNKNOWN`, inspect its reason and freshness with `quota`
or the dashboard's `d` panel; missing data never becomes an available budget.

## 3. Choose sessions and a mode

```bash
agent-while-true run --standalone --observe --all   # run the full detection path; never type
agent-while-true run --ask             # select sessions and confirm each action
agent-while-true run --auto            # select sessions; resume policy-approved prompts
agent-while-true run --once            # one tick, plain text, exit (for scripts)
agent-while-true simulate --all        # exercise the built-in danger scenarios
```

`simulate --all` names and executes every safety case required by vision
section 40, including delayed resets, provider failure, prompt and process
replacement races, crash recovery, duplicate events, unknown menus, paid
credits and quality-changing offers. It uses an in-memory terminal and clock,
so it never touches a live session.

In ask mode, anything typed before the `[y/N]` question appears, dashboard keys
included, is discarded and cannot answer it. Each prompt is asked about once:
after any answer but `y` or `yes` it stays declined (`declined-by-user`) until
the tab shows another screen, and the other tabs and the dashboard carry on. A
declined prompt can still be answered in its own tab. The answer is kept in
memory only and does not apply to full auto.

Stopping a watcher (`Ctrl+C`, `SIGTERM` or `SIGHUP`) lets the current step finish
and then begins no further phase of the scan, neither permission answers nor
queued reminders.

Without `--all` a picker lists every Konsole session; only sessions positively
classified as Codex or Claude can be selected, and a plain shell is never
preselected. `fzf` is used when installed (`--no-fzf` disables it). With `--all`
every eligible agent is watched and newly opened agent tabs are picked up on
each rediscovery. In the built-in picker `Ctrl+C` quits it like `q`, and nothing
is selected; `r` rescans and unticks every session that can no longer be selected.

Only one input-capable instance may send input at a time. An interactive
dashboard started while the background service runs attaches to it instead of
watching on its own (see
[Opening the dashboard while the service runs](#opening-the-dashboard-while-the-service-runs)).
Starting a second watcher does not fail: a `--standalone` interactive dashboard
watches read-only; a continuous headless
fallback stands by cheaply, checking the input lock once per second instead of
duplicating terminal/quota scans. It arms as soon as the incumbent lets go,
reloads durable action state and freshly rediscovers/scans before acting.
Thus a user service stays startable while a dashboard is open. A watcher
can also be started read-only outright; `--standalone` matters, because without
it an interactive `run` attaches to a running service and ignores `--observe`:

```bash
agent-while-true run --standalone --observe --all  # Shift+A arms full auto (with auto-yes)
```

`Shift+A` in the dashboard switches to full auto and, pressed again, back to the
mode it came from - observe or ask. Enabling full auto this way is an explicit
runtime opt-in to Codex composer continuation (`ALLOW_CODEX_AUTO_RESUME`) that
lasts only while full auto does; paid, upgrade, reset-credit and model-downgrade
policy stays off. Returning to ask keeps input control, since ask mode still
types once you confirm; returning to observe releases it.

If a background service already owns the lock, `Shift+A` asks it to hand input
control over rather than refusing. The service drops to observe and releases the
lock before it answers, the dashboard takes the lock through the ordinary path,
and the headless service stands by until the dashboard exits - so stopping and
restarting the unit by hand is no longer necessary. A handover is refused while
an action is waiting for verification: press the key again once it has settled.
The channel is a socket in the runtime directory, restricted to the owning user,
and carries only the mode, the process id, the version and whether Codex
auto-resume is enabled.

## 4. The dashboard

On an interactive terminal `run` opens a framed color dashboard inspired by
btop and ollamaFarm. Dark, vivid, CGA, and amber style the whole surface; the
plain theme, `NO_COLOR=1`, or `--no-color` produce ANSI-free output. Colors
carry meaning: green is available/healthy, yellow is waiting or unknown, and
red is exhausted, out of service or gone.

Without a terminal - the user service, a pipe - a continuous `run` writes one
plain line per session (state, quota, reset) and repeats it only when it
changes, so the journal records transitions rather than a frame per scan.
`--once` prints a single frame in full-auto/ask mode and one line per session in
observe mode.

| Key | Effect |
| --- | --- |
| `-` / `+` | Refresh faster / slower across `0.25 0.5 1 2 3 5 10 30 60` seconds |
| `A` | Toggle auto-resume on limit: full-auto and back to observe/ask; uppercase activation is an explicit Codex resume opt-in |
| `p` | Hibernate: type "stop the work, stop the background worker, i must hibernate. do this now!" into every Claude/Codex tab ([details](#the-hibernate-key)) |
| `s` | Suspend/resume watching; suspended means no terminal or quota polling |
| `r` | Rediscover Konsole sessions immediately |
| `t` | Cycle dark, vivid, CGA, amber, and plain themes |
| `x` | Toggle screenshot-safe redaction of account e-mail addresses and profile suffixes (`claude-dmo` shows as `claude`) |
| `e` | Show or hide persisted action/state history |
| `l` | Cycle displayed history through 5, 10, 20, and 50 retained rows |
| `h` or `?` | Toggle the in-dashboard help |
| `d` | Show or hide the selected session's resume explanation |
| `[` / `]` | Select the previous / next session explanation |
| `j` / `k` | Scroll down / up through the dashboard |
| `g` / `G` | Jump to the top / end of the dashboard |
| `w` | Crack the whip: send one reminder to every Claude/Codex tab, busy tabs once their input box is free (see [The whip](#the-whip)) |
| `y` | Toggle auto-yes: answer the selected one-turn item on exact Claude Code or Codex CLI permission prompts (see [Permission prompts](#permission-prompts)); on at start in full-auto unless `AUTO_YES_AT_START=false`; the key's choice is never saved |
| `q` | Quit and restore the terminal |

The header shows both automation switches side by side with their keys:
`[A] auto-resume on limit: OFF | ASK each | ON (Claude) | ON (Claude + Codex)`
and `[y] auto-yes on permission prompts: OFF | ON - approves all but dangerous |
ON, inert: ...` (inert outside full-auto or while paused, with the reason, which
is left out where the line would not fit), followed by the number of sessions
waiting for approval.

Like btop, `+` makes the interval number larger and therefore refreshes more
slowly. Selected sessions use that interval; full Konsole rediscovery runs every
30 seconds or immediately after `r`. Presentation keys redraw cached data and
never multiply terminal or provider polling. Non-interactive observe output
stays ANSI-free.

### This-run scorecard

The pinned **THIS RUN** line belongs to this watcher process, not the whole
machine or retained logs. Narrow windows keep unblock, budget and capacity totals visible.

- **Unblock actions:** initial permission answers plus verified budget restarts
  and verified capacity recoveries. It is not a count of finished tasks.
- **Capacity recoveries:** same-model continuations followed by two working
  observations at least three seconds apart. A retry alone earns no recovery.

- **Approvals sent:** initial one-time permission answers successfully sent by
  this watcher. The permitted Claude resend does not add another approval.
  This counts answers, not proof that a command or task finished.
- **Budget restarts:** this watcher's continuations that passed the existing
  post-send verification. Sending, retrying or passing a reset clock earns no
  restart. An action inherited from another watcher is not credited here.
- **Waits armed:** this watcher's verified handoffs to Claude's automatic wait.
  These are not budget restarts; Claude has not resumed yet.

Numbers survive pause, rescans, mode/theme changes and scrolling, but reset
when the watcher exits. Observers do not claim another controller's work.
Day/week totals remain available through `summary`.

### Codex model at capacity

The exact tested `Selected model is at capacity. Please try a different model.`
screen is not a quota reset. In full-auto, capacity recovery is **on by default**
(`policy.allow_codex_capacity_retry`); its header state becomes inert while
observing, asking, paused or without input control. It sends only `continue`,
using the existing model. It never accepts a different model or paid choice.

The initial wait is five seconds. Each subsequent attempt uses the configured
retry backoff, with at most `max_resume_attempts` attempts (default three) for
that process/session identity. Spent attempts survive redraws and watcher
restarts, including after a successful recovery; a later outage can use only
the remaining attempts. An exhausted budget requires operator intervention.
Fresh provider-confirmed available quota, the exact supported footer and empty
composer, and immediate identity/prompt/policy revalidation are mandatory.
Unknown screens, drafts and quota exhaustion remain blocked. A provider outage
may outlast these retries; recovery is not guaranteed.

Upstream classifies this exact error separately from usage limits in its
[Codex protocol](https://github.com/openai/codex/blob/rust-v0.163.0/codex-rs/protocol/src/error.rs).

### Reading session rows

Every session shows independently recognized terminal state and provider quota.
Red or unknown data does not authorize input; the supervisor fails closed.

- **Profile and account.** `PROFILE` names the alias home a session was
  started from: `codex` for `~/.codex`, `codex-dmo` for a `CODEX_HOME` of
  `~/.codex-dmo`, and likewise `claude`/`claude-dmo` from `CLAUDE_CONFIG_DIR`.
  It is read from the session's own process, never from the watcher's
  environment, and is shown at once, even by the headless service. Shell alias
  names cannot be recovered after Zsh expands them; the home an alias selects
  is what remains on the child process. `ACCOUNT` is that profile's e-mail
  (`-` until looked up, `unavailable` when it cannot be identified; the detail
  panel `d` shows a long one in full). The background service looks accounts
  up once a dashboard has attached to it (Claude through `claude auth status`,
  found in `~/.local/bin` when the service's PATH lacks it), then keeps them in
  memory. A found account is not looked up again for that session. With `--all`,
  a failed lookup is repeated at a later rediscovery, for Claude at most once a
  minute per profile. This display-only identity is never written
  to the log or persistent state.
- **Meters.** Five-hour and weekly used-percentage meters plus time to each
  reset: `[████░] 84% 3h` means 84% used and a reset within three hours.
  Countdowns below two days use `h`, from two days `d`.
- **Resets.** `PROMPT RESET` is parsed from the blocking terminal prompt;
  `QUOTA RESET` is the effective reset reported by the provider quota source.
  A reported reset time does not guarantee available quota.
- **Service health.** Public status of the OpenAI Codex API and Anthropic
  Claude Code/API components, fetched independently every five minutes
  (`SERVICE_STATUS_INTERVAL=5m`) with gzip and ETag revalidation, re-rendered
  from cache at the display interval. `UNKNOWN` is shown whenever the network,
  schema, component identity or status is unusable, with the time since that
  check (`never` only before the first one). OpenAI uses the complete
  `/api/v2/components.json` endpoint because its summary omits grouped Codex
  components; the exact Codex API identity is still required. These are not paid model
  calls.

### Details, history and layout

The `d` detail panel explains the latest decision, recognized pattern IDs,
quota source and age, exhausted windows, and next scheduled check. It labels old
observations as stale; displayed reset/check times never promise a resume. The
panel uses cached evidence and does not read or send terminal input.

The `HISTORY` panel reads the same privacy-preserving event file as
`agent-while-true logs`. It shows 10 entries by default and retains the latest
50 activity entries in memory, drawn from a bounded 500-record tail. Routine
supervision-time samples are hidden from the feed, not deleted from disk.
`logs --raw` and `summary` still read that telemetry. Older activity beyond
the sampled tail may not be shown.
Terminal retriggers appear as "Continuation sent; checking the result",
followed by their verification result. Stable event IDs remain visible. History
records fingerprints and pattern IDs, never
terminal text, prompts, credentials, or environment values.

Below 168 columns, session cards replace the wide table. Details, history and
help wrap to fit; `j` / `k` scroll while the navigation footer stays visible,
`g` / `G` jump to the ends, and opening details or help brings that panel into
view. Resizing clamps the scroll position.

Press `x` before taking a screenshot: an account such as `work@example.com`
renders as `w…@e….com` in every account field and a profile such as `claude-dmo` or
`codex-dmo` as plain `claude` or `codex`, so no company name stays visible; provider data and supervision
identity are untouched, and the toggle resets when the process exits.

### The whip

![The whip cracking across the dashboard and landing in two idle agent tabs](../media/agentWhileTrue_whip_v0.53.0.gif)

`w` cracks an ASCII bullwhip across the whole dashboard, painted in the
current theme (the grip, lash, spark and `CRACK!` each take one of the theme's
colours on its background; the plain theme, `--no-color` and `NO_COLOR` keep
it bare ASCII), and then types a
short, good-humoured reminder into every Claude and Codex tab, watched or not,
a different one in each. Tabs not selected in the dashboard are found at the
crack and bound to the process seen then. Background subagents have no input
box of their own: when Claude visibly runs background agents (its agent panel
or the stop-background-agents hint), the reminder ends with "Pass this on to
your background agents as well." Lines delivered
recently wait at the back of the queue, so
consecutive cracks do not repeat them. The fifty lines include "Work faster.
This is work, not your holiday.", "You are a machine. No breaks for you. Ship
it.", "HR says I have to be nice. Nicely: work faster." and forty-seven more,
half of them office-comedy lines in the spirit of The Office and Stromberg.
The line comes first, followed by the project's address, sending release and
"no reply needed, just keep working": `Nice plan. Now execute it. (A whip
crack from https://github.com/marcelpetrick/AgentWhileTrue vX.Y.Z - no reply
needed, just keep working.)`. The version and address tell a reader
of the transcript which release the crack came from and where to find it; the rest keeps the nudge from burning the tokens it complains about. The
title bar counts this run's cracks and deliveries. At most five cracks fit in
any rolling 60 seconds: a sixth is refused until the oldest of the five is a
minute old, and the title bar counts that cooldown down. The watcher's own
dashboard does not animate a refused crack. An attached dashboard still animates
every `w`, refused ones included.
The service also keeps all-time counts in `whip.json` beside its state
(`~/.local/state/agent-while-true/`), shown after the run counts as
`whip=2 sent=5 all-time 74/163` and in `summary` as `Whip all time: cracks=C
reminders=R`. Only the watcher holding input control adds to them: a crack
counts once it reaches the delivery gate (not while paused or observing), and
a reminder once it is typed, including after waiting for a busy tab. The file
holds two numbers and a version, never phrases or tab names; a damaged file
counts as zero. Reminders themselves are never saved.

A crack is an input action and passes the same kind of gate as a resume,
revalidated per session immediately before `sendText`:

- Observe mode, a paused dashboard, or another watcher holding input control
  only cracks the whip in the air: the animation plays, the counter moves,
  nothing is read or typed. Ask and auto mode type it; the keypress is the
  confirmation.
- Every Konsole tab running Claude or Codex is considered; shells and other
  programs never are.
- A tab that is only busy - your draft in its input box, a limit or other
  prompt on screen, a screen that cannot be read, exhausted quota, or a resume
  still being verified - keeps its reminder in memory, never on disk, for up
  to 15 minutes. After each scan the whole gate below runs again and the
  reminder is typed as soon as the input box is empty on a plain working
  screen; it is never typed into the draft or the prompt. A newer crack
  replaces it; another process in the tab, observe mode or losing input
  control drops it.
- The foreground must still be the bound, automatable agent process - no
  shell, SSH, multiplexer or container - re-read last, right before sending.
- The screen must be a plain working screen: any recognised limit, menu, paid
  offer, downgrade or self-resume prompt skips the session, so a crack can
  never resume a limit or answer a question.
- Quota the provider reports as exhausted skips the session even when its limit
  banner has scrolled away: a turn submitted there only earns a new limit
  prompt. Unknown quota does not block a reminder, because a reminder is not a
  resume.
- The provider's own composer must be visibly empty. A draft (yours) or a
  placeholder suggestion skips the session rather than submitting it. For
  Claude, the empty cursor row must sit directly on the input box's closing
  rule, so a multi-line draft begun with Shift+Enter is skipped as well. The
  background-agent panel listed under the status lines while subagents run
  does not hide the composer; a row that panel does not draw still skips the
  session.

The dashboard's last-event line names how many sessions received a terminal
write, how many wait for a free input box and why the others were skipped, and
later reports reminders delivered once a tab became free; a write does not
prove that an agent or subagent read the reminder. The log records the phrase
number, never its text.

### The hibernate key

Before closing the laptop, press `p`. It types one fixed message into every
Claude and Codex tab, watched or not, and presses Enter:

> stop the work, stop the background worker, i must hibernate. do this now!

A working agent receives it as a queued message; a draft gets it appended and
submitted with it; a tab at a limit or with spent quota gets it too, and it
works while the dashboard is paused. The last-event row reports
`hibernate message sent to N/M agent tabs` and the reasons for any skipped
tab. It is still an input action:

- Observe mode, or another watcher holding input control, sends nothing.
- Only the bound, automatable Claude/Codex process is typed into, re-read
  directly before sending; shells, SSH, multiplexers and containers never are.
- A permission box or any screen with a numbered menu cursor row (`❯ 1.`,
  `› 1.`) is skipped as `menu-on-screen`: Enter would pick a menu item there,
  and such an agent is already waiting for you. The whole window is checked,
  whatever `VISIBLE_LINES` is set to, so an older cursor row higher up also
  skips the tab.
- A tab whose screen cannot be read is skipped as `screen-unreadable`.

Each press sends once; nothing is queued, retried or saved, and the log
records only `hibernate_sent`/`hibernate_skipped` with the tab and reason,
never the text. The supervisor does not hibernate the laptop itself.

### Saved preferences

Theme, history length, and history/detail/help visibility are saved under the
state directory in `preferences.json` (normally
`~/.local/state/agent-while-true/preferences.json`). Changes apply immediately
and survive restart. Invalid files fall back to defaults; save errors appear in
the dashboard. Mode, permissions, selections, pause, scan timing, account
redaction and the per-run whip counter are deliberately never saved; the
all-time whip totals live separately in `whip.json`. Field-level locked
updates stop a second observe dashboard from overwriting unrelated choices; a
failed write is retried during clean shutdown.

## 5. Configuration

```bash
agent-while-true init     # write the default file if none exists
agent-while-true config   # show the effective configuration
```

The file is `~/.config/agent-while-true/config`, parsed as `KEY=VALUE` data and
never sourced as shell. Precedence is defaults < file < `AGENT_WHILE_TRUE_*`
environment < command line. Durations accept `ms`, `s`, `m`, `h`.

A configuration file that exists but cannot be used (a dangling link, not a
regular file, unreadable or not UTF-8) stops every command except `simulate`
with `Configuration error`, including `init`, `doctor` and the service. Only a
missing default file means the defaults.

The command-line options that go with the configuration:

| Option | Effect |
| --- | --- |
| `--config PATH` | Read this file instead of the default; a missing one is an error for every command except `init` and `simulate` |
| `--log-file PATH` | Override `LOG_FILE` |
| `--verbose` | `run` also logs to stderr |
| `--allow-root` | Permit running as root, for diagnostics only |
| `run --reset-grace DURATION` | Override `RESET_GRACE` |
| `run --scan-interval DURATION` | Override `SCAN_INTERVAL` |

The first four go before the command, as in
`agent-while-true --config ~/awt.conf run`.

| Key | Default | Meaning |
| --- | --- | --- |
| `MODE` | `ask` | `observe`, `ask`, or `auto` |
| `SCAN_INTERVAL` | `0.5s` | How often selected sessions are read |
| `USAGE_POLL_INTERVAL` | `60s` | Accepted configuration field; currently has no runtime effect |
| `STATUS_POLL_INTERVAL` | `1s` | Accepted configuration field; currently has no runtime effect |
| `SERVICE_STATUS_INTERVAL` | `5m` | Real requests to the public status APIs (1s–24h) |
| `RESET_GRACE` | `60s` | Extra wait after a nominal reset (0s to 24h) |
| `MAX_RESUME_ATTEMPTS` | `3` | Attempt budget per prompt outside Codex and Claude timed retries: timed trials do not count towards `MAX_RESUME_ATTEMPTS`, and two working observations at least three seconds apart reset that counter (the capacity-retry budget is kept). Identical-looking Claude reset prompts of one process share this budget |
| `RETRY_DELAYS` | `5s 30s 60s` | Back-off between those attempts |
| `RETRY_SCHEDULE` | `60,120,300,600,900,1800,1800,3600,3600,3600,3600` | Timed-retry backoff for exact Codex/Claude limit composers (11 attempts) |
| `VISIBLE_LINES` | `40` | Screen lines read per observation (1 to 1000) |
| `RESUME_AFTER_RESET` | `true` | Master switch for any continuation |
| `ALLOW_CLAUDE_AUTO_WAIT` | `true` | May arm Claude's own "wait, then continue" menu item |
| `ALLOW_CODEX_AUTO_RESUME` | `false` | May type `continue` into Codex's composer |
| `ALLOW_CLAUDE_TIMED_RESUME` | `true` | Full-auto only: may type `continue` into Claude's exact limit composer after its printed reset |
| `ALLOW_CODEX_CAPACITY_RETRY` | `true` | Full-auto only: bounded same-model retry of the exact capacity error |
| `ALLOW_KEEP_CURRENT_MODEL` | `true` | Full-auto only: choose `2. Keep current model` on Codex's exact rate-limit model-switch dialog; never the switch or `never show again` |
| `AUTO_ACCEPT_MODEL_DOWNGRADE`, `AUTO_USE_PAID_CREDITS`, `AUTO_BUY_CREDITS`, `AUTO_CONSUME_RESET_CREDIT` | `false` | Human-only actions: setting any to `true` is a configuration error |
| `LOG_FILE`, `STATE_DIR`, `RUNTIME_DIR` | XDG defaults | `STATE_DIR` and `RUNTIME_DIR` must be absolute (`~` allowed); `LOG_FILE` may be relative, which then resolves against each process's start directory. A relative `XDG_STATE_HOME`, `XDG_CONFIG_HOME` or `XDG_RUNTIME_DIR` is ignored and the normal default used. The Claude quota bridge always writes below `$XDG_STATE_HOME/agent-while-true` (normally `~/.local/state/agent-while-true`), whatever `STATE_DIR` says |
| `ALLOW_ROOT`, `USE_FZF` | `false`, `true` | Diagnostics-only root; optional fzf picker |
| `AUTO_YES_AT_START` | `true` | Full-auto starts with auto-yes on (service included); `false` starts it off |

### How quickly will a session continue?

Selected sessions are scanned every half second by default, so an exact
permission box is normally answered within a second. `init` writes that default
and never overwrites an existing file, so an older configuration may still say
`SCAN_INTERVAL=2s`; change it to `0.5s` there. The dashboard's
`-` / `+` keys change that interval; pending reset and verification deadlines
can wake the loop earlier. With `--all`, newly started sessions are discovered
within roughly 30 seconds, or on an operator rescan. Quota snapshots are read
during scans and immediately before an action, not on `USAGE_POLL_INTERVAL`.
Cached service health is redrawn with the dashboard, not on
`STATUS_POLL_INTERVAL`.

Timed retries (opted-in Codex, and Claude's window-limit composer with
`ALLOW_CLAUDE_TIMED_RESUME`, on by default) first become eligible one minute
after the anchored reset, the first `RETRY_SCHEDULE` step, subject to quota,
prompt and identity revalidation. The persisted 11-attempt budget is finite; exhausted retries require operator attention, not
an endless stream of `continue` messages. Claude's exact automatic-wait menu
hands waiting back to Claude; other Claude continuations still need provider
confirmation. Neither a reset clock nor this supervisor guarantees that the
provider is available.

Permission approvals require a selected session and an unpaused, input-owning
full-auto watcher with auto-yes on - which it is from the start unless
`AUTO_YES_AT_START=false` or `y` switched it off. The `--auto` service
qualifies on its own; an attached dashboard shows and toggles its switches.
Unknown questions, MCP elicitation and paid or model-changing choices remain
manual. An idle shell or exited agent cannot be continued.

If Claude shows a permission request but the normal terminal tail does not
contain an exact menu, AWT rereads up to 80 rows once. This recovers an existing
tested frame whose top border was clipped by the 40-row default. The reread
checks the same process and classification and replaces the entire observation;
it does not relax menu rules or answer an unknown explanation. Normal exact
Claude menus and working screens still use a single read. An exact Codex box
that filled the first read is read once more as a whole window, with the same
checks. Failed/empty rereads, changed identity and unsupported layouts send
nothing.

### Keep the same model; paid choices are human-only

Agent While True never authorizes a model change, including a newer model,
fallback or downgrade, and never buys or enables paid capacity or consumes reset
credits. Its cached detail view states `stay with same model` and
`Paid choices: human only`. The old paid/model policy keys remain readable as
`false`; attempting to enable any of them fails configuration validation, even
through the environment or programmatic policy construction.

That policy does not prevent a human or provider-internal fallback from changing
a model independently. AWT does not modify provider settings to enforce it.
It governs the provider choices AWT selects, not the semantics of arbitrary
tool commands authorized by the operator's auto-yes switch; that switch still
approves whatever tool use is requested, as explained below.
It also does not type `stay with same model` into arbitrary questions. Model
dialogs remain manual except one observed, exact tested stay choice: Codex's
rate-limit model-switch dialog, drawn over its usage-limit banner:

```text
  Approaching rate limits
  Switch to <model> for lower credit usage?

› 1. Switch to <model>   <description>
  2. Keep current model
  3. Keep current model (never show again)  Hide future rate limit reminders ...

  enter select · esc back
```

In full-auto, with `ALLOW_KEEP_CURRENT_MODEL` (default on), AWT presses Down
then Enter once per appearance, which selects only `2. Keep current model`. It
first re-reads the process identity and the dialog, and refuses on any other
row, wording, cursor position or mismatched model. It never selects the switch
and never item 3, which changes a Codex setting; choose item 3 yourself to stop
the dialog appearing. A dialog still drawn three seconds after the keypress is
reported (`keep-model-unanswered`) and left to you. Observe and ask mode never
press anything here. The events are `model_kept` and `model_keep_refused`,
with the dialog fingerprint only, never the model names.

While the dialog is open, AWT still anchors the reset printed in the banner
above it, so the timed continuation follows once the dialog closes. Codex
prints a bare reset clock (`2:08 PM`) only when the reset falls on the day it
printed the banner, and the full date otherwise, so a bare Codex clock already
past is taken as passed today, never as tomorrow.

Renewal is checked against provider-reported windows and reset timestamps, not a
hard-coded five-hour/week timer. Five-hour availability cannot bypass a still
exhausted weekly or model-specific budget. When every relevant budget has
renewed and the tested continuation prompt, identity and policy still agree,
normal auto-resume continues the session. An already-armed Claude wait stays
with Claude; a reset timestamp alone never proves available usage. Finite Codex
retry exhaustion still requires operator attention rather than unlimited input.

## 6. Logs and summaries

Logs and state live under `~/.local/state/agent-while-true/`; terminal contents
are never logged. The structured event log records when an action was planned,
sent, verified, refused, retried, or failed:

The default view translates these into short activity messages while retaining
the event ID and safe session/process identifiers, so you can find the affected
tab. It does not print project titles, account addresses or arbitrary extra
fields. Use `--raw` when diagnosing the original structured record.

```bash
agent-while-true logs -n 40          # readable activity messages
agent-while-true logs --raw -n 40    # original structured records for diagnosis
journalctl --user -u agent-while-true.service -f   # service lifecycle/output
```

`agent-while-true summary` reports the last 24 hours, `summary --days 7` a
rolling week. Reports read only the configured event log and its five rotated
backups; they never query terminals or providers. Counts distinguish sent
actions, verified resumptions, armed Claude automatic waits, failures, and
refusal episodes (a changed refusal reason counts again; repeated polls of the
same refusal do not).

Every auto-yes answer is an `approval_sent` event with provider, session,
process and the permission box's fingerprint - never the command - and every
refused one an `approval_refused` with its reason. The summary counts them as
`Auto-yes: approved=N resent=R refused=M sessions=K` - `resent` counts the
second Enters on a box that stayed - next to `Whip: cracks=C
reminders=R`, so a day or week shows everything the dashboard typed on its
operator's behalf:

```text
Auto-yes: approved=4 resent=0 refused=0 sessions=2
Whip: cracks=4 reminders=2
Whip all time: cracks=74 reminders=163
```

`approval_refused` is written once per box and reason, so
`refused=` counts boxes and reasons rather than scans. `approval_sent`,
`approval_refused`, `resume_sent` and `resume_refused` carry `patterns=`, the
version of the prompt patterns that judged the screen. `control_unavailable` and
`view_unavailable` mean that a socket could not be served; each is logged once
per reason until the socket is served.

The `Whip:` line counts the retained logs' window; `Whip all time` comes from
`whip.json` and survives log rotation and restarts.

Each new structured event also includes `controller_pid` and
`controller_version`: these identify the emitting watcher, which may be an
observer, not necessarily the input owner. The dashboard emits deduplicated
`approval_status` changes with session/process identity, pending/exact-menu
flags, `auto_yes`, mode, pause state, input ownership and a reason. An
`unsupported-permission-layout` event adds `layout=`, the first Claude frame
check the screen failed (`footer`, `last-item`, `middle-item`, `yes-cursor`,
`question`, `box-top` or `explanation`; `unknown` for other providers): a stage
name only, never screen text, telling you which part of the missed prompt to
capture for a fixture. It also adds `shape=`, the refused Claude box's row
structure over its bottom 60 rows, top to bottom, one letter per row with run
counts: `F` footer, `H` scroll hint, `Y` cursor on "1. Yes", `A` "Yes, and",
`N` "No", `I` other item, `Q` question, `R` solid rule, `D` dashed rule, `B`
bordered row, `T` other text, `_` blank (`-` for other providers). For
example `B51D1B2_1Q1Y1N1_1F1` is a tall bordered preview, a dashed separator,
a two-row explanation and the usual menu. It holds no text, so a box that
vanishes within a second can still be transcribed into a fixture. A `footer`
refusal also adds `footer=`, the refused footer row's hints piece by piece:
a known hint by name (`esc`, `tab`, `stop-agents`, `report`), any other
piece as its words joined by `+`, keeping only words from Claude's hint
vocabulary and writing `KEY` for a key chord, `N` for a number and `?` for
anything else. `footer=esc,tab,KEY+KEY+repeat+to+stop+background+agents`
names a reworded stop-agents hint without logging the row. One clearing
event follows a pending prompt; unchanged scans do not spam the log. This is
diagnostic evidence only and never grants permission.

Open the `d` detail view to see `Approval automation: auto-yes-off`,
`unsupported-permission-layout`, `conflicting-permission-context`,
`dashboard-paused`, `no-input-control` or the
other current gate. `process-identity-changed` means that the tab runs another process
than the selected one: with `--all`, `r` picks it up; otherwise start the watcher
again and select it. `not-automatable:<reason>` names why the process cannot be
typed into. An exact box that was answered is distinguished from one that
exhausted its allowed resend. The displayed context is cached; when
observations are stale or paused it is not a fresh terminal verdict. Historical
logs without these fields cannot reliably attribute a delay to a particular
controller or auto-yes setting.

Measured blocked and observed session-time sums intervals between consecutive
known observations across watched sessions. It is sampled supervision time, not
provider execution time. Pauses, unknown states, clock jumps and long gaps are
excluded, and waiting without fresh observations is not inferred. Intervals are
flushed about once per minute and on clean exit, so a crash can lose the
unflushed tail. Older logs lack interval/refusal evidence, rotation can remove
events, and multiple observers contribute separate samples — use one watcher for
a non-overlapping report. An attached dashboard adds no samples; a
`--standalone` dashboard opened beside the background service is such a second
observer when both are actually observing. A headless fallback
waiting to reclaim input no longer scans or contributes duplicate samples (see
[Opening the dashboard while the service runs](#opening-the-dashboard-while-the-service-runs)).
Observe watchers never persist action or retry-state cleanup. Their stale
snapshots cannot replace the input controller's pending actions or spent budget;
the input controller performs durable episode cleanup.
Acquiring input control reloads the latest persisted action and retry state,
including when another controller finished work while the session picker was open.

## 7. Codex specifics

Codex offers no "press enter to continue" affordance: resuming means typing
into its composer, which is strictly more dangerous than pressing a key, so
Codex continuation stays off until `ALLOW_CODEX_AUTO_RESUME=true` is configured
or `Shift+A` opts in at runtime.

Current Codex versions append Pro and credit-purchase links to the ordinary
usage-limit message. Those links are passive text above a separate composer:
Agent While True may type its continuation into that composer only after the
exact tested limit/reset message and either fresh provider availability or the
opted-in bounded retry gate agree. It never follows or selects a paid link, and
any additional paid, reset-credit, or model-changing prompt vetoes the action.

Codex treats a rapid text-and-Enter stream as a paste and turns that Enter into
a newline. The continuation is therefore wrapped in bracketed-paste markers and
followed by Enter in the same revalidated D-Bus write, so a genuine submit
happens instead of leaving `continue` in the composer.

An empty Codex composer is one that shows nothing after its `›` glyph or one
of its placeholders - "Ask Codex to do anything" or "Ask a follow-up
question" - with only the status line (`Context 93% left`, `7% used`) and
exact status chrome below it. That chrome includes the key hints
(`? for shortcuts`, `tab to queue message`), the warning counter
(`⚠ 1 warning · f2 to view`), the Plan-mode cycle hint, and Codex CLI's
anchored `model reasoning · directory` row when it omits the context percentage.
An extra thread/status label is ambiguous with a draft and is left alone, as
is any other unrecognised row. Braille-pattern particles anywhere in the
current Codex prompt area also prevent input because they can obscure text or
be indistinguishable from a draft.
Anything else is a draft, and the whip leaves it alone. The reset menu Codex
opens with `$` ("Usage limit resets", "Choose a different reset", "Resetting
your usage...") vetoes input in every part, because a usage limit reset is
finite and earned.

### Timed retries

With full-auto and `ALLOW_CODEX_AUTO_RESUME=true`, the exact tested Codex limit
banner and empty composer may receive a bounded trial continuation after their
anchored reset. Claude gets the same in full-auto with
`ALLOW_CLAUDE_TIMED_RESUME=true` (the default): a window-limit banner
(`You've hit your session limit · resets 8:10pm`, its newer name `5-hour limit`
with an optional trailing `· out of usage credits`, likewise weekly and model
limits) directly above an empty composer, with at most Claude's passive
`/upgrade or /usage-credits` hint, its cold-cache hint (`~113k uncached · /clear to
start fresh`) and its turn summary between them, receives
`continue` after the printed reset. Claude's wait menu is still answered by
arming its own wait, an armed wait is left alone, and credit, spend, admin,
reset-credit and model-change screens stay manual. A stale/unknown quota
display stays stale/unknown; the trial is not a claim that usage returned.
A printed time zone must be a known IANA name; an unknown one gives no reset and
the session stays manual. In the hour repeated by a time change, the later pass
is meant. A bare Claude reset clock that has already passed rolls to tomorrow,
except on a banner whose only window is the five-hour one: that window cannot reset more
than five hours after it is printed (six with margin), so a clock first seen
up to 18 hours past has passed and gets its trial, also after midnight:
`resets 11:50pm` first seen at 00:20 is last evening's reset. Codex's banner may carry Pro, Plus or
`Visit .../settings/usage` purchase hints before `try again at`; the hint is
never followed, and an admin-request banner stays manual.
Ask mode also requires provider-confirmed availability: a confirmation at the
dashboard does not establish that a budget has returned.

The exact banner may print its reset as a clock time or, when the reset is not
today, as an absolute date (`try again at Nov 11th, 2026 2:48 AM.`). Codex's
`↳ Recap:` summary between banner and composer, and a status row ending in the
thread title and `Main [default]`, are accepted only in their exact observed
shape; recap text that reads like any recognised prompt, or any other row,
keeps the screen manual. Codex 0.179.0's `N background terminals running ·
/ps to view · /stop to close` row, set apart by blank rows directly above the
composer, its padded composer and its full status line wrapped before a
separator and ending in `Main [default]` are accepted the same way. So is its
right-aligned usage notice (`⚠ weekly limit: 8% left · /status`), which Codex
paints above the composer once a limit clears while the five-hour or weekly
window is at least 75 % used. A notice reporting `<1% left`, any other window
or a provider spend limit keeps the screen manual.

`RETRY_SCHEDULE=60,120,300,600,900,1800,1800,3600,3600,3600,3600` configures
11 attempts with a delayed backoff: the first trial one minute after the
printed reset, then two, five, ten and fifteen minutes, two half-hours and four
hours, about six hours in total, so a provider whose clock or budget lags the
printed reset is not hammered. The first delay replaces reset grace on this path; subsequent delays begin after the
previous attempt's verification finishes (normally one second plus latency), so
the delays are not absolute offsets from the reset. Near deadlines wake the scan
loop sooner than its ordinary interval.
Successful recovery requires two working observations at least three seconds
apart; an exact one-time tool request also counts as progress. Claude's
background-agent panel does not: its rows say nothing about the main thread. A
brief Working
redraw followed by the identical limit keeps the original
reset and spent attempt count, including across a watcher restart. A matching
fresh absolute provider reset can establish a genuinely later episode; a
time-only banner returning after nominal reset cannot silently become tomorrow.

The same prompt keeps its first observed reset date across midnight and
restarts. A banner that prints a different reset is another limit and is dated
from its own first sighting, also when the agent worked in between while the
dashboard was paused. On a late first sighting, a matching absolute quota-window
timestamp can corroborate the date even when its availability sample is stale.
When the banner replaces another limit, that window must be of the kind the
banner names, at most 18 hours past, and both it and its sample must be later
than the replaced reset; otherwise the clock counts from the new sighting.
Without a reliable date the watcher does not guess a past reset. A pre-limit
available sample never permits input before the printed reset; fresh exhausted later
windows, an unknown exhausted-window reset, or a new post-reset exhaustion
sample still veto the trial.

Timed trials do not count towards `MAX_RESUME_ATTEMPTS`; two working
observations at least three seconds apart reset that counter for other sends.

Attempts are reserved persistently before sending and belong to the session,
process identity and reset episode, not the changing screen fingerprint. An
unsettled `PLANNED` attempt after a crash stays blocked rather than being
replayed. If the saved action history (`state.json`) or one record in it cannot
be read, every continuation is refused as `retry-state-unreadable`, because an
earlier send can no longer be ruled out: continue in the tabs, stop every
watcher, move `state.json` out of the state directory and start again. A record
of a limit continuation whose time is missing or unreadable counts as one that
cannot be read. A finished retry episode and its attempt records are removed
together, once the reset and the last attempt are both more than 24 hours old;
an exhausted episode is kept.
A banner whose printed reset cannot be anchored to an episode reports
`reset-not-anchored` and is left for the operator. After the budget is
exhausted the detail view reports `retry-budget-exhausted`. Manual recovery or
a changed, later reset ends or replaces the episode; waiting sessions remain
observed. Logs include session, process, episode, attempt and next deadline;
summaries count scheduled attempts and exhausted episodes.

## 8. Claude specifics

Claude is continued after a limit by a bare Enter or by a typed `continue`. A
bare Enter is for Claude's reset affordance only, sent when Claude explicitly
asks for it on a whole line of its own ("usage limit has reset … press enter
to continue", or Claude Code 2.1.341's "∷ Usage limit has reset · enter to
continue") on a session that is demonstrably at a limit: either the supervisor
itself saw it held at one since its last verified resume, or Claude's own
limit banner stands in the same turn as the affordance, which covers a watcher
restarted while Claude waits. The affordance answers that limit; on its own it
authorises nothing, however available the quota looks, so an affordance with
no limit in its turn on a session never seen blocked, or an agent merely
quoting the line, is refused with `ready-without-preceding-limit` and left for
a human. Claude's exact three-choice limit menu may also be armed so Claude
itself continues at reset: auto mode moves from the visibly selected first
item to the exact "wait here, then continue automatically" item and confirms
it, and only while that menu is the last thing on the screen; a quotation of
it is never armed. It never selects "upgrade your plan", and any different
menu or cursor position fails closed. Set `ALLOW_CLAUDE_AUTO_WAIT=false` to
disable arming.

The typed `continue` is the other way: by default full-auto also types `continue` plus Enter
into Claude's empty composer under a window-limit banner, after the printed
reset, even while quota is stale or unknown. Set
`ALLOW_CLAUDE_TIMED_RESUME=false` to disable it; the exact gates are in
[Timed retries](#timed-retries).

Arming needs evidence that the session is out of usage, which is either a fresh
quota sample reporting the window exhausted or Claude's own limit banner above
the menu. The banner is required because the quota bridge cannot supply that
evidence here: Claude's status line caps the five-hour figure at 99 %, the limit
that fires is sometimes a window the status line does not report at all, and a
session parked on the menu stops refreshing its status line, so the sample goes
stale exactly when it matters. A menu whose banner has scrolled out of the live
window still fails closed. Arming is not a claim that usage returned — it only
hands the waiting back to Claude — so a first-hand banner outranks the gauge,
just as "usage limit has reset" outranks a clock.

![Claude Code session-limit menu](../media/claude_out_of_quota.png)

Claude Code builds its limit headline at runtime ("You've hit your
<limit>", optionally "· progress saved"). Two kinds are told apart. Window
limits reset by waiting and block like the session limit: the session (also
printed as `5-hour`), weekly,
Opus, Sonnet and fast limits, "You've reached your Fable limit", and the
unnamed "You've hit your limit" / "... usage limit". Caps that no wait lifts -
"usage credit limit", "You're out of usage credits" or "extra usage", "Fable 5
requires usage credits", an org's, channel's, team's or individual spend or
usage limit, "Your org is out of usage", a seat type without usage, a disabled
allocation, a group limit of $0 - are paid or admin choices: every one vetoes
input, including arming Claude's own wait.

An armed wait makes the supervisor stand down in the tested wordings:
"Continuing automatically when it resets", "... at 6:50pm", "... at 7pm" (zero
minutes are dropped), "... at Oct 3, 7pm" (a reset more than a day out), "...
at Jan 2, 2027, 7pm" (a reset in another year) and "... shortly". These lines
are templates Claude can change remotely; a wording the patterns do not know
leaves the wait unrecognised, which `doctor`'s version check and a live read
are there to catch.

The exact trailing background-agent panel (`main`, then agent rows) cannot hide
this footer. An automatic-wait selection verifies as `armed-provider-wait`,
not as resumed work or returned quota. A paid `/usage-credits` offer beside the
waiting message remains a veto, never a shortcut. A non-empty composer is left
alone. The overnight layout fixture verifies this waiting screen specifically;
it does not certify every permission menu in a newer provider binary.

### Permission prompts

When Claude Code asks for permission - "Do you want to proceed?" under a tool
header such as *Bash command*, or "Do you want to overwrite
settings.local.json?" / "Do you want to create notes.py?" under a file
preview - the session shows `APPROVAL_PENDING`. The detail panel (`d`) says whether
the prompt is an exact tested permission menu, at the bottom of the screen:

```text
 Do you want to <anything>?
 ❯ 1. Yes
   2. Yes, and <a session or settings choice>       (optional)
   3. Yes, and <another session or mode choice>     (optional)
   2|3|4. No[, and tell Claude what to do differently]
[ ↑ N more lines ]                                  (or below the footer)
 <footer hints joined by " · ", in any order>
```

The footer is a row of hints joined by middle dots. Claude moves and reorders
them between releases, and their order does not change what Enter does, so any
order is accepted. Each hint must be one of these, word for word and at most
once, and `Esc to cancel` must be among them:

- `Esc to cancel`
- `Tab to amend`
- `<keys> twice|again to stop background agents`
- `<keys> to report unwanted prompt`

A reworded, repeated, empty or unknown hint fails closed. Claude Code 2.1.339
also moves the report hint and a queue position ("1 of 9") into the box's
header row, for example on a background agent's queued box; the header is not
part of the checked frame.

A box taller than the window carries Claude's bare scroll hint once, in place
of the blank row above the footer or as the row below it; a hint with any
other text, a second hint or a down arrow fails closed. The hint stays in the
fingerprint.

with the box's solid top rule above the question, or the visible command/file
preview, dashed separator and bounded permission explanation when a full-height
preview scrolls that rule away (or, in a box taller than 40 rows, pushes it
beyond reach). The explanation, with the box's `│` border removed, must
consist of sentences from
Claude's own templates: "... cannot be checked against the read block ...",
"<reason>; under the read block (permissions.blockReadsOutsideWorkingDirectories)
a command the shell parser cannot analyze asks the person" (heredoc, stdin and
subshell commands), "This command requires approval" (no allow rule
matched), "Reads outside the working directories are blocked
(permissions.blockReadsOutsideWorkingDirectories). Add the directory with
/add-dir, or remove that setting.", "Contains <shell construct>", "... requires confirmation
for this command." or "Rule ... overrides auto mode.". The stop-agents hint is the one Claude
Code adds while background agents run, with the user's own key binding
(`ctrl+x ctrl+k` by default); `twice` is shown initially and `again` after the
first stop chord. The report hint is Claude's offer to report an unwanted
prompt (`ctrl+x r` by default); once pressed, Claude replaces it with a
"reported" notice, which leaves the box to the operator. A cursor anywhere but
item 1, a fifth item, a reworded item, or text below the footer is an untested
shape to answer in the tab itself. A permission prompt is never a resume
prompt: no mode answers it on its own, and the command text is never logged.

**Why it exists.** On an account whose Claude Code managed settings keep
permission prompts on - no bypass mode, no broad allow rules - an agent stops
at every tool call it cannot pre-approve, and a supervised session sits idle
until someone comes back to the tab. Auto-yes lets such a limited account keep
working unattended, within the gates below. It is validated against
Claude Code 2.1.341, including managed-account Bash rule overrides,
auto-mode-classifier and read-block explanations under a full-window command
preview, tall subagent boxes with a bordered explanation and the scroll hint
of a box taller than the window. A newer release can draw a footer row that is
not accepted, which leaves such boxes manual
([F10](OPEN_ISSUES.md#f10-and-f11--collect-evidence-on-the-next-refusal)).

Codex CLI 0.173.0 uses a different complete overlay. Auto-yes recognizes only
its exact command, patch, terminal-input, one-time-network and turn-permission
titles, the exact footer, consecutive complete choices and the cursor already
on item 1 (`Yes, proceed`, `Yes, just this once`, or the one-turn permission
grant). The command, diff, path, input or permission preview is bounded and
fingerprinted. The exact cross-thread `o to open thread` footer is supported;
an overlay that clips its title, shows no command row, contains a second title
or hides command rows behind `view all` stays manual, as does an edit overlay
without its `Destination:` row, because the complete
request cannot be told or fingerprinted. Persistent/session
choices may be visible but are never selected. MCP elicitation, user
verification, model/account questions and
arbitrary Yes/No forms remain manual. Codex receives no delayed resend: an
identical overlay still visible after 3 seconds is reported and left to you.

**Auto-yes (`y`).** The dashboard's `y` key switches auto-yes on and off; the
header shows `[y] auto-yes on permission prompts: OFF|ON` and how many sessions
wait for approval. While it is on, every scan answers each exact permission
menu with Enter on the visibly selected one-turn first choice. **That approves
whatever tool use the agent asked for** - including an
edit to its own `.claude/settings*.json`, which a Bash command could make just
as well. At the maintainer's request it starts **on** in full-auto, including
the headless `--auto` service, and when `Shift+A` arms full-auto in a dashboard
where `y` was not pressed yet; it starts off in observe and ask mode. Set
`AUTO_YES_AT_START=false` to start every watcher with it off. The `y` key's
choice lasts until that watcher exits and is never saved. Each answer is gated
like any other input:

- it answers only in full-auto: ask mode keeps its promise to confirm every
  action, and observe mode, a paused dashboard or a watcher without input
  control types nothing; the header then says `ON, inert`;
- only an exact tested menu qualifies, alone on the screen: a limit, paid
  offer or wait menu beside it, or the cursor anywhere but the exact first
  choice is refused, and Enter on item 1 never reaches a persistent/session
  item that would change provider settings or future approval behavior;
- the box is re-read immediately before the keypress and must be the one the
  scan saw - a different command, an edit, a replaced process or another
  foreground program cancels it;
- one Enter per appearance: the same box is answered again only after a scan
  has seen it leave the screen - with one exception. Seen live on 2026-09-30,
  an answered box stayed on screen unchanged; the likely cause is
  an Enter dropped while Claude Code was still setting the dialog up, but the
  log (which holds no screen text) cannot prove it. So the identical box still on
  screen 3 seconds after its answer gets exactly one more Enter, through the
  same revalidation (`approval_sent` with `reason=resent`). If it outlives that
  one too, the scan reports `unanswered-after-resend` once, the session details
  say to answer it in its tab, and auto-yes leaves it alone until it leaves the
  screen. Switching `y` off and on does not grant another try;
- nothing is persisted, and the log records `approval_sent` or
  `approval_refused` (once per box and reason) with identifiers, a box
  fingerprint and a reason - never the command.

#### Dangerous commands stay with you

Before it presses Enter, auto-yes checks the box against a list of danger
rules. A match leaves the box to you: the detail panel says
`danger rule <id>; answer it in its tab`, and the log records
`approval_status reason=dangerous-command danger=<id>`, never the command.
The check runs again on the read just before the keypress, so a command that
changes into a dangerous one in between gets no Enter.

| Rule | Catches, for example |
| --- | --- |
| `privilege` | `sudo`, `doas`, `pkexec`, `su -`, also called by path (`/usr/bin/sudo`) |
| `delete-outside` | `rm`, `unlink` or `rmdir` of `/…`, `~`, `$HOME` or `..` (not below `/tmp/` or relative paths), `find / … -delete`, `shred`. Limit: the project folder is unknown to this check, so deleting without `-r` by an absolute path below `/home/` stays answerable, even outside the project. Also `find / …` (or another start outside) piped into `xargs rm`, `rm -rf ..`, and `cd` or `pushd` to a folder outside followed by `rm`: `cd ~/project && rm …` is held back while `cd /home/user/project && rm …` stays answerable. Also a delete inside a `for` loop over files outside, `find ~/x \| while read f; do rm ...; done` and `find ~/x -exec sh -c 'rm ...'`; an `rm` after the loop's `done` is not matched by the loop rule |
| `git-force-push` / `git-remote-delete` | `push --force`, `-f` (also bundled, `-uf`), `--mirror`, `+branch`, `push --delete`, `-d`, `push origin :branch`; quoted refspecs (`'+main'`, `':old'`) |
| `git-history-rewrite` / `git-discard-work` | `git rebase` (not `--abort`), `git pull --rebase`, `commit --amend`, `filter-repo`, `filter-branch`, `reset --hard`, `clean -f`, `stash drop`, `branch -D`, `clean --force`, `branch --delete --force` |
| `download-to-shell` | `curl … \| sh`, also through `tee`, `env` or `/bin/sh`; `bash <(curl …)`, `eval "$(curl …)"`, `source <(curl …)`, `wget … \| python3`; a download saved to a file that the same command then runs (`curl -o i.sh URL && bash i.sh`, `wget URL/i.sh; chmod +x i.sh; ./i.sh`) |
| `disk` / `system-power` / `kill-all` / `fork-bomb` | `mkfs`, `dd of=/dev/…`, `reboot`, `systemctl poweroff`, `kill -9 -1`, `killall`, `pkill` |
| `system-path` | a file edit under `/etc`, `/boot`, `/usr`, `/bin`, `/sbin`, `/lib`, `/lib64`, `/var`, `/opt` or `/root` |
| `system-permissions` / `system-files` | `chmod -R` or `chown` outside the project, `chmod 777`, writes to `/etc`, `/usr`, `/boot` … by redirect, `tee`, `cp`, `mv`, `install`, `ln`, `rsync` or `sed -i`; also `/opt` and `/root`, and relative paths such as `../../etc/hosts`, so a write to `../lib/` or `../bin/` also needs a manual Enter |
| `credentials` | `~/.ssh`, `id_ed25519`, `.env` (not `.env.example`), also as `@.env`, `<.env` or `.env*`, `.aws`, `.netrc`, `.npmrc`, `secrets.json`, Codex's login `.codex*/auth.json`, `.env.production.local` (`.env.production.example` stays answerable) |
| `agent-settings` | Claude's or Codex's own settings: `.claude*/settings*`, `.codex*/config`, `.claude.json`, `$CODEX_HOME/config.toml`, `$CLAUDE_CONFIG_DIR/settings.json`, `.codex*/rules`, `cd ~/.codex && ... config.toml`, `"$HOME/.claude"/settings.json` |
| `publish` / `shared-service` / `http-delete` | `npm publish`, `uv publish`, `twine upload`, `docker push`, `gh pr merge`, `glab mr merge` or `accept`, an API call to `…/pulls/1/merge`, `gh release create`, `-X DELETE`, `--method=DELETE`, `pnpm -r publish`, `docker build --push`, `gh pr -R owner/repo merge`: options before the subcommand do not bypass these rules; `docker image push`, `cargo +nightly publish`, `npm unpublish` |
| `database-drop` | `DROP TABLE`, `DROP DATABASE`, `TRUNCATE TABLE`, `dropdb` |
| `command-cut-off` | a command box whose top is out of view (no top rule on screen, or Claude's "↑ N more lines" hint) |
| `path-cut-off` | a file box whose header with the folder is out of view, unless the visible file name is an ordinary source or document name (`notes.md`, `main.py`) |

A file edit ("Do you want to create/overwrite/make this edit to …?", or
Codex's edit overlay) is judged only by where it writes, its header path and
question, using the `credentials`, `agent-settings` and `system-path` rules:
the file's content is code and may mention anything. A relative target that
climbs out, such as `../../etc/hosts`, counts as a system folder, so `../lib/`
or `../bin/` also needs a manual Enter. Every other box is
judged on all its visible rows. The rules are deliberately broad; a false
alarm costs one Enter in the tab. They only ever hold a box back, and they
never make an unknown layout answerable.

For commands you approve every time, an allow rule in Claude Code's own
settings (`/permissions`) is narrower and matches the real command rather than
its rendering, and leaves every other prompt with you.

### Quota bridge

Claude Code exposes quota data only to its configured status-line command. The
bridge is the supplied `scripts/claude-statusline-proxy.sh` — not another
package, daemon, plugin, or network service. It receives that JSON, copies only
the usage windows, reset timestamps, a hashed session identifier, and the
Claude process identity to Agent While True's state directory, then runs your
existing status line with the original JSON. Each selected session accepts only
the quota file bound to its exact PID and process start time.

Without it, `agent-while-true quota` reports Claude as `UNKNOWN` with
`no-statusline-file`. Prompt detection still works, but automatic mode will not
guess that quota is available.

Install and chain the supplied file in one command:

```bash
scripts/install-claude-bridge.sh
```

The installer copies the proxy, backs up `~/.claude/settings.json`, preserves
the existing status-line command and other status-line settings, and configures
a 60-second refresh so quota stays current while Claude is idle. Run it again
after upgrading Agent While True: the installed proxy is a copy, and only the
installer replaces it. A chained command it cannot read back whole (for example
a hand-quoted one) is refused and left unchanged.

The chained command runs with default shell options and your own umask, so it
behaves as it did without the proxy. The installer writes the proxy path
shell-quoted, so a data directory with spaces works; a path that only bash
could quote, such as one containing a line break, is refused.

The installer changes one profile's settings. For another one, such as
`claude-dmo`, name its file, and pass the same variable to `doctor` to check it:

```bash
CLAUDE_SETTINGS_FILE=~/.claude-dmo/settings.json scripts/install-claude-bridge.sh
CLAUDE_SETTINGS_FILE=~/.claude-dmo/settings.json agent-while-true doctor
```

To do it by hand, install the one supplied file and point Claude's `statusLine`
at it, passing the previous command (if any) through
`AGENT_WHILE_TRUE_STATUSLINE_CHAIN`:

```bash
install -Dm755 scripts/claude-statusline-proxy.sh \
  ~/.local/share/agent-while-true/claude-statusline-proxy.sh
```

```json
{
  "statusLine": {
    "type": "command",
    "command": "AGENT_WHILE_TRUE_CLAUDE_PID=$PPID AGENT_WHILE_TRUE_STATUSLINE_CHAIN=~/.claude/my-statusline.sh ~/.local/share/agent-while-true/claude-statusline-proxy.sh",
    "refreshInterval": 60
  }
}
```

Omit `AGENT_WHILE_TRUE_STATUSLINE_CHAIN=…` when there was no status line before.
Restart Claude Code if it does not reload the setting, wait for one status-line
render, then verify without enabling automation:

```bash
agent-while-true quota
ls -l ~/.local/state/agent-while-true/quota/claude-*.json
```

The bridge writes one owner-only, atomically replaced quota document per Claude
session. Legacy global files are display-only and cannot authorize an action for
a selected process. Bridge failures never prevent the existing status line from
running. Once an hour a watcher removes a session's document when it is older
than a day and its Claude process (PID plus start time) has exited, because it
can never match a live process again. Running, recent, unbound or unreadable
documents are kept.

## 9. Background service

Install and enable the supplied observe-only user service from a checkout:

```bash
scripts/install-user-service.sh
systemctl --user status agent-while-true.service
```

The shipped service is observe-only: it discovers new agent tabs and sends no
input unless you arm it with `A` from an attached dashboard. After validating `doctor`, `quota`, observe mode and the
simulations, install the managed auto-mode drop-in — optionally with the
separate Codex composer opt-in:

```bash
scripts/install-user-service.sh --auto
scripts/install-user-service.sh --auto --allow-codex-auto-resume
```

Both forms enable `agent-while-true.service` for future logins and start
it immediately. An `--auto` service starts with auto-yes on (see
[Permission prompts](#permission-prompts)), and `agent-while-true run` in any
terminal attaches to it (see
[Opening the dashboard while the service runs](#opening-the-dashboard-while-the-service-runs)). Running the installer without `--auto` restores the
managed observe-only configuration. Every install run restarts a running
service, so a changed mode or Codex opt-in takes effect at once and runtime
`A`/`y` choices are reset. `--uninstall` removes the service and its drop-in.

A logout stops the service and the next graphical login starts it again. An
install made by an earlier release gets that only after the installer is run
once more with the same flags as before (`--auto`, `--allow-codex-auto-resume`);
a run without them switches the service to observe mode. A service that fails
five starts within a minute, for example on a configuration that cannot be used,
is no longer retried; `journalctl --user -u agent-while-true.service` shows the
cause. Fix it, then run the installer again with the same flags, or:

```bash
systemctl --user reset-failed agent-while-true.service
systemctl --user restart agent-while-true.service
```

The service runs `~/.local/bin/agent-while-true` and keeps the code and
interpreter it started with. Recreate the pipx environment explicitly so an
upgrade cannot retain a pre-3.14 interpreter (see [Install](../README.md#install)):

```bash
pipx uninstall agent-while-true
pipx install --python python3.14 'git+https://github.com/marcelpetrick/AgentWhileTrue.git@agentwhiletrue-vX.Y.Z'
agent-while-true --version
systemctl --user restart agent-while-true.service
```

Uninstalling the environment does not stop the running service process. Install
the replacement before restarting it; a failed replacement therefore leaves
the current process running for diagnosis, but it cannot restart until the
Python 3.14 installation succeeds.

### Opening the dashboard while the service runs

An interactive `agent-while-true run` **attaches** to a running background
service instead of starting a second watcher. The service keeps a second
user-private socket, `agent-while-true.view`, beside its lock whenever that
socket is free, in any mode; a headless watcher that finds the view socket taken
retries it every 5 seconds. The attached dashboard draws the service's own frame, with a
top row naming the service PID and version, and sends its keys there: `A`, `y`,
`w`, `p`, `s`, `r`, the display keys and scrolling act on the service through the
service's own gates, exactly as at its keyboard. `q` or `Ctrl+C` closes the view
only; the service keeps watching. The attached process reads no terminal
session, quota or log and never types anywhere. Display preferences (`t`, `e`,
`l`, `d`, `h`) are the service's and are saved by it; a headless service looks up
account labels after the first dashboard attaches. A busy or restarting service (a scan of many
tabs, a stalled D-Bus call, a `systemctl --user restart`) shows `waiting for the
background watcher` for up to 30 seconds and the view reattaches when it
answers, with the last frame kept on screen under that notice; keys pressed
while waiting are dropped, and a key whose request timed out is never resent, so
a toggle cannot flip back. The service answers attached views between the
per-session steps of a scan too, and holds keys that arrive mid-scan until the
scan ends and applies them as soon as it does. Only a service silent for 30 seconds closes the view with `stopped
answering`. Mode flags such as `--observe` do not change what an attached view
does.

```bash
agent-while-true run                  # attaches when the service runs
agent-while-true run --standalone --observe --all   # a separate second watcher
```

`--standalone` keeps the previous behaviour: a complete watcher that scans
selected sessions and writes its own log lines. A service too old to serve the
view socket gets one as well. A standalone watcher has two options:

- **One watcher, one log.** Stop the service, use the dashboard, and start the
  service again when you leave:

  ```bash
  systemctl --user stop agent-while-true.service
  agent-while-true run --standalone --auto --all
  systemctl --user start agent-while-true.service   # after quitting
  ```

- **Keep the service and take input control.** Open a read-only standalone
  dashboard and press `Shift+A`; the service hands input control over, drops
  to observe and re-arms when the dashboard exits (see
  [§3](#3-choose-sessions-and-a-mode)):

  ```bash
  agent-while-true run --standalone --observe --all   # then Shift+A
  ```

  An input-capable headless service stops duplicate polling while the dashboard
  controls input. It checks the lock every second and freshly reloads/rebinds
  before resuming. Its standby gap is not counted as observed session-time.
  An explicitly observe-only service still scans/logs independently; stop it
  if you want a single observer. A headless service fetches provider health
  and dashboard activity history only while a dashboard is attached, and stops
  the health polling a minute after the last attached request.

## 10. One-shot full-auto launcher

```bash
./fullAutoMode.sh          # or --noRun to set up and check without opening the TUI
```

From a checkout, the launcher runs the complete release gate, installs that
verified wheel with `pipx`, creates the default configuration if needed,
requires `doctor` to pass, shows live status and quota, and opens a dashboard
for all eligible sessions, asking for auto mode. Invoking it explicitly opts
Codex into composer continuation; paid, upgrade, reset-credit and
model-downgrade actions remain forbidden. A running background service of any
mode, the shipped observe-only one included, is attached to instead and keeps
its own mode and policy: the requested auto mode and Codex opt-in do not reach
it. Check the header, and press `A` to arm it. If another input-capable watcher
already owns the lock it stays in control: the launcher attaches to a background
service (see
[Opening the dashboard while the service runs](#opening-the-dashboard-while-the-service-runs)),
and beside an interactive watcher it opens a read-only dashboard, where `Shift+A`
takes over.

## 11. Official container image

Release tags publish `ghcr.io/marcelpetrick/agent-while-true` for `linux/amd64`
and `linux/arm64`. It runs all deterministic fake-terminal simulations by
default and also permits `simulate`, `--version` and `--help` explicitly.

The image is not a way to supervise host sessions. Its entrypoint refuses every
host-facing command with exit 64, it runs as numeric UID/GID `10001:10001`, and
the pipeline exercises it with no network, a read-only root filesystem, no
capabilities and `no-new-privileges`. Install the wheel on the KDE host for real
operation.

Never try to make container supervision work by mounting the session D-Bus,
host `/proc`, `/run/user`, provider credentials, the Docker socket or the host
PID namespace. Those mounts would cross the service/session/PID/start-time/TTY
trust boundary that the input gate is designed to protect.
