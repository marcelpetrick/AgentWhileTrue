# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Codex rollouts are found through a symlinked home without mixing profiles."""

from pathlib import Path

import pytest

from agent_while_true import quota


def _process(proc: Path, pid: int, home: str, *targets: Path, child: str = "") -> None:
    process = proc / str(pid)
    (process / "task" / str(pid)).mkdir(parents=True)
    (process / "task" / str(pid) / "children").write_text(child)
    (process / "environ").write_bytes(f"CODEX_HOME={home}\0".encode() if home else b"")
    (process / "fd").mkdir()
    for number, target in enumerate(targets, start=10):
        (process / "fd" / str(number)).symlink_to(target)


@pytest.fixture
def linked(tmp_path, monkeypatch) -> tuple[Path, Path, Path]:
    real = tmp_path / "real"
    rollout = real / "sessions" / "rollout-a.jsonl"
    rollout.parent.mkdir(parents=True)
    rollout.write_text("")
    link = tmp_path / ".codex"
    link.symlink_to(real)
    proc = tmp_path / "proc"
    monkeypatch.setattr(quota, "PROC", proc)
    return proc, link, rollout


def test_a_symlinked_codex_home_variable_finds_its_rollout(linked) -> None:
    proc, link, rollout = linked
    _process(proc, 4, str(link), rollout)
    assert quota._find_codex_rollouts(4) == (rollout,)


def test_a_symlinked_default_home_finds_its_rollout(linked, monkeypatch) -> None:
    proc, link, rollout = linked
    monkeypatch.setenv("HOME", str(link.parent))
    _process(proc, 4, "", rollout)
    assert quota._find_codex_rollouts(4) == (rollout,)


def test_a_child_naming_the_same_home_differently_still_matches(linked) -> None:
    proc, link, rollout = linked
    _process(proc, 4, str(link), child="5")
    _process(proc, 5, str(rollout.parent.parent), rollout)
    assert quota._find_codex_rollouts(4) == (rollout,)


def test_a_link_to_another_profile_is_still_refused(linked, tmp_path) -> None:
    proc, _, rollout = linked
    other = tmp_path / "other"
    other.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(other)
    _process(proc, 4, str(alias), rollout)
    assert quota._find_codex_rollouts(4) == ()


def test_a_relative_home_is_not_resolved_against_this_process(linked, monkeypatch) -> None:
    proc, link, rollout = linked
    monkeypatch.chdir(link.parent)
    _process(proc, 4, link.name, rollout)
    assert quota._find_codex_rollouts(4) == ()
