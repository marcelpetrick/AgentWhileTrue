# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A configuration file that is there but unusable is an error, never the defaults."""

import io
import os
from pathlib import Path

import pytest

from agent_while_true import cli
from agent_while_true.config import Config, ConfigError, load


@pytest.fixture
def default_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "agent-while-true" / "config"
    path.parent.mkdir()
    return path


def _refused(path: Path, reason: str) -> None:
    with pytest.raises(ConfigError) as caught:
        load(environ={}, overrides={"MODE": "auto"})
    assert str(caught.value) == f"{path}: {reason}"


def test_a_missing_default_file_means_the_defaults(default_file: Path) -> None:
    assert load(environ={}) == Config()
    default_file.parent.rmdir()
    assert load(environ={}) == Config()


def test_a_working_link_is_read(default_file: Path, tmp_path: Path) -> None:
    (tmp_path / "dotfile").write_text("AUTO_YES_AT_START=false\n", encoding="utf-8")
    default_file.symlink_to(tmp_path / "dotfile")
    assert not load(environ={}).auto_yes_at_start


def test_a_dangling_link_is_refused(default_file: Path, tmp_path: Path) -> None:
    default_file.symlink_to(tmp_path / "unmounted" / "config")
    _refused(default_file, "No such file or directory")


def test_a_dangling_link_to_the_folder_is_refused(default_file: Path, tmp_path: Path) -> None:
    default_file.parent.rmdir()
    default_file.parent.symlink_to(tmp_path / "unmounted")
    _refused(default_file, f"{default_file.parent} is a dangling link")


def test_a_directory_in_its_place_is_refused(default_file: Path) -> None:
    default_file.mkdir()
    _refused(default_file, "not a regular file")


def test_a_pipe_in_its_place_is_refused_without_waiting(default_file: Path) -> None:
    os.mkfifo(default_file)
    _refused(default_file, "not a regular file")


@pytest.mark.parametrize("step", ["lstat", "read_text"])
def test_a_file_without_permission_is_refused(
    default_file: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    """The folder may refuse the look at the file, or the file its reading."""
    default_file.write_text("AUTO_YES_AT_START=false\n", encoding="utf-8")

    def denied(*args: object, **kwargs: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, step, denied)
    _refused(default_file, "Permission denied")


def test_a_file_that_is_not_utf8_is_refused_without_quoting_it(default_file: Path) -> None:
    default_file.write_bytes(b"LOG_FILE=/tmp/caf\xe9\n")
    _refused(default_file, "not UTF-8 text")


def test_the_command_line_reports_it_without_a_traceback(default_file: Path) -> None:
    default_file.write_bytes(b"\xff")
    out = io.StringIO()
    assert cli.main(["config"], stream=out) == cli.EXIT_ERROR
    assert out.getvalue() == f"Configuration error: {default_file}: not UTF-8 text\n"


@pytest.mark.parametrize("key", ["STATE_DIR", "RUNTIME_DIR", "LOG_FILE"])
def test_an_unknown_home_directory_is_a_configuration_error(tmp_path: Path, key: str) -> None:
    environ = {f"AGENT_WHILE_TRUE_{key}": "~nosuchuser/x"}
    with pytest.raises(ConfigError, match=f"{key}: cannot find the home directory"):
        load(config_path=tmp_path / "none", environ=environ)
