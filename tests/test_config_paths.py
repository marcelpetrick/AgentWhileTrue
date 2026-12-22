# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Path settings are absolute, so every process finds the same lock and state."""

from pathlib import Path

import pytest

from agent_while_true.config import ConfigError, load


@pytest.mark.parametrize("key", ["STATE_DIR", "RUNTIME_DIR"])
@pytest.mark.parametrize("value", ["", "  ", "run", "./run", "$AWT_TEST_UNSET/run", "$AWT_EMPTY"])
@pytest.mark.parametrize("origin", ["file", "environment"])
def test_an_empty_or_relative_directory_is_an_error(
    tmp_path: Path, monkeypatch, key: str, value: str, origin: str
) -> None:
    monkeypatch.delenv("AWT_TEST_UNSET", raising=False)
    monkeypatch.setenv("AWT_EMPTY", "")
    path = tmp_path / "config"
    path.write_text(f"{key}={value}\n" if origin == "file" else "", encoding="utf-8")
    environ = {f"AGENT_WHILE_TRUE_{key}": value} if origin == "environment" else {}
    with pytest.raises(ConfigError, match=f"{key}: needs an absolute path"):
        load(config_path=path, environ=environ)


def test_an_empty_log_file_is_an_error_but_a_relative_one_is_not(tmp_path: Path) -> None:
    missing = tmp_path / "none"
    with pytest.raises(ConfigError, match="LOG_FILE: needs a path"):
        load(config_path=missing, environ={"AGENT_WHILE_TRUE_LOG_FILE": ""})
    config = load(config_path=missing, environ={}, overrides={"LOG_FILE": "watch.log"})
    assert config.log_file == Path("watch.log")


def test_home_and_variables_are_expanded_before_the_check(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    environ = {
        "AGENT_WHILE_TRUE_STATE_DIR": "~/state",
        "AGENT_WHILE_TRUE_RUNTIME_DIR": "$HOME/run",
    }
    config = load(config_path=tmp_path / "none", environ=environ)
    assert config.resolved_state_dir() == tmp_path / "state"
    assert config.resolved_runtime_dir() == tmp_path / "run"
