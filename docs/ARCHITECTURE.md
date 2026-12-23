<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Agent While True architecture

This document describes the implemented architecture. It uses the C4 model to
move from the surrounding systems to the runtime components, followed by the
safety-critical action flow. The diagrams use standard Mermaid flowcharts so
they render on GitHub without a C4-specific plugin.

## System context

Codex model-capacity recovery is a separate terminal state, not a quota episode.
Its exact screen proposes same-model `continue`; full-auto policy requires fresh
available quota and the normal final identity/prompt checks. A durable
`capacity-` process/session key retains spent attempts even after success or
record expiry. Two working observations at least three seconds apart verify
recovery. Only the watcher that sent the action credits its capacity counter;
the total combines initial permissions and verified budget/capacity recoveries.

```mermaid
flowchart LR
    user["Person<br/>Desktop user"]
    awt["Software system<br/>Agent While True<br/>Observes quota and safely resumes blocked agents"]
    konsole["External system<br/>KDE Konsole<br/>Session discovery, bounded screen reads, guarded input"]
    codex["External system<br/>Codex CLI<br/>Terminal prompts and local rollout quota data"]
    claude["External system<br/>Claude Code<br/>Terminal prompts and status-line quota data"]
    openai["External system<br/>OpenAI Statuspage<br/>Codex API component health"]
    anthropic["External system<br/>Claude Statuspage<br/>Claude Code and API component health"]

    user -->|selects sessions, chooses mode, reviews history| awt
    awt -->|reads sessions; conditionally sends exact input| konsole
    konsole -->|hosts| codex
    konsole -->|hosts| claude
    codex -->|local process and rollout evidence| awt
    claude -->|local process and status-line evidence| awt
    openai -->|public JSON status| awt
    anthropic -->|public JSON status| awt
```

Agent While True does not call paid model APIs. Provider quota, public service
health, and terminal prompt state are separate evidence sources.
OpenAI health reads `/api/v2/components.json`: its summary endpoint omits
grouped Codex components. The exact Codex API identity is required; unrelated
API, desktop or aggregate health never substitutes for it. No single
source authorizes input by itself.

## Containers

```mermaid
flowchart TB
    user["Desktop user"]
    systemd["systemd user service<br/>Optional background lifecycle"]

    subgraph awt["Agent While True"]
        cli["CLI and TUI<br/>Python<br/>Commands, selection, modes, dashboard"]
        supervisor["Supervisor<br/>Python<br/>Observation and action state machine"]
        adapters["Terminal and provider adapters<br/>Python<br/>Konsole, Codex, Claude"]
        quota["Quota readers<br/>Python<br/>Codex rollout / account RPC and Claude bridge files"]
        health["Health monitor<br/>Python threads<br/>Independent conditional HTTP polling"]
        policy["Policy gate<br/>Python<br/>Fail-closed authorization"]
        state["State and event store<br/>Owner-only local files<br/>Lifecycle, retries, history"]
        bridge["Claude status-line bridge<br/>Shell<br/>Minimal quota projection"]
    end

    konsole["KDE Konsole D-Bus"]
    proc["Linux /proc"]
    localdata["Codex rollout and Claude status-line data"]
    statuspages["Provider public status APIs"]
    claudecli["Claude Code status-line hook"]

    user --> cli
    systemd --> cli
    cli --> supervisor
    supervisor --> adapters
    supervisor --> quota
    supervisor --> policy
    supervisor --> state
    adapters --> konsole
    adapters --> proc
    quota --> localdata
    health --> statuspages
    health --> cli
    claudecli --> bridge
    bridge --> localdata
```

The runtime package has no third-party dependencies. Shell is limited to the
Claude bridge, installation helpers, and quality/release integration.

### Python runtime decision

CPython 3.14.x is the sole supported runtime. This is an intentional product
decision for the rolling-release Arch/Manjaro target, not an accidental minimum:
package metadata accepts `>=3.14,<3.15`, direct source imports reject every
other minor, and Ruff, mypy, local checks, GitHub Actions, release builds and the
container all use 3.14. Supporting another Python minor requires a deliberate
decision and its own verified migration; compatibility branches and a legacy CI
matrix are not carried in the meantime.

The published GHCR image sits outside this runtime trust boundary. It contains
the verified wheel but exposes only the deterministic simulation, version and
help commands through a restrictive non-root entrypoint. It has no qdbus,
provider CLI, host namespace, socket or credential integration, and therefore
has no path to `KonsoleAdapter.send_text`. Container classification remains the
second fail-closed boundary if an operator overrides the entrypoint. Real
supervision runs only as the desktop user on the KDE host.

Presentation preferences live in a separate, versioned owner-only file and
can restore only theme, history length and panel visibility. The detail panel
reads cached decision/observation metadata; it never evaluates authorization.
Responsive rendering and viewport navigation operate solely on presentation.
The PROFILE column comes from the provider process's own `CLAUDE_CONFIG_DIR`
or `CODEX_HOME` (one `/proc` read, so the headless service always has it). The
ACCOUNT e-mail costs a provider CLI call or auth-file read, so `identity.py`
looks it up only once a dashboard displays it - an interactive watcher, or the
service after the first attach - caches a Claude account per profile in memory,
backs off a failed Claude lookup for a minute per profile, and never logs or
persists it. With `--all`, rediscovery repeats a failed lookup while the bound
process still runs; a found account is not looked up again for that session.
The screenshot-redaction toggle masks account e-mails at every rendering site,
never changes supervision identity, and is deliberately excluded from saved
preferences so a later run cannot silently inherit its privacy display state.
Persisted presentation fields are merged under an owner-only file lock and
atomically replaced. This prevents concurrent observe dashboards from losing
unrelated updates; transient failures remain dirty and are retried on shutdown.

`metrics.py` batches intervals between consecutive known observations, excluding
pauses and gaps. `summary.py` streams retained structured logs, including rotated
backups, to report event counts and sampled session-time. Both are independent
of the persisted action lifecycle; reports explicitly describe partial coverage.

Every structured event is tagged at emission with the watcher's PID and loaded
package version (`controller_pid`, `controller_version`); these fields describe
the emitter even when it is an observer. After scans and dashboard state
changes, a metadata-only `approval_status` snapshot correlates the session and
process with exact-menu recognition, auto-yes, mode, pause and input ownership.
Unchanged snapshots are suppressed, and a clearing transition is emitted once.
The cached reason is shown in details and is never an authorization source.

`activity.RunActivity` belongs to one `Supervisor` and starts at zero. Only
successful local sends count initial permission answers or attempts. Verification
credits restarts or armed waits only when the pending action key matches this
watcher's in-memory sent key. Restored actions, observers and Claude resends do
not inflate these outcomes. Rescans and mode changes retain the process-local
totals; exit discards them. No log replay or persistence feeds this scorecard.
`event_display` translates metadata for dashboard history and `logs`; stored
event schema and `logs --raw` stay unchanged. Its bounded activity tail hides
routine supervision-interval sampling from the feed, never from disk or summary.
Neither display path authorizes
input or changes quota state.

## Runtime components

```mermaid
flowchart LR
    command["cli.py<br/>Command dispatch and runtime mode toggle"]
    picker["picker.py<br/>Discovery and explicit selection"]
    tui["tui.py + ui.py + whip.py<br/>Input handling, rendering, whip animation"]
    fsm["fsm.py<br/>Supervisor and session state"]
    classify["proc.py + classify.py<br/>Process identity and safety classification"]
    terminal["terminal/konsole.py<br/>Bounded reads and sendText"]
    provider["providers/*<br/>Exact prompt recognition and resume action"]
    quota["quota.py<br/>Freshness, windows, account binding"]
    health["service_health.py<br/>Strict component health cache"]
    policy["policy.py<br/>Authorization decision"]
    store["state_store.py + logging_setup.py<br/>Idempotency and redacted history"]
    control["lock.py + control.py<br/>Single input owner, handover and view socket"]
    codexq["codex_rpc.py + codex_daemon_quota.py<br/>Read-only Codex quota proxy"]
    prefs["preferences.py<br/>Saved presentation choices"]
    doctor["doctor.py<br/>Environment support report"]

    command --> picker
    command --> tui
    command --> fsm
    picker --> classify
    picker --> terminal
    fsm --> classify
    fsm --> terminal
    fsm --> provider
    fsm --> quota
    fsm --> policy
    fsm --> store
    health --> tui
    quota --> tui
    store --> tui
    command --> control
    command --> doctor
    command --> prefs
    quota --> codexq
```

The abstractions in `terminal/base.py` and `providers/base.py` keep terminal
transport separate from provider-specific prompts. Deterministic fake-terminal
tests exercise the same supervisor and policy paths as the Konsole adapter.
Headless discovery and selection pruning use title-free enumeration: all session
and foreground-process reads remain fresh; only optional display-title RPCs are
omitted. Existing terminal adapters inherit a compatible full-enumeration fallback.

The Konsole adapter answers its read-only calls (`ListNames`, the `/Sessions`
introspection, `processId`, `foregroundProcessId`, `title` and
`getAllDisplayedTextList`) over one persistent session-bus connection,
`terminal/dbus.py`: a standard-library client for EXTERNAL authentication,
method calls, replies and errors, with only the types those calls use. It
renders each reply as qdbus prints it, so every parser is unchanged. Nothing is
cached: every read is a fresh bus call. `sendText`, the only call that types,
always launches qdbus. A D-Bus error reply (a tab that closed) is the call's
answer; a transport or protocol failure (a timeout, a malformed or oversized
message, an unsupported type) closes the connection and that call falls back
to qdbus. The next call reconnects. Whoever created the adapter closes its
connection with `disconnect()`: `status`, `quota` and `doctor` after their last
terminal call, a watcher when it ends.

Konsole caches `foregroundProcessId` and can keep naming a tab's shell after
an agent took the terminal's foreground, notably for an agent restarted in a
background tab. When the reported process leads its terminal session (the
shell), the adapter reads the kernel's foreground process group for that
terminal (`tpgid` in `/proc/<pid>/stat`, `proc.foreground_group_leader`) and
uses that group's leader instead, but only when it leads its own group in the
same session on the same terminal; any mismatch or read error keeps Konsole's
answer. Every foreground read, including the pre-send re-read, takes this path,
and classification and identity binding then apply unchanged.

Claude's status-line bridge hashes the stable Claude session identifier and
writes one owner-only quota document per session. The document also carries the
Claude PID and kernel process start time captured from the status-line parent;
`quota.py` requires both to match the selected process. The installer requests
a 60-second status-line refresh while preserving existing status-line options,
preventing idle quota evidence from silently crossing the 15-minute freshness
limit. A legacy unbound file may be displayed only when no process is supplied
and can never authorize an action for a selected session.
Decoded Claude quota records are bounded to 512 normalized entries keyed by
device/inode/size/mtime/ctime. Each snapshot still checks current directory,
file versions and PID/start identity; original observation times are retained.
Atomic replacement, in-place updates and new files invalidate evidence; excess
files are freshly decoded rather than evicting the entire cache repeatedly.
No raw quota payload or authorization decision is cached.

## Guarded resume flow

```mermaid
flowchart TD
    scan["Discover selected Konsole session"] --> identity{"Same service, session, PID,<br/>start time, and TTY?"}
    identity -- no --> refuse["Refuse and record reason"]
    identity -- yes --> process_type{"Supported local Codex<br/>or Claude process?"}
    process_type -- no --> refuse
    process_type -- yes --> prompt{"Exact current prompt<br/>recognized without veto?"}
    prompt -- no --> refuse
    prompt -- yes --> quota{"Provider confirmation or bounded<br/>timed-trial gate (opted-in Codex,<br/>Claude window limit)?"}
    quota -- no or unknown --> refuse
    quota -- yes --> mode{"Mode and policy permit<br/>the exact action?"}
    mode -- no --> refuse
    mode -- yes --> planned["Persist PLANNED with idempotency key"]
    planned --> revalidate{"Immediately re-read identity,<br/>process class, prompt, and policy"}
    revalidate -- changed --> failed["Persist FAILED; send nothing"]
    revalidate -- unchanged --> send["Send one exact action through Konsole"]
    send --> sent["Persist SENT"]
    sent --> verify{"Expected prompt transition observed?"}
    verify -- yes --> verified["Persist VERIFIED"]
    verify -- no --> retry{"Retry budget and fresh gate still valid?"}
    retry -- yes --> revalidate
    retry -- no --> failed
```

Observe mode never reaches `PLANNED` or `sendText`. Unknown/stale quota remains
unknown/stale; it does not become available. The sole trial exception is the
owner-requested exact limit composer after an anchored reset: Codex's with its
explicit opt-in, Claude's window-limit banner above an empty composer with
`allow_claude_timed_resume`, both in full-auto with a persistent backoff
episode budget and no fresh contradictory limit. Every other action still
requires provider confirmation.

In ask mode the fingerprint of a declined screen is held in memory, so the
operator is asked once until a real read shows another screen.

Waiting gates actions, not observations. Each normal scan updates displayed
state; action/verification deadlines can wake the loop sooner. Codex reset
anchors are bound to the selected process and reset hint; a later reset creates
a separate episode. A reworded hint that still names the anchored reset keeps
its first sighting; any other new hint is dated from the observation that shows
it, or by a matching quota window that is newer than the replaced reset, as is
its sample, and at most 18 hours past. All open same-profile rollouts are
considered for quota, using the newest valid report of each limit across all of
them rather than file-descriptor order, so a spent limit in one rollout is not
hidden by a newer report for another limit elsewhere. A date
printed without a year that lies more than 180 days ahead is read as last
year's, and a date outside the calendar is unknown. For a timed retry the Codex
reset is read only from the rows of the limit banner.
Discovery reads child lists from the main thread and up to 255 worker threads
per process, with a 64-process traversal cap. Linux assigns children to their
spawning thread; inspecting only the leader misses Codex's rollout writers.
Profile filtering still applies to every discovered process and rollout.

If the selected Codex process has no rollout descriptor, `CodexRolloutSource`
delegates to `CodexDaemonSource`, not a guessed shared daemon rollout. The source
binds PID/start time, process `CODEX_HOME` and the opaque account hash from the
owner-private auth file before and after reading. Its bounded LRU cache retains
the actual observation time (60-second successes, 10-second failures), and every
cache hit revalidates that binding. No raw account or environment value is logged.
`codex_rpc` starts only `codex app-server proxy` against the existing local
daemon, with `codex` taken from PATH or else from `~/.local/bin`, and speaks its
WebSocket transport over pipes. Its only application RPCs
are initialize/initialized and `account/rateLimits/read`; initialization requests
explicit OAuth so it cannot launch an automatic sign-in flow. The five-second,
512-KiB, 64-frame read cleans up only its own proxy. It never opens a thread,
submits a turn or changes provider settings. Every returned window/bucket is
validated conservatively, the response account must match, and ordinary usage
must be explicitly allowed. Missing permission or unsupported caps are UNKNOWN;
an explicit denial, exhausted window or spending-control block is EXHAUSTED.
Reset clocks never turn either state into AVAILABLE.

## Auto-yes

### Danger veto

`danger.py` holds rule ids and patterns. The providers call it on an exact
permission frame: Claude's `approval_danger` judges a file-edit box by its
header path and question (`path_danger`) and every other box on all rows from
its top rule, wherever that rule is on screen (`command_danger`); without a
visible top rule or with a scroll hint the command is `command-cut-off`, and a
file box without its header is `path-cut-off` unless the name in the question is
an ordinary source or document name. Codex
judges its edit overlay by its destination and every other overlay whole. A
match clears `approval_prompt` and the fingerprint and sets
`Recognition.approval_danger`, so `approve_pending` never offers the box and
the pre-send re-read in `_approval_refusal` vetoes it again from fresh text.
`report_approval_status` names it `dangerous-command` with the rule id. The
veto only removes boxes from auto-yes; frame recognition is unchanged.

Rows are matched joined with and without spaces, with and without the
continuation backslash, and with quoted separators blanked. Codex boxes are
judged before recap, usage-notice and background-terminal rows are dropped, and
a second approval title anywhere above makes the box manual. An exact Codex box
is always `APPROVAL_PENDING` without a reset time; other matched patterns still
make the gate refuse it as `conflicting-permission-context`. A box that is not
exact is also `APPROVAL_PENDING` without a reset time, and is left to the
operator, when its footer ends the screen and either its title is visible or
the menu directly above the footer has the cursor on a `1. Yes, ...` row. The
title may be clipped or lie above the rows that were read; an edit overlay
without a destination is not exact.

A solid row counts as the top of a Claude file box only with two dashed rules
between it and the question; otherwise it is preview content.

### Exact frames

Claude's existing exact permission grammar may contain a solid top rule up to
40 rows above its question, plus menu/footer rows; a taller box is validated
through its dashed separator and template explanation instead. The normal 40-row transport
tail can therefore clip an otherwise valid frame. For an automatable Claude
approval observation that is not exact, `Supervisor.observe` performs one
bounded 80-row reread when the configured read is smaller. It rechecks the
foreground identity and classification and replaces recognition, vetoes and
fingerprint with the new result. A failed/empty reread or identity drift fails
closed. The provider grammar and every pre-send approval check remain unchanged;
normal exact Claude menus and active screens get no extra read. An exact Codex
box whose first read filled `VISIBLE_LINES` gets one whole-window reread, with
the same identity and classification recheck, failing closed on errors or drift:
a command can print a complete approval title of its own. A refused box is
revalidated on every scan but logged once per box and reason.

A permission prompt is the `APPROVAL_PENDING` state and never a resume prompt:
`policy.evaluate` refuses it in every mode. The dashboard's `y` switch is the
only way it is answered. After each scan with the switch on,
`Supervisor.approve_pending` offers every session whose last observation was
an exact permission menu to `Supervisor.approve`, which refuses observe and ask
mode, an unsupported provider or an action in flight, re-observes the session, requires that provider's `tool-approval` as the only match with the exact
shape and the same box fingerprint, re-reads the foreground process last and
sends a single Enter. The answered fingerprint is held in memory until a scan
sees no permission prompt, so a slow redraw cannot take a second Enter. The one
exception is a dropped Claude keypress: when the identical Claude box is still
there `APPROVAL_RECHECK_SECONDS` (3 s) after its answer, `approve_pending`
offers it to `approve` once more through the same gate (`approval_sent
reason=resent`). A box that outlives that Enter too is reported once as
`unanswered-after-resend` and left to the operator. Codex never gets this
second Enter: its unchanged overlay is reported as `unanswered-no-resend`
because a delayed key could land on a consequential next modal. Toggling `y`
does not reset either state, and nothing about it is persisted.

## Operator whip

The dashboard's `w` key is the one input path an operator starts by hand. It
is deliberately outside the resume lifecycle: a crack is never planned or
persisted, so a restart cannot repeat it. It reaches every Claude/Codex tab:
selected sessions plus unwatched agent tabs bound to the identity discovered at
the crack. A tab refused only for being busy (draft, prompt, unreadable screen,
exhausted quota, action in flight) keeps one in-memory `QueuedWhip` for up to 15 minutes;
`Supervisor.deliver_queued_whips` reruns the full gate after each scan and
types it once the tab is free. Provider-managed background subagents have no
composer; Claude's visible agent panel only adds a pass-it-on sentence. A successful
write does not prove that an agent consumed the reminder. Each attempt passes
its own revalidating gate in `Supervisor.whip`:

```mermaid
flowchart LR
    key["w pressed"] --> rate{"under 5 cracks in the last 60 s?"}
    rate -->|no| cool["cooldown; nothing read, only an attached view animates"]
    rate -->|yes| anim["ASCII crack animation"]
    anim --> armed{"unpaused and holding the input lock?"}
    armed -->|no| air["cracked in the air; nothing read or typed"]
    armed -->|yes| each["for each Claude/Codex tab, watched or not"]
    each --> gate{"fresh observation: screen read, nothing in flight,<br/>same identity, automatable, ACTIVE with no prompt matched,<br/>composer visibly empty, quota not EXHAUSTED"}
    gate -->|busy| wait["queued in memory; gate rerun after each scan, max 15 min"]
    gate -->|no| skip["skipped, reason logged"]
    gate -->|yes| phrase["next phrase from this crack's order"]
    phrase --> reread{"foreground process re-read unchanged?"}
    reread -->|no| skip
    reread -->|yes| send["sendText: bracketed paste + Enter"]
```

## Hibernate key

The dashboard's `p` key (`Supervisor.hibernate`) types the fixed
`HIBERNATE_MESSAGE` once into every Claude/Codex tab, selected or bound at the
keypress like the whip's unwatched tabs. It skips the whip's busy checks
(draft, quota, action in flight, pause) by design, but keeps the
process gate: input control, not observe mode, same identity, automatable
classification, the final foreground re-read, a readable screen, and no
permission box or numbered menu cursor row on it. The check for
a cursor row (`MENU_CURSOR`) reads the whole window, whatever `VISIBLE_LINES`
is set to, so an older cursor row higher in the window also skips the tab.
Nothing is queued, persisted or retried.

"Composer visibly empty" is provider-specific: Codex's composer row holds
nothing but its placeholder and only exact footer chrome follows, including
the anchored current `model reasoning · directory` status row when no context
percentage is shown; Claude's empty cursor row must sit directly on its input
box's closing rule, so a multi-line draft begun with Shift+Enter is skipped
too. The background-agent panel Claude
draws under its status lines while subagents run (a `main` row, then
one row per agent) is cut as chrome first; any other row there fails closed.
For prompt recognition, the panel-trimmed candidate is accepted only when it
contains a recognized self-healing wait and proposes no action. All actionable
menu/reset recognition keeps the original latest-turn scope: panel-like
assistant prose must never expose a historical action. Composer and permission
checks still use the original full screen. Panel rows are never working output:
a limit with only the panel below it is no recovery evidence. The reset prompt's
Enter is withheld while the framed input box holds a draft, on its cursor row or
on the rows below it. Verification of a self-healing footer records
`armed-provider-wait`, retains the limit sighting and never claims that quota
has returned, even when the footer also offers paid credits.
Quota is used the other way round from a
resume: exhausted quota blocks a crack, while unknown quota does not, because a
reminder asks for no usage that is not already being spent. Each crack offers
all fifty phrases in an order that puts recently delivered ones last, so every
session reached gets a different line. The log records the phrase index, never
its text.

## Persisted action lifecycle

```mermaid
stateDiagram-v2
    [*] --> PLANNED: authorization passed
    PLANNED --> FAILED: revalidation changed or send failed
    PLANNED --> SENT: exact input sent
    SENT --> VERIFIED: expected transition observed
    SENT --> FAILED: verification or retry budget failed
    SENT --> SENT: screen unreadable, outcome still open
    VERIFIED --> [*]
    FAILED --> [*]
```

The state store prevents replay of unsettled action keys. Bounded Codex retries
use a persistent session/process/reset episode and a separately reserved action
key for each attempt, so a changed screen fingerprint cannot replenish budget.
Episode reservations and `PLANNED` are durable before the final recheck. That
recheck refreshes quota/prompt evidence, then directly rereads process identity
and classification immediately before `sendText`; no disk write intervenes.
Konsole offers no atomic compare-screen-and-send operation, so a residual
asynchronous boundary remains and must not be described as atomic.

Codex recovery completes only after two working observations at least three
seconds apart, including an exact one-time tool-permission request. An exact
permission box counts as working evidence even when the danger veto leaves it to
the operator. Completed
episodes remain usable as reset anchors; an identical
returning limit reopens the same episode with its spent attempts intact. A
matching fresh absolute provider reset distinguishes a genuinely later date.
Unstarted, unconfirmed future episodes created by older versions cannot outrank
an already attempted or completed anchor for the same process and prompt.

A failed screen read is not an empty screen: the observation is
`screen-unreadable`, keeps the previous prompt memory and settles nothing. A
send that raised may still have reached the terminal. A raised resume send
spends one attempt, is recorded as `FAILED` and is retried only after the backoff
and full revalidation; a raised approval or keep-model keypress is never
repeated.

An attempt is settled on the episode that reserved it. An episode governs only
the exact limit composer; an armed wait or an answered Enter prompt does not
complete it. After a restart, a `FAILED` or `VERIFIED` attempt still named as
pending is released with its attempt spent, while `PLANNED` stays blocked.

A verified Enter blocks an identical Claude reset prompt until another limit is
observed. Identical prompts then share one `MAX_RESUME_ATTEMPTS` budget and are
refused as `already-actioned` afterwards. Planned and unsettled actions and
armed waits always stay blocked.

Malformed action history refuses every continuation, not only timed trials;
pending `PLANNED` attempts are not replayed after restart. A pending `SENT` can be verified without another send.
An episode that ended in a verified resume with nothing pending is dropped,
together with its attempt records, once its reset and last attempt are both more
than 24 h old, on load and at input-controller rediscovery; an exhausted episode
is kept,
because it is what stops the same process minting a fresh budget.
Observe-mode rediscovery never persists episode cleanup: its older in-memory
snapshot must not overwrite the controller's newer action intent or retry budget.
Loading an observer's state only filters its in-memory view.
Each acquisition of input control reloads persisted state, including initial
startup after discovery and selection, so work done by the previous controller
while the picker was open remains authoritative.
The event log records identifiers, pattern IDs, decisions,
and lifecycle states, but never screen contents, prompts, credentials, or
environment values.

## Deployment and trust boundaries

```mermaid
flowchart LR
    subgraph desktop["Desktop user account"]
        tui["Interactive CLI/TUI"]
        service["Optional systemd user service"]
        lock["Runtime single-instance lock"]
        files["Owner-only state, quota projection, and rotated log"]
        konsole["Konsole session D-Bus objects"]
    end
    internet["Public provider status endpoints"]

    tui --> lock
    service --> lock
    tui --> files
    service --> files
    tui --> konsole
    service --> konsole
    tui --> internet
    service --> internet
```

Only one input-capable process may hold the runtime lock. Observe-only processes
may coexist. The holder also serves a control socket beside the lock, so a
watcher started later can ask for the lock instead of being locked out for the
lifetime of a service: the holder releases before it answers and re-arms when
the successor exits, which keeps the single-writer guarantee that the lock, not
the protocol, enforces. A non-interactive watcher additionally serves a view
socket, whatever its mode: it serves it whenever it is free, retried every 5
seconds while another watcher holds it, and only a refused connection or a
missing file counts as a dead server. An interactive `run` attaches
there instead of starting a second watcher, sends its keys and terminal size,
and receives the frame the service renders from cached observations. Keys run
through `apply_key`, the same path as the service's own keyboard, so every
gate applies unchanged; a forwarded `q` is ignored. A scan of many tabs costs
several D-Bus calls per tab and can outlast the viewer's 5-second reply
timeout, so the service also serves the view through `Supervisor.step_hook`,
called only between whole per-session steps (quota warm-up, each session's
advance, each approval, rediscovery), never between a revalidation and its
send. Keys received there are deferred to the start of the next loop, so no
switch, mode or selection changes mid-scan. The viewer retries a silent
service for 30 seconds and never resends a timed-out request's keys. The viewer process does no
discovery, quota, log or terminal access. D-Bus access, state files, and the service all remain
within the desktop user account; root execution, SSH, containers, tmux/screen,
and ambiguous process ancestry are non-automatable.

A continuous headless input-capable fallback in deferred observe mode is in
standby, not a second observer. It checks the lock once per second and retries
the view socket every 5 seconds, without terminal/quota/discovery/history/health
work. On ownership acquisition it reloads
durable state, resets metric gaps, rediscovers/rebinds and scans before acting.
Explicit observe watchers and interactive dashboards retain normal observation.
Headless operation never starts unused provider-health workers or reads the
presentation activity feed. Automation policy and pre-send checks are unchanged.

## Architectural decisions

- Keep provider quota state distinct from terminal prompt state.
- Keep the existing model and leave all paid/credit decisions to the human.
  Legacy opt-in fields may remain false but cannot enable these actions.
  Unknown model dialogs stay manual; a status hint is not injected text.
  The exception is Codex's exact rate-limit model-switch dialog: `Supervisor`
  presses Down+Enter onto `2. Keep current model` once per appearance in
  full-auto, revalidating identity and the dialog fingerprint first
  (`_keep_model`), before the ordinary resume gate runs.
  Provider-internal model remapping is outside AWT's input-control boundary.
- Bind selection to immutable process evidence, not a tab number or project path.
- Revalidate every safety input immediately before terminal input.
- Prefer refusal over inference; allow only the documented bounded timed trial
  (Codex with its explicit opt-in, Claude's window-limit composer with
  `ALLOW_CLAUDE_TIMED_RESUME`) when availability cannot refresh while blocked.
- Keep runtime dependencies empty and external traffic limited to compressed,
  bounded, conditional reads of public status endpoints.
- Persist the action intent before sending so crashes cannot silently duplicate
  an action.
- Route every operator-initiated input, such as the dashboard's whip crack or
  hibernate key, through the supervisor's revalidation. The whip types only into
  a plain working screen whose own composer is visibly empty; the hibernate key
  never into a menu. Neither is persisted or retried.
  Only its counts are durable: the input controller adds cracks and deliveries
  to `whip.json` (two integers, re-read before each addition).
- Answer a Claude Code or Codex CLI permission prompt only while the operator's
  auto-yes switch is on (`Supervisor.approve_pending`), only on that provider's
  exact complete menu with its cursor on the one-turn first choice and the
  fingerprint the scan saw; once per appearance, never persisted. Claude's
  exact bounded menu may get its one evidence-backed resend; Codex never does.
  A full-window prompt binds its visible command preview, separator, permission
  explanation, menu and footer into that fingerprint.
- Preserve a narrow adapter boundary for future terminals or providers without
  weakening the current Konsole-specific gate.
