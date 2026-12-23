# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Interactive terminal controls for the Agent While True dashboard."""

import collections
import os
import select
import sys
import termios
import tty
from collections.abc import Callable, Sequence
from dataclasses import dataclass

INTERVALS = (0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 30.0, 60.0)
THEMES = ("dark", "vivid", "cga", "amber", "plain")
HISTORY_LENGTHS = (5, 10, 20, 50)
MAX_HISTORY_ENTRIES = max(HISTORY_LENGTHS)

#: More keys than this waiting at once is a paste, not a person typing.
MAX_BURST_KEYS = 16
#: How long to wait for the rest of a burst that arrives in pieces. Terminals
#: write an escape sequence or a paste at once; a slow link may split it.
KEY_SETTLE_SECONDS = 0.02
#: Bounds one read against input that never pauses.
_MAX_BURST_READS = 64
_READ_BYTES = 4096


def nearest_interval_index(value: float) -> int:
    return min(range(len(INTERVALS)), key=lambda index: abs(INTERVALS[index] - value))


@dataclass(slots=True)
class DashboardState:
    """Mutable presentation state; it never grants terminal-input policy."""

    interval_index: int
    paused: bool = False
    help_visible: bool = False
    theme_index: int = 0
    rescan_requested: bool = False
    show_events: bool = True
    history_index: int = 1
    mode_toggle_requested: bool = False
    details_visible: bool = False
    detail_index: int = 0
    scroll_offset: int = 0
    redact_accounts: bool = False
    whip_requested: bool = False
    #: The operator pressed p: tell every agent tab to stop before hibernation.
    hibernate_requested: bool = False
    #: Answer exact provider permission prompts with the selected one-turn item.
    #: Starts on in full auto unless AUTO_YES_AT_START is false; the key's
    #: runtime choice is never saved, so a restart returns to that default.
    auto_yes: bool = False
    #: The operator pressed y during this run; entering full auto keeps that choice.
    auto_yes_chosen: bool = False
    auto_yes_toggled: bool = False

    @classmethod
    def from_interval(cls, value: float) -> DashboardState:
        return cls(interval_index=nearest_interval_index(value))

    @property
    def interval(self) -> float:
        return INTERVALS[self.interval_index]

    @property
    def theme(self) -> str:
        return THEMES[self.theme_index]

    @property
    def history_length(self) -> int:
        return HISTORY_LENGTHS[self.history_index]

    def handle(self, key: str) -> bool:
        """Apply one key. Return True only when the user requested quit."""
        lowered = key.lower()
        if lowered == "q":
            return True
        if lowered in {"h", "?"}:
            self.help_visible = not self.help_visible
        elif lowered == "s":
            self.paused = not self.paused
        elif lowered == "p":
            self.hibernate_requested = True
        elif lowered == "r":
            self.rescan_requested = True
        elif key in {"+", "="}:
            self.interval_index = min(self.interval_index + 1, len(INTERVALS) - 1)
        elif key in {"-", "_"}:
            self.interval_index = max(self.interval_index - 1, 0)
        elif lowered == "t":
            self.theme_index = (self.theme_index + 1) % len(THEMES)
        elif lowered == "x":
            self.redact_accounts = not self.redact_accounts
        elif lowered == "e":
            self.show_events = not self.show_events
        elif lowered == "l":
            self.history_index = (self.history_index + 1) % len(HISTORY_LENGTHS)
        elif lowered == "d":
            self.details_visible = not self.details_visible
            self.scroll_offset = 0
        elif key == "]":
            self.detail_index += 1
            self.scroll_offset = 0
        elif key == "[":
            self.detail_index -= 1
            self.scroll_offset = 0
        elif lowered == "j":
            self.scroll_offset += 1
        elif lowered == "k":
            self.scroll_offset = max(0, self.scroll_offset - 1)
        elif key == "g":
            self.scroll_offset = 0
        elif key == "G":
            self.scroll_offset = 10**9
        elif key == "A":
            self.mode_toggle_requested = True
        elif lowered == "w":
            self.whip_requested = True
        elif lowered == "y":
            self.auto_yes = not self.auto_yes
            self.auto_yes_toggled = True
            self.auto_yes_chosen = True
        return False

    def consume_mode_toggle(self) -> bool:
        requested = self.mode_toggle_requested
        self.mode_toggle_requested = False
        return requested

    def consume_auto_yes_toggle(self) -> bool:
        toggled = self.auto_yes_toggled
        self.auto_yes_toggled = False
        return toggled

    def consume_hibernate(self) -> bool:
        requested = self.hibernate_requested
        self.hibernate_requested = False
        return requested

    def consume_whip(self) -> bool:
        requested = self.whip_requested
        self.whip_requested = False
        return requested


class TerminalKeys:
    """Read one key with a timeout, restoring terminal mode after every wait."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        #: Descriptors that also end the wait, asked for anew on every read.
        self.watch: Callable[[], Sequence[int]] = tuple
        self._queued: collections.deque[str] = collections.deque()

    def read(self, timeout: float) -> str:
        """Return one typed key, or an empty string when there is none."""
        if not self.enabled:
            return ""
        if self._queued:
            return self._queued.popleft()
        descriptor = sys.stdin.fileno()
        previous = termios.tcgetattr(descriptor)
        try:
            # TCSANOW, not the default TCSAFLUSH: flushing would discard every
            # key typed while the dashboard was redrawing or animating.
            tty.setcbreak(descriptor, termios.TCSANOW)
            ready, _, _ = select.select([descriptor, *self.watch()], [], [], timeout)
            if descriptor in ready:
                self._queued.extend(_read_burst(descriptor))
        finally:
            termios.tcsetattr(descriptor, termios.TCSADRAIN, previous)
        return self._queued.popleft() if self._queued else ""


def discard_typed_input() -> None:
    """Forget what was typed so far, so that it cannot answer a new question."""
    if sys.stdin.isatty():
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)


def _read_burst(descriptor: int) -> str:
    """Drain the waiting input; return its keys, or nothing if nobody typed it.

    The last byte of an arrow key is ``A``, which alone switches full auto, and
    pasted text is full of command letters. A burst holding an escape sequence
    or too long to be typing is therefore dropped whole, including what is
    still arriving: its tail would otherwise look like fresh keys.
    """
    burst = b""
    for _ in range(_MAX_BURST_READS):
        chunk = os.read(descriptor, _READ_BYTES)
        burst += chunk
        if not chunk or not select.select([descriptor], [], [], KEY_SETTLE_SECONDS)[0]:
            break
    if b"\x1b" in burst or len(burst) > MAX_BURST_KEYS:
        return ""
    return burst.decode(errors="ignore")
