<!--
SPDX-FileCopyrightText: 2026 Marcel Petrick
SPDX-License-Identifier: GPL-3.0-or-later
-->

# Performance evaluation

## Session-bus transport — 2026-11-24

Hypotheses, checked read-only on the live desktop. No input was sent to any
provider session; the comparison ran the same script with the same
interpreter against the installed v0.76.8 and against the new source, five
watched agents, seven warm rounds.

| Hypothesis | Check | Result |
| --- | --- | --- |
| H1: qdbus subprocess launches dominate the service's cost | cProfile of 15 scans plus one rediscovery (30 s of service work) | **Confirmed**: 344 launches, 65% of all CPU and 71% of wall time |
| H2: rediscovery lists Konsole twice (prune, then discover) | Call trace | Confirmed, but after H1's fix one listing costs about 5 ms: left unchanged |
| H3: the per-service object-path call is the slow call type | Per-call timing | Partly: 14 ms against 7 ms for the other calls; all of them are qdbus startup |
| H4: steady service CPU comes from these launches | 60 s of `/proc` CPU, service plus children | 12.9% of one core before; the launches were most of it |
| H5: Python-side work (recognition, `/proc`, quota) matters | cProfile | About 0.4 s per 30 s, mostly Codex rollout discovery; kept, because it is quota freshness |

Since that measurement each Codex quota read walks the process tree twice, once
to choose the newest rollout and once to collect every limit. The added cost has
not been measured.

| Workload | v0.76.8 (qdbus) | New (session bus) | Change |
| --- | ---: | ---: | ---: |
| Warm scan, five agents (median) | 77.5 ms | 17.4 ms | −78% |
| Child-process CPU per scan | 62.1 ms | 0.0 ms | −100% |
| One Konsole listing (median) | 233.0 ms | 4.8 ms | −98% |
| 30 s of service work: wall time | 2.1–2.5 s | 0.49–0.52 s | about −78% |
| 30 s of service work: total CPU | 1.9–2.2 s | 0.42–0.46 s | about −79% |
| qdbus launches per 30 s of service work | 200–230 | 0 | −100% |

All live calls were compared between the two transports on every open tab:
41 calls on 8 Konsole services, no differing answer, and an identical session
list. `sendText` still launches qdbus. The numbers are this desktop's
samples with its tab count, not a promise for other machines.

### Reproduce safely

```bash
~/.local/share/pipx/venvs/agent-while-true/bin/python scripts/benchmark-performance.py --rounds 7 --live-scans
PYTHONPATH=src python3 scripts/benchmark-performance.py --rounds 7 --live-scans
```

The first line measures the installed release, the second this checkout. The
`live_scans` report names the `transport`, the child-process CPU per scan and
the listing median.

## Current polling optimization — 2026-10-21

Compared v0.71.0 (`76ffb3c`) with the v0.71.1 development source using the
same Python 3.14.7 interpreter and workload. These are measured samples, not
universal speed promises. No input was sent to live provider sessions.

| Workload | Before | After | Interpretation |
| --- | ---: | ---: | --- |
| Synthetic Claude quota: 254 files, four sessions, eight snapshots, seven warm rounds | 22.59 ms median | 13.94 ms median | About 38% less quota-scan wall time |
| JSON parses per warm synthetic scan | 2,032 | 0 | Unchanged archives are not decoded again |
| First synthetic scan parses | 2,032 | 254 | One decode per file rather than per session/read |
| Live read-only scan: four agents, seven warm rounds | 85.74 ms median | 81.11 ms median | About 5% less scan wall time in this sample |
| Live title/full versus brief discovery: eight tabs, four alternating pairs | 282.6 ms median / 33 launches | 240.1 ms median / 25 launches | About 15% faster, 24% fewer qdbus launches |

The live scan measures quota warm-up plus observations, not action lifecycle,
discovery or dashboard rendering. Repeated paired live samples varied; an
earlier pair measured 89.27 → 73.29 ms, so this is not a stable 18% speedup claim.
Synthetic parse counters wrap the decoding function directly, avoiding mock-call
bookkeeping in the timed loop. Cold live reads were 629–1,323 ms: the first
Codex daemon RPC remains variable and dominates cold-start latency. This work
does not claim to fix provider latency or guarantee a percentage reduction in
whole-machine CPU. Rendering measured about 1.2–1.3 ms and was not rewritten.
Follow-up tracing in both version orders confirmed exactly one cold quota RPC
per version, followed by cache hits. Cold variation tracked the external proxy
wait rather than duplicated RPCs; the Codex quota transport was not changed.

Before the changes, a 45.81-second service-plus-dashboard sample used 21.71% of
one core including completed child processes (8.05% service, 13.66% dashboard),
with approximately 38–39 MB RSS each. This is a baseline, **not** an after result.
Deterministic standby tests now verify zero discovery, terminal, quota, history,
health and metric sampling over twelve parked ticks; only lock checks run once
per second. A deployed before/after CPU comparison still requires matching
session counts, operator interval and workload.

### Reproduce safely

```bash
PYTHONPATH=src python3 scripts/benchmark-performance.py --rounds 7 --archived 250
PYTHONPATH=src python3 scripts/benchmark-performance.py --rounds 7 --live-scans
```

`scripts/benchmark-performance.py` creates invented quota files in an owner-only
temporary directory and removes them on exit. Inputs are `--rounds` (seven by
default) and `--archived` (250). It emits one JSON object with the loaded version,
workload size, timing samples and parse counts. Use the same interpreter and
arguments against each version; it does not force imports from this checkout,
so an installed package's interpreter can measure the baseline without editing
that installation.

Optional `--live-scans` enumerates current agents and calls read-only observation
methods with a supervisor fixed to observe mode and isolated temporary state.
It never calls `tick`, actions, approval or `sendText`; screens and private quota
data remain in memory and are not emitted. Existing Codex quota reads may use
the bounded read-only daemon RPC. This can appear in Codex's own diagnostics.
Only aggregate session counts and timings are returned. A regression test
forbids lifecycle advancement and terminal sends in this path.

The quota cache holds at most 512 normalized records, not raw payloads. Files
beyond that bound are still read freshly: 514 files require 16 warm parses per
eight-snapshot scan, rather than thrashing all 512 cached entries. Every snapshot
continues checking file versions, directory changes and current process identity;
no timestamp or stale data is promoted to available quota.

## Earlier measurements

For contributors investigating workload, not a current-release speed promise.
The dated samples below are historical measurements; compare like-for-like
sessions before drawing a new conclusion. The detached Codex quota source
additionally uses a bounded read-only proxy and timestamp-preserving cache;
these older samples do not measure that transport. Counters and message
formatting use local metadata only.

This document records measured idle workload on the primary development
machine. It is evidence for the default architecture, not a universal benchmark:
terminal count, provider latency, kernel caches, and Konsole versions affect the
result.

## Test environment

Measured on 2026-09-09 with:

- Manjaro Linux 7.1.13, KDE Plasma on Wayland, and KDE Konsole;
- Python 3.14.7;
- seven to eight visible Konsole sessions, including five selected Codex or
  Claude sessions;
- the default 2-second selected-session scan interval;
- a 1-second provider-health interval, which was the default when this
  measurement was taken; the shipped default is now 5 minutes
  (`SERVICE_STATUS_INTERVAL`), so real status traffic is far lower;
- no configured HTTP or HTTPS proxy, so the persistent direct transport was
  active;
- observe mode, `--all`, `--no-fzf`, and `--no-color`;
- output redirected to `/dev/null` so terminal rendering did not dominate the
  process measurement.

Observe mode was used throughout and no terminal input was sent.

## Method

CPU, memory, page faults, and context switches were captured with GNU `time`:

```bash
/usr/bin/time -v timeout --signal=TERM --kill-after=5s 30s \
  env PYTHONPATH=src python3 -m agent_while_true.cli run \
  --observe --all --no-fzf --no-color >/dev/null
```

External process calls were counted separately with `strace` over ten seconds:

```bash
strace -f -qq -c -e trace=process \
  timeout --signal=TERM --kill-after=5s 10s \
  env PYTHONPATH=src python3 -m agent_while_true.cli run \
  --observe --all --no-fzf --no-color >/dev/null
```

The before measurement used one new HTTPS connection per provider check and
full Konsole rediscovery on every dashboard scan. The after measurement reused
one HTTPS connection per provider, rediscovered all Konsole sessions every 30
seconds, and continued scanning selected sessions every two seconds. Manual `r`
still causes immediate rediscovery, and every proposed action still performs
fresh identity, process, prompt, quota, and policy checks.

## Results

| Metric | Before | After | Change |
| --- | ---: | ---: | ---: |
| Elapsed sample | 31.53 s | 30.78 s | comparable |
| User CPU | 3.06 s | 0.49 s | -84.0% |
| System CPU | 2.02 s | 0.25 s | -87.6% |
| Total CPU time | 5.08 s | 0.74 s | -85.4% |
| Reported share of one CPU core | 16% | 2% | -87.5% |
| Maximum resident set | 36,220 KiB | 35,288 KiB | -2.6% |
| Voluntary context switches | 33,913 | 2,607 | -92.3% |
| Involuntary context switches | 2,949 | 453 | -84.6% |
| Successful process executions per 10 s | 180 | 40 | -77.8% |

The after result averages about 25 milliseconds of CPU time per wall-clock
second and approximately 34.5 MiB peak resident memory. The remaining external
process work was primarily the conservative `qdbus` inspection of selected
Konsole sessions; the session-bus transport above has since removed it.

## Provider-health traffic

A separate ten-check live sample reused the same two persistent HTTPS
connections as the implementation:

| Provider | Checks | HTTP results | Compressed response bodies |
| --- | ---: | --- | ---: |
| OpenAI | 10 | ten `200` responses | 11,480 bytes |
| Anthropic | 10 | two `200`, eight `304` responses | 1,264 bytes |
| Total | 20 | two checks per second | 12,744 bytes |

That sample was taken at the former 1-second interval, so it is about 1.27 KB
of compressed response bodies per second across both providers. The twenty
checks average 637 bytes each; at the current `SERVICE_STATUS_INTERVAL=5m`
default the same twenty checks span fifty minutes rather than ten seconds, or
roughly 1.3 KB per five-minute round for the two providers together. HTTP
headers and the initial DNS/TCP/TLS setup are not included in that body
count. On the measured direct path, connections stay open between
checks, response bodies are bounded to 128 KiB compressed and decompressed, and
transport failure closes the connection so the next check reconnects cleanly.
When an HTTP(S) proxy is configured, Agent While True preserves the
standard-library proxy-aware transport instead; its CPU and traffic
characteristics were not measured here. Unknown or failed responses remain
`UNKNOWN`; connection reuse does not reuse authorization decisions.

## Evaluation

The original behavior was too expensive for an idle supervisor. Repeating full
Konsole discovery and TLS setup on every short interval created avoidable CPU,
process, and scheduler load.

The revised behavior meets the intended balance on this machine:

- official provider outage state is fetched every five minutes by default
  and re-rendered from cache at the display interval;
- selected terminal sessions are inspected every half second by default
  (reading eleven Konsole screens took about 0.11 s on 2026-12-08);
- new or removed Konsole sessions settle within 30 seconds, or immediately when
  the user presses `r`;
- CPU demand is low single-digit usage of one core rather than sustained
  double-digit usage;
- memory remains stable and modest for a Python TUI;
- identity, prompt and policy revalidation remains immediate; quota snapshots
  retain their actual observation time and the normal freshness gate.

Workload scales mainly with the number of selected sessions because the Konsole
adapter intentionally uses scoped D-Bus calls for each live identity and screen.
Users supervising unusually many sessions can increase the selected-session
interval with `+` or `--scan-interval`; the provider-health cadence
(`SERVICE_STATUS_INTERVAL`, five minutes by default) is independent of that
setting.

Re-run this profile after changes to terminal discovery, quota polling, status
transport, dashboard cadence, or process inspection. Compare like-for-like
session counts and record both CPU time and subprocess activity; elapsed time or
network body size alone can hide a regression.

## Deterministic application profile

The repository also includes a synthetic `cProfile` workload. It exercises all
fake-terminal safety simulations, narrow and wide dashboard rendering, Claude
quota parsing, a 50,000-line Codex rollout tail, bounded reads from a
10,000-entry event log, and its retained operational summary:

```bash
python3 scripts/profile_app.py --iterations 5 --profile artifacts/profile.prof
python3 -m pstats artifacts/profile.prof
```

The tool creates the profile's parent directory. It uses temporary synthetic
data exclusively and reports timings and function names, never terminal text,
environment values, or credentials. Running it as root does not enable live
inspection or input.

On 2026-09-10 with Python 3.14.7, the measured rendering bottleneck was
reproduced with `--iterations 1 --render-frames 300 --render-width 100`.
Before optimization, the 300 frames took 12.890 seconds and 52,845,302 calls:
`_wrap` accounted for 8.773 seconds cumulative, `_cell_width` for 6.438 seconds,
and the Unicode database functions were each called over ten million times.
After adding ASCII fast paths, the same 300 frames took 0.626 seconds and
1,746,002 calls, about 20.6 times faster. Unicode text retains the width-aware
path. Regression tests use semantic operation counts rather than fragile timing
thresholds: ASCII layout must make zero Unicode database lookups, while wide
and combining characters must retain their original layout.

A separate read-only live observe sample after the change used the existing
GNU `time` command above for 30 seconds and measured 0.64 seconds user CPU,
0.40 seconds system CPU, 31.08 seconds elapsed, and 36,096 KiB maximum RSS.
That is about 3.35% of one CPU including startup, shutdown, and subprocesses.
No terminal input was sent. Session counts differed from the earlier sample,
so this result is current evidence rather than a like-for-like comparison.

Presentation keys now redraw cached observations until the next scheduled scan.
A deterministic 20-key scroll burst previously caused 21 terminal/quota scans;
it now causes one. Explicit rescan, resume, interval and mode changes still
request fresh work, and every input action retains immediate safety revalidation.
