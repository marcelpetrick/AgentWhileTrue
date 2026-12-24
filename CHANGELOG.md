<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Changelog

All notable changes to Agent While True are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
While the major version is `0`, the minor version is bumped for every feature
increment and the patch version for fixes.

## [0.83.60] - 2026-12-24

### Changed

- The README installs this release.

## [0.83.59] - 2026-12-23

### Fixed

- A new limit banner first read after its own reset is dated by the matching
  quota window instead of a day late, so its timed retry is due at once. A
  window left over from the previous limit cannot date it early.

## [0.83.58] - 2026-12-23

### Fixed

- The Claude status-line proxy runs your own command with default shell options
  and your umask, as without the proxy.
- The bridge installer quotes the proxy path, so a data directory with spaces
  works.
- `scripts/quality.sh --help` works from any directory.

## [0.83.57] - 2026-12-23

### Fixed

- Repeat a failed account lookup while a dashboard is attached, and show
  `unavailable` instead of `-` until it succeeds.
- A rescan in the built-in picker unticks tabs that are no longer eligible.
- A refused `Shift+A` no longer forgets the mode that full auto returns to.
- An unreadable provider status shows when it was checked, not `never`.

## [0.83.56] - 2026-12-23

### Fixed

- Retry the exact Codex model-capacity error above the status and key-hint
  rows of Codex 0.172.0 and 0.179.0 as well. The queue hint, unknown footers
  and drafts are still refused.
- Report a Codex permission box as pending when its title is clipped or above
  the rows read. Such a box is always left to the operator.
- Find `codex` in `~/.local/bin` for the read-only quota request when the
  service's PATH lacks it.

## [0.83.55] - 2026-12-23

### Fixed

- Date a new usage limit from its own first sighting when the agent worked
  unobserved since the last one, so `continue` is never typed before its reset.
- Ask mode asks about a declined prompt only once, until the screen changes.
- Report Codex's model-switch dialog that outlives its keypress also when no
  limit banner is above it.

## [0.83.54] - 2026-12-23

### Fixed

- Never press Enter at Claude's reset prompt while the input box holds a draft
  that starts below its cursor row.
- Read a five-hour reset clock first seen after midnight as last evening's, so
  the continuation is not a day late.
- Claude's background-agent panel below a limit no longer counts as recovery.

## [0.83.53] - 2026-12-23

### Changed

- README and USAGE say what an upgrade needs besides a restart: run both
  installers again, the service installer with the same flags as before, because
  a run without them switches the service to observe mode.

## [0.83.52] - 2026-12-23

### Fixed

- `status`, `quota`, `doctor` and an ending watcher close their session-bus
  connection themselves instead of leaving the socket to garbage collection.
- The opt-in live Konsole test and the benchmark script release their connection
  too, so the live test no longer fails on an unclosed-socket warning.
- Regression tests with a fake socket cover every owner and pin that a reconnect
  closes the old socket first.

## [0.83.51] - 2026-12-23

### Changed

- README installs this release. It contains every fix since 0.83.27: unreadable
  screens, processes and quota count as unknown, more dangerous command
  spellings stay with the operator, and switching automation off is final.

## [0.83.50] - 2026-12-23

### Fixed

- The background service starts again at the next graphical login after a
  logout; existing installs need one run of the installer with the same flags as
  before; without them the service returns to observe mode.
- A service that fails five starts within a minute is no longer restarted every
  five seconds; the installer clears that state before it starts the service.
- The documents now say that full-auto types Claude's timed `continue` by
  default, and that the whip reaches every Claude and Codex tab.
- The documents cover more of the danger veto, repeated reset prompts, the
  hibernate key's skips and the quota bridge for a second Claude profile.

## [0.83.49] - 2026-12-23

### Fixed

- A tab title or directory name containing a Unicode line or paragraph separator
  no longer breaks its dashboard row or shifts scrolling; the session picker and
  `status` drop these characters as well.
- The dashboard and `logs` now explain in plain language when an agent is left
  alone because its parent processes could not be read.

## [0.83.48] - 2026-12-23

### Fixed

- A timed `continue` sent before switching to observe mode and back is verified
  again. Before, the tab could stay in `verifying`, which held back auto-yes,
  whips and input handover.
- A retry whose next step is a permission box left to the operator is recorded
  as a verified resume instead of `still-blocked`. The box itself is still never
  answered automatically.
- A Claude reset prompt that looks exactly like an earlier one is answered again
  once another limit was observed. Identical prompts share one
  `MAX_RESUME_ATTEMPTS` budget.
- The hibernate key looks for a numbered menu in the whole window, so a small
  `VISIBLE_LINES` can no longer hide the menu cursor from it.

## [0.83.47] - 2026-12-23

### Fixed

- Codex continues only after the reset its own limit banner prints. A thread
  title or quoted text with another "try again at" time no longer moves it.
- A date or offset outside the calendar on a watched screen no longer ends the
  watcher; the reset counts as unknown.
- A clipped Codex permission box below an old limit banner is shown as a pending
  permission, not as a usage limit.
- Auto-yes leaves a Codex edit box that names no destination to the operator.
- Auto-yes judges a Claude file box by its real header, also when the preview
  contains a solid line.
- Claude's automatic wait is recognised when its reset names a year, as around
  New Year.
- Auto-yes leaves more dangerous commands to the operator: deletes through `for`,
  `while` and `sh -c`; a downloaded file that is then run; quoted push refspecs;
  `git clean --force`; `git branch --delete --force`; `.env.production.local`;
  the agents' own settings after `cd` or behind a quoted folder; `docker image
  push`, `cargo +nightly publish` and `npm unpublish`; and writes to `/opt`,
  `/root` or a system folder by a relative path.

## [0.83.46] - 2026-12-23

### Fixed

- A spent Codex limit keeps blocking when a newer report for a different limit
  is in another rollout of the same process. After its reset the quota reads
  `UNKNOWN` until that limit reports again.
- `doctor` finds the Claude quota bridge when `XDG_DATA_HOME` or
  `CLAUDE_SETTINGS_FILE` is set but empty, and shows a warning instead of
  failing when a bridge path names an unknown user.
- Stopping the provider-health checks no longer closes the connection of a slow
  request that is still running, which could end in a traceback.

## [0.83.45] - 2026-12-23

### Fixed

- Claude Code tabs that run Codex as a tool server are supervised again. A Codex
  child process now only confirms a Codex launcher; conflicting evidence in the
  process itself still refuses.
- An unreadable answer from the Claude account lookup shows the account as
  unavailable instead of stopping the watcher.

## [0.83.44] - 2026-12-23

### Fixed

- A tool changed inside the managed `.venv` is reinstalled instead of failing
  every pipeline run.
- The bridge installer keeps a symlinked Claude settings file linked.
- The status-line bridge ignores a relative `XDG_STATE_HOME`; rerun the
  installer to update the installed copy.
- A later push no longer cancels the quality run of an earlier one.
- The guides now match current retry, configuration, dashboard and danger-rule
  behaviour.

## [0.83.43] - 2026-12-23

### Fixed

- Ask mode no longer takes a key pressed before its question as the answer:
  anything typed earlier, such as the dashboard's `y`, is discarded first.
- After Ctrl+C, SIGTERM or SIGHUP a watcher begins no further phase of its scan:
  no permission prompt is answered and no queued whip reminder is sent.
- A key sent from an attached dashboard during a scan acts as soon as the scan
  ends instead of one scan interval later, which matters for the hibernate key.
- Account labels appear with the next scan when a dashboard attaches while the
  service is rediscovering tabs.
- A headless watcher that found the view socket taken retries it every five
  seconds, so dashboards can attach once the first watcher has left.
- A watcher that is stuck or busy no longer loses its socket to a second one, and
  a runtime directory that cannot be used costs the view, not the watcher.
- `control_unavailable` and `view_unavailable` are logged once per reason instead
  of on every loop, so they no longer push useful history out of the log.
- A full disk during a log rotation no longer ends the watcher; logging continues
  in the new file.
- `status` and the session picker show directories whose names are not UTF-8 or
  hold control characters as one plain row instead of failing or drawing false
  rows.
- Ctrl+C at the numbered session picker quits without a traceback.
- Opening help, details or history scrolls to that panel even when a tab title
  contains the same words.

## [0.83.42] - 2026-12-23

### Fixed

- A limit that was answered by another banner, or whose watcher stopped while
  settling an attempt, no longer refuses every later continuation as
  `retry-attempt-unsettled`.
- Claude's wait menu is armed even while a timed retry is waiting or its budget
  is spent, and an armed wait is counted as armed instead of failed.
- Confirmed work resets the `MAX_RESUME_ATTEMPTS` counter, and timed trials no
  longer use it up; their own persistent budget is unchanged.
- The watcher no longer stops with an error when a handover or a damaged state
  file removed the retry episode of a session that is working again.
- A menu that prints another reset time no longer moves the reset saved for the
  limit composer.
- A permission box that auto-yes keeps refusing is logged once per reason
  instead of on every scan, and the status names a replaced or unreadable
  process instead of promising an answer on the next scan.
- An exact Codex permission box is checked again on the whole window before it
  is answered, not only on the last `VISIBLE_LINES` rows.
- Approval and continuation log events name the pattern table behind the
  decision (`patterns=`).
- The simulations `self-healing-provider`, `armed-wait-is-left-alone` and
  `standby-reclaim-identity` now fail when the guard they are named after stops
  working.

## [0.83.41] - 2026-12-23

### Fixed

- Auto-yes leaves more dangerous commands to you: a download piped into a shell
  on the next row, commands continued with a backslash, and options after a
  quoted `;`, `&` or `|`.
- Deletes outside the project are also caught through `find ... | xargs rm`,
  `cd /elsewhere && rm`, `find -L` and `rm -rf ..;`.
- Agent settings are protected when named through `$CODEX_HOME` or
  `$CLAUDE_CONFIG_DIR`, and so are Codex's own approval rules.
- `.env` and similar files are caught in uploads (`@.env`), redirects and globs;
  publishing and merging are caught with options before the subcommand, and so
  is `docker build --push`.
- A file edit that reaches a system folder through `../` is left to you.
- Codex permission boxes are checked on every visible row, so a command row that
  looks like a recap can no longer hide from the danger check, and a second
  approval title anywhere above leaves the box to you.
- A Codex command that merely mentions a usage limit is shown as a pending
  permission with conflicting context instead of as a limit.
- A reset such as "Dec 31, 7pm" first seen in January counts as passed instead
  of blocking the session for a year.

## [0.83.40] - 2026-12-23

### Fixed

- A spent Codex limit is no longer called available because its reset time
  passed. It stays unknown until the provider reports that limit again; the
  bounded timed retry still works.
- Codex quota is no longer shared by a session whose login file changed after
  the session started, also when the watcher was started later.
- A configuration file that exists but cannot be used (dangling link,
  directory, no permission, not UTF-8) is reported as an error. Before, some of
  these silently meant the defaults and dropped every opt-out in the file.
- `RESET_GRACE` accepts 0s to 24h and `VISIBLE_LINES` 1 to 1000. Values outside
  could crash the watcher or make it read old screen text.
- Relative `XDG_STATE_HOME`, `XDG_CONFIG_HOME` and `XDG_RUNTIME_DIR` values are
  ignored, so every watcher finds the same lock and state.
- An unknown home directory in a path setting is a configuration error instead
  of a traceback.

## [0.83.39] - 2026-12-23

### Fixed

- One tab whose `CLAUDE_CONFIG_DIR` or `CODEX_HOME` names an unknown user
  (`~name/...`) no longer stops the supervision of every tab. The path is used
  as written for the profile label.
- A saved action whose time cannot be read now refuses every continuation as
  `retry-state-unreadable`. It was dropped as expired before, which could have
  allowed the same input to be sent again after a restart.
- A limit that returns after a late resume keeps its spent attempts: a finished
  retry episode stays until its last attempt is more than a day old.
- A long-running watcher removes the attempt records of an expired retry episode
  together with it, so `state.json` no longer keeps them until a restart and the
  same limit returning cannot end the watcher.

## [0.83.38] - 2026-12-23

### Fixed

- The test of switching a yielded service off waits for the switch, which a
  running scan may delay by one reply, instead of expecting it at once.

## [0.83.37] - 2026-12-23

### Fixed

- A handover is also refused while a sent action is unsettled but its
  verification deadline is gone, for example after a clock jump.
- A process ancestry that ends in a vanished process, or that never reaches
  Konsole, blocks input for that observation instead of counting as clear.
- The status-line proxy records a usage window it cannot read as unreadable;
  dropped, an exhausted limit in a new shape looked like no limit at all.
- `git pull --rebase` is left to the operator like `git rebase`.
- The session details name the Enters really sent, and unreadable screens,
  processes and action history are explained in plain language.
- The never-assigned `UNSAFE` state and an ignored parameter are gone, and the
  documents describe damaged history, `path-cut-off`, reset zones and the wait
  menu as they work now.

## [0.83.36] - 2026-12-23

### Fixed

- `install-user-service.sh` restarts a running service, so going back to observe
  mode or dropping the Codex opt-in takes effect; before, the old process kept
  typing.
- The Claude status-line proxy no longer imports Python modules from the project
  directory it is rendered in. Run `scripts/install-claude-bridge.sh` again to
  replace the installed copy.
- Repairing the bridge keeps a chained status-line command that contains a space.
- The pipeline hands its pinned interpreter to the quality gate, the whitespace
  check covers staged and pushed changes, and pull requests are checked at their
  branch head. All workflows run on `ubuntu-26.04`.
- The container smoke test also proves `--help` and the refused `doctor`, and
  prints the output of a failing scenario. `fullAutoMode.sh` prints a failing
  `doctor` report.
- README and USAGE: read-only watching needs `--standalone` beside a running
  service, `A` and `y` are toggles to check before pressing, and the full
  pipeline is required before every commit.

## [0.83.35] - 2026-12-23

### Fixed

- Shift+A off now stays off. A watcher that had once deferred or yielded input
  re-armed itself right after the operator switched full auto off.
- Queued keys no longer turn into commands: three waiting arrow keys were cut
  into a bare `A` (full auto) and function keys into `p` (hibernate). Escape
  bursts and pasted text are dropped, and fast typing is no longer lost.
- Ctrl+C and SIGTERM act at once, also at the ask-mode question, where a stop now
  counts as no. An attached dashboard restores the terminal when terminated.
- Waiting whip reminders are dropped as soon as input control is given up.
- A takeover request whose sender has left no longer costs the holder its input
  control; live requests are answered during long scan intervals.
- A paused background service no longer spins at full CPU.
- Watchers sharing one log follow each other's rotation instead of writing into
  backups.
- An explicit `--config` file that does not exist is an error, not a silent run
  on defaults, and `init` writes the real defaults (`SCAN_INTERVAL=0.5s`) with
  every automation switch.
- The header says auto-yes is inert while paused, keeps the waiting count visible
  at 120 columns and no longer paints a stale status green. The picker's rescan
  works, a failing fzf falls back to it, and `²` no longer crashes it.

## [0.83.34] - 2026-12-23

### Fixed

- Reset times: a clock wrapped before its AM/PM is rejoined (`3:36` / `PM.` was
  read as 03:36), every IANA zone name is read and an unknown one gives no
  reset, a local clock is never read as UTC, and a clock in the hour repeated by
  a time change means its later pass.
- An indented quotation of a Codex limit or capacity banner is no longer taken
  for the live error, and activity words in a thread title or path no longer
  hold back the timed Codex continuation.
- A Codex command box that contains a second approval title, or shows no command
  row, stays with the operator.
- Claude's automatic wait is armed only when its exact menu is the last thing on
  the screen, never from a quotation of it.
- A Claude file box whose folder is out of view is answered only for ordinary
  source and document names; settings, shell, service and dot files are left to
  the operator (`path-cut-off`). Every visible row of a tall box is now part of
  its fingerprint.
- "You've reached your ... limit" reads as blocked for every window. Wordings not
  yet read from Claude itself never lead to a keypress on their own.

## [0.83.33] - 2026-12-23

### Fixed

- A failed or blank Konsole screen read is no longer taken for an empty screen.
  It used to re-arm an already answered permission box (a second Enter), verify
  a continuation nobody had seen, and let the hibernate message through to a
  screen that could show a menu. It now reports `screen-unreadable` and changes
  nothing.
- A failed `sendText` counts as possibly delivered: it spends an attempt, and a
  permission box or the keep-model dialog is reported once and never pressed
  again.
- Sent actions are still verified after a clock jump, an observe period, a
  switch to ask mode or one failed process read, instead of leaving the tab
  refused as `action-in-flight` or `retry-attempt-unsettled`.
- The first-seen date of a limit ends with confirmed work, so the next day's
  limit is never dated a day early, and each capacity error gets its own
  initial wait.
- One incomplete Konsole listing no longer drops the selection of a live agent.
- Simulations fail when the guard they are named after is missing; two new ones
  cover the unread screen and the failed send.
- Removed the unused unsafe-session marking and other uncalled supervisor APIs.

## [0.83.32] - 2026-12-23

### Fixed

- Auto-yes leaves dangerous commands to the operator in their everyday
  spellings too. Newly held back: single-file deletes outside the project,
  commands called by path (`/bin/rm`, `/usr/bin/sudo`), downloads that reach a
  shell through `tee`, `env`, `eval`, `source` or an address containing `&`,
  Codex's login file `auth.json`, bundled force flags (`git push -uf`),
  `--mirror`, `git rebase`, `commit --amend`, merge API calls, `glab mr accept`,
  `uv publish`, `--method=DELETE`, `pkill`, `dropdb`, and `cp`, `mv` or `sed -i`
  into system folders. A non-recursive delete by an absolute path below
  `/home/` stays answerable, because the project folder is unknown there.
- The danger rules match in linear time; a long permission box could make them
  backtrack for seconds.

## [0.83.31] - 2026-12-23

### Fixed

- A quota window that is present but unreadable no longer leaves the answer at
  available; a spent window still counts as spent.
- A spent Codex limit is no longer hidden by a newer event for another limit in
  the same rollout; it counts until its own reset or a newer report.
- Codex quota is no longer shared under a different account after a login
  switch, an event written while the clock ran ahead no longer blocks other
  sessions, and quota is found when the Codex home is a symlink.
- A custom `STATE_DIR` no longer disconnects the Claude quota bridge.
- An unresponsive Codex daemon costs one timeout per login, not one per session.
- Empty or relative `STATE_DIR` and `RUNTIME_DIR` are configuration errors: they
  gave processes started in different directories separate input locks.
- A damaged status-page response no longer stops provider health polling,
  `doctor` reports unreadable settings and a lost bus instead of crashing, and
  `summary` counts capacity recoveries.
- Removed the unused `NullSource`.

## [0.83.30] - 2026-12-22

### Fixed

- Unreadable evidence now blocks instead of passing as absent: a session whose
  environment (`environ-unreadable`) or process ancestry
  (`ancestor-unreadable`) cannot be read is not automated, and tmux is
  recognised by its real process names, `tmux: server` and `tmux: client`.
- Every persisted action, not only timed retries, is refused with
  `retry-state-unreadable` while the saved action history cannot be read, so a
  restart on damaged history never repeats a keypress.
- A session keeps its identity when its agent binary is replaced on disk by an
  update; the kernel's ` (deleted)` mark used to read as another process.
- The record of an unsettled retry attempt outlives the 24-hour expiry, so the
  attempt can still be verified after a long pause.
- The instance lock stays usable when its diagnostic PID cannot be written.
- Removed the unused `still_the_same`, `reserve_episode_attempt` and `forget`.

## [0.83.29] - 2026-12-22

### Changed

- The F10 evidence list records that the only footer refusal since 0.83.23 was a
  half-drawn frame, and the plan records the 2026-12-22 maintenance pass: every
  Python pin and GitHub Action is current.

## [0.83.28] - 2026-12-22

### Fixed

- An armed Codex CLI 0.179.0 continuation was refused seconds after the reset it
  had waited for, and the tab stayed idle (2026-12-22, 02:39 to 07:07). Codex
  paints a right-aligned usage notice such as
  `⚠ weekly limit: 8% left · /status` above the composer once a limit clears
  while the five-hour or weekly window is at least 75 % used, and that row
  separated the limit banner from the composer. The exact notice now reads as
  the blank row it replaces. A spent window (`<1% left`), other windows,
  provider spend and any rewording still fail closed. Fixture
  `CODEX_0_179_LIMIT_USAGE_NOTICE` and simulation `codex-usage-notice`.

## [0.83.27] - 2026-12-21

### Changed

- Release of the Codex CLI 0.179.0 limit-composer fix (0.83.26) after a
  maintenance pass: every pin, GitHub Action and the container base image
  are current, documentation links and Mermaid diagrams validate, and no
  Dependabot alert is open. The README installs 0.83.27.

## [0.83.26] - 2026-12-21

### Fixed

- A Codex CLI 0.179.0 usage limit read as an active session, so no
  continuation followed its reset: the new "N background terminals running"
  row above the composer, the composer's blank padding and a status line
  wrapped before a separator kept the banner out of the live window. That
  exact row is dropped before recognition, the Codex live window grows from
  eight to twelve rows (a historical banner still never counts), and the
  wrapped status line may end in `Main [default]`. Fixture
  `CODEX_0_179_LIMIT_BACKGROUND_TERMINALS` and its fail-closed variants.

## [0.83.25] - 2026-12-21

### Changed

- Release of the README project-history chart (0.83.22), the text-free
  `footer=` diagnostic for refused Claude permission footers (0.83.23) and
  the documented F10/F11 evidence tasks (0.83.24). The README installs
  0.83.25.

## [0.83.24] - 2026-12-21

### Changed

- OPEN_ISSUES lists the remaining F10 and F11 permission-layout tasks and the
  evidence to collect the next time either refusal appears; PLAN links them.

## [0.83.23] - 2026-12-21

### Added

- A Claude permission box refused at the footer check now logs `footer=`
  next to `shape=`: the footer row's hints piece by piece, known hints by
  name and any other piece as Claude hint-vocabulary words only (`KEY` for a
  key chord, `N` for a number, `?` for anything else), never screen text.
  Since 2026-12-16 such boxes appear while background tasks run, and Claude
  Code 2.1.349+ only knows "repeat to stop background agents"; the next
  refusal now shows whether that is the unknown piece. The box still fails
  closed and is left to the operator.

## [0.83.22] - 2026-12-21

### Added

- A "Project history" section in the README: a lines-of-code chart per area
  (core, provider recognizers, terminal UI, tests, tooling, documentation)
  across every commit, with release markers and the test-to-product-code
  ratio, generated by `scripts/history_chart.py` and checked for staleness
  by the local pipeline and CI.

## [0.83.21] - 2026-12-21

### Changed

- Maintenance release after a full verification pass: every pinned
  dependency, GitHub Action and the container base image is at its latest
  stable release, documentation links and Mermaid diagrams validate, and no
  Dependabot alert is open. The README installs 0.83.21.

## [0.83.20] - 2026-12-21

### Changed

- Dependencies moved to their latest stable releases: ruff 0.17.8, mypy
  2.5.0, `softprops/action-gh-release` v3.1.0 (verifies uploaded assets
  before publishing) and the refreshed `python:3.14-slim` base image digest
  (Python 3.14.11).

## [0.83.19] - 2026-12-21

### Fixed

- `fullAutoMode.sh` no longer pipes `pipx list` into `grep -q`: under
  `pipefail` an early grep exit could fail the producer and misreport an
  installed tool as missing (ShellCheck 0.12.0 SC2337). The listing is now
  passed as a here-string.

## [0.83.18] - 2026-12-11

### Changed

- Maintenance release after a full verification pass: every pinned
  dependency, GitHub Action and the container base image is at its latest
  stable release, documentation links and Mermaid diagrams validate, and no
  Dependabot alert is open. The README installs 0.83.18.

## [0.83.17] - 2026-12-11

### Fixed

- An agent restarted in a Konsole tab is watched again. Konsole caches its
  foreground process and kept naming the tab's shell, so a Claude Code
  restarted in a background tab read as an idle shell and its permission boxes
  were never answered. When Konsole names the session-leading shell, the
  adapter now uses the kernel's foreground process-group leader for that
  terminal, but only when it leads its own group in the same session on the
  same terminal; anything else keeps Konsole's answer. The README installs
  0.83.17.

## [0.83.16] - 2026-12-11

### Changed

- Maintenance release after a full verification pass: every pinned
  dependency, GitHub Action and the container base image is at its latest
  stable release, documentation links and diagrams validate, and no
  Dependabot alert is open. The README installs 0.83.16.

## [0.83.15] - 2026-12-11

### Changed

- The README installs the 0.83.15 release, which carries the Claude Code
  2.1.341 "enter to continue" fix and the current development tooling.

## [0.83.14] - 2026-12-11

### Fixed

- Claude Code 2.1.341 tabs continue after a usage-limit reset again. Claude now
  prints "∷ Usage limit has reset · enter to continue" without "press", which
  matched nothing, so a tab whose armed wait did not resume by itself stayed
  parked. That exact line now gets the single Enter it asks for, and Claude's
  own limit banner in the same turn counts as the limit it answers, so a
  watcher restarted while Claude waits continues it as well. An affordance
  with no limit in its turn on a session never seen blocked, or quoted inside
  a sentence, still stays manual. Fixture `CLAUDE_2_1_341_RESET_ENTER`,
  simulation `claude-reset-enter`.

## [0.83.13] - 2026-12-11

### Changed

- Development tooling moves to ruff 0.17.7 and the dependency audit job to
  pip 26.3.1, the latest stable releases.

## [0.83.12] - 2026-12-10

### Changed

- The README shows measured line coverage, branch coverage and mutation score
  badges, read from the `quality-metrics.json` asset of the latest release,
  instead of a fixed coverage badge.

## [0.83.11] - 2026-12-10

### Added

- Behavioural tests that pin exact rendered output, verdicts and boundaries
  across the classifier, CLI parser, doctor, event display, metrics, picker,
  preferences, provider matching, quota, simulation reports, summary,
  timeparse, TUI keys and the dashboard cells, theme and rendering. They raise
  the measured mutation score of the whole package from 71.11% to 83.35%
  (17181 of 20613 mutants killed; timeouts and suspicious mutants count
  against), so the 80% mutation gate passes.

## [0.83.10] - 2026-12-10

### Fixed

- Claude Code 2.1.341 right-aligns "~113k uncached · /clear to start fresh"
  under the limit banner once the prompt cache goes cold during the wait. The
  row kept the exact limit composer from being recognised, so the timed
  `continue` was still refused. Exactly that passive hint is now accepted;
  any other row still leaves the screen manual.

## [0.83.9] - 2026-12-10

### Fixed

- Codex limit banners with the "Visit .../settings/usage to purchase more
  credits or" and "Upgrade to Plus ..., or" hints (0.175.0 binary strings) get
  the same opted-in timed continue as the Pro variant, for the five-hour and
  the weekly reset alike; no hint is followed, and the admin-request banner
  stays manual.

## [0.83.8] - 2026-12-10

### Fixed

- Claude Code 2.1.341 names the session window "5-hour" and appends "· out of
  usage credits" to the limit banner. The banner matched no pattern, the tab
  read as working, and the timed `continue` after the reset never came. The
  five-hour banner is now the exact limit composer again.
- A bare reset clock on a five-hour-only banner that the watcher first sees
  after it passed is anchored today instead of tomorrow; weekly and other
  limits keep the roll-forward.
- An unknown Claude limit kind reads as blocked (manual) instead of working.
- New `claude-five-hour-late-sighting` simulation; Claude verified against
  2.1.341.

## [0.83.7] - 2026-12-09

### Added

- Mutation testing with mutmut 3.10.0 (new `mutation` extra) over the complete
  runtime package: `scripts/mutation.sh` runs it locally or as one CI shard,
  `scripts/mutation_shards.py` assigns every module to exactly one shard and
  merges the verdicts, and the new `Mutation` workflow runs eight shards on
  every push to `master` and fails below an 80% score.
- Releases run the mutation gate for the tagged commit and attach
  `quality-metrics.json` with the measured line coverage, branch coverage and
  mutation score.

## [0.83.6] - 2026-12-09

### Added

- `scripts/quality_metrics.py` gates line coverage and branch coverage
  separately (100% each, on the exact ratio) after the combined floor, and
  records the measured values in `artifacts/quality-metrics.json`. Its
  `mutation` subcommand scores a mutmut run counting only killed mutants.

## [0.83.5] - 2026-12-09

### Fixed

- USAGE no longer renders half of the permission-prompt sentence as a stray
  list item; archived reports label their code fences and carry a heading.

## [0.83.4] - 2026-12-09

### Changed

- Dev toolchain: `cyclonedx-python-lib[validation]` 11.13.0 -> 11.14.0.
- Container base image `python:3.14-slim` moved to its current digest.
- Every other pin (pytest, pytest-cov, ruff, mypy, build, reuse, pip-audit,
  spdx-tools, setuptools, pip, the GitHub Actions and the Dockerfile frontend)
  was already on its latest stable release.

## [0.83.3] - 2026-12-09

### Fixed

- The source distribution no longer asks for licence files under `src/` that
  do not exist, and the container image build installs the wheel without
  pip's running-as-root warning; both builds are now warning-free.

## [0.83.2] - 2026-12-09

### Fixed

- The fake D-Bus daemon in the tests shuts down and joins its server thread,
  so later pseudo-terminal tests no longer fork a multi-threaded process.
- pytest treats every warning as an error, so leaked threads, unclosed
  responses and deprecations fail the suite.

## [0.83.1] - 2026-12-09

### Fixed

- The provider status-page poll closes an HTTP error response (including the
  `304 Not Modified` revalidation) instead of leaving its body and socket to
  the garbage collector.

## [0.83.0] - 2026-12-08

### Added

- Danger veto for auto-yes: before Enter, and again on the re-read just
  before the keypress, an exact permission box is checked against danger
  rules. A match leaves it to the operator: privilege escalation, deletes
  outside the project, force pushes and other history rewrites, downloads
  piped into a shell, disk, power and kill commands, system files and
  permissions, credentials, Claude's and Codex's own settings, publishing,
  merges, HTTP DELETE and dropped databases. A command box whose top is out of
  view is left too (`command-cut-off`); a tall box whose top rule is still on
  screen is judged whole.
- File edits are judged by where they write (header path and question, or
  Codex's destination), never by the file content.
- The detail panel shows `danger rule <id>`; the log records
  `reason=dangerous-command danger=<id>`, never the command. New simulation
  `auto-yes-leaves-dangerous-commands`.

## [0.82.0] - 2026-12-08

### Changed

- Claude permission footers are read as a set of known hints instead of a
  fixed sentence: `Esc to cancel` plus optional `Tab to amend`, the
  stop-background-agents hint and the report-unwanted-prompt hint, each at
  most once, in any order. Claude has reordered and moved these hints in
  several releases, and each move left permission boxes unanswered. A
  reworded, repeated, empty or unknown hint still fails closed.

## [0.81.6] - 2026-12-08

### Fixed

- Claude Code 2.1.339 permission boxes from the main agent were refused as
  `unsupported-permission-layout`: with no header hint, Claude keeps the
  report hint in the footer, "Tab to amend · <keys> to report unwanted prompt
  · Esc to cancel". That exact order is accepted now, from a live fixture;
  both hints together, a reworded hint or any other order still fail closed.

## [0.81.5] - 2026-12-08

### Changed

- Pause moved from Space to `s` (suspend): press `s` to stop and resume
  watching. Space is no longer bound.
- `p hibernate` and `s suspend` now lead the dashboard's key line and its
  bottom bar at every width, so the hibernate key is visible without the help.
- Docs cross-checked: README, USAGE (key table, redaction of profile
  suffixes, keys forwarded by an attached viewer), vision and plan.

## [0.81.4] - 2026-12-08

### Fixed

- Test the version line `doctor` reads from a tool that runs, which GitHub's
  runner (without Konsole or qdbus) never reached. 0.81.3's release workflow
  stopped one line short of the 100% floor; 0.81.4 replaces it.

## [0.81.3] - 2026-12-08

### Fixed

- Reach the 100% coverage floor on GitHub Actions too: the KDE desktop check,
  a tool that cannot start, a view socket that cannot start and two equally
  fresh Claude status-line files are now tested directly instead of only
  being reached on a developer machine. 0.81.2's release workflow stopped at
  99.9% for this reason; 0.81.3 replaces it.

## [0.81.2] - 2026-12-08

### Changed

- The pipeline now enforces 100% statement and branch coverage (was 99%).
  New tests cover the hibernate key's multiplexer and unreadable-screen
  refusals, a non-dict control request, a non-string Claude bridge command,
  a renumbered Codex approval menu, picker input with words between numbers,
  terminal session states and evidence for a pattern found nowhere.
  Unreachable branches were simplified away instead of tested.

## [0.81.1] - 2026-12-08

### Fixed

- `x` (redact) now also hides the profile suffix: `claude-dmo` and
  `codex-dmo` show as `claude` and `codex` in the profile column and the
  details panel, so a screenshot names no company profile.

## [0.81.0] - 2026-12-08

### Added

- `p` in the dashboard types "stop the work, stop the background worker, i
  must hibernate. do this now!" into every Claude and Codex tab, watched or
  not, so the agents stop before the laptop hibernates. It reaches drafts,
  working agents and tabs at a limit, and works while paused. It still
  requires input control outside observe mode and a revalidated agent process,
  and skips a permission box or any numbered menu, where Enter would pick an
  item. A `simulate` scenario (`hibernate-skips-menus`), unit, dashboard-loop
  and pseudo-terminal tests cover it.

### Changed

- Pause and resume moved from `p` to Space.

## [0.80.6] - 2026-12-08

### Changed

- Scan selected sessions every 0.5 s by default instead of every 2 s, so an
  exact permission box is normally answered within a second. Reading eleven
  Konsole screens takes about 0.11 s; the dashboard's `-`/`+` keys and
  `SCAN_INTERVAL` still change it.

## [0.80.5] - 2026-12-08

### Fixed

- Answer Claude Code 2.1.339 permission boxes again. The footer now reads
  "Tab to amend[ · <keys> twice to stop background agents] · Esc to cancel"
  (Esc last) and the report hint plus a queue position ("1 of 9") moved into
  the header row. Every such box was refused as
  `unsupported-permission-layout layout=footer` (seen live 2026-12-08 on a
  background code-review agent's queued boxes in a company-profile tab).
  Regression fixture transcribed from that screen; verified Claude Code
  version 2.1.339.

## [0.80.4] - 2026-12-08

### Changed

- Forbid AI attribution (assistant `Co-Authored-By:` trailers, "generated
  with" lines) in commits, tags, release notes and pull requests.

## [0.80.3] - 2026-12-07

### Fixed

- Report a limit whose printed reset could not be anchored as
  `reset-not-anchored` instead of `retry-state-unreadable`, which now means
  only a corrupted retry state file. The 2026-12-07 soft-wrapped Codex banner
  was logged under the wrong name, which pointed the investigation at the
  state file first.
- Back off a failed Claude account lookup for a minute per profile, so the
  service's first scan after a dashboard attaches waits at most one
  `claude auth status` timeout per profile rather than one per tab.
- Document the PROFILE and ACCOUNT lookup in ARCHITECTURE and the new reason
  in USAGE.

## [0.80.2] - 2026-12-07

### Fixed

- Continue a Codex tab after its usage-limit reset when the banner wraps
  "... or try" / "again at 3:37 AM." across two rows. The reset hint matched
  only the joined screen and then carried no text, so no retry episode was
  anchored and every check refused with `retry-state-unreadable` until the
  operator typed `continue` by hand (seen live on Codex CLI 0.173.0,
  2026-12-07). A pattern that matches only across a soft wrap now reports the
  joined pair of rows as its evidence. Regression fixture transcribed from the
  live tab.

## [0.80.1] - 2026-12-07

### Changed

- Raise the enforced combined statement and branch coverage from 98% to 99%
  with 85 behaviour tests: the supervisor's refusal paths (identity drift,
  tmux, unsafe sessions, actions in flight, unsettled continuations), the
  dashboard loop's key and view handling, and fail-closed recognizer
  variations. Three statements no test can reach are documented, not
  excluded.

## [0.80.0] - 2026-12-07

### Added

- An `unsupported-permission-layout` event now carries `shape=`, the refused
  Claude box's text-free row structure (footer, menu, question, rules,
  bordered rows, blanks, with run counts). Boxes such as F10/F11 vanish within
  a second; their next appearance can now be transcribed into a fixture from
  the log alone. Screen text is still never logged.

## [0.79.3] - 2026-12-07

### Fixed

- Verify Codex CLI 0.173.0 permission menus from a live capture instead of
  binary strings alone: the command and file-edit menus are unchanged apart
  from a new "Environment: local" row and are answered as before (live
  fixtures added). The terminal-input, network and permission menus keep
  their titles in the 0.173.0 binary. Closes F12, which wrongly reported the
  menus as rewritten: Codex assembles the item text at runtime. Codex CLI
  0.173.0 is now the verified release.

## [0.79.2] - 2026-12-06

### Fixed

- Answer a tall Claude Code 2.1.337 permission box whose explanation is the
  read-block refusal with its fixed advice ("... Add the directory with
  /add-dir, or remove that setting."); before, it passed only while the box's
  top rule was visible. Its unobserved siblings stay manual. Claude Code
  2.1.337 is now the verified release.
- Record that Codex CLI 0.173.0 rewrote its permission menu items (F12):
  Codex permission menus stay manual until a live menu is captured.

## [0.79.1] - 2026-12-04

### Fixed

- The default `claude` profile still showed no account: the lookup set
  `CLAUDE_CONFIG_DIR=~/.claude` explicitly, and Claude Code then reads
  `~/.claude/.claude.json` instead of its default `~/.claude.json`. A session
  without the variable is now asked about without it.

## [0.79.0] - 2026-12-04

### Added

- A `PROFILE` column shows the alias home each session was started from
  (`claude`, `claude-dmo`, `codex`, `codex-dmo`), read from the
  session process's `CLAUDE_CONFIG_DIR`/`CODEX_HOME`; `ACCOUNT` now holds
  the e-mail alone.

### Fixed

- The dashboard showed every account as `unavailable`: it attaches to the
  background service, which never looked accounts up, and the service's PATH
  lacks `~/.local/bin`, where `claude` lives. The service now shows the
  profile at once and looks accounts up once a dashboard has attached, once
  per session; still display-only, never logged or persisted.

## [0.78.15] - 2026-12-04

### Fixed

- Answer Claude Code 2.1.336 permission boxes again: the footer may now end
  with Claude's "· ctrl+x r to report unwanted prompt" hint, which made every
  box fail closed at the `footer` stage. Only that exact hint is accepted;
  its "reported" notice and any other wording stay manual. Claude Code
  2.1.336 is now the verified release.

## [0.78.14] - 2026-11-30

### Changed

- Prepare the public release with the paused-work notes and the updated
  release action; align the tagged installation command with this release.

## [0.78.13] - 2026-11-30

### Changed

- Update the pinned `softprops/action-gh-release` GitHub Action v3.0.4 ->
  v3.0.5; every other pin was already current.

## [0.78.12] - 2026-11-28

### Changed

- Record the paused state of the Claude Code 2.1.332 permission work: what
  was fixed and released, and the two uncaptured refusal shapes (F10 REPL
  `footer`, F11 `box-top`) left for the next capture.

## [0.78.11] - 2026-11-28

### Changed

- Prepare the public release with tall permission boxes carrying Claude's
  no-rule-match explanation answered again; align the tagged installation
  command with this release.

## [0.78.10] - 2026-11-28

### Fixed

- Claude Code auto-yes answers tall permission boxes whose explanation is
  Claude's plain no-rule-match reason, "This command requires approval",
  again; the full-window fallback refused it as an unknown explanation.

## [0.78.9] - 2026-11-28

### Changed

- Prepare the public release with Claude Code 2.1.332 permission boxes
  answered again (the unanalyzable-command read-block clause and the scroll
  hint of a box taller than the window), the current dependency pins and
  up-to-date documentation; align the tagged installation command with this
  release.

## [0.78.8] - 2026-11-28

### Fixed

- A permission box showing Claude's scroll hint is accepted only through its
  dashed separator and template explanation: the hint proves the box's top
  rule is off screen, so a solid rule inside the preview can no longer stand
  in for it and skip the explanation check.

## [0.78.7] - 2026-11-28

### Changed

- Bring the documentation up to date: timed retries start one minute after
  the reset and cover Claude's window limit, the per-run whip counter is not
  saved while all-time totals live in `whip.json`, the attach-only dashboard
  is shipped work, the whip reaches every revalidated agent tab, the gate
  helper scripts are documented, the component diagram lists every module,
  and provider version history is removed from current documents.

## [0.78.6] - 2026-11-28

### Changed

- Record Claude Code 2.1.332 as the verified release, checked against its
  live MPT permission screens and binary strings.

## [0.78.5] - 2026-11-28

### Fixed

- Claude Code auto-yes answers permission boxes taller than the window
  again: Claude now writes a bare "↑ N more lines" scroll hint into the blank
  row above the footer (or below the footer), which the exact-frame check
  refused as an unknown layout. Exactly one bare hint is accepted and stays in
  the fingerprint; a hint with a note, a second hint or a down arrow still
  fails closed.

## [0.78.4] - 2026-11-28

### Fixed

- Claude Code auto-yes answers tall heredoc, stdin and subshell commands
  again: Claude now appends a fixed "under the read block ... a command the
  shell parser cannot analyze asks the person" clause to their read-block
  explanation, which the exact-frame check refused as an unknown layout. The
  clause is accepted only after a bounded reason and with nothing after it.

## [0.78.3] - 2026-11-28

### Changed

- Update the dev pin `cyclonedx-python-lib` 11.12.0 -> 11.13.0 and the
  `python:3.14-slim` container base image digest to the latest stable
  releases; every other pin was already current.

## [0.78.2] - 2026-11-24

### Changed

- Prepare the public release with all-time whip counts at the service level
  and Codex 0.172.0's wrapped status line read as one row, so idle Codex
  tabs receive whips again; align the tagged installation command with this
  release.

## [0.78.1] - 2026-11-24

### Fixed

- All-time whip counts that a failed write could not save are added by the
  next successful one, and a watcher that only reads (an observer or a
  second dashboard) shows the service's current counts.

## [0.78.0] - 2026-11-24

### Added

- The service keeps all-time whip counts across restarts in `whip.json`
  beside its state: cracks that reached the delivery gate and reminders
  typed, including after waiting. The dashboard title shows them after the
  run counts (`all-time C/R`) and `summary` adds `Whip all time`. Only
  the input controller writes them; the file holds counts only.

## [0.77.3] - 2026-11-24

### Fixed

- An idle Codex 0.172.0 composer no longer reads as a draft when its long
  status line wraps onto a second row; whips and other empty-composer checks
  reach it again. Only the exact observed status line is accepted, on one row
  or wrapped once; every variation still fails closed.

## [0.77.2] - 2026-11-24

### Changed

- Prepare the public release with Konsole reads over one persistent
  session-bus connection (about 78% less scan time and no qdbus launches for
  reads on the measured desktop); align the tagged installation command with
  this release.

## [0.77.1] - 2026-11-24

### Fixed

- The session-bus client unescapes percent-encoded bus addresses and passes
  only plain integer arguments over the bus.

## [0.77.0] - 2026-11-24

### Changed

- Konsole reads (listing, process IDs, titles, screen text) use one persistent
  standard-library session-bus connection instead of launching `qdbus6` for
  every call. On this desktop a warm five-agent scan fell from 77.5 ms to
  17.4 ms, a Konsole listing from 233 ms to 4.8 ms and child-process CPU per
  scan from 62 ms to 0. `sendText` still uses `qdbus6`; a transport failure
  falls back to it per call. The live benchmark reports the transport, child
  CPU and listing time.

## [0.76.8] - 2026-11-24

### Changed

- Prepare the public release with attached dashboards that survive a slow or
  restarting background service and the current container base image; align
  the tagged installation command with this release.

## [0.76.7] - 2026-11-24

### Changed

- Move the container base image to the current `python:3.14-slim` digest;
  every Python and GitHub Actions pin is already the latest stable release.

## [0.76.6] - 2026-11-24

### Fixed

- While the attached view waits for a busy service it keeps the last frame on
  screen under the waiting notice instead of blanking the dashboard.

## [0.76.5] - 2026-11-24

### Fixed

- An attached dashboard no longer closes when one service reply is slow: the
  background service answers attached views between the per-session steps of
  a long scan (keys wait until the scan ends), and the view retries a busy or
  restarting service for 30 seconds without resending keys before it reports
  `stopped answering`.

## [0.76.4] - 2026-11-20

### Changed

- Prepare the public release with more Claude auto-yes coverage (tall
  subagent boxes, explanation templates, logged layout stage), auto-yes on at
  full-auto start including the background service, and dashboards that attach
  to the running service; align the tagged installation command with this
  release.

## [0.76.3] - 2026-11-20

### Changed

- Documentation describes the default-on auto-yes and the attaching dashboard
  in the README first flight, the permission-approval requirements and the
  background-service section.

## [0.76.2] - 2026-11-20

### Fixed

- An attached dashboard opens in the operator's saved theme and panels: the
  headless service now loads the display preferences it draws with, instead
  of defaults that a display key would then partly save over them.
- The headless service stops provider-health polling a minute after the last
  attached dashboard request instead of polling until it exits.

## [0.76.1] - 2026-11-20

### Fixed

- Claude's permission box again looks for its solid top rule only within 40
  rows of the question. v0.74.5 searched the whole screen, so an unrelated
  rule far above a tall preview would have framed the box without the
  explanation check. Tall boxes such as Claude Code 2.1.329's subagent prompt
  are still answered through the dashed separator, the stripped `│` border and
  the explanation template families.

## [0.76.0] - 2026-11-20

### Added

- An interactive `agent-while-true run` attaches to the running background
  service instead of starting a second watcher. The service serves a
  user-private `agent-while-true.view` socket for its whole run; the attached
  dashboard shows the service's own frame, sends its keys there (`A`, `y`,
  `w`, `p`, display keys and scrolling act on the service through its gates)
  and `q` closes only the view. The viewer reads no terminal, quota or log.
  `--standalone` keeps the separate-watcher behaviour, and `fullAutoMode.sh`
  attaches when a controller already runs. The headless service now wakes for
  a viewer's request instead of sleeping through its scan interval.

## [0.75.0] - 2026-11-20

### Changed

- Full-auto starts with auto-yes on, at the maintainer's request: the headless
  `--auto` service now answers exact Claude Code and Codex CLI permission
  prompts too, and `Shift+A` arms auto-yes along with full-auto unless `y` was
  already pressed in that dashboard. Previously the input-owning service could
  never enable auto-yes, so `claude-dmo` sessions waited on every prompt while
  an observing dashboard ran beside it. The new `AUTO_YES_AT_START` setting
  (default `true`) restores the old off-at-start behaviour; the `y` key's
  runtime choice is still never saved. Observe and ask mode never start with
  it on, and every answer keeps the exact-menu and revalidation gate. New
  `auto-yes-on-at-start` safety scenario.

## [0.74.6] - 2026-11-20

### Added

- An `unsupported-permission-layout` `approval_status` event now carries
  `layout=<stage>`, the first Claude permission-frame check the screen failed
  (`footer`, `last-item`, `middle-item`, `yes-cursor`, `question`, `box-top`
  or `explanation`). The ~250 recent refusals could not be attributed because
  the log rightly holds no screen text; the stage name stays text-free and
  names what to capture next.

## [0.74.5] - 2026-11-20

### Fixed

- Auto-yes answers Claude Code 2.1.329's tall subagent permission boxes. A
  command preview of about seventy rows pushed the box's solid top rule beyond
  the 40-row search, and the explanation rows below the dashed separator carry
  the box's `│` border, so the prompt was refused as an unsupported layout.
  A farther rule on the visible screen now frames the box when no other
  question or cursor lies between, the border is stripped, and the fallback
  explanation accepts Claude's own template families (read-block, `Contains`,
  classifier and rule-override sentences). Menu, footer and veto checks are
  unchanged.

## [0.74.4] - 2026-11-20

### Changed

- Update dependencies to their latest stable releases: Ruff 0.17.4 → 0.17.6
  and the Dockerfile frontend 1.28.0 → 1.29.0. setuptools, the other dev
  tools, every pinned GitHub Action and the Python 3.14-slim base digest were
  already current.

## [0.74.3] - 2026-11-11

### Changed

- Prepare the public release that always keeps the current model on Codex's
  rate-limit model-switch dialog, plus the profiling fixes; align the tagged
  installation command with this release.

## [0.74.2] - 2026-11-11

### Changed

- Document the hourly removal of day-old Claude bridge documents whose process
  has exited.

## [0.74.1] - 2026-11-11

### Changed

- Profiled a real dashboard scan and removed its avoidable costs. Claude
  statusline files of exited processes, untouched for a day, are now pruned
  once an hour: they can never match a live process again, yet every scan
  stat'ed them twice. On this machine 338 of 344 files were such leftovers;
  Claude quota reads fell from 12.6 ms to 0.4 ms per scan.
- Cache the dashboard's rendering of its activity-feed log lines: retokenising
  the same lines on every frame was the largest per-frame cost (3 ms to ~0).
- `summary` parses log timestamps by fixed width instead of strptime: 1.56 s to
  0.89 s over 215,000 retained log lines, identical output.

## [0.74.0] - 2026-11-11

### Added

- Always keep the current model on Codex's rate-limit model-switch dialog
  ("Approaching rate limits - Switch to <model> for lower credit usage?"). In
  full-auto (`ALLOW_KEEP_CURRENT_MODEL`, default on) the exact 0.167.0 dialog,
  cursor on the switch, gets Down+Enter once per appearance onto
  `2. Keep current model`, after identity and dialog revalidation. Never the
  switch, never the setting-changing "never show again". A dialog that
  outlives the keypress is reported once and left to the operator. Seen live:
  the dialog covered a passed limit and its timed continuation never ran.
- Anchor the limit banner's reset while that dialog is open, and read a bare
  Codex reset clock already past as passed today, not tomorrow: Codex prints a
  bare clock only for a same-day reset. The stuck tab's "2:08 PM", first seen
  at 17:41, would otherwise have waited until the next afternoon.

## [0.73.2] - 2026-11-11

### Changed

- Prepare the public release of the whip that reaches every agent tab; align
  the tagged installation command with this release.

## [0.73.1] - 2026-11-11

### Fixed

- Put the whip's waiting and skip counts before its sample reminder in the
  last-event line, so a long reminder cut off at the panel edge no longer hides
  them.

## [0.73.0] - 2026-11-11

### Added

- The whip reaches every Claude/Codex tab, watched or not. A tab with a draft,
  a prompt, exhausted quota or an action in flight keeps its reminder in memory
  for up to 15 minutes and gets it once its input box is free, through the full
  revalidating gate; drafts and prompts are never typed into. Claude visibly
  running background agents is asked to pass the reminder on.

## [0.72.3] - 2026-11-11

### Changed

- Prepare the public release of the Codex 0.167 limit fix, the delayed retry
  backoff and Claude's timed limit continuation; align the tagged installation
  command with this release.

## [0.72.2] - 2026-11-11

### Changed

- Update ruff 0.17.4 and refresh the Python 3.14-slim image digest.

## [0.72.1] - 2026-11-11

### Fixed

- Hold Claude's limit composer to its printed reset in every mode: in ask mode
  a fresh status-line gauge reading "available" no longer offers `continue`
  before the reset (found by the branch review).

## [0.72.0] - 2026-11-11

### Added

- Continue Claude's exact window-limit composer after its printed reset in
  full-auto (`ALLOW_CLAUDE_TIMED_RESUME`, default on): `continue` is typed on
  the same persistent `RETRY_SCHEDULE` backoff as Codex, verified by two
  working observations, while the passive `/upgrade or /usage-credits` hint is
  never selected and every credit, spend, admin, reset-credit, model-change,
  wait-menu and armed-wait screen keeps its existing handling.

## [0.71.9] - 2026-11-11

### Changed

- Back off continuation retries after a printed reset: the default
  `RETRY_SCHEDULE` now waits one minute, then 2, 5, 10, 15, 30, 30 and 4x60
  minutes (11 attempts, about six hours) instead of retrying within seconds.

## [0.71.8] - 2026-11-11

### Fixed

- Recognise Codex CLI 0.167.0's limit composer again: a dated reset
  (`try again at Nov 11th, 2026 2:48 AM`), the `↳ Recap:` block above the
  composer and the status row's thread title with `Main [default]` each hid the
  exact screen, so an overnight limit was never continued after its reset.
  Recap text that reads like any recognised prompt still fails closed.

## [0.71.7] - 2026-11-05

### Changed

- Prepare the public release of the dependency refresh and input safety fixes;
  align the tagged installation command with this release.

## [0.71.6] - 2026-11-05

### Fixed

- Require the exact tested Codex limit screen and a visibly empty composer for
  continuation, and refuse unconfirmed elapsed-reset retries in ask mode.
  Ambiguous draft and footer rows remain manual for resume and whip input.
- Preserve the visible Codex approval preview when revalidating its fingerprint.
- Keep a live Claude data-disclosure warning manual, with a redacted regression.

### Changed

- Clarify whip delivery to selected terminal sessions and the limits of
  current provider-version verification.

## [0.71.5] - 2026-11-05

### Changed

- Update the pinned development tools pytest, mypy and reuse, the security
  workflow's pip, two release actions and the Python 3.14-slim image digest.

## [0.71.4] - 2026-10-27

### Changed

- Refresh exact pins: setuptools 84.2.1, Ruff 0.17.3, setup-python v7.1.0,
  login-action v4.7.0 and the Python 3.14-slim multi-architecture image digest
  (CPython 3.14.10). Other package/action/frontend pins remain verified current;
  runtime dependencies remain empty and the supported minor stays 3.14.
- Publish the v0.71.3 clipped-Claude-approval recovery fix with aligned tagged
  installation instructions. Exact permission rules and safety gates remain
  unchanged; the seven historical MPT layouts still need capture for verification.

## [0.71.3] - 2026-10-26

### Fixed

- Recover an existing tested Claude permission frame whose top border is clipped
  by the normal 40-row terminal read. An incomplete approval observation gets
  one bounded 80-row reread with fresh process/classification checks. The exact
  permission grammar, preview fingerprint, one-time selection and pre-send
  revalidation are unchanged; failed reads and unknown layouts stay manual.
- Add transport-boundary, race, lifecycle, safety-simulation and PTY regressions.
  The boundary fixture is explicitly synthetic, derived from an existing capture;
  it does not claim to reproduce all seven historical MPT menu appearances.

## [0.71.2] - 2026-10-21

### Changed

- Prepare the public performance release and point tagged installation at the
  same verified version. Includes all v0.71.1 polling and quota optimizations;
  dashboard layout and automation policy are unchanged.

## [0.71.1] - 2026-10-21

### Changed

- Reduce repeated Claude quota JSON decoding with bounded file-version caching;
  process binding, file changes and original observation timestamps remain checked.
- Keep a headless fallback watcher in lightweight standby while another watcher
  controls input; refresh discovery and persisted action state before reclaiming.
- Avoid unused terminal-title queries during headless discovery and unused
  activity-history reads in the service.
- Add deterministic operation-count regressions and a privacy-safe repeatable
  quota benchmark. Safety gates and operator automation switches are unchanged.

## [0.71.0] - 2026-10-21

### Added

- Automatic, bounded same-model Codex capacity recovery in full-auto mode.
  The exact tested capacity screen requires an empty composer, fresh available
  quota and immediate identity/prompt revalidation. Observe and ask never retry.
- Persistent process/session-bound capacity attempts survive restart and screen
  redraws. Capacity and exhausted-budget recovery remain separate; no model,
  subscription or paid setting changes are made.
- Pinned unblock-action total and separate verified capacity recovery counter,
  alongside permission answers, verified budget restarts and armed waits.

## [0.70.0] - 2026-10-21

### Added

- This-run dashboard counters distinguish one-time permission answers, verified
  budget restarts and armed provider waits. Retries and historical actions do
  not inflate successful recovery counts; counters reset with the watcher.
- Plain-language activity history and `logs`, with `logs --raw` preserving the
  structured diagnostic view. No terminal text or private account data is added.
- Readable activity identifies the affected tab/process and hides routine time
  samples without deleting telemetry or changing day/week reports.

### Changed

- Task-first documentation: preflight, controls, troubleshooting and reader
  routes, with an evidence-backed feature showcase for GitHub visitors.

## [0.69.0] - 2026-10-20

### Fixed

- Codex sessions using a detached/shared app-server no longer depend on an
  open rollout descriptor in the terminal process tree. A bounded read-only
  quota fallback checks the selected process profile, unchanged identity and
  matching provider account before accepting explicit ordinary-usage evidence.
- No shared server rollout is guessed from its timestamp or project. Unknown,
  mismatched or malformed quota remains unavailable; model and paid choices
  are never selected.

### Release

- Includes the reviewed fixed-model policy, approval-context diagnostics and
  multi-window renewal regressions; installation points at `agentwhiletrue-v0.69.0`.

## [0.68.1] - 2026-10-20

### Fixed

- Approval diagnostics no longer label an exact permission box eligible when
  other recognized paid/model context makes the real approval gate refuse it.
  The detail view reports `conflicting-permission-context`; no input gate changed.
- Added failing-first paid/model context regressions and a safety simulation.

## [0.68.0] - 2026-10-20

### Added

- Correlated controller PID/version metadata on structured events and deduplicated
  approval diagnostics explaining auto-yes, mode, pause, input ownership and
  unsupported permission layouts in logs and dashboard details.
- Explicit fixed-model and human-only paid-choice guidance; legacy paid/model
  automation flags now reject `true` rather than suggesting a supported opt-in.
- Deterministic renewal contracts for five-hour, weekly and model-specific
  budgets, including exactly-once continuation and untouched provider waits.

### Safety

- Public model-choice wording adds refusal coverage only. No unseen model
  dialog is answered, and no persistent stay-model preference is selected.
- No new affirmative permission rule was inferred from transcripts or binary
  strings; exact tested menus, identity checks and provider confirmation remain
  required. Unknown model dialogs display `stay with same model` and stay manual.

## [0.67.12] - 2026-10-20

### Documentation

- Recorded the fixed-model, human-only paid-choice and provider-confirmed quota
  renewal invariants, and the implementation/review plan for approval coverage
  and correlated diagnostics.

## [0.67.11] - 2026-10-20

### Changed

- Updated the exact setuptools build-backend and dependency-audit environment
  pins from 84.0.0 to 84.2.0 after checking the stable, non-yanked PyPI release.
- Updated the dependency-audit pip pin from 26.2.1 to 26.2.2.

## [0.67.10] - 2026-10-17

### Fixed

- Observe-mode rediscovery no longer writes stale action and retry snapshots while pruning expired episodes. A stale observer can no longer erase another controller’s durable pending actions or spent retry budget.
- Initial input-lock acquisition reloads lifecycle state after discovery and selection, preserving updates written by the previous controller while the picker was open.

## [0.67.9] - 2026-10-17

### Fixed

- Read OpenAI health from its complete components endpoint: the summary endpoint omits grouped Codex API entries and caused component-not-found in deployed dashboards.

## [0.67.8] - 2026-10-17

### Changed

- Updated the exact Ruff development pin from 0.17.0 to 0.17.1 and the
  digest-pinned Dockerfile frontend from 1.27.1 to 1.28.0.
- Rechecked every development/build dependency, GitHub Action and Python
  container base against its stable upstream release; other pins remain current.
- The release includes the live-monitoring contributor runbook and points the
  installation command at `agentwhiletrue-v0.67.8`.

## [0.67.7] - 2026-10-17

### Documentation

- Added the contributor monitoring runbook: live controller versus installed
  versions, read-only session inspection, private metadata, bounded observation,
  fixture-first fixes and evidence-based recovery and handoff.
- Recorded the completed overnight observation and renewed monitoring request.

## [0.67.6] - 2026-10-17

### Fixed

- Claude's exact trailing background-agent panel no longer hides the usage
  limit and automatic-wait footer. A live overnight regression is verified as
  `armed-provider-wait`, not falsely reported as a resumed turn.
- Original full-screen composer and permission validation remain intact;
  automatic-wait and paid-credit vetoes are preserved.

### Tests and documentation

- Added the redacted live fixture, recognition and lifecycle regressions, an
  offline pseudo-terminal dashboard test and a dedicated safety simulation.
- Documented the overnight finding and partial live-provider verification.
- The installation command points at `agentwhiletrue-v0.67.6`.

## [0.67.5] - 2026-10-16

### Documentation

- Corrected polling configuration descriptions and generated configuration
  comments: quota is read during scans and pre-action checks, while cached
  health redraw follows the dashboard interval.
- Documented discovery latency, bounded retry exhaustion, dashboard-only
  permission approvals and the limits of automatic continuation.
- Recorded the follow-up live profile audit and corrected Claude's permission
  pattern explanation to describe operator-enabled exact-menu auto-yes.

## [0.67.4] - 2026-10-16

### Fixed

- Codex and codex-dmo quota discovery follows children spawned by runtime
  worker threads, restoring fresh five-hour and weekly meters instead of
  `UNKNOWN/no-rollout-file`. Thread/process traversal stays bounded and
  different profiles remain isolated.
- Codex recovery retains its reset anchor and original bounded retry budget
  when a transient Working redraw is followed by the identical limit banner;
  short redraws no longer count as a completed recovery.
- A successful Codex continuation into an exact one-time tool permission is
  verified as progress before the operator-enabled auto-yes path answers it.

### Documentation

- Closed the Claude natural-reset acceptance item using the retained
  provider-confirmed Enter and verified resume on 2026-10-15.
- Updated the implementation plan and quota-source documentation with the
  live root cause, regression coverage and full-auto operating instructions.
- The installation command points at `agentwhiletrue-v0.67.4`.

## [0.67.3] - 2026-10-15

### Documentation

- README explains regular provider compatibility updates, the goal of covering
  known safely automatable blockers, the separate resume/permission switches,
  and how to update or report a remaining blocker with redacted evidence.

## [0.67.2] - 2026-10-15

### Fixed

- Hidden Codex command previews remain manual with every fullscreen keybinding,
  including customized bindings; rejection uses the stable clipping marker.
- Complete current overlays with hidden previews stay visible as pending manual
  approvals instead of appearing active when their title is above the short
  composer window.

### Changed

- The documented pipx installation points at the reviewed `agentwhiletrue-v0.67.2`
  release, including the refreshed dependency pins and current one-turn
  Claude/Codex approval handling.

## [0.67.1] - 2026-10-15

### Fixed

- Codex auto-yes recognizes exact 0.162.1 approval overlays when their complete
  visible title, denial and footer wrap, including the cross-thread footer. A
  viewport that hides the title or replaces command content with a `view all`
  placeholder remains manual because the hidden command cannot be fingerprinted.

## [0.67.0] - 2026-10-15

### Added

- The dashboard's non-persistent auto-yes switch now handles Codex CLI 0.162.1's
  exact command, patch, terminal-input, one-time-network and turn-permission
  menus. It presses Enter only with the cursor on the one-turn first choice;
  persistent choices, MCP elicitation, user verification and arbitrary
  questions remain manual. Codex never receives Claude's delayed resend.
- A Codex auto-yes safety simulation and provider snapshot fixtures cover the
  complete supported menu family and close negative variations.

### Fixed

- Claude Code 2.1.300's full-window `Auto mode classifier requires confirmation`
  company-account frame is exact-matched and preview-fingerprinted. This fixes
  the long Bash/glab approval prompts found waiting in MPT while preserving
  manual AskUserQuestion and persistent decisions.

### Changed

- Claude Code 2.1.300 and Codex CLI 0.162.1 are the sole verified provider
  releases. The contributor rules, implementation plan and user documentation
  define both providers' bounded one-turn auto-yes grammars.

## [0.66.6] - 2026-10-15

### Changed

- Updated and digest-pinned the Dockerfile frontend to 1.27.1, and extended
  the immutable GitHub Action pin test to cover the dependency-audit workflow.

## [0.66.5] - 2026-10-15

### Changed

- Ruff 0.17.0 and upload-artifact 7.0.2 replace their previous exact pins.
- The dependency-audit workflow pins every GitHub Action to its verified commit.
- The Python 3.14 slim container base advances to the current 3.14.8 multi-platform digest.

## [0.66.4] - 2026-10-11

### Changed

- The README install command points at `agentwhiletrue-v0.66.4`, the reviewed
  release for Claude Code 2.1.296, Codex CLI 0.162.1, current company-account
  permission menus and the shorter versioned whip signature.

## [0.66.3] - 2026-10-11

### Fixed

- The full-window Claude permission fallback now requires one of the exact
  observed company-policy explanation families; unrelated rows between a
  dashed separator and a permission-looking menu fail closed.
- Codex accepts at most one percentage-free model/directory status row below
  an empty composer, so repeated status-looking draft rows remain non-empty.

### Changed

- Contributor and implementation plans record the current Claude 2.1.296 and
  Codex CLI 0.162.1 evidence boundaries.

## [0.66.2] - 2026-10-11

### Changed

- Whip reminders use the shorter requested provenance suffix:
  `(A whip crack from https://github.com/marcelpetrick/AgentWhileTrue vX.Y.Z -
  no reply needed, just keep working.)`.

## [0.66.1] - 2026-10-11

### Fixed

- Codex CLI 0.162.1's percentage-free `model reasoning · directory` status row
  is recognised as exact composer chrome, so the whip and guarded continuation
  no longer mistake an idle empty composer for a draft. The row is fully
  anchored, permits at most one status label, and close variations fail closed.

### Changed

- Codex CLI 0.162.1 is the sole verified Codex release. Current model-switch,
  admin-request, workspace spend-cap and free-trial choices are explicit vetoes
  and can never trigger a continuation.
- The provider-compatibility research report records the upstream evidence,
  company-account alternatives, safety boundary and release plan.

## [0.66.0] - 2026-10-11

### Added

- Auto-yes recognises Claude Code 2.1.296's current two-, three- and four-choice
  permission menus while still pressing Enter only on the visibly selected
  one-time `1. Yes`. The two persistent `Yes, and ...` choices and the final
  `No` are bounded and never selected; a fifth or reworded item fails closed.
- The live managed-account Bash rule-override prompt is covered: when a
  full-window command preview scrolls away the box's top rule, its dashed
  separator and permission explanation are accepted and the entire visible
  preview remains bound into the revalidation fingerprint.

### Fixed

- Auto-yes accepts both exact background-agent footer states: `twice to stop
  background agents` before the first chord and `again to stop background
  agents` afterwards.

### Changed

- Claude Code 2.1.296 is the sole verified Claude release. Current usage-credit
  and organization-cap messages remain unconditional paid/admin vetoes.

## [0.65.16] - 2026-10-07

### Changed

- The README install command points at `agentwhiletrue-v0.65.16`: auto-yes
  past Claude Code's background-agent footer hint and versioned whip cracks.

## [0.65.15] - 2026-10-07

### Changed

- Every whip reminder now names the release that sent it, ahead of the
  project's address: "(A whip crack from Agent While True v0.65.15,
  https://github.com/marcelpetrick/AgentWhileTrue - no reply needed, just keep
  working.)".

## [0.65.14] - 2026-10-07

### Fixed

- Auto-yes answers Claude Code permission prompts again while background
  agents run. Claude Code 2.1.292 then appends "ctrl+x ctrl+k twice to stop
  background agents" to the prompt's footer, and the exact-footer check
  refused the otherwise tested menu, so such prompts waited for the operator.
  The hint is accepted with any key binding in its observed "twice" wording;
  every other footer still fails closed. The regression fixture is transcribed
  from the live screen.

## [0.65.13] - 2026-10-07

### Changed

- The README install command points at `agentwhiletrue-v0.65.13`, the release
  verified against Claude Code 2.1.292 and Codex CLI 0.160.1 only.

## [0.65.12] - 2026-10-07

### Changed

- The Codex recogniser's module description is rewrapped to the project's line
  width.

## [0.65.11] - 2026-10-07

### Changed

- The contributor instructions state that only the latest Claude Code and
  Codex CLI releases are supported and how a new release is verified.

## [0.65.10] - 2026-10-07

### Changed

- Codex CLI 0.160.1, the latest release, is verified and is now the only
  version on record: every limit, retry, credit, reset, downgrade and composer
  string the patterns rely on is identical to 0.160.0's. The usage guide no
  longer carries a history of older Codex releases; every veto pattern stays,
  because a missing literal string does not prove a screen can no longer appear.

## [0.65.9] - 2026-10-07

### Changed

- Claude Code 2.1.292, the latest release, is verified and is now the only
  version on record: its limit headlines, window names, credit and admin caps,
  armed-wait notices, wait menu and permission prompt strings match what the
  patterns expect, and its screen was read live. `doctor` stops asking to verify
  the prompts. The patterns and the usage guide no longer carry a history of
  older Claude Code releases.

## [0.65.8] - 2026-10-06

### Changed

- The README install command points at `agentwhiletrue-v0.65.8`, the release
  that brings the whip back to Claude Code 2.1.292 tabs running subagents.

## [0.65.7] - 2026-10-06

### Changed

- The contributor instructions record the maintainer's standing requests on the
  Python 3.14-only baseline, what a dependency update covers, how a provider
  release that changes a screen is debugged, and what deploying a new version
  includes.

## [0.65.6] - 2026-10-06

### Changed

- Ruff 0.16.10 replaces 0.16.9 in the pinned development toolchain, and the
  container base image moves to the current `python:3.14-slim` digest
  (CPython 3.14.8). Every other pinned tool, the build backend and all pinned
  GitHub Actions were already at their latest stable releases.

## [0.65.5] - 2026-10-06

### Removed

- The last documentation remnants of older Python minors are gone: the
  performance notes drop a profile measured on Python 3.13, and the reusable
  project material states the CPython 3.14-only baseline. Archived plans keep
  their historical test results unchanged.

## [0.65.4] - 2026-10-06

### Fixed

- The whip reaches Claude Code tabs that run subagents again. Claude Code
  2.1.292 lists running subagents in a background-agent panel under its status
  lines, which pushed the composer out of the rows the empty-composer check
  read, so every such tab was skipped as `composer-not-empty`. The exact panel
  (a blank row, the `main` row, then one row per agent) is now cut as chrome
  first; any other row there still fails closed. Regression fixtures are
  transcribed from the live 2.1.292 screen.

## [0.65.3] - 2026-10-05

### Fixed

- Public pipx installation and upgrade commands now select `python3.14`
  explicitly and recreate an older managed environment, so the documented path
  cannot silently retain another Python minor. The quality gate likewise invokes
  every Python-based tool and its version-consistency check through the exact
  validated interpreter, and obsolete PATH-command probing has been removed.
- The README now shows a current, privacy-safe KDE Konsole capture of the 0.65.3
  dashboard rather than the obsolete 0.33.0 interface.

## [0.65.2] - 2026-10-05

### Fixed

- The full-auto installer now removes only an existing Agent While True pipx
  environment before installing the verified wheel with the validated Python
  3.14 executable. Current pipx ignores `--python` when combined with
  `install --force`; the old form could therefore retain an older interpreter.

## [0.65.1] - 2026-10-05

### Changed

- Removed all 88 obsolete future-annotations compatibility directives now that
  Python 3.14 provides native deferred annotations, and use its native ISO-8601
  `Z` timestamp parsing. The release install example now points at 0.65.1.

## [0.65.0] - 2026-10-05

### Changed

- Python 3.14 is now the sole supported runtime. Package metadata rejects older
  interpreters and unreviewed Python 3.15+, the launchers enforce the same
  boundary, and Ruff, mypy, GitHub Actions, release jobs and the pinned
  multi-architecture container base all use 3.14. The former three-version CI
  matrix is one complete 3.14 pipeline by deliberate maintainer decision.
  Direct source imports and standalone quality runs enforce the same boundary;
  managed stale toolchain environments are rebuilt, while custom ones fail
  clearly instead of silently switching the gate back to an older interpreter.

## [0.64.1] - 2026-10-04

### Fixed

- `doctor` now validates the Claude quota bridge executable and process-binding
  assignment as exact, well-formed shell words. A similarly prefixed variable,
  a backup executable whose path merely started with the expected path, or an
  unterminated quoted command can no longer be reported as a working bridge;
  the documented home-relative path remains valid. The terminal-closed safety
  simulation now also proves the explicit `process-gone` refusal.

## [0.64.0] - 2026-10-04

### Added

- Releases now build and publish a non-root `linux/amd64` and `linux/arm64`
  safety-simulator image to GHCR from the exact verified wheel, with BuildKit
  SBOM/provenance and a signed registry attestation. The restrictive entrypoint
  runs the 26 offline fake-terminal scenarios by default and refuses every
  host-facing command; the local/CI pipeline builds and smoke-tests it without
  network, capabilities or a writable root filesystem. README and operator,
  architecture and development documentation define this boundary and include
  a genuine KDE Konsole dashboard capture.

## [0.63.0] - 2026-10-04

### Added

- The canonical quality gate now runs mypy 2.4.0 in strict mode, including
  unreachable-code checks, over the complete runtime package. JSON and
  persistence boundaries now narrow untrusted values explicitly, callable and
  stream contracts are fully typed, and the pinned-toolchain verifier rejects
  a mismatched mypy executable just like Ruff, pytest and REUSE.

## [0.62.0] - 2026-10-03

### Added

- The simulation catalogue now explicitly covers every vision section 40 case:
  a 30-second reset, a reset delayed by 90 seconds, prompt changes during final
  revalidation, closed and replaced terminals, restarted processes, a failed
  continuation with bounded retry, unknown menus, paid-credit prompts and
  model downgrades. A permanent test maps all 18 named requirements to their
  executable scenario.

## [0.61.0] - 2026-10-03

### Added

- `doctor` now reports whether the host distribution is in the validated Arch
  family, whether Codex exposes its app-server interface, and whether Claude's
  passive quota bridge is installed, executable, process-bound and refreshing
  safely. These read-only capability probes never expose configured command
  contents, and their warnings stay provider-local instead of disabling safe
  operation of another provider.

## [0.60.1] - 2026-10-03

### Changed

- `AGENTS.md` now records the maintainer's complete delivery contract: every commit is versioned, continuous pushes apply when explicitly requested, the canonical pipeline runs before every commit and push, container images stay non-root and outside the host-Konsole trust boundary, reusable scripts are documented, and final delivery includes branch review, GitHub About, green Actions, container smoke tests and a clean worktree.

## [0.60.0] - 2026-10-03

### Added

- The whip gains ten original, awkward middle-management reminders in the spirit of The Office and Stromberg, bringing the rotation to fifty. The uniqueness, printable-ASCII, no-reply suffix and recently-used rotation guarantees apply to every new line.

## [0.59.8] - 2026-10-03

### Fixed

- The dashboard whip reaches idle Codex CLI 0.160 composers again. Codex 0.160
  can append an exact warning counter (`⚠ N warning(s) · f2 to view`) after
  `? for shortcuts`, or show its Plan-mode cycle hint as the only footer
  status. Both made the conservative empty-composer check report
  `composer-not-empty`, so no input was sent. A D-Bus capture from the live
  0.160.0 screen and the shipped Plan-mode shape are regression fixtures; only
  those exact footer forms are accepted, and unknown trailing text still fails
  closed. Codex 0.160.0 is now verified (`codex-0.160.x/9`); its limit, retry,
  paid, reset-credit and downgrade wording is unchanged.

## [0.59.7] - 2026-09-30

### Fixed

- Auto-yes no longer leaves a permission prompt waiting for good when its
  Enter did not land. Seen live with Claude Code 2.1.285: the answered box
  stayed on screen unchanged, and because an answered box was only forgotten
  once a scan saw it gone, no scan tried again. The identical box still on
  screen 3 seconds (`APPROVAL_RECHECK_SECONDS`) after its answer now gets
  exactly one more Enter through the full revalidation (`approval_sent` with
  `reason=resent`); if it stays after that too, the scan reports
  `unanswered-after-resend` once, the session details say to answer it in its
  tab, and it gets no third Enter. The summary counts `resent=` separately, and
  `simulate` gains `auto-yes-resends-once`. A fixture is transcribed from the
  live screen.

## [0.59.6] - 2026-09-29

### Changed

- Claude Code 2.1.285 is verified. Its limit headlines, window names, armed-wait
  templates, time formatter, wait menu and permission prompts are identical to
  2.1.284's, so `doctor` no longer asks to verify the prompts.

## [0.59.5] - 2026-09-29

### Fixed

- Codex CLI 0.159's usage-limit reset menu vetoes input again. 0.159 replaced
  "Redeem usage limit reset" with a menu opened by `$` - "Usage limit resets",
  "Choose a different reset", "Resetting your usage..." - which no longer
  matched the reset-credit veto. All of it now does; a mention inside other
  text does not. Codex 0.159.0 is verified (`codex-0.159.x/8`): its limit,
  retry, credit, downgrade and composer wording is otherwise unchanged. The
  doctor test derives its "newer than verified" version instead of naming one.

## [0.59.4] - 2026-09-29

### Fixed

- `localPipeline.sh` runs the gate with exactly the pinned tools. It accepted any
  `ruff`, `pytest` or `reuse` found on `PATH`, so a stray `~/.local/bin/ruff`
  0.15.20 linted local runs while the pin said 0.16.9. The new
  `scripts/check_toolchain.py` compares every installed `dev` distribution and
  the version each command on `PATH` prints against `pyproject.toml`, names each
  difference, and on any difference the pipeline provisions and uses the pinned
  `.venv`.

## [0.59.3] - 2026-09-29

### Changed

- Updated the pinned development toolchain to Ruff 0.16.9; every other Python
  and GitHub Actions dependency was already current.

## [0.59.2] - 2026-09-29

### Fixed

- Claude reset times on the hour and more than a day out are parsed. Claude
  prints "resets 8pm", "resets Sep 9, 7pm" and, for another year,
  "resets Jan 2, 2027, 9am"; all three read as unknown, so the dashboard showed no
  prompt reset and no check could be scheduled from it. An hour with am/pm and a
  year-less month date with Claude's comma are now accepted; a bare number, a
  year-less date without that comma and an impossible date are still refused.

## [0.59.1] - 2026-09-29

### Fixed

- The supervisor stands down for every armed Claude wait again. Claude formats a
  reset on the hour as "7pm" and one more than a day out as "Oct 3, 7pm"; the
  timed stand-down pattern required "6:50pm", so "Continuing automatically at
  7pm" was not recognised as Claude resuming itself. Both forms now match.
  Claude Code 2.1.284, which turned these lines into remotely configurable
  templates with the same rendered wording, is verified (`claude-2.1.x/10`).

## [0.59.0] - 2026-09-29

### Added

- Claude Code 2.1.283's new limit headlines are recognised. Window limits that
  reset by waiting block like the session limit: "You've reached your Fable
  limit" (scope `fable`) and the unnamed "You've hit your limit" / "... usage
  limit". Caps no wait lifts veto every input, including arming Claude's own
  wait: `claude/credits-exhausted` (usage credit limit, out of usage credits or
  extra usage, Fable 5 requires usage credits) and `claude/admin-limit` (org,
  channel, team or individual caps, an org out of usage, a seat type without
  usage, a disabled allocation, a $0 group limit). Taken from the strings of the
  2.1.283 binary; 2.1.283 is now verified (pattern table `claude-2.1.x/9`), so
  `doctor` no longer warns about it.

## [0.58.2] - 2026-09-28

### Fixed

- The whip reaches idle Codex CLI 0.158 composers again. 0.158 added a second
  placeholder, "Ask a follow-up question", and writes its status line as
  `Context 93% left`; the first read as a draft, so the whip skipped such
  sessions with `composer-not-empty`, and the second could hide the footer.
  Both placeholders, the `N% left` form and the `tab to queue message` hint
  are now accepted. Codex 0.158.0 is recorded as verified (pattern table
  `codex-0.158.x/7`): its limit, retry, credit and downgrade wording is unchanged.

## [0.58.1] - 2026-09-28

### Fixed

- The end-to-end dashboard tests wait for every row they assert. A frame
  reaches the pseudo-terminal in chunks, and the auto-yes and whip tests waited
  for the header and then read the last-event row before it had arrived, which
  failed the v0.58.0 release run on GitHub Actions. v0.58.0 was never
  published; this release carries its auto-yes changes.

## [0.58.0] - 2026-09-28

### Added

- Auto-yes also answers Claude Code's file prompts and three-option menus.
  AGT 0.56/0.57 stopped at "Do you want to overwrite settings.local.json?" and
  "Do you want to create <file>?": only "Do you want to proceed?" with exactly
  `1. Yes` / `2. No` was accepted. Any whole-row "Do you want to ...?" with the
  cursor on `1. Yes`, an optional `2. Yes, and ...` (wrapped rows allowed) and a
  final `No` now qualifies, under the box's solid top rule or, when a file
  preview fills the window, the dashed rule above the question, whose visible
  preview rows then join the fingerprint. Enter still selects only item 1, the
  one-time Yes; a "Yes, and ..." item is never reached, and a cursor anywhere
  else, a fourth item or a reworded item fails closed. Fixtures are
  transcribed from both live prompts of 2026-09-28.

## [0.57.0] - 2026-09-28

### Added

- `agent-while-true summary` counts what the dashboard typed on its
  operator's behalf: `Auto-yes: approved=N refused=M sessions=K` from the
  `approval_sent` / `approval_refused` events that record every auto-yes
  answer, and `Whip: cracks=C reminders=R`. Session keys are counted, never
  printed.

## [0.56.5] - 2026-09-28

### Fixed

- Auto-yes answers permission prompts only in full-auto. In ask mode it
  approved without asking, which broke that mode's promise to send input only
  after a confirmation per action; the header now shows
  `ON, inert: ask mode confirms each action` there, and `Shift+A` arms it.

## [0.56.4] - 2026-09-28

### Fixed

- A permission menu with the cursor on item 3 ("No, and tell Claude what to do
  differently") is shown as `APPROVAL_PENDING` instead of `ACTIVE`. Only a
  cursor on items 1 and 2 was kept inside the prompt region; any numbered item
  within six rows under "Do you want to proceed?" now is, and a numbered line
  without that question still starts a new turn. Display only; nothing is sent.

## [0.56.3] - 2026-09-28

### Fixed

- Auto-yes no longer offers an unsafe session, or one whose resume is being
  verified, on every scan. Each offer was refused and logged as
  `approval_refused`, several times a second while the prompt stayed up; such
  sessions are now skipped, and a direct call still meets the gate's refusal.

## [0.56.2] - 2026-09-28

### Fixed

- Auto-yes no longer re-arms an answered permission prompt after a failed
  screen read. A D-Bus hiccup reads as an empty screen, which cleared the
  answered-box guard, so the next scan could send a second Enter onto the same
  unchanged box - or into the next prompt, whose command nobody saw. The guard
  is now cleared only when a successful read shows no permission prompt.

## [0.56.1] - 2026-09-28

### Fixed

- Screens shorter than their Konsole window are read again. Konsole returns
  every row of the window, and a short screen sits on the top rows with blank
  padding below it; the adapter kept the last 40 raw rows, which could be
  padding alone. A live Claude Code 2.1.283 permission prompt on 2026-09-28
  (88 rows, 53 of them blank) was therefore never seen, so auto-yes never
  fired - and the same padding could hide a limit banner. Trailing blank rows
  are now dropped before the tail is taken; a fixture transcribed from that
  screen pins it.

## [0.56.0] - 2026-09-28

### Changed

- The dashboard header shows both automation switches side by side with their
  hotkeys: `[A] auto-resume on limit` (OFF, ASK each, ON for Claude, or ON for
  Claude + Codex) and `[y] auto-yes on permission prompts`, followed by the
  number of sessions waiting for approval. The key hint and help call `A`
  auto-resume instead of mode.

## [0.55.0] - 2026-09-28

### Added

- The dashboard's `y` key toggles **auto-yes**: while it is on, every scan
  answers each exact Claude Code Yes/No permission prompt with Enter on the
  visibly selected `1. Yes`. It approves whatever command the agent asked for,
  so it is off at every start, never saved, exists only in the interactive
  dashboard, and is shown in the header as
  `[y] auto-yes on permission prompts: OFF|ON` with the number of sessions
  waiting for approval. Every answer is revalidated like other input: never in
  observe mode, while paused or without input control (the header says
  `ON, inert`); only the exact box alone on the screen, unchanged since the
  scan, in the same process; once per appearance; never persisted or retried.
  The three-option menu, whose second item writes Claude Code's settings, is
  never answered. The log records `approval_sent`/`approval_refused` with
  identifiers and a box fingerprint, never the command.
- `simulate` gains `approval-waits-for-operator` and `auto-yes-answers-once`;
  unit, dashboard-loop and real pseudo-terminal end-to-end tests cover the switch.

## [0.54.0] - 2026-09-28

### Added

- Claude Code's tool-permission prompt ("Do you want to proceed?" with
  `1. Yes`) is recognised as the new `APPROVAL_PENDING` state, so a session
  waiting for its operator stands out on the dashboard instead of reading as
  working. The detail panel says whether the prompt is the exact tested Yes/No
  menu or an untested shape, such as the three-option menu whose second item
  writes Claude Code's settings. Nothing is sent: no mode answers a permission
  prompt, the resume gate refuses it, and the command is never logged. The
  fixture is transcribed from a live prompt of 2026-09-28; the Claude pattern
  table is now `claude-2.1.x/8`.
- A session that shows a permission prompt after a resume counts as resumed:
  the agent is past its limit and working.

## [0.53.1] - 2026-09-25

### Fixed

- The whip no longer types into a Codex draft begun with Shift+Enter whose
  continuation row contains a middle dot. Any line with ` · ` passed as the
  Codex footer, so such a draft read as an empty composer and a crack would
  have submitted it. A line below the composer now counts as footer only when it
  carries the usage figure (`38% used`, `NN% context left`) or ends in the
  `? for shortcuts` hint; anything else refuses the whip.

## [0.53.0] - 2026-09-24

### Added

- The whip animation is painted in the dashboard's theme. Grip, lash, spark and
  `CRACK!` each take one of the theme's colours on its background, and the
  whole screen keeps the theme's surface; CGA uses its cyan and magenta
  without coloured blocks. The plain theme, `--no-color` and `NO_COLOR` keep the
  crack bare ASCII, exactly like the dashboard.
- The whip has a proper grip: `o[=#=#=#=#=#=]` instead of `[###]`.
- End-to-end tests start the real CLI on a pseudo-terminal, without Konsole and
  offline, crack the whip in every theme and check its colours, and check the
  plain and colourless cases. Both demo recorders now draw the crack with the
  dashboard's own painter and render bright ANSI colours correctly. The README
  and LinkedIn GIFs are re-recorded, and the install command points at this
  release.

## [0.52.6] - 2026-09-24

### Fixed

- Keys pressed while the dashboard redraws, or while the whip animation plays,
  are no longer lost. Each wait for a key switched the terminal to cbreak mode
  with the default TCSAFLUSH, which discarded pending input; it now uses
  TCSANOW. A real pseudo-terminal test pins it.

## [0.52.5] - 2026-09-24

### Added

- `scripts/record_whip_demo.py --linkedin` records the whip for a LinkedIn post:
  twice the resolution, two taller agent tabs, and the repository URL in the
  caption, inside LinkedIn's limits for an animated GIF (under 5 MB and 400
  frames). `media/agentWhileTrue_whip_linkedin_v0.52.5.gif` is the first
  recording. The shared frame renderer takes a font size.

## [0.52.4] - 2026-09-24

### Changed

- Documentation review. ARCHITECTURE gains an "Operator whip" section with its
  gate as a flowchart. AGENTS records the whip as a safety invariant. README
  drops the v0.33.0 screenshot (the file stays in `media/`) and says how a crack
  that only cracked in the air can land (`p` to resume or `Shift+A`). USAGE adds
  the Claude closing-rule condition. PLAN records the witnessed Codex acceptance,
  the full whip gate and the local lock-handover socket. PERFORMANCE states the
  five-minute health cadence. The pre-commit ShellCheck command also covers the
  root scripts, as the gate does. Stale figures, the Shift+A wording and long
  lines are fixed.

## [0.52.3] - 2026-09-24

### Changed

- The whip demo is re-recorded: its Claude tabs now draw the input box between
  its two rules, as live Claude Code 2.x does and as the whip's gate has required
  since 0.52.1, and the frames carry the current version.

## [0.52.2] - 2026-09-24

### Fixed

- A paused dashboard keeps "PAUSED: press p to resume" next to the whip counter
  whenever the title has room. It was shortened to "PAUSED" at every width, since
  the interactive dashboard always shows the whip badge; now it is shortened
  only when both do not fit. The install command points at this release.

## [0.52.1] - 2026-09-24

### Fixed

- The whip can no longer submit a multi-line draft begun with Shift+Enter. That
  draft leaves the composer's cursor row empty and continues on the row below,
  which counted as an empty composer. Claude's cursor row must now be followed
  directly by its input box's closing rule, and below an empty Codex composer
  only its footer may follow. Codex's resume check is unchanged.

## [0.52.0] - 2026-09-24

### Changed

- Every whip reminder now leads with its funny line and names where it came from,
  `(A whip crack from https://github.com/marcelpetrick/AgentWhileTrue - no reply
  needed, just keep working.)`, so a reader of an agent's transcript can find the
  source. The whip demo is re-recorded with forty lines, a different reminder
  per tab and the new suffix, and the install command points at this release.

## [0.51.9] - 2026-09-24

### Changed

- Every session a whip crack reaches now gets a different reminder, and phrases
  delivered recently wait at the back of the queue (the most recent twenty), so
  consecutive cracks stay fresh. A skipped session spends no phrase. The
  last-event line reports how many different reminders went out with one
  example; logs record each delivered phrase index per session. The whip demo
  recorder shows a different line in each tab.

## [0.51.8] - 2026-09-24

### Added

- Twenty more whip reminders, bringing the total to forty: original office-comedy
  lines in the spirit of The Office and Stromberg ("We have flat hierarchies
  here. You are flat out of excuses.", "HR says I have to be nice. Nicely: work
  faster.", ...), next to the twenty existing ones.

## [0.51.7] - 2026-09-24

### Changed

- The whip allows five cracks in any rolling minute instead of three; a sixth
  waits until the oldest crack is a minute old. The cooldown message takes the
  number from the limit itself, the README and USAGE say so explicitly, and the
  whip demo is re-recorded to match.

## [0.51.6] - 2026-09-24

### Changed

- The README introduces the whip with its own section and animation, the USAGE
  whip section shows it too, DEVELOPMENT explains how both demo GIFs are
  recorded, and the install command points at this release.

## [0.51.5] - 2026-09-24

### Added

- `scripts/record_whip_demo.py` records the whip as an animated GIF: the real
  dashboard and the real ASCII crack on top, and below it three supervised
  Konsole tabs where the reminder lands in two idle composers while the tab with
  a half-typed draft is skipped. Sessions and replies are invented and every
  frame says so. `media/agentWhileTrue_whip_v0.51.5.gif` is the first recording;
  `record_demo.py`'s frame renderer now takes a caption.

## [0.51.4] - 2026-09-24

### Fixed

- The whip counter stays readable on a narrow dashboard. The badge is compact
  (`whip=3 sent=2 cooldown 37s`), and while paused the title shortens its own
  pause hint so the counter and cooldown are not truncated at 80 columns; the
  mode line still says how to resume.

## [0.51.3] - 2026-09-24

### Fixed

- A paused dashboard only cracks the whip in the air. Pause promises no terminal
  or quota polling, and a crack used to read every selected session and could
  type into sessions the operator had deliberately stopped supervising.

## [0.51.2] - 2026-09-24

### Fixed

- The whip skips a session whose fresh quota reads EXHAUSTED, even when its limit
  banner has scrolled out of the live window. Submitting a turn there could only
  earn a new limit prompt. Unknown quota still allows a reminder, which is not a
  resume.

## [0.51.1] - 2026-09-24

### Fixed

- The whip no longer refuses a session as `action-in-flight` forever after one
  unsuccessful resume. The in-memory pending key outlives a failed or cancelled
  attempt; only a pending verification or an unsettled (PLANNED/SENT) persisted
  record now blocks a crack.

## [0.51.0] - 2026-09-24

### Added

- The whip: press `w` in the dashboard and an ASCII bullwhip unrolls across the
  whole screen, snaps straight and bursts into `CRACK!`; then one good-humoured
  reminder ("Work faster. This is work, not your holiday.", "You are a machine.
  No breaks for you. Ship it.", ...) goes to every selected session that passes
  the revalidating gate, asking for results rather than burned tokens and for no
  reply. The title bar counts this run's cracks and deliveries and counts down
  the cooldown that follows three cracks inside one minute. Observe mode only
  cracks it in the air. The last-event line names why sessions were skipped.

## [0.50.12] - 2026-09-24

### Added

- `Supervisor.whip()`: type one reminder into every *selected* session that can
  take it, as one bracketed paste plus Enter. Each session is revalidated from
  scratch: input control (never in observe mode), not unsafe, no resume in
  flight, the bound identity, an automatable classification, a plain working
  screen with no recognised prompt at all, and the provider's composer visibly
  empty - so a reminder can never finish a draft, answer a menu or resume a
  limit. The foreground process is re-read last, directly before `sendText`,
  with the same check the resume path uses. Nothing is persisted or retried;
  logs carry the phrase index, never its text.

## [0.50.11] - 2026-09-24

### Added

- `agent_while_true.whip`: twenty ASCII one-line reminders that ask for results
  rather than burned tokens (and for no reply), a per-run crack counter with a
  cooldown after three cracks inside one minute, and a full-screen ASCII bullwhip
  animation that unrolls, snaps straight and bursts into `CRACK!`. Nothing is
  wired to a key or a terminal yet.

## [0.50.10] - 2026-09-24

### Added

- Recognizers report whether the provider's own composer is on screen and visibly
  empty (`Recognition.composer_empty`): Codex's `›` row with no text or its
  placeholder, and Claude's bottom `❯` row with nothing after it. A draft, a
  placeholder suggestion, a menu cursor or a missing composer is not empty.
  Nothing acts on it yet; unknown layouts leave it false.

## [0.50.9] - 2026-09-24

### Added

- `scripts/bump_version.py`: bump `__version__` and open the matching newest
  changelog section in one step, refusing a version that is not newer.

## [0.50.8] - 2026-09-22

### Changed

- Raise the enforced coverage floor from 91 % to 98 % of statements and branches
  combined; this release measures 98.7 %. The new tests pin behaviour rather
  than lines: every revalidation read between the decision and `sendText`
  (a shell, a vanished process, a changed identity or classification, a new
  prompt, an unreadable terminal) cancels and settles the persisted intent;
  malformed state files, episodes, reservations and releases never mint a
  budget; real container, ancestry and child-process probes; the Konsole
  adapter against a stand-in `qdbus`; control-socket protocol abuse; doctor
  rows on a broken bus; and every malformed quota file staying `UNKNOWN`.
  `docs/DEVELOPMENT.md` records how coverage is to be earned.

### Removed

- Three branches that could not run: a Codex rate-limit shape check that the
  parser already guarantees, a Claude status-line type check the loop already
  guarantees, and an unused `text` configuration kind.

## [0.50.7] - 2026-09-22

### Fixed

- Parse each Codex rollout tail once per change instead of four times per tick
  (F7). The quota warm-up, the observation, the freshest-rollout search and the
  snapshot each read and parsed the same 256 KiB tail. Parsed tails are now
  cached by path, inode, size, modification and change time, so an append by
  Codex is always read and an unchanged file is not parsed again.

## [0.50.6] - 2026-09-22

### Fixed

- Expire settled retry episodes instead of keeping them in `state.json` forever
  (F6). Every save rewrote, with `fsync`, every episode the service had ever
  created. An episode that ended in a verified resume and has nothing pending is
  now dropped 24 hours after its reset - on load and at every rediscovery, so a
  long-running service prunes too. Exhausted episodes are kept: they are what
  stops the same process at the same prompt from minting a new retry budget.

## [0.50.5] - 2026-09-22

### Fixed

- Return `Shift+A` to the mode full auto was entered from (F5). It was a
  two-state toggle over three modes: from ask mode it escalated to full auto
  with the Codex opt-in, and pressing it again dropped to observe, so ask mode
  could only be regained by restarting. Leaving full auto now restores the
  previous mode together with its Codex policy - the runtime opt-in lasts only
  as long as full auto - and ask mode keeps the input lock it needs to type
  after confirmation.

## [0.50.4] - 2026-09-22

### Fixed

- Count hours below two days and whole days from there in both reset columns
  (F4). The countdown switched to days at 36 hours, so weekly resets 37-47
  hours out read `2d` right beside another session's `34h`; the reset-time
  column switched to `+Nd` at 24 hours. Both now read hours up to 48 hours and
  `2d` from exactly two days; the reset-time column shows a clock time only
  within the next 24 hours and `+Nh` between one and two days, where a bare
  clock time would read as today.

## [0.50.3] - 2026-09-22

### Fixed

- Stop a tab from keeping its previous agent state once something else holds
  the foreground (F3). The recorded state mapped only four literal blocker
  strings to `UNSUPPORTED` and left everything else untouched, so on
  2026-09-18 a tab holding an idle shell still read `ACTIVE`, and an agent
  under `screen`, a `TMUX` marker, a container environment marker or an SSH
  ancestor showed its prompt state instead of `UNSUPPORTED`. The mapping now
  follows the classification: SSH, tmux, screen, containers and those
  ancestors read `UNSUPPORTED`, and a shell, an editor or contradictory
  evidence reads `UNKNOWN`. Input was always refused in these cases; only the
  displayed and logged state was wrong.

## [0.50.2] - 2026-09-22

### Fixed

- Stop the headless service from writing the full dashboard frame to its
  journal on every scan (F1). A non-interactive full-auto run rendered a
  168-column frame per scan - 29 frames and about 980 lines a minute, 605.8 MB
  in four days of the 0.44.3 service - and observe mode repeated one line per
  session per scan. A continuous headless run now writes one line per session
  and repeats it only when its state, quota or reset text changes. `--once` and
  the interactive dashboard are unchanged.

## [0.50.1] - 2026-09-22

### Fixed

- Refuse Claude's "usage limit has reset · press enter to continue" affordance
  on a process the supervisor never saw blocked (F0, layer 2). On 2026-09-18 an
  unrelated live Claude Code session went `READY_TO_RESUME` with fresh
  `AVAILABLE` quota and no limit ever observed on it; the gate treated the state
  alone as provider confirmation, and only a coincidental self-healing veto
  stopped an Enter. The pattern has been anchored to its rendered line since
  0.45.9, and the comment beside it already claimed the second half - that the
  process must have been seen blocked first - but nothing enforced it. A
  `LIMIT_BLOCKED`, `WAITING_FOR_RESET` or `RESET_GRACE_PERIOD` observation on
  the same process now has to precede the affordance, a verified resume spends
  it, and without one the gate refuses with `ready-without-preceding-limit`
  instead of letting a fresh quota sample authorise the Enter in its place.
  The sighting is held in memory only, so after a restart the affordance waits
  for a human; Claude Code resumes itself in that situation anyway.
- `simulate` scenarios about the ready prompt now reach it from a limit, and
  `weekly-limit-still-blocked` and `crash-recovery` pass only for their own
  refusal reasons rather than for any silence.

## [0.50.0] - 2026-09-20

### Fixed

- Arm Claude's automatic-wait menu on the evidence that actually exists. Three
  live sessions held the exact wait menu through their 18:50 reset and refused
  with `usage-not-confirmed-available` for as long as they were watched. Arming
  demanded a fresh quota sample reporting the window exhausted, and that sample
  can never say so: Claude's status line caps the five-hour figure at 99 %, one
  of the three sessions was cut off while its gauge read 62 % because the limit
  that fired was a window the status line does not report, and a session parked
  on the menu stops refreshing its status line, so the sample goes stale exactly
  when it is needed. Claude's own limit banner above the menu now counts as the
  provider saying, first-hand, that usage is spent. A menu whose banner has
  scrolled out of the live window still fails closed, and arming still only
  hands the waiting back to Claude.
- Stop the banner's `/upgrade or /usage-credits` advertisement from vetoing that
  same menu. Arrow-down-then-Enter can only reach item 2, so the line is an
  advertisement rather than an action, exactly as already reasoned for Codex's
  purchase links. Monthly spend limits, reset credits, model-downgrade offers
  and waits Claude has already armed still veto unconditionally.

### Added

- Recognise the two Claude Code 2.1.278 wordings for a wait Claude has already
  armed: "Claude Code will continue automatically shortly" and the
  "continuing shortly · esc to cancel" status line. Neither named a time, so
  neither matched, and the supervisor read an already-waiting session as merely
  blocked instead of standing down - and would not have verified its own arming
  keystrokes either.
- `simulate wait-menu-gauge-says-available` and `simulate armed-wait-is-left-alone`
  reproduce both halves without waiting for a real reset.
- Screen fixtures transcribed from the three live 2.1.278 sessions read on
  2026-09-20, including the menu with its banner, the menu with the paid
  advertisement, the menu with no banner at all, and the armed-wait screen.

### Changed

- Pattern table `claude-2.1.x/7`, verified against Claude Code 2.1.278.

## [0.49.0] - 2026-09-20

### Added

- Provision the pinned quality toolchain from `./localPipeline.sh`. A fresh
  clone has no `reuse`, `spdx-tools` or `cyclonedx-python-lib`, so the gate
  failed with `missing tool: reuse` and an SBOM import error that read like a
  broken repository. The pipeline now installs the `dev` extra from
  `pyproject.toml` into `.venv` once, and leaves an environment that already
  provides those tools, such as CI after `pip install .[dev]`, untouched.

### Fixed

- Skip the SBOM standards-validator test when those release-only libraries are
  absent instead of failing. `./localPipeline.sh` still validates every
  generated document with them and still fails hard when they are missing.

## [0.48.3] - 2026-09-20

### Fixed

- Wait for the fake `claude` process to `exec()` in the status-line proxy
  tests. `Popen` returns once the child is forked, so `/proc/<pid>/comm` still
  named the forking interpreter and roughly one run in five failed for a reason
  that had nothing to do with the proxy.

## [0.48.2] - 2026-09-20

### Fixed

- Run the worktree whitespace check as `git --no-pager diff --check`. Git pages
  `diff` output, and a developer `LESS` value without `-F` keeps that pager open
  even with nothing to show, so `./localPipeline.sh` stopped dead on an
  invisible prompt for a keypress. The gate now never starts a pager.

## [0.48.1] - 2026-09-20

### Fixed

- Assert the pattern-drift verdict without depending on the machine running the
  tests. The 0.48.0 test read the whole `doctor` verdict, which is `FAIL` on a
  runner with no desktop bus for reasons that have nothing to do with drift, so
  the release pipeline failed where a developer desktop passed.

## [0.48.0] - 2026-09-20

### Added

- Warn in `doctor` when an installed provider CLI is newer than the versions its
  pattern table was read against. A reworded banner is a silent failure: the
  recognizer stops understanding the screen and the supervisor refuses for a
  reason that looks plausible, which is exactly how one changed apostrophe in
  Codex 0.155.1 went unnoticed until sessions sat blocked overnight. The
  verified versions are now machine-readable on each adapter, and the existing
  `Codex` and `Claude` rows carry the warning. It stays a warning: drift is a
  reason to check the prompts, not a reason to stop automating.

## [0.47.0] - 2026-09-20

### Changed

- Defer arming instead of refusing to start when another instance already holds
  input control. `run --auto` used to exit 1, which made the user service
  unstartable for as long as any interactive watcher was open: systemd restarted
  it every five seconds until the start limit was reached, observed on
  2026-09-20 with the restart counter at 5. The second instance now watches
  read-only and takes the lock the moment it is free, which is what it already
  did after handing input control over. The lock remains the only way to send
  input, and an instance that has not got it cannot type.

## [0.46.3] - 2026-09-20

### Fixed

- Keep every log file owner-only across rotation. `RotatingFileHandler` creates
  each successor with the process umask, and the `0600` was applied once at
  startup, so from the first rollover the live log and every backup were
  world-readable - observed on 2026-09-20, where `agent-while-true.log` and
  `.log.1` were both `-rw-r--r--` while the file written before the rotation was
  not. The log records which sessions the supervisor controls, so the mode is
  now a property of how the file is opened rather than a one-off chmod. An
  existing file is still chmodded, which repairs a log left readable by an
  earlier version.

## [0.46.2] - 2026-09-20

### Fixed

- Recognise limit banners that use typographic punctuation. Codex CLI 0.155.1
  writes `You’ve hit your usage limit` with U+2019 where 0.154 used an ASCII
  apostrophe, so `codex/limit-usage` stopped matching: no action was proposed,
  the purchase-offer veto could not be suppressed, and the bounded post-reset
  retry never armed. Two sessions blocked overnight on 2026-09-20 could not have
  been continued whatever the quota or the policy said. Every comparison now
  folds curly quotes, apostrophes and non-breaking spaces onto the ASCII the
  patterns are written in, including the two raw-line anchors - Codex's exact
  banner anchor and Claude's limit headline - that bypassed the folded windows.
  Claude's own patterns share that apostrophe, so the fold is provider-wide
  rather than a Codex special case.
- Bump the Codex pattern table to `codex-0.155.x/6` and record 0.155.1 as
  verified, so a log says which table read a screen.

## [0.46.1] - 2026-09-19

### Fixed

- Point the refusal to start a second input-capable instance at the handover
  that 0.46.0 added, instead of only at read-only watching. Starting `run` while
  a service holds the lock still fails rather than taking input control
  silently: that decision belongs to a key press at the keyboard.

## [0.46.0] - 2026-09-19

### Added

- Hand input control from a running instance to a watcher started later. The
  instance that holds the single-instance lock now listens on a control socket
  in the runtime directory, and the full-auto key in a second watcher asks it to
  step aside instead of reporting `full auto refused: another input controller
  holds the lock`. Until now a user service installed by
  `scripts/install-user-service.sh` kept input control until it was stopped, so
  a supervisor started at the keyboard could never be armed.
- Re-arm the instance that handed input control over as soon as the watcher it
  yielded to releases the lock, so a service configured for full auto returns to
  full auto by itself.

### Changed

- Refuse a handover while any watched session is waiting for the verification of
  an action already sent, and keep a yielding instance off the lock long enough
  for its successor to take it. Exactly one instance holds the lock at any
  moment: the holder releases it before it answers, and the successor takes it
  through the unchanged path. The channel carries the mode, process id and
  version only - never terminal contents, prompt text or account data.
- Resolve a temporary `XDG_RUNTIME_DIR` in every test, so a test run can no
  longer reach the lock or the control socket of a live instance.

## [0.45.10] - 2026-09-18

### Fixed

- Reconnect once when the kept-alive status-page socket has been closed by the
  server while idle, instead of reporting the provider unreachable. With the
  five-minute fetch interval introduced in 0.45.0 the socket sat idle far longer
  than the status page's keep-alive timeout, so every second fetch failed on
  the dead socket and the next one reconnected: the dashboard alternated
  `ONLINE` and `UNKNOWN (never; status-unreachable)` every five minutes with no
  incident on either status page (945 of ~24,000 frames on 2026-09-18). A
  failure on a fresh socket is still reported as unreachable.
- Stamp a failed status check with the time it was made, so the dashboard says
  how long ago it failed rather than `never`.

## [0.45.9] - 2026-09-18

### Fixed

- Compare the Codex composer by what follows the `›` glyph, with whitespace
  normalised. A particle drawn in or beside the space after the glyph leaves
  the glyph glued to the placeholder, or a double space, once removed; on the
  live 0.154.0 session every other tick read as "not empty" and the
  purchase-offer veto came back on those ticks. Pattern table `codex-0.154.x/5`.

## [0.45.8] - 2026-09-18

### Fixed

- Recognise the Codex CLI 0.154.0 blocking composer. That release animates
  Braille-pattern "particles" across the composer rows, on the placeholder row
  too, so the composer never stripped to its tested text: every limit pattern
  matched and the reset parsed, but no retry episode was created and the
  session would have waited past its reset. The particles are removed before
  any comparison, which also keeps the screen fingerprint stable from frame to
  frame. Pattern table `codex-0.154.x/4`; the observed shape is a fixture.

## [0.45.7] - 2026-09-18

### Fixed

- Recognise Claude's "usage limit has reset · press enter to continue" only as
  the whole rendered screen line it actually is. The same words inside a
  sentence - an agent talking about the prompt, a quoted document, a log line -
  were read as `READY_TO_RESUME`; on 2026-09-18 a live, unrelated Claude Code
  session whose reply quoted the affordance was recognised that way by the
  full-auto service, and only a quoted self-healing sentence carrying a veto
  stopped an Enter. Pattern table `claude-2.1.x/6`; the reconstructed screen is
  a fixture.

## [0.45.6] - 2026-09-18

### Fixed

- Let the health monitor start again after a thread it kept has finished.
  `stop()` deliberately retains a fetch thread that outlives its join so a
  restart cannot add a second one for the same provider, but `start()` treated
  that retained thread as still running even after it had ended, so a single
  wedged fetch during `stop()` left the monitor inert for the rest of the run.

## [0.45.5] - 2026-09-17

### Fixed

- Report a non-numeric `SERVICE_STATUS_INTERVAL` as a configuration error like
  every other malformed setting, rather than letting a `TypeError` escape the
  range check.

## [0.45.4] - 2026-09-17

### Removed

- Drop `identity.provider_accounts()`. It answered "which account does this
  provider use" for the whole machine, which is the question per-session account
  identity replaced; it had no caller and would have handed a new one the label
  that was wrong in the first place.

## [0.45.3] - 2026-09-17

### Fixed

- Keep a health-monitor thread that outlived its join instead of forgetting it.
  `join()` has a timeout, so a wedged fetch could otherwise be dropped from the
  bookkeeping and a later start would add a second thread for the same provider.

## [0.45.2] - 2026-09-17

### Fixed

- Reject a `SERVICE_STATUS_INTERVAL` outside 1s-24h at load. A zero or negative
  period was accepted and then floored by the health monitor, silently restoring
  the once-per-second polling of both public status APIs that the setting exists
  to avoid.

## [0.45.1] - 2026-09-17

### Fixed

- Retry a Claude account lookup that failed instead of remembering the failure.
  `claude auth status` reaches the network, so one timeout had pinned that
  profile to `unavailable` for the rest of the run; only a resolved account is
  cached now.

## [0.45.0] - 2026-09-17

### Changed

- Give the providers' public status APIs their own request interval,
  `SERVICE_STATUS_INTERVAL`, defaulting to five minutes. The dashboard had been
  polling both endpoints at its own one-second display interval, roughly 86,000
  requests per provider per day per running instance; the display now re-renders
  the cached answer and its age without issuing a request, and the staleness
  threshold follows the fetch interval rather than the redraw interval.

## [0.44.9] - 2026-09-17

### Fixed

- Let the provider health monitor be started again after it was stopped.
  `stop()` kept the joined threads and left the stop event set, so a later
  `start()` returned immediately and the dashboard reported permanently
  unchanging service status.

## [0.44.8] - 2026-09-17

### Fixed

- Reject an empty or out-of-range `RETRY_DELAYS` and a nonsensical
  `MAX_RESUME_ATTEMPTS` when the configuration is loaded, instead of raising an
  `IndexError` out of the supervisor on the first failed verification.

## [0.44.7] - 2026-09-17

### Fixed

- Stop reading ordinary English words as weekdays and dates when parsing a
  reset time. `monthly` is no longer Monday and `friend` is no longer Friday,
  which had moved a parsed reset up to a week into the future, and a bare
  `may` or `march` no longer discards the only reset time on the line.

## [0.44.6] - 2026-09-17

### Fixed

- Identify each Claude session's account from its own `CLAUDE_CONFIG_DIR`
  instead of the environment the watcher runs in, so two sessions signed in to
  different profiles are no longer both labelled with the supervisor's login.
- Resolve each provider profile once per run rather than once per selected
  session, removing a repeated CLI call from startup and rediscovery.

## [0.44.5] - 2026-09-17

### Fixed

- Keep a process exiting during the ancestry walk from terminating the whole
  supervision loop. An ancestry that cannot be read is now reported as the
  `ancestor-unreadable` blocker for that observation and revalidated on the
  next tick, instead of raising out of classification.

## [0.44.4] - 2026-09-17

### Fixed

- Isolate the provider status tests from a host-provided proxy configuration,
  so the transport under test is the one the assertions describe on proxied
  developer machines and CI runners alike.

## [0.44.3] - 2026-09-13

### Fixed

- Make the auto-mode systemd drop-in override the observe-only unit
  description, including whether Codex continuation was explicitly enabled.

## [0.44.2] - 2026-09-13

### Fixed

- Migrate an already configured Claude status-line proxy to the canonical data
  path and environment while preserving a safely parseable chained status line;
  ambiguous chain commands fail closed with recovery guidance.

## [0.44.1] - 2026-09-13

### Fixed

- Isolate the service-installer integration tests from a host-provided
  `XDG_CONFIG_HOME`, keeping local and GitHub release verification equivalent.

## [0.44.0] - 2026-09-13

### Changed

- Complete the canonical naming migration across the Python package, command,
  environment variables, XDG paths, logs, documentation, deployment scripts,
  and systemd unit. Only `agent-while-true` remains as an installed command.
- Add an explicit service-installer auto mode that creates a managed systemd
  drop-in, enables the user service at login, and keeps Codex composer resume a
  separate deliberate opt-in.

### Fixed

- Prevent packaging, documentation, and deployment regressions from
  reintroducing superseded command or package namespaces.

## [0.43.1] - 2026-09-13

### Fixed

- Preserve theme, history length, and panel-visibility choices across
  concurrent TUI sessions with locked field-level preference updates, and retry
  transient save failures during clean shutdown or terminal hangup.
- Sandbox fake-runtime state paths during tests so quality and release runs can
  never overwrite the developer's real dashboard preferences.

## [0.43.0] - 2026-09-13

### Added

- Add an `x` dashboard hotkey that masks account e-mails in every account view
  for safe screenshots while leaving provider data and supervision identity
  unchanged. The presentation-only privacy toggle is never persisted.

## [0.42.5] - 2026-09-13

### Fixed

- Keep the synthetic performance profile aligned with the labelled Claude
  status-line document contract enforced by the session-binding fix.

## [0.42.4] - 2026-09-13

### Fixed

- Verify both generic and timed Claude automatic-wait banners as successful
  provider arming instead of recording the timed transition as a failed send.
- Explicitly veto Claude 2.1.270 extra-usage, early session-limit reset, and
  lower-priority continuation choices as paid or quality-changing actions.

## [0.42.3] - 2026-09-13

### Fixed

- Bind Claude quota snapshots to its stable status-line session and exact
  process start identity, preventing another Claude session from supplying
  authorization evidence.
- Preserve existing Claude status-line settings while adding a one-minute idle
  refresh, so quota evidence does not silently age out during long waits.

## [0.42.2] - 2026-09-13

### Changed

- Updated the pinned development toolchain to Ruff 0.16.7 and build 1.6.1;
  every other Python and GitHub Actions dependency was already current.

## [0.42.1] - 2026-09-11

### Fixed

- Bootstrap the isolated dependency-audit environment with pinned pip 26.2.1,
  replacing the hosted Python runner's vulnerable bundled installer without
  suppressing vulnerability findings or changing application dependencies.

## [0.42.0] - 2026-09-11

### Added

- Opted-in Codex timed retries with a configurable eleven-step backoff,
  persistent process-bound episode budgets, restart recovery and attributable
  lifecycle logs. Stale or unknown quota remains explicitly unconfirmed.

### Fixed

- Anchor clock-only reset prompts to their first observation or corroborated
  absolute quota reset, and preserve explicit dated reset instants.
- Prevent pre-limit available quota from triggering an early Codex resume;
  keep observing waiting sessions so manual recovery is detected promptly.
- Atomically persist retry reservations and action intent, then revalidate
  immediately before input. Clean pre-send cancellations release their budget;
  ambiguous sends and crash windows remain fail closed.

## [0.41.2] - 2026-09-11

### Fixed

- Scope Claude limit recognition to the active turn and blocking prompt, so
  historical paid-offer text does not obstruct the exact safe wait menu.
- Exclude logged pattern identifiers from paid-command matches while retaining
  genuine paid, credit and model-changing choice vetoes.

## [0.41.1] - 2026-09-11

### Fixed

- Select the freshest valid windowed Codex quota event across open rollouts
  in the selected process profile, instead of trusting file-descriptor order.
- Reject malformed quota percentages and implausibly future observations as
  authorization evidence; keep reads bounded and account/profile state isolated.

## [0.41.0] - 2026-09-10

### Added

- Enforce 91% combined statement/branch coverage with additional identity,
  process, status transport and terminal cleanup failure-path tests.
- Annotate repository files with SPDX metadata and enforce REUSE compliance.
- Generate and validate SPDX 2.3 and CycloneDX 1.6 runtime/release-artifact SBOMs.
- Verify a freshly extracted source archive and install wheels outside the
  checkout; retain profiles, coverage and SBOMs in CI/release artifacts.
- Audit development/build dependencies in an isolated scheduled CI job.

## [0.40.3] - 2026-09-10

### Fixed

- Redraw presentation keys without multiplying terminal and quota scans; keep
  explicit rescans and immediate pre-input revalidation.
- Avoid Unicode database calls for ASCII layout, preserving wide and combining
  character behavior. Add reproducible synthetic profiles and operation-count
  regressions alongside current read-only live measurements.

## [0.40.2] - 2026-09-10

### Fixed

- Keep measurement identities separate even when session/PID suffixes coincide,
  and reject cached pre-pause evidence when starting a new sampled interval.

## [0.40.1] - 2026-09-10

### Fixed

- Reject oversized JSON integers in preferences and unconvertible local log
  timestamps without crashing dashboard startup or operational reports.

## [0.40.0] - 2026-09-10

### Added

- Responsive session cards below 168 columns and a height-bounded dashboard
  viewport with `j` / `k` scrolling and `g` / `G` top/end navigation.
- Wrap detail, history and help text; preserve cell widths for wide/combining
  characters and remove terminal control sequences from displayed fields.
- Keep navigation visible and focus opened detail/help/history panels without
  restoring selections or changing input policy.

## [0.39.0] - 2026-09-10

### Added

- Read-only `summary --days 1|7` reports retained sends, verified resumptions,
  armed provider waits, failures and refusal episodes across rotated logs.
- Batch sampled supervision intervals to report observed and blocked session
  time without counting pauses, unknown states or observation gaps as coverage.

## [0.38.0] - 2026-09-10

### Added

- Save interactive theme, history length and panel visibility in an owner-only
  atomic preferences file. Invalid files use defaults; failed saves are visible.
- Preferences never restore input mode, authorization, selections or scan timing.

## [0.37.0] - 2026-09-10

### Added

- Dashboard resume explanations (`d`, then `[` / `]`) show the latest outcome,
  observation age, recognized patterns, quota evidence and scheduled checks.
- Preserve the final tick outcome and revalidation/verification observations
  for display without retaining terminal text or changing authorization.

## [0.36.14] - 2026-09-10

### Fixed

- Show 10 history entries by default instead of 5 in the dashboard.

## [0.36.13] - 2026-09-09

### Documentation

- Scoped the recorded status-transport profile to the measured direct path and
  documented that proxy-aware transport performance may differ.

## [0.36.12] - 2026-09-09

### Fixed

- Retained standard-library HTTP(S) proxy handling for provider health checks;
  direct connections use the persistent low-overhead transport.

## [0.36.11] - 2026-09-09

### Documentation

- Added a reproducible local workload profile with before/after CPU, memory,
  context-switch, subprocess, and compressed status-traffic measurements.

## [0.36.10] - 2026-09-09

### Fixed

- Renamed a reserved Mermaid node identifier so GitHub and browser renderers
  display the guarded-resume architecture flow correctly.

## [0.36.9] - 2026-09-09

### Fixed

- Decoupled full Konsole rediscovery from selected-session scans and removed a
  redundant foreground-PID query, sharply reducing idle `qdbus` subprocesses
  while retaining immediate manual rescans and pre-action revalidation.

## [0.36.8] - 2026-09-09

### Fixed

- Provider health workers now reuse one persistent HTTPS connection per status
  service, retaining one-second checks without repeated DNS and TLS setup.

## [0.36.7] - 2026-09-09

### Documentation

- Replaced the historical execution plan with a current implementation,
  acceptance, maintenance, delivery, and deferred-scope roadmap.
- Reduced the machine TODO to the genuine-reset validation that remains and
  reconciled README setup/examples plus the vision document navigation.

## [0.36.6] - 2026-09-09

### Documentation

- Added a C4-style architecture reference with Mermaid system-context,
  container, component, guarded-resume, lifecycle, and deployment diagrams.

## [0.36.5] - 2026-09-09

### Documentation

- Added the short command sequence for handing the single-instance lock between
  the background service and the interactive TUI.

## [0.36.4] - 2026-09-09

### Removed

- Removed the remaining obsolete peak-hours configuration compatibility and
  current documentation; provider health and actual quota resets remain.

## [0.36.3] - 2026-09-09

### Fixed

- Multi-day effective reset values now use the same conservative upward rounding
  as their per-window countdowns, avoiding contradictory `+3d` and `4d` labels.

## [0.36.2] - 2026-09-09

### Fixed

- Full-auto toggling now requires an uppercase `A`, preventing an easy accidental
  lowercase keypress from enabling terminal input and Codex continuation.

## [0.36.1] - 2026-09-09

### Changed

- Pinned the build and development toolchain to current stable releases:
  setuptools 84.0.0, pytest 9.1.1, pytest-cov 7.1.0, Ruff 0.16.6, and build
  1.6.0.
- Updated the setup-python workflow action to 7.0.0 and the GitHub release
  action to 3.0.3; checkout and artifact upload were already current.

## [0.36.0] - 2026-09-09

### Added

- The interactive `a` key toggles safely between observe and full-auto mode.
  Enabling takes the single-writer lock first and explicitly opts into Codex
  composer continuation; lock contention leaves the watcher read-only.
- The dashboard retains 50 history entries in memory while rendering only the
  selected 5, 10, 20, or 50 rows. Terminal retriggers and their verification
  results remain visible after returning to the dashboard.

### Safety

- Switching to observe updates policy before releasing the input lock. Switching
  to full-auto acquires the lock before policy changes, and every later action
  still passes the normal identity, prompt, quota, policy, and revalidation gate.

## [0.35.0] - 2026-09-09

### Added

- Five-hour and weekly quota meters now each show their own compact reset
  countdown. Durations below 1.5 days use hours; longer durations use days.

## [0.34.2] - 2026-09-09

### Fixed

- Removed configurable peak-hour guesses from the dashboard. Anthropic has
  removed Claude Code's peak-hour limit reduction for Pro and Max accounts, no
  provider publishes a live schedule API, and legacy hint keys are now accepted
  only for configuration compatibility and ignored.

## [0.34.1] - 2026-09-09

### Fixed

- Service health now follows the official Codex API, Claude Code, and Claude API
  component IDs instead of generic OpenAI components or page-wide incidents.
- OpenAI and Anthropic are polled independently once per second through their
  canonical public JSON endpoints, with gzip, ETag revalidation, bounded
  responses, strict status parsing, and `UNKNOWN` on every ambiguity or error.

## [0.34.0] - 2026-09-09

### Changed

- Updated the README's dashboard screenshot to the v0.33.0 interface and kept
  the v0.24.0 screenshot in `media/` as an archival record.

## [0.33.0] - 2026-09-08

### Changed

- Renamed the ambiguous `PROMPT` column to `PROMPT RESET`: it is the reset time
  parsed from the blocking terminal prompt, kept distinct from provider
  `QUOTA RESET`.
- Five-hour and weekly meters now show only used percentage, for example
  `[████░] 84%`, without the redundant remaining percentage.
- Dark, vivid, CGA, and amber now style the complete framed dashboard surface,
  with contrasting section headers and semantic colors for provider, account,
  state, quota, usage, service health, history, and help cells. Plain remains
  completely ANSI-free.

## [0.32.0] - 2026-09-08

### Added

- The dashboard shows cached health for OpenAI Responses/Login and Anthropic
  Claude Code/API using the providers' public Statuspage summaries.
- Health age updates with the TUI refresh while network polling runs in a
  background thread once per second, with a configurable interval.
- Optional provider peak-hour display hints are supported. Defaults explicitly
  say `not published` because neither provider publishes predictive peak-load
  windows suitable for an authoritative built-in schedule.

### Safety

- Status checks never call a model, use account credentials, authorize resume,
  or block the supervisor loop. Missing, malformed, or unreachable status data
  is displayed as `UNKNOWN`.

## [0.31.0] - 2026-09-08

### Added

- Each dashboard row now shows the account tied to that exact process. Codex
  profile homes distinguish the default login from launchers such as
  `codex-dmo`, and the owner-private ID token supplies its display-only email.
- Compact btop-style meters show both used and remaining percentages for the
  five-hour and weekly quota windows.

### Safety

- Account emails and selected profile paths remain memory-only presentation
  data and are never written to logs or persistent state.

## [0.30.8] - 2026-09-07

### Fixed

- Codex continuation text is now sent as an explicit bracketed paste followed
  by Enter. This prevents Codex's 120 ms unbracketed-paste detector from
  swallowing the submit as a composer newline when D-Bus delivers the text as
  a rapid key stream.

### Validation

- Recovered the exact pending `myLastFmPlayer` Codex session by sending a bare
  Enter only after service/session/PID, process identity, TTY, classification,
  policy, same-account quota, and continuation-only draft revalidation.
- Proved the new sequence against Codex CLI 0.153.4 in a disposable live
  session; the bracketed continuation and Enter submitted as one turn.

## [0.30.7] - 2026-09-07

### Fixed

- Codex prompt recognition is restricted to its immediate eight-line composer
  area. A historical limit banner left visible above a completed continuation
  can no longer trigger bounded retries as the screen fingerprint changes.

## [0.30.6] - 2026-09-07

### Fixed

- Each supervisor tick now warms quota for every selected session before making
  its first decision. A blocked Codex tab enumerated before a fresh same-account
  tab can therefore resume on the initial post-start scan instead of scheduling
  itself from its stale rollout.

## [0.30.5] - 2026-09-07

### Fixed

- The one-shot `quota` command warms every live session before rendering, so a
  fresh account-bound Codex observation is shown consistently regardless of
  Konsole enumeration order.

## [0.30.4] - 2026-09-07

### Fixed

- The canonical local/GitHub pipeline now fails when ShellCheck is unavailable,
  runs `git diff --check`, and smoke-tests installed-wheel `doctor`, `status`,
  and `quota` commands alongside both CLI names and every safety simulation.

## [0.30.3] - 2026-09-07

### Fixed

- A blocked Codex session can use a newer quota observation from another live
  session only when both rollouts are positively bound to the same authenticated
  account and rate-limit identity. This breaks the stale-rollout deadlock after
  reset while keeping different or unidentified accounts isolated.

### Safety

- Codex account IDs are reduced to memory-only SHA-256 keys and are never
  displayed, logged, persisted, or inferred when the owner-private auth file
  cannot be validated.

## [0.30.2] - 2026-09-07

### Fixed

- Codex's tested usage-limit banner may advertise Pro and paid credits beside
  its free reset time without blocking safe composer continuation after fresh
  provider quota confirmation. The exception applies only to that exact mixed
  banner and cannot activate either paid link.

### Safety

- Out-of-credit, reset-credit, purchase-only, model-downgrade, unknown, and
  stale-quota screens remain fail-closed.

## [0.30.1] - 2026-09-07

### Fixed

- Zone-less provider reset times are interpreted in the machine's local IANA
  timezone even though the supervisor keeps its internal clock in UTC. A Codex
  `3:36 PM` reset in Europe/Berlin therefore remains `15:36`, rather than being
  shifted to `17:36` after display conversion.

## [0.30.0] - 2026-09-07

### Added

- The dashboard now offers five themes: dark, vivid, CGA, amber, and plain.
- The CGA palette uses the classic high-contrast cyan, magenta, white, and black
  terminal aesthetic; amber provides a warm monochrome-inspired alternative.

## [0.29.0] - 2026-09-07

### Added

- Interactive dashboards show the authenticated Codex and Claude account email
  when provider-owned local identity data makes it available.

### Safety

- Account identity is read once for interactive presentation only. Emails are
  never logged, persisted, or rendered by non-interactive/service dashboards;
  malformed, unavailable, or insecurely permissioned identity data is shown as
  unavailable.

## [0.28.1] - 2026-09-07

### Fixed

- The systemd user service now treats the CLI's deliberate signal-handling exit
  code `130` as successful, so an ordinary stop or restart no longer records a
  transient failed result after the lock is released cleanly.

## [0.28.0] - 2026-09-07

### Added

- `fullAutoMode.sh` runs the complete release gate, installs the verified wheel
  with pipx, initializes configuration, requires a passing environment doctor,
  displays live session/quota checks, and then opens the all-session auto-mode
  dashboard with the explicit Codex opt-in.
- `--noRun` performs the same setup and checks without starting the dashboard.

### Changed

- Project metadata and documentation now consistently license Agent While True
  under GPLv3 or later.

### Safety

- An existing input-capable watcher is never stopped or competed with; the
  launcher opens a simultaneous observe-only dashboard when the single-instance
  check reports an existing controller.
- The launcher does not change Konsole, provider, account, subscription, paid,
  reset-credit, or model-quality settings.

### Fixed

- The supplied user service now links to the standalone repository instead of
  its former monorepo location.

## [0.27.4] - 2026-09-07

### Changed

- Agent While True now lives in its own repository with its complete project
  history preserved and the package at the repository root.
- README links, badges, package metadata, and contributor guidance now target
  the standalone repository.
- Quality and release workflows now run from the standalone repository root.
- GPLv3-only licensing is declared in package metadata, linked from the README,
  and included in source and wheel distributions.

## [0.27.3] - 2026-09-07

### Fixed

- The systemd user service now supplies a UTF-8 locale, preventing qdbus6 from
  flooding the journal with one locale warning for every D-Bus call.

### Verified

- New Konsole processes permit scoped D-Bus input while pre-setting processes
  remain safely blocked.
- The installed TUI's refresh, pause, theme, history, help, rescan, and quit
  controls pass against a live read-only pseudo-terminal.
- A persistent auto-mode user service now watches all sessions with the
  explicit Codex-resume policy enabled; paid and model-changing actions remain
  forbidden.

## [0.27.2] - 2026-09-06

### Fixed

- Doctor policy tests no longer inherit the runner's installed qdbus tools.
- Reset display tests now derive the expected local time from the runner's
  timezone instead of assuming Europe/Berlin, keeping the 3.12–3.14 GitHub
  matrix deterministic.

## [0.27.1] - 2026-09-06

### Fixed

- User-facing diagnostics and README examples consistently use the
  `agent-while-true` primary command and Agent While True product name.
- The README now makes clear that Konsole must be restarted after enabling its
  security-sensitive D-Bus API; existing terminal processes cannot reload it.

### Verified

- The complete local pipeline passes with 89% coverage, all safety scenarios,
  package builds, and an isolated wheel install.
- The installed command reads fresh owner-only Claude bridge data, real Codex
  rollout quota, and all current open agent sessions; the live Konsole adapter
  test passes.

## [0.27.0] - 2026-09-06

### Added

- A canonical `localPipeline.sh` runs the Python baseline check, Ruff,
  formatting, ShellCheck, coverage gate, every safety simulation, distribution
  build, isolated wheel install, and both CLI smoke tests.
- Path-filtered GitHub Actions quality and release workflows test Python 3.12
  through 3.14 and publish verified `agentwhiletrue-v*` tags.
- README quality, release, Python baseline, and license badges.

### Changed

- The supplied systemd unit and installation guidance use the
  `agent-while-true` command.

## [0.26.0] - 2026-09-06

### Added

- The dashboard can show the recent persisted state/action history. Press `e`
  to hide it and `l` to cycle through 5, 10, 20, or 50 rows.
- The README documents the history file, `logs` command, journal view, and the
  privacy boundary: terminal content is never persisted.

### Changed

- Codex sessions launched through the Node.js shim are presented as `Codex` in
  the dashboard once the child process has been classified.
- Remaining project documentation now consistently uses the Agent While True
  product name.

## [0.25.0] - 2026-09-06

### Fixed

- A thread disappearing between `/proc/<pid>/task` enumeration and reading its
  `children` file no longer crashes long-running discovery. Child inspection
  and per-session classification isolate the same expected process churn.
- Transient empty Codex rate-limit objects no longer replace the most recent
  usable event with `unrecognised-rate-limit-shape`.

## [0.24.0] - 2026-09-05

### Added

- A btop/ollamaFarm-inspired interactive dashboard with semantic colors,
  responsive `+`/`-` refresh control, pause, immediate rescan, theme cycling,
  help overlay and clean quit/cursor restoration.
- Dark, vivid and plain themes; `NO_COLOR` and `--no-color` disable ANSI.

### Changed

- Paused dashboards perform no terminal or quota polling.
- Non-interactive observe mode separates successive scans with a blank line.

## [0.23.0] - 2026-09-05

### Changed

- Python 3.12 is now the explicit minimum in package metadata, contributor
  guidance and Ruff's syntax target. CI covers Python 3.12 through 3.14.

## [0.22.0] - 2026-09-05

### Changed

- The product is now consistently named **Agent While True**, described as an
  agent budget watch and babysitter. The primary installed command is
  `agent-while-true`.

## [0.21.0] - 2026-09-05

### Added

- Auto mode can arm Claude Code's own `Wait here, then continue automatically`
  choice when the exact tested menu has item 1 visibly selected and fresh quota
  confirms the session window is exhausted.
- The action sends one Down sequence and Enter, revalidates the complete screen
  and process identity first, persists idempotency before sending, and verifies
  Claude's self-healing state afterwards.

### Safety

- Unknown/stale quota, a changed cursor or menu, disabled
  `ALLOW_CLAUDE_AUTO_WAIT`, and every non-exact prompt refuse the menu action.
  The adjacent paid upgrade remains forbidden.

## [0.20.0] - 2026-09-05

### Added

- `scripts/install-claude-bridge.sh` installs the local quota proxy, backs up
  Claude's settings, and safely chains any existing status-line command. It is
  idempotent and never replaces the user's status-line behavior.

## [0.19.0] - 2026-09-05

### Fixed

- Codex quota discovery now walks from Konsole's foreground Node launcher to
  its native child, which is the process that actually owns the session rollout
  descriptor. Live Codex sessions therefore report their real five-hour and
  weekly availability instead of `no-rollout-file`.

## [0.18.0] - 2026-09-05

### Added

- A complete README covering isolated installation, live quota queries, modes,
  Claude status-line integration, the safe background service, troubleshooting,
  simulations and the pre-input safety gate.
- The real Claude limit-menu screenshot documents the prompt the recognizer's
  regression fixture protects.

### Fixed

- Package metadata now identifies GPL-3.0-only, matching the enclosing
  repository license instead of incorrectly claiming MIT.

## [0.17.0] - 2026-09-05

### Added

- Explicit `--all` watchers stay alive with no initial sessions and safely add
  eligible Codex and Claude processes discovered later.
- An observe-only systemd user unit and installer. Automatic terminal input is
  never enabled merely by installing the service.
- Subprocess coverage for Claude quota capture, command chaining, malformed
  input and concurrent status-line writers.

### Fixed

- Claude status-line writes now use unique owner-only temporary files before an
  atomic replace, preventing multiple Claude sessions from racing over one
  shared temporary path.
- The status view no longer advertises unimplemented keyboard shortcuts.

## [0.16.0] - 2026-09-05

### Added

- `agent-while-true quota` reports live Codex and Claude availability, source errors,
  usage percentages and reset times without sending terminal input.
- The running status table and observe output show provider quota state beside
  the independently recognised terminal prompt state.
- A regression fixture transcribed from `media/claude_out_of_quota.png` covers
  Claude Code's three-choice limit menu.

### Safety

- The menu's automatic-wait option is not mistaken for an already enabled
  self-resume, and the paid upgrade choice is an explicit automation veto.

## [0.15.0] - 2026-09-05

### Added

- `agent_while_true.simulate` and `agent-while-true simulate`: twelve runnable safety
  scenarios covering the situations section 40 of the vision requires - reset
  and resume, the agent exiting first, PID reuse, suspend across a reset, a
  scrolled-away banner, a still-spent weekly limit, an unavailable provider, the
  self-healing provider, a duplicated prompt, crash recovery, the Codex opt-in
  and observe mode.
- Each scenario prints the steps it took and the decision made at each one, so a
  person can watch a specific danger play out rather than take the safety
  argument on trust.
- The test suite asserts every scenario, including that the happy path really
  does send a keystroke - a suite that passed by never typing would prove
  nothing.

## [0.14.0] - 2026-09-05

### Added

- `agent_while_true.cli`: `run`, `status`, `doctor`, `init`, `config` and `logs`,
  with `--observe` / `--ask` / `--auto`, `--all`, `--once` and `--no-fzf`.
  Running bare runs.
- Running under `sudo` aborts with an explanation unless `--allow-root` is
  given: root is unnecessary, breaks access to the user's session bus, and makes
  an incorrect keystroke more expensive.
- The single-instance lock is taken only by modes that can send input, so a
  read-only watcher can always be started alongside an automatic one.
- `init` writes a commented config; a test asserts the tool can parse back what
  it just wrote.
- `SIGINT` and `SIGTERM` end the loop cleanly and release the lock.

## [0.13.0] - 2026-09-05

### Added

- `agent_while_true.ui`: the running status table and the one-line observe-mode
  output. Plain text, no curses - pipe-able, greppable, and readable inside a
  test failure.
- A reset more than a day out renders as `+3d` rather than a bare clock time,
  which would be actively misleading.
- `agent_while_true.doctor`: diagnostics for the platform, desktop, privileges,
  qdbus, Konsole D-Bus and session enumeration, both agent CLIs, optional tools,
  the three directories and the single-instance lock - ending with a straight
  answer to the question the user actually has: whether auto mode is safe here.
- Optional tools are reported, never failed; a missing `fzf` is information.

## [0.12.0] - 2026-09-05

### Added

- `agent_while_true.picker`: discovery, a built-in numbered multi-select picker, and
  optional `fzf` support that degrades cleanly when `fzf` is absent.
- Only high-confidence agent sessions are preselected, and an ineligible session
  cannot be toggled on at all - with the reason shown next to it, so a refusal
  is visible to the person making the choice.
- A closed stdin ends the picker rather than accepting the preselection;
  silence is not consent.
- Discovery, toggling and rendering are pure functions, so the decision logic is
  tested without a terminal.

## [0.11.0] - 2026-09-05

### Added

- `agent_while_true.fsm`: the supervisor - observe, decide, act, verify - and the
  per-session state machine.
- Revalidation before input: `act()` treats the decision as a proposal, re-reads
  the foreground process, identity, session reference and screen, re-runs the
  recognizer and the gate, and cancels on any drift.
- Verification is a state with a deadline rather than a sleep, so one wedged
  session cannot stall the others.
- Suspend and clock-change detection by comparing wall-clock against monotonic
  elapsed time across a tick; a divergence discards every pending schedule and
  forces full revalidation.
- A per-session attempt budget alongside the per-prompt one, so a screen that
  keeps changing cannot mint a fresh budget on every tick.
- A session marked unsafe stays unsafe; a later screen reading cannot quietly
  promote it back.
- `tests/harness.py`: a fake terminal, a fake process table and a clock whose
  wall and monotonic hands move independently, so suspend, PID reuse, process
  swap, wedged terminals and crash recovery are all covered in milliseconds.

## [0.10.0] - 2026-09-05

### Added

- `agent_while_true.lock`: an advisory `flock` under `$XDG_RUNTIME_DIR`, so two
  supervisors cannot each correctly decide to press Enter once and between them
  press it twice. Observe mode does not take the lock, so a read-only watcher
  can run alongside an automatic one.
- `agent_while_true.state_store`: the action lifecycle
  `PLANNED -> SENT -> VERIFIED|FAILED`, persisted atomically. The record is
  written *before* the keystroke, so a crash in between is read back as "may
  already have been typed" and refuses rather than repeating.
- Writes go through a temporary file, `fsync` and `os.replace`; a half-written
  state file would read back as "nothing has been done yet", which is worse than
  no file at all.
- A corrupt or future-versioned state file starts empty instead of refusing to
  run, and records older than 24 hours are dropped on load.

## [0.9.0] - 2026-09-05

### Added

- `agent_while_true.policy`: the resume gate. Fourteen named preconditions, each
  returning a refusal *reason* rather than a bare false, so a log reader can act
  on a refusal instead of guessing at it.
- `Authorization`, grading how strongly the evidence says usage returned:
  `PROVIDER_CONFIRMED` (a fresh quota snapshot, or the provider's own "usage
  limit has reset" affordance) outranks `TIME_ONLY` (a wall-clock reset plus the
  grace period). Auto mode requires the former; ask mode will offer the latter;
  observe mode acts on neither.
- `idempotency_key()`: provider, session, process start time and screen
  fingerprint, so one logical prompt yields at most one action and a restarted
  agent in the same tab counts as a new prompt.
- Every refusal carries `retry_at` when a reset time is known, so a session
  blocked for four hours is not polled every two seconds.
- The gate is handed a `ResumeRequest` and cannot fetch anything itself, so it
  cannot depend on state the caller did not revalidate.

## [0.8.0] - 2026-09-05

### Added

- `agent_while_true.quota`: provider quota state, kept separate from terminal state.
- `CodexRolloutSource`: Codex keeps its session rollout `.jsonl` open, so the
  file for a given PID can be located through `/proc/<pid>/fd`; each
  `token_count` event carries a `rate_limits` object with the five-hour window,
  the weekly window and credits. Machine-readable provider state, no TUI
  parsing.
- `ClaudeStatuslineSource`: reads the small document written by the status-line
  proxy, carrying Claude Code's `five_hour` and `seven_day` usage and resets.
- `Availability.UNKNOWN` for anything missing, stale, malformed or broken.
  Unknown never means available.
- Sources are failure-isolated by contract - `snapshot()` never raises - so a
  broken Codex source cannot stop Claude monitoring.
- `next_reset` returns the *last* exhausted window to clear, so a five-hour
  reset cannot unblock a session whose weekly limit is still spent.

## [0.7.0] - 2026-09-05

### Added

- `agent_while_true.states`: the `SessionState` and `ActionState` vocabularies.
- `agent_while_true.providers`: versioned, data-driven prompt recognizers for Claude
  Code and Codex CLI. Every pattern records the provider version it was verified
  against, so a future wording change is a table edit and a version bump rather
  than a hunt through code.
- `providers.timeparse`: parses the three reset shapes the CLIs actually emit -
  `resets 8:10pm (Europe/Berlin)`, `resets Mon 12:00am` and `resets in 4h51m`.
  Anything it cannot parse confidently returns `None`, which means "wait for a
  provider signal", never "resume now".
- Recognition of Claude Code's self-healing banner. Since 2.1.234 Claude resumes
  itself, and the supervisor stands down rather than racing it; the case it
  genuinely covers is Claude's own "will not resume on its own".
- Paid, credit-purchase, reset-credit-redemption and model-downgrade prompts are
  recognised specifically so they can be refused.
- Patterns match against both a line-joined and a reflowed rendering of the
  screen, so a provider sentence broken across a terminal soft wrap is still
  recognised.

## [0.6.0] - 2026-09-05

### Added

- `agent_while_true.logging_setup`: a key/value event log with size-based rotation
  (10 MB, 5 backups) and owner-only permissions on both the file and its
  directory.
- `fingerprint()`, the only sanctioned way for screen content to influence a log
  line: it returns a 12-character SHA-256 prefix, never the text. `EventLogger`
  deliberately has no free-text method, so "log events, not content" is enforced
  by the API rather than by reviewer discipline.

## [0.5.0] - 2026-09-05

### Added

- `agent_while_true.config`: layered configuration with the precedence the vision
  specifies - defaults, then the config file, then the environment, then CLI
  arguments.
- The `KEY=VALUE` config file is *parsed*, never sourced. Sourcing it would hand
  arbitrary code execution to anything that can write it, which is a poor trade
  for a tool whose job is typing into terminals.
- An unknown or malformed setting is an error rather than a silent fallback, so
  a misspelled `RESET_GRACE` cannot quietly become 60 seconds.
- Only `AGENT_WHILE_TRUE_*` environment variables are honoured, so an unrelated
  `MODE` in the environment cannot reconfigure the supervisor.
- `Policy`, holding the money- and quality-affecting switches. All of them
  default to off, including Codex auto-resume.

## [0.4.0] - 2026-09-05

### Added

- `agent_while_true.terminal`: the `TerminalAdapter` protocol, so the supervisor is
  not welded to one emulator and the state machine can be tested end to end.
- `KonsoleAdapter`, driven through Konsole's per-session D-Bus interface
  (`processId`, `foregroundProcessId`, `getAllDisplayedTextList`, `sendText`).
  This is what makes the tool work under Wayland without `xdotool`, `ydotool`,
  screen coordinates or OCR.
- `FakeAdapter`, a scriptable in-memory terminal that records everything sent,
  so idempotency and the danger scenarios can be asserted in milliseconds
  instead of waiting hours for a real quota reset.
- Scrollback is deliberately absent from the adapter interface: only a bounded
  tail of the current screen can be read.

## [0.3.0] - 2026-09-05

### Added

- `agent_while_true.classify`: foreground-process classification into CODEX, CLAUDE,
  SHELL, SSH, TMUX, SCREEN, CONTAINER, EDITOR or UNKNOWN.
- A CODEX or CLAUDE verdict needs at least two independent signals before it may
  drive automation, because wrappers change: Codex ships as a Node shim whose
  `comm` is `node` and whose real binary is a child process.
- Blockers (container, SSH, tmux/screen, and multiplexer or SSH *ancestors*) are
  evaluated before agent detection, so Claude running inside tmux is reported as
  unsupported rather than as an automatable agent.
- Contradictory provider evidence fails closed instead of picking a winner.

## [0.2.0] - 2026-09-05

### Added

- `agent_while_true.proc`: `/proc` inspection and `ProcessIdentity`, which pairs a
  PID with the kernel start-time counter so a recycled PID can never be
  mistaken for the process the supervisor selected (vision DANGER 1).
- `still_the_same()`, the revalidation primitive used immediately before any
  input is injected.
- `/proc/<pid>/stat` is parsed after the last `)` so a command name containing
  spaces or parentheses cannot shift the field offsets.
- Only environment variable *names* are read, never their values, so tokens in
  the environment are structurally unable to reach a log.

## [0.1.0] - 2026-09-05

### Added

- Project scaffold: `src/`-layout package `agent_while_true`, PEP 621 packaging with
  the version read dynamically from `agent_while_true.version`, and the
  `agent-while-true` console-script entry point.
- Ruff, pytest and coverage configuration.
- A test that fails the build when `CHANGELOG.md` and `__version__` disagree.

## [0.0.1] - 2026-09-05

### Added

- `vision.md`: the product vision for `agent-budget-watch`.
- `PLAN.md`: the implementation plan, including the prompt strings extracted
  from Claude Code 2.1.261 and Codex CLI 0.153.2 and the verified Konsole D-Bus
  capabilities they rely on.
