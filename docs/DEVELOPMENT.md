<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick

SPDX-License-Identifier: GPL-3.0-or-later
-->

# Development and release engineering

## Contributor flight card

1. Clone the repository and run `./localPipeline.sh` before changing behavior.
2. Reproduce blockers with privacy-redacted fixtures, never saved live transcripts.
3. Test the narrow change, refusal paths and visible dashboard behavior.
4. Run the complete gate and review against the pre-feature commit.
5. Bump version/changelog, commit atomically, and use the release checklist in
   [AGENTS.md](../AGENTS.md) when publication is requested.

The rest of this page explains the instruments behind that checklist. Runtime
dependencies stay empty; permission and quota gates are not display preferences.

How the quality gate, CI, packaging and release artifacts work. The contributor
rules — one logical change per commit, version and changelog bumps, the release
procedure and the safety invariants — are in [AGENTS.md](../AGENTS.md).

## Set up a checkout

```bash
git clone https://github.com/marcelpetrick/AgentWhileTrue.git
cd AgentWhileTrue
./localPipeline.sh
```

The gate provisions what it needs: when any pinned tool is missing or at
another version it installs the `dev` extra into `.venv` once and uses it, so a
fresh clone runs its own gate with no setup step. `scripts/check_toolchain.py`
decides: every `dev` distribution installed for the validated Python 3.14
interpreter must equal its pin, and each difference is printed as
`[INFO] toolchain: ...`. The quality gate invokes those tools through that exact
interpreter, so an unrelated `ruff`, `mypy`, `pytest` or `reuse` on `PATH` cannot
participate. An environment that already has exactly the pinned tools, such as
CI after `pip install .[dev]`, is used unchanged. Set
`AGENT_WHILE_TRUE_TOOLCHAIN_VENV` to put that environment elsewhere.

Runtime code uses only the Python 3.14 standard library; the `dev` extra pins
exact versions of the test, lint, strict type-checking, build, licensing and
SBOM tooling.

## The gate

`./localPipeline.sh` is the canonical release gate and the same script GitHub
Actions runs on Python 3.14. It checks, in order:

1. Python 3.14.x, and the pinned toolchain at exactly its pinned versions,
   provisioned if anything is missing or differs.
2. `scripts/quality.sh`: REUSE SPDX licensing, Ruff lint and format, strict
   mypy checking of the complete runtime package, ShellCheck on every tracked
   shell script, the whitespace check (staged and unstaged changes against
   `HEAD`, plus the pushed or pull-request commits in CI), pytest with a 100% combined
   statement/branch coverage floor, separate 100% line and 100% branch gates,
   and version/changelog consistency.
3. Every built-in safety simulation (`simulate --all`).
4. A synthetic application profile, retained under `artifacts/`.
5. sdist and wheel construction; the wheel is built from the sdist.
6. A native container build from that exact wheel and a hardened smoke run when
   Docker is reachable (required in the Python 3.14 CI and release jobs).
7. The extracted source archive running its own quality gate outside Git.
8. SPDX 2.3 and CycloneDX 1.6 SBOM generation from the actual wheel and sdist,
   validated with maintained standards validators, retained in `dist/sbom/`.
9. The wheel installed into a fresh virtual environment, with `PYTHONPATH`
   removed, exercising `--version`, `doctor`, `status`, `quota`, `summary` and
   `simulate --all`.

### Gate helper scripts

The pipeline calls these; each also runs on its own from the repository root.

- `scripts/quality.sh [--fix] [--no-cov]` - the quality stage above. `--fix`
  applies Ruff lint and format fixes first; `--no-cov` skips the coverage
  floor for a faster inner loop. `AGENT_WHILE_TRUE_DIFF_BASE=<commit>` also
  checks the whitespace of the commits since it; a commit absent from the clone
  is reported and skipped. Reads the worktree; writes only tool caches
  and coverage data. Runs every check and exits 1 if any failed.
- `python3 scripts/quality_metrics.py coverage coverage.json --line-min 100
  --branch-min 100 --out artifacts/quality-metrics.json` gates line and branch
  coverage separately on the exact ratio from pytest-cov's JSON report;
  `python3 scripts/quality_metrics.py mutation mutants/mutmut-cicd-stats.json
  --min 80 --out artifacts/quality-metrics.json` gates the mutation score,
  counting only killed mutants as detected (see
  [Mutation testing](#mutation-testing)). Each prints the measured numbers,
  exits 1 below its gate and 2 on a missing, malformed or interrupted report,
  and only on success merges its values, rounded down to two decimals, into
  the metrics file the README badges read. Reads and writes only the named
  files.
- `scripts/mutation.sh [--shard I --shards N] [--max-children K]` runs mutmut
  (the pinned `mutation` extra) over the modules of one shard, or the whole
  package by default, in a freshly recreated, git-ignored `mutants/` copy. It
  writes `artifacts/mutation/shard-<I>.json`; a whole-package run also merges
  and gates the score at 80% into `artifacts/quality-metrics.json`. Needs no
  network and never touches anything outside the checkout.
- `python3 scripts/mutation_shards.py plan|count|merge` assigns every module
  to exactly one shard by source size (`plan --shard I --shards N` prints its
  mutmut name globs), counts one shard's verdicts from mutmut's `.meta` result
  files (`count ... --mutants mutants --out F`, failing on a missing result),
  and sums all shards into mutmut's CI stats format (`merge F... --shards N
  --out F`, refusing a missing, duplicate or foreign shard). Reads `src/` and
  the named files; writes only `--out`.
- `python3 scripts/check_toolchain.py pyproject.toml` - compares every `dev`
  pin with the distributions installed for the running interpreter. Prints one
  `[INFO] toolchain: ...` line per difference; exit 0 means exactly pinned, 1
  means the pipeline must provision `.venv`. Read-only.
- `python3 scripts/sbom.py generate --wheel W --sdist S --output-dir D` writes
  deterministic SPDX 2.3 and CycloneDX 1.6 JSON for the two release artifacts
  and the runtime dependency graph; `python3 scripts/sbom.py validate --spdx F
  --cyclonedx F` validates both against their standard schemas and checks
  that project identity, version and licence agree across the two. Generation
  refuses inexact runtime requirements. Reads only the given files; writes only
  under the output directory; build and dev environments are out of scope.
- `python3 scripts/history_chart.py [--check]` regenerates the README's
  project-history chart, `docs/project-history/loc-history.svg`, and its table
  `docs/project-history/loc-current.md`. It reads every first-parent commit
  and the `agentwhiletrue-v*` tags through `git ls-tree` and `git cat-file`
  without checking anything out, counts non-blank, non-comment-only lines per
  area (every non-blank Markdown line), and leaves the two generated files out
  of the count. A tag on `HEAD` is drawn as the blue current marker, so
  tagging a release does not make the chart stale. `--check` writes nothing
  and exits 1 when either file differs from a fresh render; without it the
  two files are rewritten. Every commit changes the counts, so commit first,
  regenerate, and amend the commit with the two files; the pipeline runs
  `--check` whenever the checkout is a complete (non-shallow) clone, and both
  CI workflows check out the full history for it. Needs Git and the standard
  library only; reads nothing outside the repository.
- `scripts/container-entrypoint.sh` is the image's entrypoint: with no
  arguments it runs `simulate --all`; it passes only `simulate`, `--version`
  and `--help` to `scripts/container-simulate.py` and refuses every other
  command with exit 64. `container-simulate.py` runs the CLI with the
  container markers cleared so the fake-world scenarios classify their invented
  processes; it is reachable only through that allowlist and never controls a
  host terminal.

### Container gate and publication

`AGENT_WHILE_TRUE_CONTAINER` controls the local image step: `auto` (default)
runs it when Docker is reachable, `require` fails if it cannot run, and `skip`
omits it. `AGENT_WHILE_TRUE_CONTAINER_ENGINE` selects another compatible
engine. The reusable `scripts/container-smoke.sh` builds from the exact
versioned wheel in `dist/`, then proves the image is non-root, has no qdbus,
answers `--version` and `--help`, runs every scenario offline and refuses
`doctor` and an operational `run` command.

The official image is a simulation artifact, not a containerized supervisor.
Release tags alone publish `linux/amd64` and `linux/arm64` manifests to
`ghcr.io/marcelpetrick/agent-while-true`, tagged with the full version, minor
version, `latest`, and a 12-character commit SHA. The workflow generates
BuildKit SBOM and maximal provenance attestations, then signs an additional
registry attestation. Action versions and the multi-architecture Python base
image are pinned to immutable hashes.

### Coverage

The floor is 100% of statements and branches combined, and separately 100%
of lines and 100% of branches, measured over `src/agent_while_true` by
`scripts/quality.sh`. The separate values are written to
`artifacts/quality-metrics.json`. Read the current pipeline artifact
for its measured percentage; a past release's number is not a current result. It is a
floor for behaviour, not for lines:

- Cover a branch with a test that states what the branch is for - a refusal, a
  fail-closed read, a degraded diagnostic - not with a call that merely
  executes it. Fake-terminal, fake-`/proc` and stand-in-executable tests are
  the norm; nothing may send input to a real session or depend on the host.
- Delete a branch that cannot run instead of excluding it. `# pragma: no cover`
  is reserved for code that is reachable only outside a test process (signal
  handlers, `__main__`) or defensively unreachable by construction, with the
  reason written beside it.
- `Protocol` classes are excluded in `pyproject.toml`: a structural interface
  has no behaviour of its own.

Run `.venv/bin/python -m pytest --cov=agent_while_true
--cov-report=term-missing:skip-covered` to see what a change left uncovered.

### Mutation testing

Coverage shows that a line ran; mutation testing shows that a test would
notice if it were wrong. [mutmut](https://github.com/boxed/mutmut) changes the
complete runtime package one small edit at a time (a flipped comparison, a
changed constant, a dropped argument) and runs the tests that cover it. The
score is killed mutants divided by all mutants: survived, untested, timed-out,
suspicious, segfaulted and unchecked mutants count against it; only mutants
mutmut was told to skip are left out (there are none). The gate is 80%.

The run takes hours on one machine, so it is not part of `./localPipeline.sh`.
The `Mutation` workflow runs it on every push to `master` as eight parallel
shards of whole modules and fails below 80%; a release reruns it for the tagged
commit and publishes the score in `quality-metrics.json`, which the README
badges read. Locally:

```bash
python3 -m venv .mutation-venv && .mutation-venv/bin/pip install '.[dev,mutation]'
PYTHON=.mutation-venv/bin/python scripts/mutation.sh --max-children 8
.mutation-venv/bin/mutmut results            # surviving mutants
.mutation-venv/bin/mutmut show <mutant-name> # the change a test should notice
```

Kill a survivor with a test that pins the behaviour it changed - an exact
refusal reason, a boundary, a rendered line - never with a test that only
executes it. A mutant no observable behaviour can tell apart is equivalent;
leave it and say so in review rather than contorting a test.

Before every commit, AGENTS.md requires the full pipeline,
`./localPipeline.sh --noRun`. These faster checks are only for the inner loop
while developing:

```bash
ruff check . && ruff format --check . && shellcheck --severity=style *.sh scripts/*.sh
python3 -m pytest -q
git --no-pager diff --check HEAD
```

`--no-pager` matters in a script: Git pages `diff` output, and a `LESS` value
without `-F` then holds an automated run open on an empty diff.

End-to-end tests (`-m e2e`, part of the normal suite) start the real CLI on a
pseudo-terminal (`tests/pty_dashboard.py`) and drive it with key presses: a
dashboard cracks the whip in every theme and checks each crack is painted in
that theme's colours, and bare ASCII in the plain theme, with `--no-color` and
with `NO_COLOR`; another toggles auto-yes with `y` and reads the header and
last-event row it shows. They run
without Konsole (no `qdbus` on `PATH`), in observe mode, with isolated state
directories and the status poll pointed at a closed local proxy, so nothing is
typed anywhere and nothing reaches the network:

```bash
python3 -m pytest -q -m e2e
```

The opt-in live adapter test needs a running KDE Konsole and only reads:

```bash
AGENT_WHILE_TRUE_LIVE_KONSOLE=1 python3 -m pytest -q -m konsole
```

Deterministic operation-count tests guard performance without machine-speed
thresholds; measured timings and workloads are in
[PERFORMANCE.md](PERFORMANCE.md).

For repeatable quota operation counts and optional read-only live scan timing:

```bash
PYTHONPATH=src python3 scripts/benchmark-performance.py --rounds 7 --archived 250
PYTHONPATH=src python3 scripts/benchmark-performance.py --rounds 7 --live-scans
```

The default workload is invented data in temporary files. `--live-scans` reads
current sessions and quota but never advances the action lifecycle or sends
input; output contains aggregate counts/timings only. See the performance page
for inputs, cache bounds, interpretation and privacy limitations.

## Recording the demos

The README animations are recorded, not screen-captured, so they never publish
real project names, accounts or usage:

```bash
python3 scripts/record_demo.py media/agentWhileTrue_demo_vX.Y.Z.gif       # limit -> reset -> resume
python3 scripts/record_demo.py --still media/agentWhileTrue_dashboard_vX.Y.Z.png  # invented scorecard
python3 scripts/record_whip_demo.py media/agentWhileTrue_whip_vX.Y.Z.gif  # the whip
python3 scripts/record_whip_demo.py --linkedin media/agentWhileTrue_whip_linkedin_vX.Y.Z.gif
```

`--linkedin` renders the whip at twice the resolution (about 2900x1460, close
to LinkedIn's 1.91:1 landscape) with two taller agent tabs and the repository
URL in the caption. LinkedIn only animates a GIF in a post when it is under
5 MB and under 400 frames and is uploaded through the photo button; the
recording is about 0.6 MB, 16 frames and a 13-second loop.

Both feed invented sessions to the real renderer (and the real whip frames)
and caption every frame accordingly. They need Pillow and a DejaVu or Noto
monospace font; with `ffmpeg` on `PATH` the GIF is built through a generated
palette at about half the size. Add a matching `.license` file for REUSE.

## Licensing and SBOMs

All tracked files carry SPDX metadata through native comments or `.license`
sidecars, checked by `reuse lint`; new files must do the same. The SBOMs
describe the project, its empty third-party runtime dependency graph and the
release-artifact checksums — not the OS, interpreter or build environment.
An unexpected runtime dependency fails generation until inventory support is
added.

The online dependency advisory check is separate from the offline-capable gate:

```bash
python3 -m pip_audit --progress-spinner off
```

## Continuous integration

Every job runs on `ubuntu-26.04`.

| Workflow | Trigger | Does |
| --- | --- | --- |
| `quality.yml` | push/PR to `master` | Complete Python 3.14 pipeline on the pushed commit or pull-request branch head (not the merge commit), including required container smoke and a whitespace check of the new commits; uploads dist, coverage and profile |
| `mutation.yml` | push to `master`, release, manual | mutmut over the whole package in eight shards; fails below an 80% mutation score |
| `security.yml` | push/PR, weekly | `pip-audit` over the installed development, build and mutation tooling |
| `release.yml` | tag `agentwhiletrue-vX.Y.Z` | Runs the mutation gate, verifies the version, reruns the pipeline, and publishes distributions, SBOMs, `quality-metrics.json` and the attested multi-architecture GHCR image |

## Versioning

`src/agent_while_true/version.py` is the single source of truth; `pyproject`
reads it and the gate asserts the newest `CHANGELOG.md` heading matches. The
project follows semantic versioning; while the major version is `0`, the minor
version bumps for features and the patch version for fixes. Intermediate
versioned commits are normal development versions — a tag is cut only for a
fully verified release, and the README install command is pointed at that tag.

Every versioned commit bumps `__version__` and opens the matching newest
`CHANGELOG.md` section. `scripts/bump_version.py` makes both edits together,
reading the section body from standard input:

```bash
printf -- '- Describe the change.\n' | scripts/bump_version.py 0.50.10 Fixed
```

It refuses a version that is not newer, an unknown Keep a Changelog category
and an empty body, and writes nothing when it refuses.
