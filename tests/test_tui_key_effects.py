# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins the exact dashboard state change of every key, and the raw key read."""

from dataclasses import replace

import pytest

from agent_while_true import tui
from agent_while_true.tui import DashboardState


def _base() -> DashboardState:
    return DashboardState(interval_index=4, detail_index=3, scroll_offset=5, history_index=1)


@pytest.mark.parametrize(
    ("key", "changes"),
    [
        ("h", {"help_visible": True}),
        ("H", {"help_visible": True}),
        ("?", {"help_visible": True}),
        ("s", {"paused": True}),
        ("S", {"paused": True}),
        ("p", {"hibernate_requested": True}),
        ("P", {"hibernate_requested": True}),
        ("r", {"rescan_requested": True}),
        ("R", {"rescan_requested": True}),
        ("+", {"interval_index": 5}),
        ("=", {"interval_index": 5}),
        ("-", {"interval_index": 3}),
        ("_", {"interval_index": 3}),
        ("t", {"theme_index": 1}),
        ("T", {"theme_index": 1}),
        ("x", {"redact_accounts": True}),
        ("X", {"redact_accounts": True}),
        ("e", {"show_events": False}),
        ("E", {"show_events": False}),
        ("l", {"history_index": 2}),
        ("L", {"history_index": 2}),
        ("d", {"details_visible": True, "scroll_offset": 0}),
        ("D", {"details_visible": True, "scroll_offset": 0}),
        ("]", {"detail_index": 4, "scroll_offset": 0}),
        ("[", {"detail_index": 2, "scroll_offset": 0}),
        ("j", {"scroll_offset": 6}),
        ("J", {"scroll_offset": 6}),
        ("k", {"scroll_offset": 4}),
        ("K", {"scroll_offset": 4}),
        ("g", {"scroll_offset": 0}),
        ("G", {"scroll_offset": 10**9}),
        ("A", {"mode_toggle_requested": True}),
        ("a", {}),
        ("w", {"whip_requested": True}),
        ("W", {"whip_requested": True}),
        ("y", {"auto_yes": True, "auto_yes_toggled": True, "auto_yes_chosen": True}),
        ("Y", {"auto_yes": True, "auto_yes_toggled": True, "auto_yes_chosen": True}),
        (" ", {}),
        ("z", {}),
        ("", {}),
    ],
)
def test_each_key_changes_exactly_its_own_field(key: str, changes: dict) -> None:
    state = _base()
    assert state.handle(key) is False
    assert state == replace(_base(), **changes)


@pytest.mark.parametrize("key", ["q", "Q"])
def test_q_quits_without_changing_anything(key: str) -> None:
    state = _base()
    assert state.handle(key) is True
    assert state == _base()


def test_toggles_flip_back_and_counters_clamp_or_wrap() -> None:
    state = DashboardState(interval_index=0, scroll_offset=0, theme_index=4, history_index=3)
    for key in ("h", "s", "x", "e", "d", "y", "y"):
        state.handle(key)
        state.handle(key)
    assert (state.help_visible, state.paused, state.redact_accounts) == (False, False, False)
    assert (state.show_events, state.details_visible, state.auto_yes) == (True, False, False)
    state.handle("-")
    state.handle("k")
    state.handle("t")
    state.handle("l")
    assert (state.interval_index, state.scroll_offset) == (0, 0)
    assert (state.theme, state.history_length) == ("dark", 5)
    state.interval_index = 8
    state.handle("+")
    assert state.interval == 60.0


@pytest.mark.parametrize(
    ("flag", "consume"),
    [
        ("mode_toggle_requested", "consume_mode_toggle"),
        ("auto_yes_toggled", "consume_auto_yes_toggle"),
        ("hibernate_requested", "consume_hibernate"),
        ("whip_requested", "consume_whip"),
    ],
)
def test_consuming_a_request_reports_it_once(flag: str, consume: str) -> None:
    state = DashboardState(interval_index=0)
    assert getattr(state, consume)() is False
    setattr(state, flag, True)
    assert getattr(state, consume)() is True
    assert getattr(state, flag) is False
    assert getattr(state, consume)() is False


@pytest.mark.parametrize(
    ("value", "index"),
    [
        (0.0, 0),
        (0.25, 0),
        (0.375, 0),
        (0.38, 1),
        (0.5, 1),
        (2.4, 3),
        (2.6, 4),
        (7.5, 5),
        (7.6, 6),
        (45.0, 7),
        (45.1, 8),
        (1000.0, 8),
    ],
)
def test_nearest_interval_prefers_the_lower_step_on_a_tie(value: float, index: int) -> None:
    assert tui.nearest_interval_index(value) == index
    assert DashboardState.from_interval(value) == DashboardState(interval_index=index)


def test_defaults_and_ladders() -> None:
    state = DashboardState(interval_index=1)
    assert (state.interval, state.theme, state.history_length) == (0.5, "dark", 10)
    assert tui.INTERVALS == (0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0, 30.0, 60.0)
    assert tui.HISTORY_LENGTHS == (5, 10, 20, 50)
    assert tui.MAX_HISTORY_ENTRIES == 50


def test_terminal_keys_passes_exact_arguments(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(tui.sys.stdin, "fileno", lambda: 7)
    monkeypatch.setattr(tui.termios, "tcgetattr", lambda fd: calls.append(("get", fd)) or ["m"])
    monkeypatch.setattr(tui.tty, "setcbreak", lambda *args: calls.append(("cbreak", *args)))

    def select(*args):
        calls.append(("select", *args))
        return ([7] if args[-1] == 0.25 else []), [], []

    def read(fd, size):
        calls.append(("read", fd, size))
        return b"\xffxyz"

    monkeypatch.setattr(tui.select, "select", select)
    monkeypatch.setattr(tui.os, "read", read)
    monkeypatch.setattr(tui.termios, "tcsetattr", lambda *args: calls.append(("set", *args)))

    keys = tui.TerminalKeys(True)
    assert keys.enabled is True
    keys.watch = lambda: [8, 9]
    assert keys.read(0.25) == "x"
    assert calls == [
        ("get", 7),
        ("cbreak", 7, tui.termios.TCSANOW),
        ("select", [7, 8, 9], [], [], 0.25),
        ("read", 7, 4096),
        ("select", [7], [], [], tui.KEY_SETTLE_SECONDS),
        ("set", 7, tui.termios.TCSADRAIN, ["m"]),
    ]
    # The rest of the burst is delivered without touching the terminal again.
    assert [keys.read(0.25), keys.read(0.25)] == ["y", "z"]
    assert len(calls) == 6


def test_a_disabled_reader_touches_no_terminal(monkeypatch) -> None:
    def forbidden(*args):
        raise AssertionError("terminal touched")

    monkeypatch.setattr(tui.termios, "tcgetattr", forbidden)
    keys = tui.TerminalKeys(False)
    assert keys.enabled is False
    assert keys.read(1.0) == ""
