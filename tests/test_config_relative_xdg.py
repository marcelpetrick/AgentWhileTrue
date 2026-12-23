# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A relative XDG directory is ignored, so every process finds the same lock and state."""

from pathlib import Path

import pytest

from agent_while_true.config import Config, default_config_path

RELATIVE = ["state", "./state", "~/state"]


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize("value", RELATIVE)
def test_a_relative_state_home_is_ignored(home: Path, monkeypatch, value: str) -> None:
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", value)
    expected = home / ".local/state/agent-while-true"
    assert Config().resolved_state_dir() == expected
    assert Config().resolved_runtime_dir() == expected


@pytest.mark.parametrize("value", RELATIVE)
def test_a_relative_runtime_directory_is_ignored(home: Path, monkeypatch, value: str) -> None:
    monkeypatch.setenv("XDG_RUNTIME_DIR", value)
    monkeypatch.setenv("XDG_STATE_HOME", str(home / "state"))
    assert Config().resolved_runtime_dir() == home / "state/agent-while-true"


@pytest.mark.parametrize("value", RELATIVE)
def test_a_relative_config_home_is_ignored(home: Path, monkeypatch, value: str) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", value)
    assert default_config_path() == home / ".config/agent-while-true/config"
