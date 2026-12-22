# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The configuration file: a named one must exist, and the written one is the default."""

import io
from pathlib import Path

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, load


@pytest.mark.parametrize("command", ["config", "status", "quota", "doctor", "logs", "summary"])
def test_a_named_config_that_does_not_exist_is_an_error(tmp_path: Path, command: str) -> None:
    out = io.StringIO()
    missing = tmp_path / "saef.conf"
    assert cli.main(["--config", str(missing), command], stream=out) == cli.EXIT_ERROR
    assert out.getvalue() == f"Configuration error: {missing}: no such file\n"


@pytest.mark.parametrize("arguments", [["run", "--auto"], []])
def test_nothing_is_watched_with_a_mistyped_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    def forbidden(*args: object) -> int:
        pytest.fail("a watcher started without the configuration it was given")

    monkeypatch.setattr(cli, "command_run", forbidden)
    argv = ["--config", str(tmp_path / "typo"), *arguments]
    assert cli.main(argv, stream=io.StringIO()) == cli.EXIT_ERROR


def test_a_directory_is_not_a_config_file(tmp_path: Path) -> None:
    argv = ["--config", str(tmp_path), "config"]
    assert cli.main(argv, stream=io.StringIO()) == cli.EXIT_ERROR


def test_init_creates_the_named_config(tmp_path: Path) -> None:
    path = tmp_path / "new" / "config"
    assert cli.main(["--config", str(path), "init"], stream=io.StringIO()) == cli.EXIT_OK
    assert cli.main(["--config", str(path), "config"], stream=io.StringIO()) == cli.EXIT_OK


def test_the_default_config_may_be_absent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert cli.main(["config"], stream=io.StringIO()) == cli.EXIT_OK


def test_the_written_config_changes_no_default(tmp_path: Path) -> None:
    """Running init must leave the tool behaving as it did without a file."""
    path = tmp_path / "config"
    path.write_text(cli.DEFAULT_CONFIG_TEMPLATE, encoding="utf-8")
    assert load(config_path=path, environ={}) == Config()


@pytest.mark.parametrize("switch", ["AUTO_YES_AT_START", "ALLOW_CODEX_CAPACITY_RETRY"])
def test_the_written_config_names_every_switch_that_starts_on(switch: str) -> None:
    assert f"\n{switch}=true\n" in cli.DEFAULT_CONFIG_TEMPLATE


def test_the_written_config_does_not_offer_the_human_only_choices() -> None:
    assert "unless you turn it on" not in cli.DEFAULT_CONFIG_TEMPLATE
    assert "human-only" in cli.DEFAULT_CONFIG_TEMPLATE
