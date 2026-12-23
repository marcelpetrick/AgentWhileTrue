# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Command-line interface.

Subcommands mirror the vision: ``run``, ``status``, ``doctor``, ``init``,
``logs``, ``config``, plus ``simulate`` for the scenario harness. Running with
no subcommand starts ``run``, because that is what the tool is for.

Two behaviours here are safety-relevant rather than cosmetic. Running under
``sudo`` aborts unless ``--allow-root`` is given: root is unnecessary for normal
operation, breaks access to the user's session bus, and makes every mistake
more expensive. And the single-instance lock is taken only by the modes that
can send input, so a read-only watcher can always be started alongside.
"""

import argparse
import collections
import contextlib
import itertools
import math
import os
import re
import shutil
import signal
import sys
import termios
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from types import FrameType
from typing import TextIO

from agent_while_true import doctor as doctor_module
from agent_while_true import whip
from agent_while_true.config import (
    Config,
    ConfigError,
    Mode,
    default_config_path,
    describe,
    load,
)
from agent_while_true.control import (
    OP_STATUS,
    OP_VIEW,
    OP_YIELD_INPUT,
    VIEW_SOCKET_FILENAME,
    ControlError,
    ControlServer,
    request_view,
    request_yield_input,
    view_available,
)
from agent_while_true.event_display import describe_event, explain_reason, read_activity_history
from agent_while_true.fsm import (
    ConfirmCallback,
    Observation,
    SupervisedSession,
    Supervisor,
    SystemInspector,
)
from agent_while_true.identity import session_account, session_profile
from agent_while_true.lock import LockHeldError, SingleInstanceLock
from agent_while_true.logging_setup import read_history, setup
from agent_while_true.metrics import ObservationMetrics
from agent_while_true.picker import Candidate, NumberedPicker, discover, pick_with_fzf
from agent_while_true.policy import Decision
from agent_while_true.preferences import load_preferences, save_preferences
from agent_while_true.quota import default_sources
from agent_while_true.service_health import HealthMonitor
from agent_while_true.state_store import StateStore
from agent_while_true.summary import render_summary
from agent_while_true.terminal.konsole import KonsoleAdapter
from agent_while_true.tui import (
    MAX_HISTORY_ENTRIES,
    DashboardState,
    TerminalKeys,
    discard_typed_input,
)
from agent_while_true.ui import (
    CLEAR_SCREEN,
    HIDE_CURSOR,
    SHOW_CURSOR,
    account_columns,
    clamp_scroll_offset,
    paint_whip_frame,
    render_line,
    render_quota,
    render_status,
    render_viewport,
    viewport_header_rows,
)
from agent_while_true.version import __version__

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INTERRUPTED = 130
REDISCOVERY_INTERVAL_SECONDS = 30.0
STANDBY_POLL_SECONDS = 1.0
#: A yielding instance releases the lock before it answers, so the successor
#: normally takes it on the first try. The retries only cover the scheduler.
HANDOVER_ACQUIRE_ATTEMPTS = 20
HANDOVER_RETRY_SECONDS = 0.05
#: How long a yielding instance keeps its hands off the lock afterwards. It has
#: to outlast the successor's retries, or the instance that just gave input
#: control away would take it straight back.
HANDOVER_GRACE_SECONDS = 2.0
#: Keys one attached-dashboard request may carry; more is not a person typing.
VIEW_MAX_KEYS = 16
#: Keys that stay with the attached dashboard: quitting closes the view only.
VIEW_LOCAL_KEYS = frozenset({"q", "\x03"})
#: How often an attached dashboard asks for a fresh frame at most.
VIEW_REFRESH_SECONDS = 1.0
#: How long after the last attached request the service stops health polling.
VIEW_IDLE_SECONDS = 60.0
#: How long an attached view keeps retrying a busy, restarting or silent
#: service before it closes. One slow reply is normal; a gone service is not.
VIEW_GIVE_UP_SECONDS = 30.0
#: How often a service that could not serve its view tries again. Each attempt
#: connects to whoever holds the socket and wakes that watcher.
VIEW_RETRY_SECONDS = 5.0
PREFERENCE_FIELDS_BY_KEY = {
    "t": frozenset({"theme"}),
    "e": frozenset({"show_events"}),
    "l": frozenset({"history_length"}),
    "d": frozenset({"details_visible"}),
    "h": frozenset({"help_visible"}),
    "?": frozenset({"help_visible"}),
}

ROOT_WARNING = """\
WARNING: Agent While True should run as your KDE desktop user, not as root.

Running as root can break access to the user's D-Bus session, change the
environment the agents were started with, and makes an incorrect keystroke more
expensive. Re-run without sudo, or pass --allow-root if you know why you want
this.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-while-true",
        description=(
            "Supervise Codex CLI and Claude Code sessions in KDE Konsole and resume "
            "them safely once a usage window resets."
        ),
    )
    parser.add_argument("--version", action="version", version=f"Agent While True {__version__}")
    parser.add_argument("--config", type=Path, default=None, help="path to the config file")
    parser.add_argument("--log-file", type=Path, default=None, help="override the log file")
    parser.add_argument(
        "--allow-root", action="store_true", help="permit running as root (diagnostics only)"
    )
    parser.add_argument("--verbose", action="store_true", help="also log to stderr")

    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser("run", help="watch selected sessions (default)")
    modes = run_parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--observe", action="store_true", help="never send input; report what would happen"
    )
    modes.add_argument("--ask", action="store_true", help="ask before resuming a session")
    modes.add_argument("--auto", action="store_true", help="resume automatically where permitted")
    run_parser.add_argument(
        "--reset-grace", default=None, help="extra wait after a reset, e.g. 90s"
    )
    run_parser.add_argument("--scan-interval", default=None, help="terminal scan interval")
    run_parser.add_argument(
        "--all", action="store_true", help="watch every detected agent without prompting"
    )
    run_parser.add_argument(
        "--once", action="store_true", help="run a single tick and exit (useful in scripts)"
    )
    run_parser.add_argument(
        "--no-fzf", action="store_true", help="never use fzf even when it is installed"
    )
    run_parser.add_argument("--no-color", action="store_true", help="disable dashboard colors")
    run_parser.add_argument(
        "--standalone",
        action="store_true",
        help="start a separate watcher even when the background service is running",
    )

    subparsers.add_parser("status", help="list Konsole sessions and how they classify")
    subparsers.add_parser("quota", help="show provider availability, errors and reset times")
    subparsers.add_parser("doctor", help="check whether this environment is supported")
    subparsers.add_parser("init", help="write a default config file")
    subparsers.add_parser("config", help="show the effective configuration")

    logs_parser = subparsers.add_parser("logs", help="show persisted action and state history")
    logs_parser.add_argument("-n", "--lines", type=int, default=40, help="how many lines to show")
    logs_parser.add_argument("--raw", action="store_true", help="show original structured records")
    summary_parser = subparsers.add_parser("summary", help="summarize retained operational events")
    summary_parser.add_argument(
        "--days", type=int, choices=(1, 7), default=1, help="rolling report window (default: 1 day)"
    )

    simulate_parser = subparsers.add_parser(
        "simulate", help="run a built-in safety scenario against a simulated terminal"
    )
    simulate_parser.add_argument(
        "scenario", nargs="?", help="scenario name; omit to list the available ones"
    )
    simulate_parser.add_argument(
        "--all", dest="run_all", action="store_true", help="run every scenario"
    )
    return parser


def _overrides(args: argparse.Namespace) -> dict[str, str]:
    overrides: dict[str, str] = {}
    if getattr(args, "observe", False):
        overrides["MODE"] = Mode.OBSERVE.value
    elif getattr(args, "ask", False):
        overrides["MODE"] = Mode.ASK.value
    elif getattr(args, "auto", False):
        overrides["MODE"] = Mode.AUTO.value
    if getattr(args, "reset_grace", None):
        overrides["RESET_GRACE"] = args.reset_grace
    if getattr(args, "scan_interval", None):
        overrides["SCAN_INTERVAL"] = args.scan_interval
    if args.log_file is not None:
        overrides["LOG_FILE"] = str(args.log_file)
    if args.allow_root:
        overrides["ALLOW_ROOT"] = "true"
    if getattr(args, "no_fzf", False):
        overrides["USE_FZF"] = "false"
    return overrides


def _check_privileges(config: Config, stream: TextIO) -> bool:
    if os.geteuid() != 0 or config.allow_root:
        return True
    stream.write(ROOT_WARNING)
    return False


def _select_sessions(
    config: Config,
    candidates: list[Candidate],
    *,
    watch_all: bool,
    stream: TextIO,
    reader: Callable[[str], str],
    rescan: Callable[[], list[Candidate]] | None = None,
) -> list[Candidate] | None:
    if watch_all:
        return [candidate for candidate in candidates if candidate.eligible]
    if config.use_fzf:
        chosen = pick_with_fzf(candidates)
        if chosen is not None:
            return chosen

    def write_line(text: str) -> None:
        stream.write(text + "\n")

    picker = NumberedPicker(read=reader, write=write_line)
    return picker.run(candidates, rescan=rescan)


class _StopRequested(Exception):  # noqa: N818 - a request, not an error
    """A stop signal arrived during a call that may be abandoned."""


class _StopRequest:
    """A stop asked for by signal, noticed at once but acted on only when safe.

    The handler normally just records the request and writes to a pipe that the
    idle waits select on. It raises only inside :meth:`interruptible`, which
    never wraps anything that types: a send is never split from its persistence.
    """

    def __init__(self) -> None:
        self.requested = False
        self._may_raise = False
        self._wake: tuple[int, int] | None = os.pipe()

    def handle(self, signum: int, frame: FrameType | None) -> None:
        if not self.requested:
            self.requested = True
            if self._wake is not None:
                os.write(self._wake[1], b"\0")
        if self._may_raise:
            # Once only: a repeated signal must not interrupt the unwinding.
            self._may_raise = False
            raise _StopRequested

    def stopping(self) -> bool:
        """Whether to begin nothing more; a signal may change it at any time."""
        return self.requested

    def descriptors(self) -> list[int]:
        """What becomes readable, and stays so, once a stop is requested."""
        return [] if self._wake is None else [self._wake[0]]

    def interruptible[Result](self, call: Callable[[], Result]) -> Result:
        """Run one blocking call; a stop before or during it raises."""
        self._may_raise = True
        try:
            # Checked after arming, so no signal can fall between the two.
            if self.requested:
                raise _StopRequested
            return call()
        finally:
            self._may_raise = False

    def declining(self, confirm: ConfirmCallback) -> ConfirmCallback:
        """Let a stop count as "no", also when it overtakes the answer."""

        def ask(observation: Observation, decision: Decision) -> bool:
            try:
                agreed = self.interruptible(lambda: confirm(observation, decision))
            except _StopRequested:
                return False
            return agreed and not self.requested

        return ask

    def close(self) -> None:
        # Cleared first: a late signal must not write to a reused descriptor.
        wake, self._wake = self._wake, None
        for descriptor in wake or ():
            os.close(descriptor)


def _confirmer(stream: TextIO, reader: Callable[[str], str]) -> ConfirmCallback:
    def confirm(observation: Observation, decision: Decision) -> bool:
        try:
            # A dashboard key pressed during the scan, such as y, is no answer.
            discard_typed_input()
        except termios.error:
            return False
        action = decision.action
        keys = action.kind.value if action else "?"
        stream.write(
            f"\n{observation.recognition.provider if observation.recognition else '?'} "
            f"{observation.ref.session_id} is blocked and usage looks available again.\n"
            f"Send {keys} to resume it? [y/N] "
        )
        stream.flush()
        try:
            answer = reader("").strip().lower()
        except EOFError:
            # No one is there to answer, and silence is not a yes.
            return False
        return answer in {"y", "yes"}

    return confirm


def _build_supervisor(
    config: Config,
    args: argparse.Namespace,
    stream: TextIO,
    reader: Callable[[str], str],
) -> Supervisor:
    log = setup(config.resolved_log_file(), to_stderr=args.verbose)
    return Supervisor(
        terminal=KonsoleAdapter(),
        config=config,
        store=StateStore.in_directory(config.resolved_state_dir()).load(),
        quota_sources=default_sources(),
        log=log,
        inspector=SystemInspector(),
        confirm=_confirmer(stream, reader) if config.mode is Mode.ASK else None,
    )


def command_run(
    config: Config,
    args: argparse.Namespace,
    stream: TextIO,
    reader: Callable[[str], str],
) -> int:
    if not _check_privileges(config, stream):
        return EXIT_ERROR
    if (
        not args.once
        and not args.standalone
        and hasattr(stream, "isatty")
        and stream.isatty()
        and sys.stdin.isatty()
    ):
        # One watcher is enough: a dashboard opened beside the background
        # service shows and steers that service (maintainer request 2026-11-20).
        attached = _attach(config, args, stream)
        if attached is not None:
            return attached

    supervisor = _build_supervisor(config, args, stream, reader)
    try:
        return _supervise(supervisor, config, args, stream, reader)
    finally:
        supervisor.terminal.disconnect()


def _supervise(
    supervisor: Supervisor,
    config: Config,
    args: argparse.Namespace,
    stream: TextIO,
    reader: Callable[[str], str],
) -> int:
    """Choose the sessions of ``command_run`` and watch them until it ends."""
    display_accounts = bool(
        not args.once and hasattr(stream, "isatty") and stream.isatty() and sys.stdin.isatty()
    )
    # The --all service needs no picker. When it cannot own input, avoid even
    # initial terminal discovery; ownership will trigger a fresh complete bind.
    # Explicit observers, one-shot diagnostics and interactive selection retain
    # their normal observation path.
    if args.all and not args.once and not display_accounts and config.mode.may_send_input:
        standby_lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
        try:
            standby_lock.acquire()
        except LockHeldError:
            wanted = config
            config = replace(config, mode=Mode.OBSERVE)
            supervisor.config = config
            supervisor.log.info("input_arming_deferred", requested=wanted.mode.value)
            stream.write("Another Agent While True instance holds input control; standing by.\n")
            stream.flush()
            try:
                return _loop(supervisor, config, args, stream, standby_lock, deferred=wanted)
            finally:
                standby_lock.release()
        else:
            standby_lock.release()
    inspector = SystemInspector()
    candidates = discover(
        supervisor.terminal, inspector, include_titles=display_accounts or not args.all
    )
    if not candidates and not args.all:
        stream.write("No Konsole sessions found. Run 'agent-while-true doctor' for details.\n")
        return EXIT_ERROR
    if not candidates:
        stream.write("No agent sessions yet; waiting because --all was specified.\n")

    chosen = _select_sessions(
        config,
        candidates,
        watch_all=args.all,
        stream=stream,
        reader=reader,
        rescan=lambda: discover(supervisor.terminal, inspector),
    )
    if chosen is None:
        stream.write("Nothing selected.\n")
        return EXIT_OK
    for candidate in chosen:
        if candidate.info is None or candidate.provider is None:  # pragma: no cover - guarded
            continue
        label = _display_identity(candidate.provider, candidate.info.pid, display_accounts)
        supervisor.select(
            candidate.session.ref,
            candidate.info.identity,
            candidate.provider,
            candidate.session.title,
            label,
            account_resolved=_account_found(label),
        )
    if not supervisor.sessions and not args.all:
        stream.write("Nothing selected.\n")
        return EXIT_OK

    # Only a mode that can type needs to exclude a second instance.
    lock = SingleInstanceLock.in_directory(config.resolved_runtime_dir())
    # Arming is deferred rather than refused when another instance is already
    # the input controller: exiting made a service unstartable for as long as a
    # watcher was open, and systemd then burned its restart budget on it. The
    # single-writer guarantee is the lock, which is still the only way in.
    deferred: Config | None = None
    if config.mode.may_send_input:
        try:
            lock.acquire()
        except LockHeldError:
            deferred = config
            config = replace(config, mode=Mode.OBSERVE)
            supervisor.config = config
            stream.write(
                "Another Agent While True instance holds input control. Watching read-only and "
                "arming as soon as it lets go; press Shift+A to take input control over now.\n"
            )
            supervisor.log.info("input_arming_deferred", requested=deferred.mode.value)
        else:
            # Discovery and the picker ran before ownership was acquired.
            # The previous controller may have persisted an action meanwhile.
            supervisor.store.load()
    try:
        return _loop(supervisor, config, args, stream, lock, deferred=deferred)
    finally:
        lock.release()


class _InputControl:
    """This instance's side of the control channel.

    The socket is open exactly while this instance holds the lock, so whoever
    reaches it is talking to the current input controller. Requests are served
    between scans, never inside one, so a handover cannot split a keystroke from
    the observation that follows it.
    """

    def __init__(
        self,
        supervisor: Supervisor,
        lock: SingleInstanceLock,
        config: Config,
        deferred: Config | None = None,
    ) -> None:
        self.supervisor = supervisor
        self.lock = lock
        self.config = config
        self.server = ControlServer.in_directory(config.resolved_runtime_dir())
        #: What to arm with once the lock is free: the configuration handed over
        #: to a successor, or the one this instance started with while another
        #: instance already held input control.
        self.rearm: Config | None = deferred
        self.rearm_not_before = 0.0
        #: Whether another instance was observed holding the lock. Until it is,
        #: a free lock means a handover fell through, not that it is over. An
        #: instance that deferred its arming has seen one by definition.
        self.successor_seen = deferred is not None
        self.note = ""
        #: Why the socket is not served, as last logged.
        self.unserved = ""

    def tick(self, config: Config) -> tuple[Config, str]:
        """Serve what is waiting, then re-arm if the successor is gone."""
        self.config = config
        self.note = ""
        self._match_socket_to_lock()
        self.server.poll(self._handle)
        self._rearm_if_free()
        self._match_socket_to_lock()
        return self.config, self.note

    def cancel_rearm(self) -> None:
        """Forget what to re-arm with: the operator took input control directly.

        From here Shift+A decides. A leftover would arm this instance again the
        moment the operator switches full auto off.
        """
        self.rearm = None

    def close(self) -> None:
        self.server.close()

    def _match_socket_to_lock(self) -> None:
        if self.lock.held and not self.server.active:
            # Usually a predecessor that has not closed its socket yet.
            # Trying again next tick is enough; nothing depends on it.
            self.unserved = _start_server(
                self.server, self.supervisor, "control_unavailable", self.unserved
            )
        elif not self.lock.held and self.server.active:
            self.server.close()

    def _handle(self, op: str, request: dict[str, object]) -> dict[str, object]:
        if op == OP_STATUS:
            return {
                "ok": True,
                "pid": os.getpid(),
                "mode": self.config.mode.value,
                "codex_auto_resume": self.config.policy.allow_codex_auto_resume,
                "version": __version__,
            }
        if op == OP_YIELD_INPUT:
            return self._yield_input()
        return {"ok": False, "reason": "unknown-op"}

    def _yield_input(self) -> dict[str, object]:
        if not self.lock.held:
            return {"ok": False, "reason": "no-input-control"}
        if any(map(self.supervisor.action_in_flight, self.supervisor.sessions.values())):
            # Handing over between a keystroke and its verification would leave
            # that result unverified. Refusing costs the caller one key press.
            return {"ok": False, "reason": "action-in-flight"}
        previous = self.config
        self.config = replace(previous, mode=Mode.OBSERVE)
        self.supervisor.config = self.config
        # No scan may follow before this instance re-arms, so drop them here.
        self.supervisor.whip_queue.clear()
        self.lock.release()
        self.rearm = previous
        self.rearm_not_before = self.supervisor.monotonic_fn() + HANDOVER_GRACE_SECONDS
        self.successor_seen = False
        self.note = "input control handed over; re-arming when the other watcher exits"
        self.supervisor.log.info(
            "input_yielded",
            previous=previous.mode.value,
            codex_auto_resume=previous.policy.allow_codex_auto_resume,
        )
        return {"ok": True, "detail": "input control released"}

    def _rearm_if_free(self) -> None:
        """Arm as soon as the instance that holds input control lets go."""
        if self.rearm is None or self.lock.held:
            return
        if self.supervisor.monotonic_fn() < self.rearm_not_before:
            # Still the successor's moment to take the lock it just asked for.
            return
        try:
            self.lock.acquire()
        except LockHeldError:
            self.successor_seen = True
            return
        if not self.successor_seen:
            # The grace period passed with nobody taking over: the handover fell
            # through, so this instance simply resumes its own role.
            self.supervisor.log.info("input_handover_lapsed")
        armed, self.rearm = self.rearm, None
        self.config = armed
        self.supervisor.config = armed
        # The other watcher may have spent action budget while it was in charge.
        self.supervisor.store.load()
        self.supervisor.log.info(
            "input_rearmed",
            mode=armed.mode.value,
            codex_auto_resume=armed.policy.allow_codex_auto_resume,
        )
        self.note = "input control is free; this watcher is armed"


def _take_input_control(
    supervisor: Supervisor, config: Config, lock: SingleInstanceLock
) -> tuple[bool, str]:
    """Ask the running input controller to hand the lock over, then take it.

    A person pressing the full-auto key is a deliberate decision made at the
    keyboard, while the instance that happens to hold the lock is often a
    service started at login. The handover is still the only way to get input
    control, and the holder releases before it answers, so the guarantee that
    exactly one instance can type is unchanged. A refusal leaves that holder
    armed and this watcher read-only.
    """
    granted, detail = request_yield_input(config.resolved_runtime_dir())
    supervisor.log.info("input_handover_requested", granted=granted, detail=detail)
    if not granted:
        return False, detail
    for _ in range(HANDOVER_ACQUIRE_ATTEMPTS):
        try:
            lock.acquire()
        except LockHeldError:
            time.sleep(HANDOVER_RETRY_SECONDS)
            continue
        return True, "input control taken over"
    return False, "the lock is still held after the handover"


def _toggle_runtime_mode(
    supervisor: Supervisor,
    config: Config,
    lock: SingleInstanceLock,
    before: Config | None = None,
) -> tuple[Config, str]:
    """Toggle the interactive watcher without weakening the single-writer gate.

    Leaving full auto returns to ``before``, the configuration it was entered
    from, including that configuration's Codex policy; without one it falls
    back to observe. Ask mode keeps the input lock, because it still types
    once a human confirms.
    """
    if config.mode is Mode.AUTO:
        if before is not None and before.mode is Mode.ASK:
            updated = before
            supervisor.config = updated
            supervisor.log.info("mode_changed", previous="full-auto", new="ask", source="tui")
            return updated, "full auto disabled; ask mode confirms every action"
        updated = replace(before or config, mode=Mode.OBSERVE)
        supervisor.config = updated
        # While paused no scan would drop the waiting reminders.
        supervisor.whip_queue.clear()
        lock.release()
        supervisor.log.info("mode_changed", previous="full-auto", new="observe", source="tui")
        return updated, "full auto disabled; observe mode cannot send input"

    try:
        if not lock.held:
            lock.acquire()
    except LockHeldError:
        taken, detail = _take_input_control(supervisor, config, lock)
        if not taken:
            supervisor.log.warning(
                "mode_change_refused",
                previous=config.mode.value,
                requested="full-auto",
                reason="lock-held",
                detail=detail,
            )
            return config, f"full auto refused: {detail}"

    # Pressing the dedicated full-auto key is an explicit runtime opt-in to
    # Codex composer continuation. Paid and quality-changing policy stays off.
    updated = replace(
        config,
        mode=Mode.AUTO,
        policy=replace(config.policy, allow_codex_auto_resume=True),
    )
    # A previous observe period may have overlapped another input controller.
    # Reload its durable action/episode budget only after acquiring the lock.
    supervisor.store.load()
    supervisor.config = updated
    supervisor.log.info(
        "mode_changed",
        previous=config.mode.value,
        new="full-auto",
        source="tui",
        codex_auto_resume=True,
    )
    return updated, "full auto enabled; policy and revalidation still apply"


def _crack_whip(
    supervisor: Supervisor,
    lock: SingleInstanceLock,
    counter: whip.WhipCounter,
    stream: TextIO,
    *,
    paused: bool = False,
    color: bool = False,
    theme: str = "plain",
    sleep: Callable[[float], None] = time.sleep,
    animate: bool = True,
) -> str:
    """Crack the whip once: animate, then offer one reminder to every session.

    The animation is presentation only. Whether the reminder is typed anywhere
    is decided afterwards, per session, by the supervisor's revalidating gate,
    so the observation it acts on is never older than the animation.
    """
    order = counter.crack(time.monotonic())
    if order is None:
        remaining = math.ceil(counter.cooldown_remaining(time.monotonic()))
        return (
            f"whip cooling down for {remaining}s: "
            f"{whip.CRACKS_PER_WINDOW} cracks a minute is the limit"
        )
    if animate:
        # An attached dashboard plays the crack on its own terminal instead.
        _animate_whip(stream, color=color, theme=theme, sleep=sleep)
    if paused:
        # Pause promises no terminal or quota polling, so nothing is read or typed.
        supervisor.log.info("whip_cracked", delivered=0, reason="paused")
        return "whip cracked in the air: the dashboard is paused (s resumes)"
    if not lock.held:
        # Observe mode, or another watcher holds input control: this one types nothing.
        supervisor.log.info("whip_cracked", delivered=0, reason="observe-mode")
        return "whip cracked in the air: observe mode sends nothing (Shift+A arms input)"
    # Every agent tab hears the crack, watched or not; each is bound to the
    # identity seen now and revalidated again directly before typing.
    others = [
        (candidate.session.ref, candidate.info.identity, candidate.provider)
        for candidate in discover(supervisor.terminal, supervisor.inspector, include_titles=False)
        if candidate.eligible and candidate.info is not None and candidate.provider is not None
    ]
    outcomes = supervisor.whip(
        ((phrase, whip.message(phrase)) for phrase in itertools.cycle(order)), others=others
    )
    used = [
        outcome.phrase
        for outcome in outcomes.values()
        if outcome.delivered and outcome.phrase is not None
    ]
    counter.record_delivery(used, crack=True)
    waiting = collections.Counter(
        outcome.reason.removeprefix("queued:") for outcome in outcomes.values() if outcome.queued
    )
    supervisor.log.info(
        "whip_cracked",
        delivered=len(used),
        queued=sum(waiting.values()),
        sessions=len(outcomes),
    )
    summary = f"whip cracked: reached {len(used)}/{len(outcomes)}"
    # Counts first: a long sample phrase may be cut off at the panel edge.
    if waiting:
        summary += (
            f"; {sum(waiting.values())} waiting for a free input box ("
            + ", ".join(f"{count}x {reason}" for reason, count in sorted(waiting.items()))
            + ")"
        )
    skipped = collections.Counter(
        outcome.reason
        for outcome in outcomes.values()
        if not outcome.delivered and not outcome.queued
    )
    if skipped:
        summary += "; skipped " + ", ".join(
            f"{count}x {reason}" for reason, count in sorted(skipped.items())
        )
    if used:
        different = len(set(used))
        summary += (
            f"; {different} different reminder{'s' if different != 1 else ''}, "
            f'e.g. "{whip.PHRASES[used[0]]}"'
        )
    return summary


def _broadcast_hibernate(supervisor: Supervisor, lock: SingleInstanceLock, config: Config) -> str:
    """The ``p`` key: tell every Claude/Codex tab to stop before hibernation.

    Runs even while paused - it is one explicit keypress, not polling - but
    only in the watcher that holds input control and never in observe mode.
    Each tab is bound to the identity discovery sees now and revalidated by
    :meth:`Supervisor.hibernate` directly before typing.
    """
    if not lock.held or not config.mode.may_send_input:
        supervisor.log.info("hibernate_requested", delivered=0, reason="observe-mode")
        return "hibernate message not sent: observe mode sends nothing (Shift+A arms input)"
    others = [
        (candidate.session.ref, candidate.info.identity, candidate.provider)
        for candidate in discover(supervisor.terminal, supervisor.inspector, include_titles=False)
        if candidate.eligible and candidate.info is not None and candidate.provider is not None
    ]
    outcomes = supervisor.hibernate(others=others)
    delivered = sum(reason == "delivered" for reason in outcomes.values())
    supervisor.log.info("hibernate_requested", delivered=delivered, sessions=len(outcomes))
    summary = f"hibernate message sent to {delivered}/{len(outcomes)} agent tabs"
    skipped = collections.Counter(reason for reason in outcomes.values() if reason != "delivered")
    if skipped:
        summary += "; skipped " + ", ".join(
            f"{count}x {reason}" for reason, count in sorted(skipped.items())
        )
    return summary


def _animate_whip(
    stream: TextIO, *, color: bool, theme: str, sleep: Callable[[float], None] = time.sleep
) -> None:
    size = shutil.get_terminal_size((168, 24))
    # The crack is painted in the dashboard's own theme, or left plain ASCII
    # exactly where the dashboard is (plain theme, --no-color, NO_COLOR).
    whip.animate(
        stream,
        size.columns,
        max(1, size.lines - 1),
        clear=CLEAR_SCREEN,
        paint=lambda rows: paint_whip_frame(rows, color=color, theme=theme),
        sleep=sleep,
    )


def _start_server(server: ControlServer, supervisor: Supervisor, event: str, unserved: str) -> str:
    """Try to serve; return why that failed, or nothing.

    ``unserved`` is the previous attempt's result. The callers retry for as long
    as they run, so a reason is logged only when it is a new one.
    """
    try:
        server.start()
    except ControlError as exc:
        reason = str(exc)
        if reason != unserved:
            supervisor.log.warning(event, reason=reason)
        return reason
    return ""


def _start_view(view: ControlServer, supervisor: Supervisor, unserved: str = "") -> str:
    """Serve the dashboard to attaching viewers; a failure only costs the view."""
    return _start_server(view, supervisor, "view_unavailable", unserved)


def _bounded_int(value: object, default: int, low: int, high: int) -> int:
    """A client-supplied size, clamped; anything that is not an int is the default."""
    if type(value) is not int:
        return default
    return max(low, min(high, value))


def _attach(config: Config, args: argparse.Namespace, stream: TextIO) -> int | None:
    """Show the background watcher's dashboard instead of starting a second one.

    Returns None when there is nothing to attach to, so the caller starts a
    watcher of its own. Keys go to the background watcher and act there,
    through its gates; q closes only this view. This process reads no terminal
    session, no quota and no log, and never sends input anywhere itself.
    """
    runtime_dir = config.resolved_runtime_dir()
    if not view_available(runtime_dir):
        return None
    keys = TerminalKeys(True)
    color = not args.no_color and "NO_COLOR" not in os.environ
    pending: list[str] = []
    attached = False
    #: Monotonic time of the first unanswered request in the current outage.
    silent_since: float | None = None
    last_frame = ""
    # The default action would end this process without restoring the terminal.
    stop = _StopRequest()
    keys.watch = stop.descriptors
    previous_handlers = _install_handler(stop, (signal.SIGTERM, signal.SIGHUP))
    stream.write(HIDE_CURSOR)
    try:
        while not stop.requested:
            size = shutil.get_terminal_size((168, 24))
            payload: dict[str, object] = {
                "keys": pending,
                "width": size.columns,
                "height": max(1, size.lines - 2),
                "color": color,
            }
            # A request that timed out may still have reached the service, so
            # its keys are never sent twice: a toggle must not flip back.
            pending = []
            try:
                reply = stop.interruptible(partial(request_view, runtime_dir, payload))
            except ControlError as exc:
                if not attached:
                    return None
                now = time.monotonic()
                silent_since = now if silent_since is None else silent_since
                if now - silent_since >= VIEW_GIVE_UP_SECONDS:
                    stream.write(
                        f"{CLEAR_SCREEN}The background watcher stopped answering ({exc}); "
                        "this view closed. Run agent-while-true again to reattach.\n"
                    )
                    return EXIT_ERROR
                notice = (
                    f"waiting for the background watcher ({now - silent_since:.0f}s; "
                    "it is busy or restarting): keys pause; q closes this view only"
                )
                # The last frame stays readable; only its banner row changes.
                stream.write(f"{CLEAR_SCREEN}{notice[: size.columns]}\n{last_frame}\n")
                stream.flush()
                if keys.read(VIEW_REFRESH_SECONDS).lower() in VIEW_LOCAL_KEYS:
                    return EXIT_OK
                continue
            attached = True
            silent_since = None
            banner = (
                f"attached to the background watcher (PID {reply.get('pid')}, "
                f"v{reply.get('version')}): keys act there; q closes this view only"
            )
            last_frame = str(reply["frame"])
            stream.write(f"{CLEAR_SCREEN}{banner[: size.columns]}\n{last_frame}\n")
            stream.flush()
            refresh = reply.get("refresh")
            wait = (
                min(VIEW_REFRESH_SECONDS, float(refresh))
                if isinstance(refresh, int | float) and refresh > 0
                else VIEW_REFRESH_SECONDS
            )
            key = keys.read(wait)
            if key.lower() in VIEW_LOCAL_KEYS:
                return EXIT_OK
            if key.lower() == "w":
                _animate_whip(stream, color=color, theme=str(reply.get("theme", "plain")))
            if key:
                pending.append(key)
        return EXIT_INTERRUPTED
    except _StopRequested:
        return EXIT_INTERRUPTED
    except KeyboardInterrupt:
        return EXIT_OK
    finally:
        # After a hangup there is no terminal left to restore.
        with contextlib.suppress(OSError):
            stream.write(SHOW_CURSOR)
            stream.flush()
        for received, handler in previous_handlers.items():
            signal.signal(received, handler)
        stop.close()


def _install_handler(
    stop: _StopRequest, signals: Iterable[signal.Signals]
) -> dict[signal.Signals, Callable[[int, FrameType | None], object] | int | None]:
    """Route ``signals`` to ``stop``; return the handlers they had before."""
    previous = {}
    for received in signals:
        # Not the main thread: there is nothing to install, and nothing to do.
        with contextlib.suppress(ValueError):
            previous[received] = signal.signal(received, stop.handle)
    return previous


def _deliver_queued_whips(
    supervisor: Supervisor, lock: SingleInstanceLock, counter: whip.WhipCounter, config: Config
) -> str:
    """Hand each waiting reminder to its tab once the tab can take it."""
    if not lock.held or not config.mode.may_send_input:
        # Input control moved or observe mode began: a reminder never waits
        # for another watcher, it is simply dropped.
        supervisor.whip_queue.clear()
        return ""
    outcomes = supervisor.deliver_queued_whips()
    delivered = [outcome.phrase for outcome in outcomes.values() if outcome.delivered]
    counter.record_delivery([phrase for phrase in delivered if phrase is not None])
    if not delivered:
        return ""
    return f"whip reached {len(delivered)} more tab{'s' if len(delivered) != 1 else ''} once free"


def _auto_yes_note(
    supervisor: Supervisor,
    enabled: bool,
    config: Config,
    lock: SingleInstanceLock,
    *,
    paused: bool = False,
) -> str:
    """Log the auto-yes switch and say what it will do from now on."""
    supervisor.log.info("auto_yes_toggled", enabled=enabled)
    if not enabled:
        return "auto-yes off: permission prompts wait for you"
    if not lock.held or not config.mode.may_send_input:
        return "auto-yes on, but observe mode sends nothing (Shift+A arms input)"
    if config.mode is not Mode.AUTO:
        return "auto-yes on, but ask mode confirms each action (Shift+A for full auto)"
    if paused:
        return "auto-yes on, but paused: nothing is answered (s resumes)"
    return "auto-yes on: exact Claude/Codex one-turn permission prompts are answered"


def _approval_summary(approvals: dict[str, str]) -> str:
    """One line for the last-event row; empty when nothing was tried."""
    if not approvals:
        return ""
    resent = sum(1 for reason in approvals.values() if reason == "resent")
    fresh = [reason for reason in approvals.values() if reason != "resent"]
    parts = []
    if fresh:
        approved = fresh.count("approved")
        summary = f"auto-yes approved {approved}/{len(fresh)} permission prompt(s)"
        refused = collections.Counter(reason for reason in fresh if reason != "approved")
        if refused:
            summary += "; refused " + ", ".join(
                f"{count}x {reason}" for reason, count in sorted(refused.items())
            )
        parts.append(summary)
    if resent:
        parts.append(f"auto-yes pressed Enter again on {resent} permission prompt(s) that stayed")
    return "; ".join(parts)


def _loop(
    supervisor: Supervisor,
    config: Config,
    args: argparse.Namespace,
    stream: TextIO,
    lock: SingleInstanceLock,
    deferred: Config | None = None,
) -> int:
    stop = _StopRequest()
    _install_handler(stop, (signal.SIGINT, signal.SIGTERM, signal.SIGHUP))
    if supervisor.confirm is not None:
        supervisor.confirm = stop.declining(supervisor.confirm)

    interactive = bool(
        not args.once and hasattr(stream, "isatty") and stream.isatty() and sys.stdin.isatty()
    )
    dashboard = DashboardState.from_interval(config.scan_interval)
    preferences_path = config.resolved_state_dir() / "preferences.json"
    # A headless service draws for attached dashboards, in the saved style.
    load_preferences(preferences_path, dashboard)
    if (deferred or config).starts_auto_yes:
        dashboard.auto_yes = True
        supervisor.log.info("auto_yes_toggled", enabled=True, source="start")
    keys = TerminalKeys(interactive)
    color = interactive and not args.no_color and "NO_COLOR" not in os.environ
    last_event = ""
    preferences_warning = ""
    unsaved_preference_fields: set[str] = set()
    #: Pattern for the header row of the panel that was just opened.
    focus_section = ""
    event_history: list[str] = []
    headless_lines: dict[str, str] = {}
    #: The configuration Shift+A left for full auto, and returns to.
    before_auto: Config | None = None
    metrics = ObservationMetrics(supervisor.log)
    #: Cracks and deliveries of this run only; deliberately never persisted.
    # All-time counts live beside the durable state; only the input
    # controller adds to them (see _crack_whip and _deliver_queued_whips).
    whip_counter = whip.WhipCounter(
        totals=whip.WhipTotals.load(config.resolved_state_dir() / whip.TOTALS_FILENAME)
    )
    health = HealthMonitor(interval=config.service_status_interval)
    # command_run() discovered sessions unless a headless --all start deferred.
    next_rediscovery = time.monotonic() + REDISCOVERY_INTERVAL_SECONDS
    next_scan = 0.0
    if interactive:
        # Plain service output never displays provider-health data. Keep its
        # unused network workers off, including during lock handover.
        health.start()
        stream.write(HIDE_CURSOR)
    # Only an instance that can type has anything to hand over.
    control = _InputControl(supervisor, lock, config, deferred=deferred)
    # The background service serves its dashboard to interactive instances,
    # which attach instead of starting a second watcher (maintainer request
    # 2026-11-20). It holds this socket whatever its mode or input control.
    view = ControlServer.in_directory(config.resolved_runtime_dir(), VIEW_SOCKET_FILENAME)
    serves_view = not interactive and not args.once
    view_unserved = _start_view(view, supervisor) if serves_view else ""
    next_view_start = time.monotonic() + VIEW_RETRY_SECONDS

    def wakers() -> list[int]:
        """What must not wait for the next key, scan or attached request."""
        return [*control.server.descriptors(), *stop.descriptors()]

    keys.watch = view.watch = wakers
    history_read_at = -math.inf
    #: When an attached dashboard last asked; health polling stops when idle.
    viewed_at: float | None = None
    #: Once a dashboard has attached, the service looks accounts up for it too.
    accounts_shown = interactive
    #: True while a scan serves attached dashboards between its per-session
    #: steps; their keys then wait in ``deferred_keys`` until the scan ends,
    #: so no key changes policy, mode or selection in the middle of a scan.
    scanning = False
    deferred_keys: list[str] = []

    def compose(*, width: int, height: int, paint: bool, badge: bool) -> str:
        """Render the dashboard from cached observations; height 0 = no viewport."""
        nonlocal focus_section
        now = datetime.now(UTC)
        frame = render_status(
            supervisor.sessions.values(),
            now=now,
            config=config,
            last_event=preferences_warning or last_event,
            refresh_interval=dashboard.interval,
            paused=dashboard.paused,
            input_control=lock.held,
            show_help=dashboard.help_visible,
            color=paint,
            theme=dashboard.theme,
            width=width,
            events=event_history,
            show_events=dashboard.show_events,
            history_length=dashboard.history_length,
            show_details=dashboard.details_visible,
            detail_index=dashboard.detail_index,
            service_health=health.snapshot(),
            redact_accounts=dashboard.redact_accounts,
            whip_badge=whip_counter.badge(time.monotonic()) if badge else "",
            auto_yes=dashboard.auto_yes,
            activity=supervisor.activity,
        )
        if height:
            frame_lines = frame.splitlines()
            if focus_section:
                # A tab title may hold the same words. A panel's name starts its
                # row, and the panels follow the session list: search upwards.
                for index in reversed(range(len(frame_lines))):
                    if re.search(f"│ {focus_section}", frame_lines[index]):
                        header_rows = viewport_header_rows(height)
                        dashboard.scroll_offset = max(0, index - header_rows)
                        break
                focus_section = ""
            dashboard.scroll_offset = clamp_scroll_offset(
                len(frame_lines), height, dashboard.scroll_offset
            )
            frame = render_viewport(frame, height, dashboard.scroll_offset)
        return frame

    def apply_key(key: str, *, remote: bool = False) -> bool:
        """Apply one dashboard key, local or from an attached viewer; True quits."""
        nonlocal config, last_event, before_auto, next_scan, event_history
        nonlocal focus_section, preferences_warning
        if dashboard.handle(key):
            return True
        if key.lower() == "d" or key in {"[", "]"}:
            focus_section = r"DETAIL \d+/\d+ \(" if dashboard.details_visible else ""
        elif key.lower() in {"h", "?"}:
            focus_section = "KEYS " if dashboard.help_visible else ""
        elif key.lower() == "e":
            focus_section = r"HISTORY \(last " if dashboard.show_events else ""
        if key.lower() == "s":
            metrics.reset()
        if key.lower() == "s" or key in {"+", "=", "-", "_"}:
            next_scan = 0.0
        preference_fields = PREFERENCE_FIELDS_BY_KEY.get(key.lower(), frozenset())
        if preference_fields:
            unsaved_preference_fields.update(preference_fields)
            saved = save_preferences(
                preferences_path,
                dashboard,
                unsaved_preference_fields,
            )
            if saved:
                unsaved_preference_fields.clear()
            preferences_warning = (
                ""
                if saved
                else "Display preferences could not be saved; current choices remain active"
            )
        if dashboard.consume_hibernate():
            last_event = _broadcast_hibernate(supervisor, lock, config)
            next_scan = 0.0
        if dashboard.consume_whip():
            last_event = _crack_whip(
                supervisor,
                lock,
                whip_counter,
                stream,
                paused=dashboard.paused,
                color=color,
                theme=dashboard.theme,
                animate=not remote,
            )
            next_scan = 0.0
            event_history = read_activity_history(
                config.resolved_log_file(), limit=MAX_HISTORY_ENTRIES
            )
        if dashboard.consume_auto_yes_toggle():
            last_event = _auto_yes_note(
                supervisor, dashboard.auto_yes, config, lock, paused=dashboard.paused
            )
            next_scan = 0.0
            event_history = read_activity_history(
                config.resolved_log_file(), limit=MAX_HISTORY_ENTRIES
            )
        if dashboard.consume_mode_toggle():
            previous_config = config
            config, last_event = _toggle_runtime_mode(supervisor, config, lock, before=before_auto)
            if config.mode is Mode.AUTO and previous_config.mode is not Mode.AUTO:
                before_auto = previous_config
                control.cancel_rearm()
                if (
                    not dashboard.auto_yes
                    and not dashboard.auto_yes_chosen
                    and config.starts_auto_yes
                ):
                    dashboard.auto_yes = True
                    supervisor.log.info("auto_yes_toggled", enabled=True, source="start")
            elif previous_config.mode is Mode.AUTO:
                # Full auto was left. A refused activation changes nothing: a
                # handover may still re-arm full auto, with its way back.
                before_auto = None
            next_scan = 0.0
            event_history = read_activity_history(
                config.resolved_log_file(), limit=MAX_HISTORY_ENTRIES
            )
        return False

    def serve_view(op: str, request: dict[str, object]) -> dict[str, object]:
        """Answer an attached dashboard: apply its keys, return its frame.

        Only the background service serves this. Quitting belongs to the
        viewer, so a forwarded q never stops the service; every other key acts
        exactly as it would at this watcher's own keyboard, through the same
        gates. The frame is drawn from cached observations, like a redraw.
        """
        nonlocal history_read_at, event_history, viewed_at, accounts_shown
        if op != OP_VIEW:
            return {"ok": False, "reason": "unknown-op"}
        keys_pressed = request.get("keys", [])
        if not isinstance(keys_pressed, list):
            return {"ok": False, "reason": "malformed-request"}
        for key in keys_pressed[:VIEW_MAX_KEYS]:
            if isinstance(key, str) and len(key) <= 8 and key.lower() not in VIEW_LOCAL_KEYS:
                if scanning:
                    if len(deferred_keys) < VIEW_MAX_KEYS:
                        deferred_keys.append(key)
                else:
                    apply_key(key, remote=True)
        width = _bounded_int(request.get("width"), 168, 20, 1000)
        height = _bounded_int(request.get("height"), 24, 1, 1000)
        # Provider-health workers run only while someone looks at them.
        health.start()
        viewed_at = time.monotonic()
        if not accounts_shown:
            # The first attached dashboard gets account labels at the next
            # rediscovery, which this brings forward; the view never waits.
            accounts_shown = True
            dashboard.rescan_requested = True
        if time.monotonic() - history_read_at >= 1.0:
            event_history = read_activity_history(
                config.resolved_log_file(), limit=MAX_HISTORY_ENTRIES
            )
            history_read_at = time.monotonic()
        frame = compose(width=width, height=height, paint=request.get("color") is True, badge=True)
        return {
            "ok": True,
            "frame": frame,
            "pid": os.getpid(),
            "version": __version__,
            "mode": config.mode.value,
            "theme": dashboard.theme,
            "refresh": dashboard.interval,
        }

    def serve_during_scan() -> None:
        """Answer attached dashboards between a scan's per-session steps.

        A scan of many tabs can outlast the viewer's reply timeout (each D-Bus
        read is a qdbus subprocess). Only frames are served here; keys wait
        for the end of the scan. A presentation failure never aborts a scan.
        """
        nonlocal scanning
        scanning = True
        try:
            view.poll(serve_view)
        except Exception as exc:
            supervisor.log.warning("view_failed", reason=type(exc).__name__)
        finally:
            scanning = False

    if serves_view:
        supervisor.step_hook = serve_during_scan

    standby = False
    try:
        while not stop.requested:
            previously_owned_input = lock.held
            config, control_note = control.tick(config)
            last_event = control_note or last_event
            if serves_view and not view.active and time.monotonic() >= next_view_start:
                # The socket belonged to another watcher, which may have left.
                view_unserved = _start_view(view, supervisor, view_unserved)
                next_view_start = time.monotonic() + VIEW_RETRY_SECONDS
            # Keys held during the last scan go first, ahead of newer ones.
            while deferred_keys:
                apply_key(deferred_keys.pop(0), remote=True)
            view.poll(serve_view)
            if viewed_at is not None and time.monotonic() - viewed_at > VIEW_IDLE_SECONDS:
                # Nobody is looking any more: no public status requests for nobody.
                health.stop()
                viewed_at = None
            if serves_view and control.rearm is not None and not lock.held:
                # A deferred input-capable service is not another observer.
                # The lock remains authoritative even if its holder has no
                # control socket. Do no terminal, quota, history or metric work.
                if not standby:
                    metrics.reset()
                standby = True
                view.wait(STANDBY_POLL_SECONDS)
                continue
            if standby or (lock.held and not previously_owned_input):
                # _InputControl already reloaded the durable store under the
                # acquired lock. Discard the observation gap, rebind identities,
                # discover --all additions and scan afresh before any action.
                metrics.reset()
                dashboard.rescan_requested = True
                next_scan = 0.0
                standby = False
            monotonic_now = time.monotonic()
            if not dashboard.paused and (dashboard.rescan_requested or monotonic_now >= next_scan):
                if dashboard.rescan_requested or monotonic_now >= next_rediscovery:
                    # Cleared first: a dashboard that attaches while this one
                    # runs asks for another.
                    dashboard.rescan_requested = False
                    supervisor.prune_and_rebind()
                    if args.all:
                        _sync_all_sessions(supervisor, show_accounts=accounts_shown)
                    next_rediscovery = monotonic_now + REDISCOVERY_INTERVAL_SECONDS
                # A stop is honoured between the steps that may type.
                if stop.stopping():
                    break
                decisions = supervisor.tick()
                metrics.record(
                    supervisor.sessions.values(),
                    monotonic=time.monotonic(),
                    max_gap=max(2, dashboard.interval * 2),
                )
                last_event = _summarise(supervisor.sessions.values(), decisions) or last_event
                if args.once and not last_event and decisions:
                    # One-shot frames have no interactive history feed, but
                    # must still explain why the observation cannot act.
                    last_event = explain_reason(decisions[0].reason)
                if dashboard.auto_yes and lock.held and not stop.stopping():
                    approvals = supervisor.approve_pending()
                    last_event = _approval_summary(approvals) or last_event
                if supervisor.whip_queue and not stop.stopping():
                    last_event = (
                        _deliver_queued_whips(supervisor, lock, whip_counter, config) or last_event
                    )
                if interactive:
                    event_history = read_activity_history(
                        config.resolved_log_file(), limit=MAX_HISTORY_ENTRIES
                    )
                # Presentation keys redraw cached observations, not terminal/quota
                # reads. Schedule from completion so slow scans never catch up in
                # a busy loop. Input authorization still revalidates in Supervisor.
                next_scan = time.monotonic() + _scan_delay(supervisor, dashboard.interval)
            supervisor.report_approval_status(
                auto_yes=dashboard.auto_yes, paused=dashboard.paused, input_control=lock.held
            )
            now = datetime.now(UTC)
            if interactive or (args.once and config.mode is not Mode.OBSERVE):
                if interactive:
                    stream.write(CLEAR_SCREEN)
                size = shutil.get_terminal_size((168, 24))
                frame = compose(
                    width=size.columns if interactive else max(168, size.columns),
                    height=max(1, size.lines - 1) if interactive else 0,
                    paint=color,
                    badge=interactive,
                )
                stream.write(frame + "\n")
            elif args.once:
                for session in supervisor.sessions.values():
                    stream.write(render_line(session, now) + "\n")
                stream.write("\n")
            else:
                # A headless run is a service whose stdout is the journal: a
                # frame per scan filled 605.8 MB in four days. Write a session's
                # line only when it says something new; the clock alone is not.
                for session in supervisor.sessions.values():
                    line = render_line(session, now)
                    body = line.partition("] ")[2]
                    if headless_lines.get(session.ref.key()) != body:
                        headless_lines[session.ref.key()] = body
                        stream.write(line + "\n")
            stream.flush()
            if args.once:
                return EXIT_INTERRUPTED if stop.requested else EXIT_OK
            if deferred_keys:
                timeout = 0.0
            elif dashboard.paused:
                # Nothing advances next_scan while paused.
                timeout = dashboard.interval
            else:
                timeout = max(0.0, next_scan - time.monotonic())
            if interactive:
                key = keys.read(timeout)
                if apply_key(key):
                    return EXIT_OK
            else:
                # A service wakes early for an attached dashboard's request.
                view.wait(timeout)
        return EXIT_INTERRUPTED
    finally:
        control.close()
        view.close()
        stop.close()
        if interactive and unsaved_preference_fields:
            save_preferences(preferences_path, dashboard, unsaved_preference_fields)
        metrics.reset()
        health.stop()
        if interactive:
            stream.write(SHOW_CURSOR + "\n")
            stream.flush()


def _scan_delay(supervisor: Supervisor, interval: float) -> float:
    """Wake for a near action/verification deadline without catch-up polling."""
    now = supervisor.now_fn()
    future = [
        (due - now).total_seconds()
        for session in supervisor.sessions.values()
        for due in (session.verify_after, session.next_check_at)
        if due is not None and due > now
    ]
    return min(interval, *future) if future else interval


def _sync_all_sessions(supervisor: Supervisor, *, show_accounts: bool = False) -> None:
    """Select newly discovered agents when the user explicitly chose ``--all``.

    Replacing a changed process identity is limited to this explicit mode. An
    interactive selection never silently transfers to a later process in the
    same Konsole tab.
    """
    just_selected: set[str] = set()
    for candidate in discover(
        supervisor.terminal, supervisor.inspector, include_titles=show_accounts
    ):
        supervisor.between_steps()
        if not candidate.eligible or candidate.info is None or candidate.provider is None:
            continue
        current = supervisor.sessions.get(candidate.key)
        if current is not None and current.identity == candidate.info.identity:
            continue
        label = _display_identity(candidate.provider, candidate.info.pid, show_accounts)
        supervisor.select(
            candidate.session.ref,
            candidate.info.identity,
            candidate.provider,
            candidate.session.title,
            label,
            account_resolved=_account_found(label),
        )
        just_selected.add(candidate.key)
    if show_accounts:
        # Sessions bound while nobody looked carry only their profile, and a
        # failed lookup is repeated here; a found account is never asked again.
        for key, session in supervisor.sessions.items():
            if session.account_resolved or key in just_selected:
                continue
            if supervisor.inspector.identify(session.identity.pid) != session.identity:
                # An exited process no longer says which profile it used; asking
                # now would label its tab with the default login.
                continue
            session.account_label = _display_identity(
                session.provider_name, session.identity.pid, True
            )
            session.account_resolved = _account_found(session.account_label)


def _display_identity(provider: str, pid: int, with_account: bool) -> str:
    """The display label for one process: profile, and its account when shown.

    The profile costs one ``/proc`` read; the account may spawn the provider
    CLI, so it waits until a dashboard displays it. Display only: never logged
    or persisted.
    """
    if with_account:
        return session_account(provider, pid).label()
    return session_profile(provider, pid)


def _account_found(label: str) -> bool:
    """Whether a display label names an account, so no lookup is left to do."""
    return account_columns(label)[1] not in {"-", "unavailable"}


def _summarise(sessions: Iterable[SupervisedSession], decisions: Sequence[Decision]) -> str:
    for session, decision in zip(sessions, decisions, strict=False):
        if decision.allowed:
            return (
                f"{session.provider_name} {session.ref.session_id}: "
                f"{explain_reason(decision.reason)}"
            )
    return ""


def command_status(config: Config, stream: TextIO) -> int:
    adapter = KonsoleAdapter()
    try:
        if not adapter.is_available():
            stream.write("Konsole D-Bus is not reachable. Run 'agent-while-true doctor'.\n")
            return EXIT_ERROR
        candidates = discover(adapter, SystemInspector(), include_titles=False)
    finally:
        adapter.disconnect()
    if not candidates:
        stream.write("No Konsole sessions found.\n")
        return EXIT_OK
    for candidate in candidates:
        note = f"  ({candidate.note})" if candidate.note else ""
        stream.write(
            f"{candidate.label:<10} {candidate.tty:<8} PID {candidate.session.foreground_pid:<8} "
            f"{candidate.cwd}{note}\n"
        )
    return EXIT_OK


def command_quota(config: Config, stream: TextIO) -> int:
    """Query live quota sources for every detected agent session."""
    adapter = KonsoleAdapter()
    try:
        if not adapter.is_available():
            stream.write("Konsole D-Bus is not reachable. Run 'agent-while-true doctor'.\n")
            return EXIT_ERROR
        candidates = [
            candidate
            for candidate in discover(adapter, SystemInspector(), include_titles=False)
            if candidate.eligible
        ]
    finally:
        adapter.disconnect()
    if not candidates:
        stream.write("No Codex or Claude sessions found.\n")
        return EXIT_OK
    sources = default_sources()
    now = datetime.now(UTC)
    # First visit every process so account-bound sources can learn the freshest
    # observation regardless of Konsole enumeration order. The second pass then
    # renders a consistent account view for every session.
    for candidate in candidates:
        sources[candidate.provider or ""].snapshot(pid=candidate.session.foreground_pid)
    for index, candidate in enumerate(candidates):
        if index:
            stream.write("\n")
        source = sources[candidate.provider or ""]
        snapshot = source.snapshot(pid=candidate.session.foreground_pid)
        identity = f"{candidate.tty} PID {candidate.session.foreground_pid}"
        stream.write(render_quota(snapshot, now=now, identity=identity) + "\n")
    return EXIT_OK


def command_doctor(config: Config, stream: TextIO) -> int:
    checks = doctor_module.run(config)
    stream.write(doctor_module.render(checks) + "\n")
    return doctor_module.exit_code(checks)


DEFAULT_CONFIG_TEMPLATE = """\
# Agent While True configuration. Parsed as KEY=VALUE; never executed.

# observe | ask | auto
MODE=ask

SCAN_INTERVAL=0.5s
# Accepted fields with no runtime effect. Quota is reread during scans and
# before actions; cached service health is redrawn with the dashboard.
USAGE_POLL_INTERVAL=60s
STATUS_POLL_INTERVAL=1s

# How often the providers' public status APIs are actually requested. The
# dashboard re-renders the cached answer's age far more often than this.
SERVICE_STATUS_INTERVAL=5m

# Extra wait after the provider's nominal reset, because a reset timestamp can
# pass while usage is not yet actually available.
RESET_GRACE=60s

MAX_RESUME_ATTEMPTS=3
RETRY_DELAYS=5s 30s 60s

# Timed retries of exact Codex/Claude limit composers: first delay after the
# anchored reset, subsequent delays after verification. Everything else
# retains MAX_RESUME_ATTEMPTS above.
RETRY_SCHEDULE=60,120,300,600,900,1800,1800,3600,3600,3600,3600

# Full-auto only: start with auto-yes on, which answers exact one-turn
# permission prompts. The y key switches it for the running watcher.
AUTO_YES_AT_START=true

RESUME_AFTER_RESET=true

# Paid choices and model changes are human-only. These four must stay false;
# any other value is a configuration error.
AUTO_ACCEPT_MODEL_DOWNGRADE=false
AUTO_USE_PAID_CREDITS=false
AUTO_BUY_CREDITS=false
AUTO_CONSUME_RESET_CREDIT=false

# Claude resumes with a bare Enter on an explicit affordance. Codex has no such
# affordance: resuming it means typing into the composer, so it is opt-in.
ALLOW_CLAUDE_AUTO_WAIT=true
ALLOW_CODEX_AUTO_RESUME=false
# Full-auto only: type continue into Claude's exact limit composer after its
# printed reset, on the RETRY_SCHEDULE backoff. Paid hints are never selected.
ALLOW_CLAUDE_TIMED_RESUME=true
# Full-auto only: continue with the same model after Codex's exact capacity
# error, while fresh quota is available and within a bounded attempt budget.
ALLOW_CODEX_CAPACITY_RETRY=true
# Full-auto only: on Codex's exact rate-limit "switch model?" dialog choose
# "Keep current model". The switch itself is never selected.
ALLOW_KEEP_CURRENT_MODEL=true
"""


def command_init(config: Config, args: argparse.Namespace, stream: TextIO) -> int:
    path = args.config or default_config_path()
    if path.exists():
        stream.write(f"{path} already exists; leaving it alone.\n")
        return EXIT_OK
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(DEFAULT_CONFIG_TEMPLATE, encoding="utf-8")
    stream.write(f"Wrote {path}\n")
    return EXIT_OK


def command_config(config: Config, stream: TextIO) -> int:
    for key, value in describe(config):
        stream.write(f"{key:<31} {value}\n")
    return EXIT_OK


def command_simulate(args: argparse.Namespace, stream: TextIO) -> int:
    """Run the safety scenarios.

    This is the honest way to gain confidence in a tool that types into
    terminals: watch a specific danger play out and read the decisions it made.
    """
    from agent_while_true import simulate

    if args.run_all:
        results = simulate.run_all()
        for result in results:
            stream.write(f"{result.name:<31} {'PASS' if result.passed else 'FAIL'}\n")
        return EXIT_OK if all(result.passed for result in results) else EXIT_ERROR
    if not args.scenario:
        stream.write("Available scenarios:\n")
        for name, description in simulate.catalogue():
            stream.write(f"  {name:<31} {description}\n")
        return EXIT_OK
    try:
        result = simulate.run(args.scenario)
    except KeyError:
        stream.write(f"Unknown scenario: {args.scenario}\n")
        return EXIT_ERROR
    stream.write(result.render() + "\n")
    return EXIT_OK if result.passed else EXIT_ERROR


def command_logs(config: Config, args: argparse.Namespace, stream: TextIO) -> int:
    path = config.resolved_log_file()
    if not path.is_file():
        stream.write(f"No log at {path} yet.\n")
        return EXIT_OK
    reader = read_history if args.raw else read_activity_history
    lines = reader(path, limit=max(0, args.lines))
    if not lines and args.lines > 0 and not args.raw:
        stream.write("No recent activity in the sampled tail; use --raw for routine telemetry.\n")
    for line in lines:
        stream.write((line if args.raw else describe_event(line)) + "\n")
    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    stream: TextIO | None = None,
    reader: Callable[[str], str] = input,
) -> int:
    parser = build_parser()
    arguments = list(argv) if argv is not None else sys.argv[1:]
    args = parser.parse_args(arguments)
    if args.command is None:
        # Running bare means running; re-parse so `run`'s own defaults exist.
        args = parser.parse_args([*arguments, "run"])
    out = stream if stream is not None else sys.stdout

    if args.command == "simulate":
        # Scenarios run entirely against fakes, so no configuration is needed
        # and a broken config file must not stop them.
        return command_simulate(args, out)

    if args.config is not None and args.command != "init" and not args.config.is_file():
        # Defaults instead would drop every opt-out the named file holds.
        out.write(f"Configuration error: {args.config}: no such file\n")
        return EXIT_ERROR
    try:
        config = load(config_path=args.config, overrides=_overrides(args))
    except ConfigError as exc:
        out.write(f"Configuration error: {exc}\n")
        return EXIT_ERROR

    if args.command == "run":
        return command_run(config, args, out, reader)
    if args.command == "status":
        return command_status(config, out)
    if args.command == "quota":
        return command_quota(config, out)
    if args.command == "doctor":
        return command_doctor(config, out)
    if args.command == "init":
        return command_init(config, args, out)
    if args.command == "config":
        return command_config(config, out)
    if args.command == "logs":
        return command_logs(config, args, out)
    if args.command == "summary":
        out.write(
            render_summary(
                config.resolved_log_file(),
                now=datetime.now(UTC),
                days=args.days,
                whip_totals=config.resolved_state_dir() / whip.TOTALS_FILENAME,
            )
            + "\n"
        )
        return EXIT_OK
    parser.print_help(out)  # pragma: no cover - argparse covers the known set
    return EXIT_ERROR  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
