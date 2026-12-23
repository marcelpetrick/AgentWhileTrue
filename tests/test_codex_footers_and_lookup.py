# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Codex capacity footers, permission boxes without a title, and the quota proxy."""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import codex_rpc as rpc
from agent_while_true import providers
from agent_while_true.config import Config, Mode
from agent_while_true.states import SessionState
from tests import harness, screens

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
SESSION = "/Sessions/1"
CAPACITY = screens.CODEX_MODEL_CAPACITY[:4]
FOOTERS = {
    "0.179-thread-title": screens.CODEX_0_179_LIMIT_USAGE_NOTICE[-2:],
    "0.179-full-status": screens.CODEX_0_179_LIMIT_BACKGROUND_TERMINALS[-3:],
    "0.172-full-status": screens.CODEX_0_172_WRAPPED_STATUS_SHORTCUTS[-3:],
    "context-status": screens.CODEX_0_158_WORKING[-2:],
}
COMMAND = "  $ touch probe.txt"
TALL_BOX = [
    row
    for line in screens.CODEX_APPROVAL_EXEC_0_173_0
    for row in ([line] * 45 if line == COMMAND else [line])
]


def _read(lines: list[str]):
    return providers.CODEX.recognise(lines, now=NOW)


def _kit(tmp_path: Path, screen: list[str]):
    kit = harness.build(tmp_path, config=Config(mode=Mode.AUTO))
    info = kit.inspector.add_codex(4321)
    ref = kit.terminal.add(SESSION, shell_pid=100, foreground_pid=info.pid, screen=screen)
    kit.supervisor.select(ref, info.identity, "codex", "synthetic")
    return kit, kit.supervisor.sessions[ref.key()]


# -- capacity footers ------------------------------------------------------


@pytest.mark.parametrize("footer", FOOTERS.values(), ids=FOOTERS.keys())
def test_capacity_above_each_tested_footer_proposes_the_same_model(footer: list[str]) -> None:
    result = _read([*CAPACITY, *footer])

    assert result.state is SessionState.CAPACITY_BLOCKED
    assert result.composer_empty
    assert result.capacity_prompt
    assert result.action is not None
    assert result.action.text == "continue"


@pytest.mark.parametrize("footer", FOOTERS.values(), ids=FOOTERS.keys())
def test_capacity_above_each_tested_footer_is_continued_once(tmp_path, footer) -> None:
    kit, _ = _kit(tmp_path, [*CAPACITY, *footer])
    assert kit.supervisor.tick()[0].reason == "capacity-retry-not-due"
    kit.clock.advance(4)
    harness.refresh_quota(kit)
    kit.supervisor.tick()
    assert not kit.sent
    kit.clock.advance(1)
    harness.refresh_quota(kit)
    assert kit.supervisor.tick()[0].allowed
    kit.supervisor.tick()
    assert kit.sent == [(SESSION, "\x1b[200~continue\x1b[201~\r")]


@pytest.mark.parametrize(
    "rows",
    [
        [*CAPACITY, *screens.CODEX_0_172_WRAPPED_STATUS[-3:]],
        [*CAPACITY, *screens.CODEX_0_160_PLAN_FOOTER[-1:]],
        [*CAPACITY, FOOTERS["0.179-thread-title"][0], "  ← for agents · ? for shortcuts · new"],
        [*CAPACITY, *FOOTERS["0.179-full-status"][:2], "  unknown footer"],
        [*CAPACITY[:2], "\u203a my draft", "", *FOOTERS["0.179-full-status"]],
        [*CAPACITY[:3], "  second draft row", *FOOTERS["0.179-full-status"]],
        CAPACITY,
    ],
    ids=["queue-hint", "plan-mode", "longer-hint", "unknown", "draft", "multiline", "no-footer"],
)
def test_capacity_above_any_other_footer_or_a_draft_is_refused(rows: list[str]) -> None:
    result = _read(rows)

    assert not result.capacity_prompt
    assert result.action is None


# -- permission boxes whose title is out of view ---------------------------


def _assert_manual(result) -> None:
    assert result.state is SessionState.APPROVAL_PENDING
    assert result.action is None
    assert result.reset_at is None
    assert not result.approval_prompt
    assert not result.approval_fingerprint
    assert not result.input_ready
    assert not result.composer_empty


@pytest.mark.parametrize(
    "screen",
    [
        screens.CODEX_APPROVAL_EXEC_CLIPPED_TITLE_0_162_1,
        TALL_BOX[-40:],
        [
            "■ You've hit your usage limit. Try again at 1:00 PM.",
            "",
            *screens.CODEX_APPROVAL_EXEC_CLIPPED_TITLE_0_162_1,
        ],
    ],
    ids=["clipped-title", "title-above-the-read", "old-limit-above"],
)
def test_a_box_without_its_title_waits_for_the_operator(screen: list[str]) -> None:
    _assert_manual(_read(screen))


@pytest.mark.parametrize(
    "screen",
    [screens.CODEX_APPROVAL_EXEC_CLIPPED_TITLE_0_162_1, TALL_BOX],
    ids=["clipped-title", "title-above-the-read"],
)
def test_a_box_without_its_title_is_reported_and_never_answered(tmp_path, screen) -> None:
    kit, session = _kit(tmp_path, screen)
    kit.supervisor.tick()

    assert kit.supervisor.approve_pending() == {}
    kit.supervisor.report_approval_status(auto_yes=True, paused=False, input_control=True)
    assert session.observed_state == "APPROVAL_PENDING"
    assert session.approval_status == "unsupported-permission-layout"
    assert not kit.sent


BOX = screens.CODEX_APPROVAL_EXEC_CLIPPED_TITLE_0_162_1


@pytest.mark.parametrize(
    "screen",
    [
        [line.replace("\u203a 1.", "  1.").replace("  2.", "\u203a 2.") for line in BOX],
        [line.replace("Yes, proceed", "Verify and approve") for line in BOX],
        [*BOX[:3], "", *BOX[3:]],
        [*BOX, "unexpected text"],
        BOX[-2:],
    ],
    ids=["cursor-on-two", "no-yes", "menu-not-above-footer", "text-below", "footer-alone"],
)
def test_other_screens_are_no_permission_box(screen: list[str]) -> None:
    result = _read(screen)

    assert result.state is SessionState.ACTIVE
    assert not result.approval_prompt
    assert not result.composer_empty
    assert result.action is None


def test_an_information_request_waits_for_the_operator_too() -> None:
    label = "Yes, provide the requested info (y)"
    _assert_manual(_read([line.replace("Yes, proceed (y)", label) for line in BOX]))


# -- the quota proxy's executable ------------------------------------------


@pytest.fixture
def home(tmp_path: Path, monkeypatch) -> Path:
    """A home directory for a service whose PATH holds no Codex."""
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setattr(rpc.Path, "home", staticmethod(lambda: tmp_path))
    return tmp_path


@pytest.fixture
def commands(monkeypatch) -> list[list[str]]:
    started: list[list[str]] = []

    def popen(command, **kwargs):
        started.append(command)
        raise FileNotFoundError("private path")

    monkeypatch.setattr(subprocess, "Popen", popen)
    return started


def _install(path: Path, mode: int = 0o755) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    path.chmod(mode)
    return str(path)


def _assert_unavailable() -> None:
    with pytest.raises(rpc.CodexRPCError, match=r"^daemon-quota-unavailable$") as caught:
        rpc.read_daemon_quota(Path("/fixture/profile"))
    assert caught.value.__cause__ is None


def test_the_proxy_starts_from_local_bin_when_path_lacks_it(home, commands) -> None:
    installed = _install(home / ".local" / "bin" / "codex")
    _assert_unavailable()
    assert commands == [[installed, "app-server", "proxy"]]


def test_codex_on_path_wins_over_local_bin(home, commands) -> None:
    _install(home / ".local" / "bin" / "codex")
    on_path = _install(home / "empty" / "codex")
    _assert_unavailable()
    assert commands == [[on_path, "app-server", "proxy"]]


@pytest.mark.parametrize("mode", [None, 0o644], ids=["absent", "not-executable"])
def test_no_codex_executable_is_the_generic_error(home, commands, mode) -> None:
    if mode is not None:
        _install(home / ".local" / "bin" / "codex", mode)
    _assert_unavailable()
    assert commands == []
