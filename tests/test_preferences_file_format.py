# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin the preferences file format, its strict schema, size bound and atomic owner-only write."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from agent_while_true.preferences import (
    MAX_PREFERENCES_BYTES,
    load_preferences,
    save_preferences,
)
from agent_while_true.tui import DashboardState

VALID = {
    "version": 1,
    "theme": "amber",
    "history_length": 50,
    "show_events": True,
    "details_visible": True,
    "help_visible": True,
}


def _plain_state() -> DashboardState:
    state = DashboardState.from_interval(2)
    state.theme_index = 0
    state.history_index = 0
    state.show_events = False
    state.details_visible = False
    state.help_visible = False
    return state


def _loaded(path: Path) -> tuple[object, ...]:
    state = _plain_state()
    load_preferences(path, state)
    return (
        state.theme,
        state.history_length,
        state.show_events,
        state.details_visible,
        state.help_visible,
    )


UNCHANGED = ("dark", 5, False, False, False)


def test_a_valid_file_sets_every_presentation_field(tmp_path: Path) -> None:
    path = tmp_path / "preferences.json"
    path.write_text(json.dumps(VALID), encoding="utf-8")
    state = _plain_state()
    load_preferences(path, state)
    assert state.theme == "amber"
    assert state.history_length == 50
    assert state.show_events is True
    assert state.details_visible is True
    assert state.help_visible is True


@pytest.mark.parametrize(
    "override",
    [
        {"version": 1.0},
        {"version": True},
        {"history_length": 10.0},
        {"history_length": 7},
        {"theme": "neon"},
        {"show_events": 1},
    ],
)
def test_a_value_of_the_wrong_type_or_range_rejects_the_whole_file(
    tmp_path: Path, override: dict[str, object]
) -> None:
    path = tmp_path / "preferences.json"
    path.write_text(json.dumps(VALID | override), encoding="utf-8")
    assert _loaded(path) == UNCHANGED


def test_a_file_of_exactly_the_maximum_size_is_read_whole(tmp_path: Path) -> None:
    body = json.dumps(VALID)
    path = tmp_path / "preferences.json"
    # Leading padding: a short read would cut off the closing brace.
    path.write_text(" " * (MAX_PREFERENCES_BYTES - len(body)) + body, encoding="utf-8")
    assert path.stat().st_size == MAX_PREFERENCES_BYTES
    assert _loaded(path) == ("amber", 50, True, True, True)


def test_a_file_one_byte_over_the_maximum_is_ignored(tmp_path: Path) -> None:
    body = json.dumps(VALID)
    path = tmp_path / "preferences.json"
    path.write_text(" " * (MAX_PREFERENCES_BYTES + 1 - len(body)) + body, encoding="utf-8")
    assert _loaded(path) == UNCHANGED


def test_saved_file_is_compact_sorted_json_with_a_newline(tmp_path: Path) -> None:
    path = tmp_path / "preferences.json"
    state = _plain_state()
    state.theme_index = 3
    assert save_preferences(path, state)
    assert path.read_text(encoding="utf-8") == (
        '{"details_visible":false,"help_visible":false,"history_length":5,'
        '"show_events":false,"theme":"amber","version":1}\n'
    )
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_save_creates_missing_parents_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "state" / "nested" / "preferences.json"
    assert save_preferences(path, _plain_state())
    assert path.is_file()
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    lock = path.parent / ".preferences.json.lock"
    assert stat.S_IMODE(lock.stat().st_mode) == 0o600


def test_an_invalid_existing_file_is_replaced_by_the_whole_state(tmp_path: Path) -> None:
    path = tmp_path / "preferences.json"
    path.write_text('{"version": 2, "theme": "neon"}', encoding="utf-8")
    state = _plain_state()
    state.theme_index = 1
    assert save_preferences(path, state, {"theme"})
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "version": 1,
        "theme": "vivid",
        "history_length": 5,
        "show_events": False,
        "details_visible": False,
        "help_visible": False,
    }


def test_the_write_goes_through_a_hidden_temporary_file_beside_the_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "preferences.json"
    replaced: list[Path] = []
    original = Path.replace

    def recording_replace(self: Path, target: Path) -> Path:
        replaced.append(self)
        return original(self, target)

    monkeypatch.setattr(Path, "replace", recording_replace)
    assert save_preferences(path, _plain_state())
    (temporary,) = replaced
    assert temporary.parent == tmp_path
    assert temporary.name.startswith(".preferences.json.")
    assert temporary.name.endswith(".tmp")
    assert sorted(item.name for item in tmp_path.iterdir()) == [
        ".preferences.json.lock",
        "preferences.json",
    ]


def test_a_vanished_temporary_file_after_a_failed_replace_is_still_a_clean_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "preferences.json"

    def vanishing_replace(self: Path, target: Path) -> Path:
        self.unlink()
        raise OSError("replace failed")

    monkeypatch.setattr(Path, "replace", vanishing_replace)
    assert save_preferences(path, _plain_state()) is False
    assert not path.exists()
