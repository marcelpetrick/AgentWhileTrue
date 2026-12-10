# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pins every theme's SGR colour codes and which role paints each dashboard part."""

import re
import time

import pytest

from agent_while_true import ui
from agent_while_true.config import Config, Mode
from agent_while_true.quota import Availability, QuotaSnapshot, QuotaWindow
from agent_while_true.service_health import HealthState, ProviderHealth
from tests.test_ui_rendered_dashboard import _EVENTS, NOW, _claude, _codex, _health

#: SGR parameters per theme, in role order.
_ROLES = (
    "surface",
    "structure",
    "header",
    "text",
    "accent",
    "healthy",
    "warning",
    "danger",
    "claude",
    "codex",
    "dim",
)
_SGR = {
    "dark": (
        "38;5;252;48;5;235",
        "1;38;5;45;48;5;235",
        "1;38;5;16;48;5;45",
        "38;5;252;48;5;235",
        "1;38;5;51;48;5;235",
        "1;38;5;48;48;5;235",
        "1;38;5;220;48;5;235",
        "1;38;5;203;48;5;235",
        "1;38;5;213;48;5;235",
        "1;38;5;75;48;5;235",
        "38;5;245;48;5;235",
    ),
    "vivid": (
        "38;5;231;48;5;17",
        "1;38;5;51;48;5;17",
        "1;38;5;16;48;5;201",
        "38;5;231;48;5;17",
        "1;38;5;226;48;5;17",
        "1;38;5;48;48;5;17",
        "1;38;5;214;48;5;17",
        "1;38;5;196;48;5;17",
        "1;38;5;213;48;5;17",
        "1;38;5;81;48;5;17",
        "38;5;153;48;5;17",
    ),
    "cga": (
        "37;40",
        "1;96;40",
        "1;97;45",
        "97;40",
        "1;95;40",
        "1;96;40",
        "1;97;44",
        "1;97;45",
        "1;95;40",
        "1;96;40",
        "37;40",
    ),
    "amber": (
        "38;5;223;48;5;52",
        "1;38;5;214;48;5;52",
        "1;38;5;52;48;5;214",
        "38;5;223;48;5;52",
        "1;38;5;228;48;5;52",
        "1;38;5;220;48;5;52",
        "1;38;5;208;48;5;52",
        "1;38;5;196;48;5;52",
        "1;38;5;215;48;5;52",
        "1;38;5;221;48;5;52",
        "38;5;172;48;5;52",
    ),
}


@pytest.fixture(autouse=True)
def _utc_and_fixed_version(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    monkeypatch.setattr(ui, "__version__", "9.9.9")
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize("theme", sorted(_SGR))
@pytest.mark.parametrize("index", range(len(_ROLES)))
def test_each_theme_role_has_its_exact_colour(theme: str, index: int) -> None:
    role = _ROLES[index]
    painted = ui._paint("cell", role, color=True, theme=theme)
    assert painted == f"\x1b[{_SGR[theme][index]}mcell\x1b[0m"


def test_unknown_themes_fall_back_to_dark_and_plain_paints_nothing() -> None:
    assert ui._paint("x", "danger", color=True, theme="neon") == "\x1b[1;38;5;203;48;5;235mx\x1b[0m"
    assert ui._paint("x", "danger", color=True, theme="plain") == "x"
    assert ui._paint("x", "danger", color=False, theme="dark") == "x"


# -- role per dashboard part ---------------------------------------------------

_DARK_ROLE = {
    f"\x1b[{sgr}m": role for role, sgr in reversed(list(zip(_ROLES, _SGR["dark"], strict=True)))
}
_PAINTED = re.compile(r"(\x1b\[[0-9;]*m)(.*?)\x1b\[0m")


def _segments(line: str) -> list[tuple[str, str]]:
    """``(role, text)`` per painted run; dark's surface and text share a colour."""
    segments = [(_DARK_ROLE[m.group(1)], m.group(2)) for m in _PAINTED.finditer(line)]
    assert _PAINTED.sub("", line) == ""
    return segments


def _strip(text: str) -> str:
    return _PAINTED.sub(lambda m: m.group(2), text)


def _coloured_table(**overrides) -> tuple[str, str]:
    arguments = {
        "now": NOW,
        "config": Config(mode=Mode.AUTO),
        "auto_yes": True,
        "service_health": _health(),
        "last_event": "x",
        "events": _EVENTS,
        "theme": "dark",
        **overrides,
    }
    sessions = [_claude(), _codex()]
    return (
        ui.render_status(sessions, color=True, **arguments),
        ui.render_status(sessions, color=False, **arguments),
    )


def test_a_coloured_table_has_the_plain_text_and_a_role_per_line() -> None:
    coloured, plain = _coloured_table()
    assert _strip(coloured) == plain
    lines = coloured.split("\n")
    whole_line_roles = [
        segments[0][0] if len(segments) == 1 else "cells" for segments in map(_segments, lines)
    ]
    assert whole_line_roles == [
        "structure",  # title rule
        "accent",  # mode line
        "healthy",  # run activity
        "warning",  # toggles: auto-yes is on
        "surface",  # keys and clock
        "warning",  # services: Anthropic degraded
        "surface",
        "header",  # SESSIONS
        "cells",  # column headings
        "structure",  # separator
        "cells",
        "cells",
        "surface",
        "accent",  # Last:
        "surface",
        "header",  # HISTORY
        "dim",
        "dim",
        "structure",  # footer
    ]


def test_coloured_table_cells_carry_semantic_roles() -> None:
    lines = _coloured_table()[0].split("\n")
    heading, claude, codex = _segments(lines[8]), _segments(lines[10]), _segments(lines[11])
    gap = ("surface", " ")
    assert heading == [
        ("structure", "│ "),
        ("header", "ID "),
        gap,
        ("header", "TYPE   "),
        gap,
        ("header", "PROFILE   "),
        gap,
        ("header", "ACCOUNT             "),
        gap,
        ("header", "STATE             "),
        gap,
        ("header", "PROMPT RESET"),
        gap,
        ("header", "5H USED/IN      "),
        gap,
        ("header", "WEEK USED/IN    "),
        gap,
        ("header", "QUOTA     "),
        gap,
        ("header", "QUOTA RESET "),
        gap,
        ("header", "PID    "),
        gap,
        ("header", "SESSION               "),
        ("structure", " │"),
    ]
    assert claude == [
        ("structure", "│ "),
        ("accent", "1  "),
        gap,
        ("claude", "Claude "),
        gap,
        ("surface", "claude-wor"),
        gap,
        ("surface", "dev@example.test    "),
        gap,
        ("warning", "WAITING_FOR_RESET "),
        gap,
        ("warning", "21:00       "),
        gap,
        ("danger", "[█████] 100% 3h "),
        gap,
        ("warning", "[████░]  76% 3d "),
        gap,
        ("danger", "EXHAUSTED "),
        gap,
        ("warning", "23:00       "),
        gap,
        ("dim", "15102  "),
        gap,
        ("surface", "beta : Claude         "),
        ("structure", " │"),
    ]
    assert [role for role, _ in codex[1::2]] == [
        "accent",
        "codex",
        "surface",
        "surface",
        "healthy",
        "dim",
        "healthy",
        "dim",
        "healthy",
        "dim",
        "dim",
        "surface",
    ]


def test_the_last_table_column_takes_the_remaining_width() -> None:
    lines = _coloured_table(width=200)[0].split("\n")
    session_cell = _segments(lines[10])[-2]
    assert session_cell == ("surface", "beta : Claude".ljust(200 - 146))


def test_an_unknown_provider_cell_uses_the_text_role() -> None:
    other = _codex()
    other.provider_name = "gemini"
    coloured = ui.render_status([other], now=NOW, config=Config(), color=True, theme="cga")
    row = coloured.split("\n")[9]
    assert "\x1b[97;40mGemini " in row


@pytest.mark.parametrize(
    ("states", "role"),
    [
        ((HealthState.ONLINE, HealthState.ONLINE), "healthy"),
        ((HealthState.ONLINE, HealthState.UNKNOWN), "warning"),
        ((HealthState.OUTAGE, HealthState.DEGRADED), "danger"),
        ((HealthState.DEGRADED, HealthState.OUTAGE), "danger"),
    ],
)
def test_the_services_line_takes_the_worst_role(states, role) -> None:
    health = {
        provider: ProviderHealth(provider, state, "", NOW)
        for provider, state in zip(("openai", "anthropic"), states, strict=True)
    }
    coloured = ui.render_status(
        [], now=NOW, config=Config(), color=True, theme="dark", service_health=health
    )
    services = coloured.split("\n")[5]
    assert [segment_role for segment_role, _ in _segments(services)] == [role]
    assert "services=OpenAI" in services


@pytest.mark.parametrize(
    ("used", "role"),
    [
        (None, "dim"),
        (0.0, "healthy"),
        (74.9, "healthy"),
        (75.0, "warning"),
        (99.9, "warning"),
        (100.0, "danger"),
        (130.0, "danger"),
    ],
)
def test_usage_meter_roles(used, role) -> None:
    windows = () if used is None else (QuotaWindow("weekly", used, None),)
    snapshot = QuotaSnapshot("codex", Availability.AVAILABLE, "test", NOW, windows)
    assert ui._usage_role(snapshot, "weekly") == role
    assert ui._usage_role(snapshot, "session") == "dim"


@pytest.mark.parametrize(
    ("value", "role"),
    [
        ("ACTIVE", "healthy"),
        ("AVAILABLE", "healthy"),
        ("READY_TO_RESUME", "healthy"),
        ("ONLINE", "healthy"),
        ("UNSAFE", "danger"),
        ("PROCESS_GONE", "danger"),
        ("EXHAUSTED", "danger"),
        ("OUTAGE", "danger"),
        ("STALE", "warning"),
        ("DEGRADED", "warning"),
        ("UNKNOWN", "warning"),
    ],
)
def test_state_roles(value: str, role: str) -> None:
    assert ui._state_role(value) == role


def test_coloured_cards_paint_header_and_text_lines() -> None:
    coloured = ui.render_status([_claude()], now=NOW, config=Config(), color=True, width=40)
    lines = coloured.split("\n")
    card_start = lines.index(next(line for line in lines if "SESSION 1/1" in line))
    assert _segments(lines[card_start]) == [("header", "│ " + "SESSION 1/1".ljust(36) + " │")]
    assert _segments(lines[card_start + 1]) == [("surface", "│ " + "ID: 1".ljust(36) + " │")]
    assert _segments(lines[-1]) == [("structure", "└ " + "p s j/k g/G h q".ljust(36) + " ┘")]


def test_a_tiny_panel_paints_the_bare_fitted_text() -> None:
    assert ui._panel_line("abcdef", 4, "dim", color=False, theme="dark") == "abcd"
    assert ui._panel_line("abcdef", 5, "dim", color=False, theme="dark") == "│ a │"
    assert ui._panel_line("ab", 4, "dim", color=True, theme="cga") == "\x1b[37;40mab  \x1b[0m"
    assert ui._panel_line("ab", 6, "header", color=True, theme="cga") == (
        "\x1b[1;97;45m│ ab │\x1b[0m"
    )


def test_title_rules() -> None:
    assert ui._rule("T", 10, color=False, theme="dark") == "┌─ T ────┐"
    assert ui._rule("Title", 8, color=False, theme="dark") == "┌─ Title"
    assert ui._rule("Title", 9, color=False, theme="dark") == "┌─ Title "
    assert ui._rule("Title", 10, color=False, theme="dark") == "┌─ Title ─"
    assert ui._rule("Title", 11, color=False, theme="dark") == "┌─ Title ─┐"
    assert ui._rule("\x1b[31mT\x07", 8, color=True, theme="cga") == ("\x1b[1;96;40m┌─ T ──┐\x1b[0m")
    assert ui._rule("界", 9, color=False, theme="dark") == "┌─ 界 ──┐"
