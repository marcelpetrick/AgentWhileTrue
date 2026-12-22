# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A permission box is judged and bound by all its rows, or left to the operator."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true.providers import CLAUDE
from agent_while_true.states import SessionState
from tests import harness, screens

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
OVERWRITE = screens.CLAUDE_APPROVAL_OVERWRITE_LIVE


def _claude(lines: list[str]):
    return CLAUDE.recognise(lines, now=NOW)


def _tall(target: str = ".claude/settings.local.json", rows: int = 45) -> list[str]:
    """The live overwrite box with a preview longer than a 40-row read."""
    name = target.rsplit("/", 1)[-1]
    return [
        line.replace(".claude/settings.local.json", target).replace("settings.local.json", name)
        for line in [*OVERWRITE[:6], *[f"  {n}  x" for n in range(rows)], *OVERWRITE[-7:]]
    ]


def _kit(tmp_path: Path, screen: list[str]):
    kit = harness.build(tmp_path)
    info = kit.inspector.add_claude(4101)
    ref = kit.terminal.add("/Sessions/1", shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "claude", "clipped box")
    return kit, ref


def test_a_file_box_whose_header_is_out_of_view_is_left_to_the_operator() -> None:
    """The question names only the file, so this may be the agent's own settings."""
    result = _claude(_tall()[-40:])

    assert result.state is SessionState.APPROVAL_PENDING
    assert result.approval_layout == ""
    assert result.approval_danger == "path-cut-off"
    assert not result.approval_prompt
    assert not result.approval_fingerprint


def test_a_rule_the_visible_name_already_matches_is_still_named() -> None:
    assert _claude(_tall("app/.env")[-40:]).approval_danger == "credentials"


def test_a_scroll_hint_means_the_file_box_header_is_out_of_view() -> None:
    screen = [*OVERWRITE[5:-2], " ↑ 9 more lines ", OVERWRITE[-1]]

    assert _claude(screen).approval_danger == "path-cut-off"


@pytest.mark.parametrize(
    ("target", "danger"),
    [
        (".claude/settings.local.json", "agent-settings"),
        ("/home/user/.ssh/config", "credentials"),
        ("/etc/hosts", "system-path"),
        ("docs/notes.md", ""),
    ],
)
def test_the_longer_reread_judges_the_whole_path(tmp_path: Path, target: str, danger: str) -> None:
    kit, ref = _kit(tmp_path, _tall(target))

    result = kit.supervisor.observe(ref).recognition
    assert result.approval_danger == danger
    assert result.approval_prompt is (danger == "")
    kit.supervisor.tick()
    kit.supervisor.approve_pending()
    assert kit.sent == ([] if danger else [(ref.session_id, "\r")])


@pytest.mark.parametrize(
    ("name", "danger"),
    [
        ("notes.md", ""),
        ("main.py", ""),
        ("Main.QML", ""),
        ("config", "path-cut-off"),
        ("config.toml", "path-cut-off"),
        ("hosts", "path-cut-off"),
        (".bashrc", "path-cut-off"),
        (".hidden.md", "path-cut-off"),
        ("install.sh", "path-cut-off"),
        ("agent.service", "path-cut-off"),
        ("authorized_keys", "path-cut-off"),
        ("notes.md.conf", "path-cut-off"),
    ],
)
def test_only_an_ordinary_file_name_is_answerable_without_its_folder(
    name: str, danger: str
) -> None:
    result = _claude(_tall(f"somewhere/{name}")[-40:])

    assert result.approval_danger == danger
    assert result.approval_prompt is (danger == "")


def test_a_settings_box_taller_than_the_reread_gets_no_enter(tmp_path: Path) -> None:
    kit, ref = _kit(tmp_path, _tall(rows=120))

    assert kit.supervisor.observe(ref).recognition.approval_danger == "path-cut-off"
    kit.supervisor.tick()
    assert kit.supervisor.approve_pending() == {}
    assert kit.sent == []


def test_every_visible_command_row_is_part_of_the_fingerprint() -> None:
    first = screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329
    prints = {_claude(first).approval_fingerprint}
    for row in (0, 27, 28, 67):
        prints.add(
            _claude(
                [
                    "   │ make deploy" if line.endswith(f"command preview row {row}") else line
                    for line in first
                ]
            ).approval_fingerprint
        )

    assert "" not in prints
    assert len(prints) == 5


def test_rows_above_a_tall_box_do_not_change_its_fingerprint() -> None:
    box = screens.CLAUDE_APPROVAL_TALL_BOX_2_1_329

    assert (
        _claude(["✻ Waiting (3s)", "", *box]).approval_fingerprint
        == _claude(["✻ Waiting (4s)", "", *box]).approval_fingerprint
    )


@pytest.mark.parametrize(
    ("screen", "danger"),
    [
        (screens.CLAUDE_APPROVAL_YES_NO, ""),
        (_tall(rows=3), "agent-settings"),
        (_tall()[-40:], "path-cut-off"),
    ],
    ids=["command", "file", "file-header-out-of-view"],
)
def test_a_typographic_space_in_the_question_changes_nothing(
    screen: list[str], danger: str
) -> None:
    spaced = [line.replace("Do you want to ", "Do you\u00a0want\u202fto\u00a0") for line in screen]
    result = _claude(spaced)

    assert result.approval_danger == danger
    assert result.approval_prompt is (danger == "")
