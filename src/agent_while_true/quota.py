# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Provider quota state, kept strictly separate from terminal state.

The vision insists on two sources of truth that must not be conflated: provider
state answers "is usage available, and when does the limit reset", while
terminal state answers "is *this* session waiting, and what input does the
prompt expect". This module is the first of those.

The decisive rule is DANGER 19: if a quota source is missing, stale or broken,
the answer is :data:`Availability.UNKNOWN`. Unknown never means available.

Two passive sources are implemented, both verified against real files:

Codex
    The native Codex process keeps its session rollout ``.jsonl`` open, so the
    exact file for a given PID can be found through ``/proc/<pid>/fd``. Each
    ``token_count`` event in it carries a ``rate_limits`` object with
    ``primary`` (the five-hour window), ``secondary`` (the weekly window) and
    ``credits``. That is machine-readable provider state, which beats parsing
    the rendered TUI.

Claude Code
    Claude Code hands its status-line command a JSON document that includes
    ``five_hour`` and ``seven_day`` usage and reset timestamps. The status-line
    proxy shipped in ``scripts/`` captures that into a small file, which this
    module reads.
"""

import enum
import json
import math
import os
import time
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from itertools import islice
from pathlib import Path
from typing import cast

from agent_while_true.config import default_state_dir
from agent_while_true.identity import codex_account_key
from agent_while_true.proc import PROC, ProcessGoneError, read_start_time

#: A window at or above this percentage is treated as exhausted.
EXHAUSTED_PERCENT = 100.0

#: Quota data older than this is not trusted. It is generous compared to the
#: 60-second poll interval so that a briefly idle session is not treated as
#: unknown, and short compared to a five-hour window.
DEFAULT_MAX_AGE_SECONDS = 15 * 60.0

#: How much of a rollout file's tail to scan for the newest rate-limit event.
_ROLLOUT_TAIL_BYTES = 256 * 1024
_PROCESS_ENVIRONMENT_BYTES = 64 * 1024
_PROCESS_THREAD_LIMIT = 256
_PROCESS_TREE_LIMIT = 64
_PROCESS_CHILD_LIST_BYTES = 4096
_MAX_CLOCK_SKEW_SECONDS = 5 * 60.0

_MINUTES_PER_WEEK = 10080


class Availability(enum.StrEnum):
    """Whether the provider says ordinary usage is allowed."""

    AVAILABLE = "AVAILABLE"
    EXHAUSTED = "EXHAUSTED"
    #: No usable data. Never treated as permission to act.
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class QuotaWindow:
    """One limit window reported by a provider."""

    scope: str
    used_percent: float
    resets_at: datetime | None

    @property
    def exhausted(self) -> bool:
        return self.used_percent >= EXHAUSTED_PERCENT


@dataclass(frozen=True, slots=True)
class QuotaSnapshot:
    """What a source knows about a provider's quota at one instant."""

    provider: str
    availability: Availability
    source: str
    observed_at: datetime | None = None
    windows: tuple[QuotaWindow, ...] = ()
    note: str = ""

    @property
    def exhausted_scopes(self) -> frozenset[str]:
        return frozenset(window.scope for window in self.windows if window.exhausted)

    @property
    def next_reset(self) -> datetime | None:
        """When the *last* currently exhausted window clears.

        Taking the maximum is what stops a five-hour reset from unblocking a
        session whose weekly limit is still spent (vision section 25).
        """
        resets = [
            window.resets_at for window in self.windows if window.exhausted and window.resets_at
        ]
        return max(resets) if resets else None

    def is_stale(self, now: datetime, max_age: float = DEFAULT_MAX_AGE_SECONDS) -> bool:
        if self.observed_at is None:
            return True
        age = (now - self.observed_at).total_seconds()
        return age > max_age or age < -_MAX_CLOCK_SKEW_SECONDS


def unknown(provider: str, source: str, note: str) -> QuotaSnapshot:
    """Build the fail-closed snapshot. Used wherever a source cannot answer."""
    return QuotaSnapshot(
        provider=provider, availability=Availability.UNKNOWN, source=source, note=note
    )


def _availability(windows: Iterable[QuotaWindow], *, unreadable: bool = False) -> Availability:
    """Judge the reported windows; ``unreadable`` says one more could not be read."""
    materialised = list(windows)
    if any(window.exhausted for window in materialised):
        return Availability.EXHAUSTED
    # The window that could not be read may be the spent one.
    if unreadable or not materialised:
        return Availability.UNKNOWN
    return Availability.AVAILABLE


def _plausible(observed_at: datetime | None, now: datetime) -> bool:
    """Whether an observation time could be real; a clock may have run ahead."""
    return observed_at is None or observed_at <= now + timedelta(seconds=_MAX_CLOCK_SKEW_SECONDS)


def _timestamp(value: object) -> datetime | None:
    """Accept a unix timestamp or an ISO-8601 string; reject anything else."""
    if isinstance(value, int | float) and value > 0:
        return datetime.fromtimestamp(float(value), tz=UTC)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return None


def _percent(value: object) -> float | None:
    if value is None:
        return None
    if type(value) not in {int, float}:
        raise ValueError("invalid quota percentage")
    percent = float(cast(int | float, value))
    if not math.isfinite(percent) or percent < 0:
        raise ValueError("invalid quota percentage")
    return percent


class QuotaSource:
    """A provider quota source.

    Sources are failure-isolated by contract: :meth:`snapshot` must never raise,
    because a broken Codex source must not stop Claude monitoring (vision
    section 29).
    """

    provider: str = "abstract"
    name: str = "abstract"

    def snapshot(self, *, pid: int | None = None) -> QuotaSnapshot:
        raise NotImplementedError


# -- Codex ----------------------------------------------------------------


def _process_codex_home(pid: int) -> Path | None:
    """Read only CODEX_HOME from a bounded process environment snapshot."""
    try:
        with (PROC / str(pid) / "environ").open("rb") as handle:
            raw = handle.read(_PROCESS_ENVIRONMENT_BYTES + 1)
    except OSError:
        return None
    if len(raw) > _PROCESS_ENVIRONMENT_BYTES:
        return None
    prefix = b"CODEX_HOME="
    for entry in raw.split(b"\0"):
        if entry.startswith(prefix):
            value = entry[len(prefix) :].decode(errors="replace")
            return Path(value).expanduser() if value else None
    return None


def _resolved_home(home: Path) -> Path:
    """Resolve symlinks as the kernel does for descriptor targets.

    A relative home belongs to the provider's working directory, not to this
    process, so it is left alone and matches no rollout.
    """
    return Path(os.path.realpath(home)) if home.is_absolute() else home


def _codex_home_from_rollout(rollout: Path) -> Path | None:
    for parent in rollout.parents:
        if parent.name == "sessions":
            return parent.parent
    return None


def _process_children(pid: int) -> tuple[int, ...]:
    """Read bounded child lists from the main thread and worker threads.

    Linux assigns a child to the thread that spawned it. Codex's runtime
    workers can therefore own the rollout-writing child even though the
    process leader's children file is empty.
    """
    task_root = PROC / str(pid) / "task"
    main = task_root / str(pid)
    try:
        workers = sorted(
            islice(
                (task for task in task_root.iterdir() if task != main and task.name.isdecimal()),
                _PROCESS_THREAD_LIMIT - 1,
            ),
            key=lambda task: int(task.name),
        )
    except OSError:
        workers = []
    children: list[int] = []
    seen: set[int] = set()
    for task in (main, *workers):
        try:
            with (task / "children").open("rb") as handle:
                raw = handle.read(_PROCESS_CHILD_LIST_BYTES + 1)
            if len(raw) > _PROCESS_CHILD_LIST_BYTES:
                continue
            candidates = [int(value) for value in raw.split()]
        except OSError, ValueError:
            continue
        for child in candidates:
            if child > 0 and child not in seen:
                children.append(child)
                seen.add(child)
                if len(children) >= _PROCESS_TREE_LIMIT:
                    return tuple(children)
    return tuple(children)


def _find_codex_rollouts(pid: int) -> tuple[Path, ...]:
    """Return every profile-matching rollout open in the process tree."""
    found: list[Path] = []
    found_set: set[Path] = set()
    selected_home = _resolved_home(_process_codex_home(pid) or Path.home() / ".codex")
    pending = [pid]
    queued = {pid}
    seen: set[int] = set()
    while pending and len(seen) < _PROCESS_TREE_LIMIT:
        # ``queued`` admits each PID once, so every popped PID is new.
        current = pending.pop(0)
        seen.add(current)
        process_home = _process_codex_home(current)
        profile_matches = process_home is None or _resolved_home(process_home) == selected_home
        fd_dir = PROC / str(current) / "fd"
        try:
            entries = list(fd_dir.iterdir())
        except OSError:
            entries = []
        for entry in entries:
            try:
                target = Path(entry.readlink())
            except OSError:
                continue
            text = str(target)
            if not ("/sessions/" in text and text.endswith(".jsonl") and "rollout-" in text):
                continue
            rollout_home = _codex_home_from_rollout(target)
            if (
                not profile_matches
                or rollout_home is None
                or _resolved_home(rollout_home) != selected_home
            ):
                continue
            if target not in found_set:
                found.append(target)
                found_set.add(target)
        for child in _process_children(current):
            if len(queued) >= _PROCESS_TREE_LIMIT:
                break
            if child not in queued:
                pending.append(child)
                queued.add(child)
    return tuple(found)


def find_codex_rollout(pid: int) -> Path | None:
    """Return the freshest usable rollout opened in a Codex process tree.

    Konsole normally reports Codex's Node launcher as the foreground PID. The
    native child, not that launcher, owns the rollout descriptor, so checking
    only the foreground process makes every real Codex quota look unavailable.
    A process may keep several rollouts open; a valid windowed event timestamp
    wins over descriptor order and file mtime.
    """
    candidates = _find_codex_rollouts(pid)
    evidence: list[tuple[datetime, Path]] = []
    now = datetime.now(UTC)
    for path in candidates:
        for _, observed_at in _last_rate_limits(path):
            if observed_at is not None and _plausible(observed_at, now):
                evidence.append((observed_at, path))
    if evidence:
        return max(evidence, key=lambda item: (item[0], str(item[1])))[1]

    by_mtime: list[tuple[int, Path]] = []
    for path in candidates:
        try:
            by_mtime.append((path.stat().st_mtime_ns, path))
        except OSError:
            continue
    return max(by_mtime, default=(0, None), key=lambda item: (item[0], str(item[1])))[1]


_JsonObject = dict[str, object]
#: The last windowed event of each limit in a rollout tail, latest line first.
_RateLimits = tuple[tuple[_JsonObject, datetime | None], ...]

#: Parsed tails keyed by file identity and version. A tick used to parse every
#: rollout tail at least four times; an unchanged file is now parsed once.
_TAIL_CACHE: dict[tuple[str, int, int, int, int], _RateLimits] = {}
_TAIL_CACHE_LIMIT = 64


def _last_rate_limits(path: Path) -> _RateLimits:
    """Return the last ``rate_limits`` object of each limit in a rollout file."""
    try:
        with path.open("rb") as handle:
            status = os.fstat(handle.fileno())
            key = (
                str(path),
                status.st_ino,
                status.st_size,
                status.st_mtime_ns,
                status.st_ctime_ns,
            )
            if key in _TAIL_CACHE:
                return _TAIL_CACHE[key]
            handle.seek(max(0, status.st_size - _ROLLOUT_TAIL_BYTES))
            tail = handle.read(_ROLLOUT_TAIL_BYTES)
    except OSError:
        return ()
    found = _parse_rate_limits(tail)
    if len(_TAIL_CACHE) >= _TAIL_CACHE_LIMIT:
        _TAIL_CACHE.clear()
    _TAIL_CACHE[key] = found
    return found


def _parse_rate_limits(tail: bytes) -> _RateLimits:
    """Return the last usable ``rate_limits`` object of each limit in a tail.

    The file is append-only, so within one limit the later line is the newer
    state even when the clock was corrected in between. An event without a
    timestamp only stands in for a limit that has no dated one.
    """
    dated: dict[str, tuple[_JsonObject, datetime | None]] = {}
    undated: dict[str, tuple[_JsonObject, datetime | None]] = {}
    # A partial first line is expected after seeking; it simply fails to parse.
    for raw in reversed(tail.split(b"\n")):
        if b"rate_limits" not in raw:
            continue
        try:
            event = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError, UnicodeDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        payload = event.get("payload")
        if not isinstance(payload, dict):
            continue
        limits = payload.get("rate_limits")
        # Startup and reconnect events can carry an empty or partial object
        # after a perfectly usable event. Keep scanning backward rather than
        # allowing that transient shape to erase known provider state.
        if isinstance(limits, dict) and _codex_windows(limits):
            observed_at = _timestamp(event.get("timestamp"))
            known = undated if observed_at is None else dated
            known.setdefault(_limit_id(limits), (limits, observed_at))
    return tuple((undated | dated).values())


def _limit_id(limits: _JsonObject) -> str:
    """The provider's name for a limit, or an empty string when it gave none."""
    identifier = limits.get("limit_id")
    return identifier if isinstance(identifier, str) else ""


def _codex_unreadable(limits: _JsonObject) -> bool:
    """Whether a window is present without a percentage; null means not reported."""
    entries = [limits.get(key) for key in ("primary", "secondary")]
    return any(
        entry is not None and (not isinstance(entry, dict) or entry.get("used_percent") is None)
        for entry in entries
    )


def _codex_windows(limits: _JsonObject) -> list[QuotaWindow]:
    windows: list[QuotaWindow] = []
    for key, default_scope in (("primary", "session"), ("secondary", "weekly")):
        entry = limits.get(key)
        if not isinstance(entry, dict):
            continue
        used = _percent(entry.get("used_percent"))
        if used is None:
            continue
        minutes = entry.get("window_minutes")
        scope = default_scope
        if isinstance(minutes, int | float):
            scope = "weekly" if minutes >= _MINUTES_PER_WEEK else "session"
        windows.append(
            QuotaWindow(
                scope=scope,
                used_percent=used,
                resets_at=_timestamp(entry.get("resets_at")),
            )
        )
    return windows


def _codex_auth_file(rollout: Path) -> Path | None:
    """Find the auth file belonging to the exact home that owns a rollout."""
    home = _codex_home_from_rollout(rollout)
    return home / "auth.json" if home is not None else None


def _login_predates(auth_file: Path, start_time: int) -> bool:
    """Whether the login file was last changed before a process started.

    ``start_time`` is the kernel's counter, in ticks since boot. The change time
    counts as well as the modification time, which a restored file keeps, and
    so does the link itself where the file is one.
    """
    age = time.clock_gettime(time.CLOCK_BOOTTIME) - start_time / os.sysconf("SC_CLK_TCK")
    try:
        changed = max(
            moment
            for status in (auth_file.stat(), auth_file.lstat())
            for moment in (status.st_mtime, status.st_ctime)
        )
    except OSError:
        return False
    return changed <= time.time() - age


def _newer_snapshot(first: QuotaSnapshot, second: QuotaSnapshot) -> QuotaSnapshot:
    """Choose the newest provider observation; missing time never wins."""
    first_at = first.observed_at
    second_at = second.observed_at
    if first_at is None:
        return second
    if second_at is None:
        return first
    return first if first_at >= second_at else second


def _without_expired(snapshot: QuotaSnapshot, now: datetime) -> QuotaSnapshot:
    """What another limit's last report still says once its reset has passed.

    A spent limit counts until its own reset. After that it is unknown, not
    available: only a newer report of the same limit confirms the renewal.
    Without a full window the report does not say which one was reached, so all
    of them have to pass; a missing reset never passes.
    """
    if snapshot.availability is not Availability.EXHAUSTED:
        return snapshot
    spent = [window for window in snapshot.windows if window.exhausted] or snapshot.windows
    if any(window.resets_at is None or window.resets_at > now for window in spent):
        return snapshot
    return replace(
        snapshot,
        availability=Availability.UNKNOWN,
        windows=tuple(window for window in snapshot.windows if window not in spent),
        note="reset-not-confirmed",
    )


def _with_other_limits(
    newest: QuotaSnapshot, others: Iterable[QuotaSnapshot], now: datetime
) -> QuotaSnapshot:
    """Overlay the limits that still block onto the newest report.

    The blocking windows come first, so the display shows what is spent.
    """
    current = [_without_expired(other, now) for other in others]
    blocking = [other for other in current if other.availability is not Availability.AVAILABLE]
    if not blocking:
        return newest
    found = {newest.availability, *(other.availability for other in blocking)}
    return replace(
        newest,
        availability=(
            Availability.EXHAUSTED if Availability.EXHAUSTED in found else Availability.UNKNOWN
        ),
        windows=(*(window for other in blocking for window in other.windows), *newest.windows),
        note=newest.note or next((other.note for other in blocking if other.note), ""),
    )


@dataclass(slots=True)
class CodexRolloutSource(QuotaSource):
    """Read Codex's own rate-limit reporting out of its session rollout."""

    provider: str = "codex"
    name: str = "codex-rollout"
    fallback: QuotaSource | None = None
    _account_snapshots: dict[tuple[str, str], QuotaSnapshot] = field(
        default_factory=dict, init=False, repr=False
    )
    #: Per PID: its start time and the account first seen for that process, or
    #: None if the login changed after the process started. An entry is replaced
    #: when the PID is reused.
    _accounts: dict[int, tuple[int, str | None]] = field(
        default_factory=dict, init=False, repr=False
    )

    def _producing_account(self, pid: int, rollout: Path) -> str | None:
        """The account whose quota this process reports, or None when unsure.

        ``auth.json`` names the current login, not the one behind an event
        already written. After a switch the two cannot be told apart, so the
        process stops sharing for good, even if the first login returns. A file
        changed between the start of the process and the first look may be such
        a switch or only a token refresh; the process does not share either way.
        """
        auth_file = _codex_auth_file(rollout)
        account = codex_account_key(auth_file=auth_file) if auth_file is not None else None
        if auth_file is None or account is None:
            return None
        try:
            start_time = read_start_time(pid)
        except ProcessGoneError:
            return None
        pinned = self._accounts.get(pid)
        if pinned is None or pinned[0] != start_time:
            pinned = (start_time, account if _login_predates(auth_file, start_time) else None)
        elif pinned[1] != account:
            pinned = (start_time, None)
        self._accounts[pid] = pinned
        return pinned[1]

    def _limit_snapshot(self, limits: _JsonObject, observed_at: datetime | None) -> QuotaSnapshot:
        # _parse_rate_limits only returns limits that yield windows.
        windows = _codex_windows(limits)
        reached = limits.get("rate_limit_reached_type")
        availability = _availability(windows, unreadable=_codex_unreadable(limits))
        return QuotaSnapshot(
            provider=self.provider,
            availability=Availability.EXHAUSTED if reached else availability,
            source=self.name,
            observed_at=observed_at,
            windows=tuple(windows),
            note=str(reached) if reached else "",
        )

    def _shared(
        self, account: str, limit_id: str, own: QuotaSnapshot, now: datetime
    ) -> QuotaSnapshot:
        """Exchange one limit's observation with the account's other sessions."""
        # A future-dated event would win here until real time caught up.
        if not _plausible(own.observed_at, now):
            return own
        known = self._account_snapshots.get((account, limit_id), own)
        freshest = _newer_snapshot(own, known) if _plausible(known.observed_at, now) else own
        self._account_snapshots[(account, limit_id)] = freshest
        return freshest

    def snapshot(self, *, pid: int | None = None) -> QuotaSnapshot:
        if pid is None:
            return unknown(self.provider, self.name, "no-pid")
        try:
            path = find_codex_rollout(pid)
            if path is None:
                if self.fallback is not None:
                    return self.fallback.snapshot(pid=pid)
                return unknown(self.provider, self.name, "no-rollout-file")
            # The newest file need not name every limit: a spent one may have been
            # reported in another rollout this process holds open. The chosen
            # file comes first, so it wins a tie.
            rollouts = dict.fromkeys((path, *_find_codex_rollouts(pid)))
            found = [report for rollout in rollouts for report in _last_rate_limits(rollout)]
            if not found:
                return unknown(self.provider, self.name, "no-rate-limit-event")
            now = datetime.now(UTC)
            oldest = datetime.min.replace(tzinfo=UTC)
            newest_first = sorted(
                found,
                key=lambda item: (_plausible(item[1], now), item[1] or oldest),
                reverse=True,
            )
            newest_by_limit: dict[str, tuple[_JsonObject, datetime | None]] = {}
            for report in newest_first:
                newest_by_limit.setdefault(_limit_id(report[0]), report)
            account = self._producing_account(pid, path)
            snapshots = []
            for limit_id, (limits, observed_at) in newest_by_limit.items():
                snapshot = self._limit_snapshot(limits, observed_at)
                if account is not None and limit_id:
                    snapshot = self._shared(account, limit_id, snapshot, now)
                snapshots.append(snapshot)
            return _with_other_limits(snapshots[0], snapshots[1:], now)
        except Exception as exc:  # a source must never break the supervision loop
            return unknown(self.provider, self.name, f"error:{type(exc).__name__}")


# -- Claude Code ----------------------------------------------------------

#: Keys the status-line proxy writes, mapped to the scope names used here.
_CLAUDE_SCOPES = {
    "five_hour": "session",
    "seven_day": "weekly",
    "seven_day_opus": "opus",
    "seven_day_sonnet": "sonnet",
}
_CLAUDE_CACHE_LIMIT = 512
_CLAUDE_FILE_BYTES = 64 * 1024
#: A bridge file untouched this long whose bound process is gone can never
#: match a live process again (PID plus start time); it is removed so every
#: scan does not stat it. Profiling 2026-11-11: 338 of 344 files were such
#: leftovers and cost two stat calls each per Claude snapshot.
_CLAUDE_STALE_SECONDS = 24 * 3600
_CLAUDE_PRUNE_INTERVAL_SECONDS = 3600.0
type _FileVersion = tuple[int, int, int, int, int]


def _file_version(path: Path) -> _FileVersion:
    status = path.stat()
    return (status.st_dev, status.st_ino, status.st_size, status.st_mtime_ns, status.st_ctime_ns)


@dataclass(frozen=True, slots=True)
class _ClaudeQuotaDocument:
    """Only normalized quota and process metadata; never retain the raw payload."""

    pid: int | None
    start_time: int | None
    snapshot: QuotaSnapshot
    invalid_timestamp: bool = False


def _claude_document(document: object, provider: str, source: str) -> _ClaudeQuotaDocument | None:
    if not isinstance(document, dict) or document.get("source") != "claude":
        return None
    process = document.get("process")
    process = process if isinstance(process, dict) else {}
    pid = process.get("pid")
    start = process.get("start_time")
    try:
        observed_at = _timestamp(document.get("updated_at"))
    except Exception as exc:
        return _ClaudeQuotaDocument(
            pid if type(pid) is int else None,
            start if type(start) is int else None,
            unknown(provider, source, f"error:{type(exc).__name__}"),
            invalid_timestamp=True,
        )
    try:
        windows = []
        unreadable = False
        for key, scope in _CLAUDE_SCOPES.items():
            entry = document.get(key)
            if entry is None:
                continue
            used = None
            if isinstance(entry, dict):
                used = _percent(entry.get("used_percentage"))
                if used is None:
                    used = _percent(entry.get("utilization"))
            if used is None:
                unreadable = True
            else:
                windows.append(QuotaWindow(scope, used, _timestamp(entry.get("resets_at"))))
        note = "unreadable-window" if unreadable else ""
        snapshot = QuotaSnapshot(
            provider,
            _availability(windows, unreadable=unreadable),
            source,
            observed_at=observed_at,
            windows=tuple(windows),
            note=note if windows else "no-usable-windows",
        )
    except Exception as exc:
        snapshot = QuotaSnapshot(
            provider,
            Availability.UNKNOWN,
            source,
            observed_at=observed_at,
            note=f"error:{type(exc).__name__}",
        )
    return _ClaudeQuotaDocument(
        pid if type(pid) is int else None,
        start if type(start) is int else None,
        snapshot,
    )


@dataclass(slots=True)
class ClaudeStatuslineSource(QuotaSource):
    """Read process-bound bridge files with a bounded, stat-version parsed index.

    Every call still enumerates and validates current files and process identity.
    Only decoding is cached: observation timestamps and quota decisions are not
    refreshed, and changed files/directories during a scan produce UNKNOWN.
    """

    path: Path
    provider: str = "claude"
    name: str = "claude-statusline"
    _parsed: dict[Path, tuple[_FileVersion, _ClaudeQuotaDocument | None]] = field(
        default_factory=dict, init=False, repr=False
    )
    _pruned_at: float | None = field(default=None, init=False, repr=False)

    def prune_stale(self, *, now: float | None = None) -> int:
        """Remove bridge files of exited processes untouched for a day.

        Only a valid Claude document naming a PID and start time qualifies, and
        only when that process is gone or its start time differs: such a file
        can never be selected again. Unparsable, unbound, recent or live files
        are kept. Returns how many files were removed; errors remove nothing.
        """
        current = time.time() if now is None else now
        removed = 0
        try:
            candidates = [
                path
                for path in self.path.parent.iterdir()
                if path.name.startswith("claude-") and path.name.endswith(".json")
            ]
        except OSError:
            return 0
        for path in candidates:
            try:
                version = _file_version(path)
                if current - version[3] / 1e9 < _CLAUDE_STALE_SECONDS:
                    continue
                document = self._read_document(path, version)
                if document is None or document.pid is None or document.start_time is None:
                    continue
                try:
                    alive = read_start_time(document.pid) == document.start_time
                except ProcessGoneError:
                    alive = False
                if alive or _file_version(path) != version:
                    continue
                path.unlink(missing_ok=True)
            except OSError, ValueError:
                continue
            self._parsed.pop(path, None)
            removed += 1
        return removed

    def _maybe_prune(self) -> None:
        moment = time.monotonic()
        if self._pruned_at is not None and moment - self._pruned_at < (
            _CLAUDE_PRUNE_INTERVAL_SECONDS
        ):
            return
        self._pruned_at = moment
        self.prune_stale()

    def _read_document(self, path: Path, version: _FileVersion) -> _ClaudeQuotaDocument | None:
        cached = self._parsed.get(path)
        if cached is not None and cached[0] == version:
            return cached[1]
        document = None
        if version[2] <= _CLAUDE_FILE_BYTES:
            try:
                with path.open("rb") as handle:
                    raw = handle.read(_CLAUDE_FILE_BYTES + 1)
                if len(raw) <= _CLAUDE_FILE_BYTES:
                    document = _claude_document(
                        json.loads(raw.decode("utf-8")), self.provider, self.name
                    )
            except json.JSONDecodeError:
                pass
        if _file_version(path) != version:
            raise ValueError("statusline-changed")
        # Keep admitted slots stable: sequential scans of more than the bound
        # must not evict the whole index and reparse every file on every call.
        # Excess files are still read and validated, just not retained. Removed
        # files release slots at the next snapshot's directory enumeration.
        if cached is not None or len(self._parsed) < _CLAUDE_CACHE_LIMIT:
            self._parsed[path] = (version, document)
        return document

    def snapshot(self, *, pid: int | None = None) -> QuotaSnapshot:
        try:
            # Housekeeping first, so this scan's directory version is taken
            # after any removal and stays a valid change detector.
            self._maybe_prune()
            try:
                directory_version = _file_version(self.path.parent)
                candidates = tuple(
                    path
                    for path in self.path.parent.iterdir()
                    if path.name.startswith("claude-") and path.name.endswith(".json")
                )
            except FileNotFoundError:
                self._parsed.clear()
                return unknown(self.provider, self.name, "no-statusline-file")
            if pid is None and self.path.is_file():
                candidates = (*candidates, self.path)
            candidate_set = set(candidates)
            self._parsed = {
                path: cached for path, cached in self._parsed.items() if path in candidate_set
            }
            if not candidates:
                return unknown(self.provider, self.name, "no-statusline-file")
            expected_start = read_start_time(pid) if pid is not None else None
            newest: QuotaSnapshot | None = None
            versions = []
            for candidate in candidates:
                try:
                    version = _file_version(candidate)
                    versions.append((candidate, version))
                    document = self._read_document(candidate, version)
                except OSError:
                    self._parsed.pop(candidate, None)
                    continue
                if document is None:
                    continue
                if pid is not None:
                    if document.pid != pid or document.start_time != expected_start:
                        continue
                if document.invalid_timestamp:
                    return document.snapshot
                snapshot = document.snapshot
                if newest is None or (snapshot.observed_at or datetime.min.replace(tzinfo=UTC)) > (
                    newest.observed_at or datetime.min.replace(tzinfo=UTC)
                ):
                    newest = snapshot
            if any(_file_version(path) != version for path, version in versions):
                return unknown(self.provider, self.name, "statusline-changed")
            if _file_version(self.path.parent) != directory_version:
                return unknown(self.provider, self.name, "statusline-directory-changed")
            if pid is not None and read_start_time(pid) != expected_start:
                return unknown(self.provider, self.name, "process-changed")
            if newest is None:
                note = (
                    "no-process-bound-statusline-file" if pid is not None else "no-statusline-file"
                )
                return unknown(self.provider, self.name, note)
            return newest
        except ProcessGoneError:
            return unknown(self.provider, self.name, "process-gone")
        except Exception as exc:  # a source must never break the supervision loop
            return unknown(self.provider, self.name, f"error:{type(exc).__name__}")


def default_sources() -> dict[str, QuotaSource]:
    """Build the standard source per provider.

    The status-line proxy runs inside Claude Code, knows nothing of the
    ``STATE_DIR`` setting and always writes below the XDG state directory, so
    that is where its files have to be read.
    """
    # Loaded here to keep the quota data model independent of the optional
    # local-daemon transport. Direct rollout readers remain usable on their own.
    from agent_while_true.codex_daemon_quota import CodexDaemonSource

    return {
        "codex": CodexRolloutSource(fallback=CodexDaemonSource()),
        "claude": ClaudeStatuslineSource(path=default_state_dir() / "quota" / "claude.json"),
    }
