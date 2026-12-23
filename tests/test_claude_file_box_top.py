# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A solid row inside a file preview is not the top of the permission box."""

from datetime import UTC, datetime

import pytest

from agent_while_true.providers import CLAUDE
from tests import screens

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
#: A long "# ────" comment and the row its tail wraps onto.
WRAPPED_COMMENT = ["   2 +  # " + "─" * 88, "        " + "─" * 20]


def _box(target: str) -> list[str]:
    name = target.rsplit("/", 1)[-1]
    box = [
        line.replace(".claude/settings.local.json", target).replace("settings.local.json", name)
        for line in screens.CLAUDE_APPROVAL_OVERWRITE_LIVE
    ]
    return [*box[:7], *WRAPPED_COMMENT, *box[7:]]


def _read(lines: list[str]):
    return CLAUDE.recognise(lines, now=NOW)


@pytest.mark.parametrize(
    ("target", "danger"),
    [
        (".claude/settings.local.json", "agent-settings"),
        ("/home/user/.codex/config.toml", "agent-settings"),
        ("/etc/app/main.py", "system-path"),
        ("src/main.py", ""),
    ],
)
def test_the_folder_above_a_solid_preview_row_is_judged(target: str, danger: str) -> None:
    result = _read(_box(target))

    assert result.approval_danger == danger
    assert result.approval_prompt is (danger == "")


def test_the_fingerprint_covers_the_header_above_a_solid_preview_row() -> None:
    first = _read(_box("src/main.py")).approval_fingerprint
    second = _read(_box("lib/main.py")).approval_fingerprint

    assert first
    assert second
    assert first != second


@pytest.mark.parametrize(
    ("name", "danger"), [("settings.local.json", "path-cut-off"), ("main.py", "")]
)
def test_a_solid_preview_row_does_not_stand_in_for_a_hidden_header(name: str, danger: str) -> None:
    result = _read(_box(f".claude/{name}")[6:])

    assert result.approval_danger == danger
    assert result.approval_prompt is (danger == "")


def test_every_visible_row_is_bound_when_the_header_is_hidden() -> None:
    screen = _box("src/main.py")[6:]
    changed = ["   1  [", *screen[1:]]

    assert _read(screen).approval_fingerprint != _read(changed).approval_fingerprint
