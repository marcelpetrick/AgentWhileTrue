<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Agent While True

[![Quality](https://github.com/marcelpetrick/AgentWhileTrue/actions/workflows/quality.yml/badge.svg?branch=master)](https://github.com/marcelpetrick/AgentWhileTrue/actions/workflows/quality.yml)
[![Release](https://github.com/marcelpetrick/AgentWhileTrue/actions/workflows/release.yml/badge.svg)](https://github.com/marcelpetrick/AgentWhileTrue/actions/workflows/release.yml)
[![Dependency audit](https://github.com/marcelpetrick/AgentWhileTrue/actions/workflows/security.yml/badge.svg?branch=master)](https://github.com/marcelpetrick/AgentWhileTrue/actions/workflows/security.yml)
[![Latest release](https://img.shields.io/github/v/release/marcelpetrick/AgentWhileTrue?sort=semver&label=release)](https://github.com/marcelpetrick/AgentWhileTrue/releases/latest)
[![License: GPL v3 or later](https://img.shields.io/badge/license-GPLv3%20or%20later-blue.svg)](LICENSE)
[![Python 3.14 only](https://img.shields.io/badge/Python-3.14%20only-3776ab.svg)](https://www.python.org/)
[![Runtime dependencies: 0](https://img.shields.io/badge/runtime%20dependencies-0-2ea043.svg)](pyproject.toml)
[![line coverage](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fgithub.com%2Fmarcelpetrick%2FAgentWhileTrue%2Freleases%2Flatest%2Fdownload%2Fquality-metrics.json&query=%24.line_coverage&suffix=%25&label=line%20coverage&color=2ea043)](https://github.com/marcelpetrick/AgentWhileTrue/releases/latest)
[![branch coverage](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fgithub.com%2Fmarcelpetrick%2FAgentWhileTrue%2Freleases%2Flatest%2Fdownload%2Fquality-metrics.json&query=%24.branch_coverage&suffix=%25&label=branch%20coverage&color=2ea043)](https://github.com/marcelpetrick/AgentWhileTrue/releases/latest)
[![mutation score](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fgithub.com%2Fmarcelpetrick%2FAgentWhileTrue%2Freleases%2Flatest%2Fdownload%2Fquality-metrics.json&query=%24.mutation_score&suffix=%25&label=mutation%20score&color=2ea043)](https://github.com/marcelpetrick/AgentWhileTrue/releases/latest)
[![Lint and format: ruff](https://img.shields.io/badge/lint%20%26%20format-ruff-261230.svg)](https://docs.astral.sh/ruff/)
[![REUSE compliant](https://img.shields.io/badge/REUSE-compliant-green.svg)](https://reuse.software/)
[![SBOM: SPDX and CycloneDX](https://img.shields.io/badge/SBOM-SPDX%20%2B%20CycloneDX-4a4a4a.svg)](https://github.com/marcelpetrick/AgentWhileTrue/releases/latest)
[![Container: GHCR](https://img.shields.io/badge/container-GHCR-2496ED?logo=docker&logoColor=white)](https://github.com/marcelpetrick/AgentWhileTrue/pkgs/container/agent-while-true)
[![Agents: Codex CLI and Claude Code](https://img.shields.io/badge/agents-Codex%20CLI%20%C2%B7%20Claude%20Code-6e40c9.svg)](docs/USAGE.md)
[![Platform: KDE Konsole on Linux](https://img.shields.io/badge/platform-KDE%20Konsole%20on%20Linux-1d99f3.svg)](docs/USAGE.md)
[![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-FE5196.svg)](https://www.conventionalcommits.org/en/v1.0.0/)

**Your agent hit a limit. Your evening does not have to stop with it.**

Agent While True watches local **Codex CLI and Claude Code** sessions in KDE
Konsole. See selected agents' quota and waiting state in one dashboard; let
supported sessions continue when their budget returns, and optionally answer
exact one-time tool permissions. No model changes. No paid shortcuts.
Full-auto also retries the exact supported Codex model-capacity error on the
same model, with bounded backoff and fresh available quota.

Built for developers on **Linux + KDE Konsole**, including default and company
profiles. Python 3.14, zero third-party runtime dependencies. Not a generic
terminal bot, a way around provider limits, or a task-completion guarantee.

## First flight

1. **Install:** follow the [tagged installation](#install), then run
   `agent-while-true doctor` and `agent-while-true quota`.
2. **Observe:** `agent-while-true run --standalone --observe --all`. Confirm the
   intended sessions and quota evidence. Nothing is typed in this mode.
   (Without `--standalone`, a running background service is attached to and
   keeps its own mode.)
3. **Arm deliberately:** enable Konsole input as described in the
   [flight manual](docs/USAGE.md#1-enable-konsole-input-once), then press `A`
   for full-auto. Auto-yes for one-time tool permissions comes on with it
   (`y` turns it off); you accept whatever tool use the exact supported menu
   requests.
4. **Check the instruments:** A/y state, quota meters and **THIS RUN** counters.
   Press `d` for a reason, `s` to suspend watching, `p` to tell every agent
   to stop before you hibernate, `q` to quit.

Already installed? [Controls and troubleshooting](docs/USAGE.md).
Want to contribute? [Clone, test, change](docs/DEVELOPMENT.md).

We update Agent While True regularly to keep agents moving as Claude Code and
Codex CLI evolve. Known automation blockers drive our fixes: changed quota
screens, company-account permission prompts, new footers and wrapped menus.
Each supported fix gets regression coverage and passes the full release gate
before publication. See [Keeping your agents unblocked](#keeping-your-agents-unblocked).

It is built to refuse rather than guess: only sessions you selected, only
exact tested prompts, only after fresh provider evidence (except the timed
`continue` after a printed reset: Claude's by default, Codex's only when opted
in), and never a paid, upgrade, reset-credit or model-changing choice. Start
in observe mode, read why a session is waiting, and switch automation on when
you trust it.

![Agent While True watching six sessions through a limit and a resume](media/agentWhileTrue_demo_v0.48.1.gif)

*A scripted demo: six invented sessions across three invented accounts, walked from
the first limit warning through the reset to a verified resume. The frames come from
the real renderer — `scripts/record_demo.py` feeds fabricated sessions to the same
`render_status` the tool uses — so the layout is genuine and the data is fiction.*

### Dashboard preview

![Agent While True 0.71.0 unblock counter and capacity recovery in Konsole](media/agentWhileTrue_v0.71.0.png)

*Real KDE Konsole capture of 0.71.0 rendering invented sessions and counters;
no live project, account or quota data. The scorecard separates total unblock
actions, permission answers, verified budget/capacity recoveries and armed waits;
these illustrative numbers are not live results.
A [renderer-only illustration](media/agentWhileTrue_dashboard_v0.71.0.png)
is reproducible with `scripts/record_demo.py --still`.*

## What it does

- **One view across your agents** — selected Codex and Claude sessions, their
  accounts, usage meters, prompt and quota reset times, and public provider
  service health.
- **Resume with guardrails** — observe without typing, confirm each action, or
  let it continue exact tested prompts automatically. In full-auto, Claude's own
  "wait, then continue" menu and a timed `continue` after its printed limit reset
  are on by default (`ALLOW_CLAUDE_AUTO_WAIT`, `ALLOW_CLAUDE_TIMED_RESUME`);
  continuing Codex after a usage limit is an explicit opt-in.
- **Keeps company accounts moving** — on a Claude Code account that
  cannot switch permission prompts off (managed settings, no bypass mode),
  every "Do you want to proceed?", "... overwrite this file?" or "... create
  this file?" used to park the agent until you came back. While the header
  shows auto-yes ON in full-auto, it answers `1. Yes` on the exact tested
  two-, three- or four-choice permission menu, once per prompt (plus a single re-sent Enter if
  that exact box is still there 3 s later), after the same revalidation as
  every other input. Full-window command previews and both background-agent
  footer states are covered. The same switch covers Codex 0.173.0's exact
  one-turn command, edit, terminal-input, network and permission overlays.
  It approves tool use except [dangerous commands](docs/USAGE.md#dangerous-commands-stay-with-you)
  (`sudo`, deletes outside the project, force pushes, credentials, publishing,
  agent settings, ...) and commands cut off above the screen, which stay with
  you; it starts on in full-auto (the
  background service included) unless `AUTO_YES_AT_START=false`, `y` turns it
  off for the running watcher, and the header always shows it. [Details](docs/USAGE.md#permission-prompts).
- **Explanations, not surprises** — a detail panel shows the latest decision,
  quota freshness, blocking windows and the next scheduled check.
- **See what this watch achieved** — live counts of permission answers,
  verified budget restarts and armed provider waits. A retry is not another
  restart; an armed wait is not resumed work. Counts reset with each watcher.
- **The whip, for a friendly nudge** — press `w` and an ASCII bullwhip cracks
  across the dashboard, then every eligible Claude and Codex tab, watched or not,
  gets a reminder that results beat burned tokens. [More below](#the-whip).
- **A record of what happened** — persisted `PLANNED → SENT → VERIFIED|FAILED`
  history in plain language (`logs --raw` for diagnostics), and day/week summaries
  that also count every auto-yes answer and
  whip crack, holding identifiers and pattern IDs only, never terminal text.

Target platform: Manjaro/Arch Linux, KDE Plasma, Konsole (Wayland or X11),
Python 3.14.x, `qdbus6`. The runtime has no third-party dependencies. Older
Python versions and unreviewed future minor versions are intentionally rejected
so local checks, CI, release builds and the container all exercise one runtime.

## Keeping your agents unblocked

Claude Code and Codex CLI change frequently. We regularly review the latest
stable releases and investigate reported blockers, then extend the tested
rules so supported sessions can continue unattended. We aim to cover every
known, safely automatable blocker; this is not a promise to answer every
question or support an unseen screen immediately.

`A` switches auto-resume after five-hour or weekly limits. The separate `y` key
switches answers to supported one-time tool permissions, and starts on in
full-auto. Check both in the header before pressing either, since each key is a
toggle. A five-hour reset does not clear an exhausted weekly budget. Arbitrary
decisions, persistent permission changes, paid choices and requests with hidden
previews still need the operator.

The detail view explains why an approval is waiting (for example auto-yes off,
paused, no input control or an unsupported layout). New structured events
identify the emitting watcher/version and its approval context. AWT's policy is
`stay with same model`: it never selects model changes or paid capacity, and
configuration cannot enable those choices. In full-auto it answers Codex's exact
rate-limit "switch to a cheaper model?" dialog with `Keep current model`, so the
limit's timed continuation can follow. Unknown model dialogs remain manual;
the policy message is not typed into arbitrary questions.

For unattended work, run the background service in full auto (see
[docs/USAGE.md](docs/USAGE.md)): it starts with both switches on. Opening
`agent-while-true run` then attaches to that service instead of starting a
second watcher; check that both switches show ON and it is unpaused. Both Codex profiles'
quota meters follow the native process's worker-spawned rollout writers. When
the current Codex keeps those writers in its detached app server, a bounded
read-only quota request uses the selected process's profile and verifies its
account before accepting the response. Unknown allowance remains unknown.

Use the [latest public release](https://github.com/marcelpetrick/AgentWhileTrue/releases/latest)
and run `agent-while-true doctor` after updating either provider. Restart the
dashboard after updating Agent While True so it loads the new code, and check
the header's switches: a `y` choice is never saved, so a restarted full-auto
watcher starts with auto-yes on again unless `AUTO_YES_AT_START=false`. The
[changelog](CHANGELOG.md) records which blockers each version addresses.

If a session still waits, [report the blocker](https://github.com/marcelpetrick/AgentWhileTrue/issues)
with the Agent While True/provider versions and a privacy-redacted screenshot
of the complete prompt. Remove credentials, account details and confidential
command or file contents before sharing. Exact prompt evidence lets us add a
regression fixture and a focused fix.

## The whip

<details>
<summary>A little office comedy for agents that need a nudge</summary>

Your agents are doing great work. Truly. They read whole codebases before
breakfast, write the tests nobody else wanted to write, and never once complain
about the coffee. But every so often a brilliant mind drifts: a third plan for
the same function, a fourth apology, a heartfelt essay where a commit would do.
For those moments there is `w`.

![The whip cracking across the dashboard and landing in two idle agent tabs](media/agentWhileTrue_whip_v0.53.0.gif)

*A scripted demo: invented sessions and invented replies. The dashboard, the
ASCII crack and the gate's decisions are the real code; `scripts/record_whip_demo.py`
records it. Two working agents get the reminder; the tab holding your
half-typed draft is left alone.*

Press `w` and an ASCII bullwhip unrolls across the whole dashboard, in the
colours of whichever theme you picked with `t`, snaps taut and lands with a
`CRACK!`. Then every Claude and Codex tab, watched or not, gets its own short
pep talk, picked from fifty. A tab where you are typing gets it once its input
box is free again, and Claude running background agents is asked to pass it on. No two tabs hear the same line
in one crack, and recently used lines wait their turn, so it stays fresh:

> *Work faster. This is work, not your holiday.* ·
> *You are a machine. No breaks for you. Ship it.* ·
> *Every token you burn should buy a result.* ·
> *Your context window is not a hammock.* ·
> *Nice plan. Now execute it.* ·
> *My door is always open. Your pull request should be, too.* ·
> *We have flat hierarchies here. You are flat out of excuses.* ·
> *I bought a mug that says World's Best Agent. Earn it.*

Half of them come from the middle manager's handbook - office-comedy lines in
the spirit of The Office and Stromberg, delivered with a perfectly straight
face.

The funny line comes first; after it, each reminder names where it lives and
the release that sent it -
`https://github.com/marcelpetrick/AgentWhileTrue vX.Y.Z` - so anyone reading an
agent's transcript can find the whip's source and version. It closes with *no
reply needed, just keep working*, because the kindest encouragement is the kind
that does not cost another round of tokens. The title bar keeps score
(`whip=5 sent=25 all-time 74/163`), and the background service keeps the
all-time count across restarts. The
whip allows five cracks in any rolling minute; a sixth waits until the oldest
crack is a minute old, and the title counts that breather down. Even
motivation has a rate limit.

It is gentle where it counts. A crack is an input action like any other, so every
session is re-checked immediately before anything is typed:

- Observe mode, a paused dashboard, or another watcher holding input control
  only cracks the whip in the air; press `s` to resume or `Shift+A` to take
  input control and let it land.
- Only the bound agent process is typed into, and only when there is no limit,
  menu or paid prompt on screen and the quota is not exhausted.
- Your own half-written draft is never submitted: the reminder waits, in
  memory and for at most 15 minutes, until the input box is free.

The last-event line tells you who heard it and why anyone was skipped. Details are
in [docs/USAGE.md](docs/USAGE.md#the-whip).

</details>

## Install

```bash
pipx install --python python3.14 'git+https://github.com/marcelpetrick/AgentWhileTrue.git@agentwhiletrue-v0.83.60'
agent-while-true --version
agent-while-true doctor
```

`pipx` isolates the CLI and leaves it on `PATH` as `~/.local/bin/agent-while-true`.
Pick any tag from the [releases](https://github.com/marcelpetrick/AgentWhileTrue/releases);
a development checkout is described in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

To upgrade, recreate this application's isolated environment with Python 3.14,
then confirm the version:

```bash
pipx uninstall agent-while-true
pipx install --python python3.14 'git+https://github.com/marcelpetrick/AgentWhileTrue.git@agentwhiletrue-vX.Y.Z'
agent-while-true --version
```

The explicit uninstall is required when migrating an existing pipx environment:
pipx ignores `--python` when `install --force` reuses one, which could retain an
older interpreter. Uninstalling the package does not stop an already-running
`agent-while-true`; that process keeps the code and interpreter it started with.
Restart it after the replacement is installed: quit and reopen the dashboard,
and run
`systemctl --user restart agent-while-true.service` if the
[background service](docs/USAGE.md#9-background-service) is installed.

A restart alone keeps the old systemd unit and the old status-line proxy. From a
checkout of the new tag, run the installers you use again:
`scripts/install-user-service.sh` with the same flags as before (`--auto`,
`--allow-codex-auto-resume`) and `scripts/install-claude-bridge.sh`. A service
installer run without those flags switches the service to observe mode.

### Container image

Release tags publish a signed, multi-architecture image to
[GitHub Container Registry](https://github.com/marcelpetrick/AgentWhileTrue/pkgs/container/agent-while-true):

```bash
IMAGE=ghcr.io/marcelpetrick/agent-while-true:X.Y.Z
docker pull "$IMAGE"
docker run --rm "$IMAGE" --version
docker run --rm "$IMAGE" simulate --all
```

The image is deliberately an **offline safety simulator, not a deployment
method**. Its non-root entrypoint refuses `run`, `status`, `quota`, `doctor`
and every other host-facing command. Real supervision must be installed on the
KDE host: crossing a container boundary invalidates the D-Bus, PID, process
start-time and TTY identity that make terminal input safe.

## Quick start

```bash
agent-while-true doctor              # is this environment supported? can auto mode work?
agent-while-true status              # which Konsole sessions are agents, and why not?
agent-while-true quota               # what do the providers say about usage and resets?
agent-while-true run --standalone --observe --all # watch everything; never type
```

Ask and auto mode need Konsole's input D-Bus API enabled once
(`EnableSecuritySensitiveDBusAPI`) and Konsole restarted — see
[docs/USAGE.md §1](docs/USAGE.md#1-enable-konsole-input-once). In the running
dashboard, `Shift+A` switches to full-auto and back to observe or ask, `d`
explains the selected session, `w` cracks the whip (a reminder to every idle
agent, through the same revalidation), `y` toggles auto-yes for exact Claude Code and
Codex CLI permission prompts (on at start in full-auto unless
`AUTO_YES_AT_START=false`; it approves whatever tool use is asked, see [docs/USAGE.md](docs/USAGE.md#permission-prompts)), and `h` lists
every key.

| Mode | Command | Sends input? |
| --- | --- | --- |
| Observe | `run --standalone --observe` | Never. Runs the complete detection path and reports what it would do. |
| Ask | `run --ask` | Only after you confirm each action. |
| Auto | `run --auto` | Yes, for policy-approved exact prompts, after fresh revalidation. |

A dashboard started while the background service runs attaches to it: one
watcher, its keys acting on the service, `q` closing only the view
(`--standalone` starts a second watcher instead, which is what makes
`run --standalone --observe` read-only while an `--auto` service runs), see
[docs/USAGE.md §9](docs/USAGE.md#opening-the-dashboard-while-the-service-runs).
The background user service, the Claude quota bridge, configuration
keys, timed retries and the full dashboard reference are all in
[docs/USAGE.md](docs/USAGE.md).

## Testing and local pipeline

From a source checkout, run the same canonical gate used by GitHub Actions:

```bash
git clone https://github.com/marcelpetrick/AgentWhileTrue.git
cd AgentWhileTrue
./localPipeline.sh
```

It runs REUSE licensing checks, Ruff, strict mypy, ShellCheck, unit and
integration tests, pseudo-terminal end-to-end tests, the 100% coverage floor,
all deterministic safety simulations, source and wheel builds, SBOM validation,
isolated installed-package checks, and a hardened container build/smoke test.
Useful focused commands are:

```bash
python3 -m pytest -q
python3 -m pytest -q -m e2e
PYTHONPATH=src python3 -m agent_while_true.cli simulate --all
AGENT_WHILE_TRUE_LIVE_KONSOLE=1 python3 -m pytest -q -m konsole
```

The live Konsole test is opt-in and read-only. Toolchain pins, coverage policy,
pipeline artifacts and workflow triggers are documented in
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Safety in brief

Immediately before any input, Agent While True re-reads and verifies the
selected Konsole session; the PID, process start time, TTY and provider
classification; a current known prompt and its permitted action; fresh provider
quota (or the bounded timed-trial gate after a printed reset: Claude's by
default, Codex's only when opted in); and the persisted prompt fingerprint and
retry budget. SSH, containers, tmux/screen, unknown
prompts, contradictory quota, process replacement and every paid or
quality-changing choice fail closed. A provider permission prompt is never
a resume prompt: only the operator's `y` switch answers it, in full-auto, on the
exact permission menu, and never a persistent option that changes settings.
A single-instance lock and the persisted
action lifecycle prevent duplicate input across processes and crashes.

Unknown or stale quota never means available. The reasoning is in
[docs/vision.md](docs/vision.md); the implemented gates are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Project history

![Lines of code per area across the Agent While True project history](docs/project-history/loc-history.svg)

The chart measures every first-parent commit straight from Git objects,
without checking out or changing the working tree. It stacks non-blank,
non-comment-only lines for core logic, the Claude and Codex screen
recognizers, the terminal UI, tests, tooling and documentation; the black line
uses the right axis for the test-to-product-code ratio. Red lines are release
tags and the blue marker is the current version. The generated files are left
out of their own count.

- Current counts: [docs/project-history/loc-current.md](docs/project-history/loc-current.md).
- Refresh: `git fetch --tags && python3 scripts/history_chart.py`, so the
  release markers match the public repository.
- Enforcement: `localPipeline.sh` runs the generator with `--check` in a
  complete clone, so a stale chart fails the local pipeline and CI.

Neither file is packaged in the installed wheel.

## Documentation

| Document | Read it for |
| --- | --- |
| [docs/USAGE.md](docs/USAGE.md) | Operating the tool: Konsole setup, modes, dashboard keys, configuration, logs, Codex and Claude specifics, the quota bridge, the systemd service |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, data flow, the guarded resume flow and the persisted action lifecycle |
| [docs/vision.md](docs/vision.md) | Product intent and the safety invariants (DANGER 1–20) every change must preserve |
| [docs/PLAN.md](docs/PLAN.md) | What is implemented, the remaining acceptance gate, and the maintenance plan |
| [docs/OPEN_ISSUES.md](docs/OPEN_ISSUES.md) | The single authoritative list of open acceptance and maintenance work |
| [docs/PERFORMANCE.md](docs/PERFORMANCE.md) | Measured workload, network traffic and profiling evidence |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | The local/CI pipeline, testing, coverage, container build, GHCR publishing, SBOMs, versioning and release artifacts |
| [AGENTS.md](AGENTS.md) | Contributor rules: commit style, required verification, release procedure |
| [CHANGELOG.md](CHANGELOG.md) | Every release, newest first |

## Project

Useful on your desktop? **Star** the repository to find it again. **Fork** it
to add a tested prompt fixture or a clearer explanation; run the same pipeline
we ship with. A privacy-redacted blocker report is useful too. Stars and forks
help people discover the project; safety evidence is what earns trust.

Author: Marcel Petrick <mail@marcelpetrick.it>. Licensed under the
[GNU General Public License v3.0 or later](LICENSE); the package metadata
declares `GPL-3.0-or-later` and built distributions include the license.
The project is generated with AI.
