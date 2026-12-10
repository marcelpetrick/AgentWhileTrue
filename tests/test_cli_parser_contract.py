# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pin the command-line interface: program name, every option, its default, type and help."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from agent_while_true.cli import build_parser
from agent_while_true.version import __version__

DESCRIPTION = (
    "Supervise Codex CLI and Claude Code sessions in KDE Konsole and resume "
    "them safely once a usage window resets."
)

HELP = "show this help message and exit"

TOP_LEVEL = [
    ("_HelpAction", ["-h", "--help"], "help", argparse.SUPPRESS, None, None, HELP),
    ("_StoreAction", ["--config"], "config", None, Path, None, "path to the config file"),
    ("_StoreAction", ["--log-file"], "log_file", None, Path, None, "override the log file"),
    (
        "_StoreTrueAction",
        ["--allow-root"],
        "allow_root",
        False,
        None,
        None,
        "permit running as root (diagnostics only)",
    ),
    ("_StoreTrueAction", ["--verbose"], "verbose", False, None, None, "also log to stderr"),
]

SUBCOMMAND_HELP = {
    "run": "watch selected sessions (default)",
    "status": "list Konsole sessions and how they classify",
    "quota": "show provider availability, errors and reset times",
    "doctor": "check whether this environment is supported",
    "init": "write a default config file",
    "config": "show the effective configuration",
    "logs": "show persisted action and state history",
    "summary": "summarize retained operational events",
    "simulate": "run a built-in safety scenario against a simulated terminal",
}

SUBCOMMAND_OPTIONS = {
    "run": [
        (
            "_StoreTrueAction",
            ["--observe"],
            "observe",
            False,
            None,
            None,
            "never send input; report what would happen",
        ),
        ("_StoreTrueAction", ["--ask"], "ask", False, None, None, "ask before resuming a session"),
        (
            "_StoreTrueAction",
            ["--auto"],
            "auto",
            False,
            None,
            None,
            "resume automatically where permitted",
        ),
        (
            "_StoreAction",
            ["--reset-grace"],
            "reset_grace",
            None,
            None,
            None,
            "extra wait after a reset, e.g. 90s",
        ),
        (
            "_StoreAction",
            ["--scan-interval"],
            "scan_interval",
            None,
            None,
            None,
            "terminal scan interval",
        ),
        (
            "_StoreTrueAction",
            ["--all"],
            "all",
            False,
            None,
            None,
            "watch every detected agent without prompting",
        ),
        (
            "_StoreTrueAction",
            ["--once"],
            "once",
            False,
            None,
            None,
            "run a single tick and exit (useful in scripts)",
        ),
        (
            "_StoreTrueAction",
            ["--no-fzf"],
            "no_fzf",
            False,
            None,
            None,
            "never use fzf even when it is installed",
        ),
        (
            "_StoreTrueAction",
            ["--no-color"],
            "no_color",
            False,
            None,
            None,
            "disable dashboard colors",
        ),
        (
            "_StoreTrueAction",
            ["--standalone"],
            "standalone",
            False,
            None,
            None,
            "start a separate watcher even when the background service is running",
        ),
    ],
    "status": [],
    "quota": [],
    "doctor": [],
    "init": [],
    "config": [],
    "logs": [
        ("_StoreAction", ["-n", "--lines"], "lines", 40, int, None, "how many lines to show"),
        (
            "_StoreTrueAction",
            ["--raw"],
            "raw",
            False,
            None,
            None,
            "show original structured records",
        ),
    ],
    "summary": [
        (
            "_StoreAction",
            ["--days"],
            "days",
            1,
            int,
            (1, 7),
            "rolling report window (default: 1 day)",
        ),
    ],
    "simulate": [
        (
            "_StoreAction",
            [],
            "scenario",
            None,
            None,
            None,
            "scenario name; omit to list the available ones",
        ),
        ("_StoreTrueAction", ["--all"], "run_all", False, None, None, "run every scenario"),
    ],
}


def _describe(action: argparse.Action) -> tuple[object, ...]:
    return (
        type(action).__name__,
        action.option_strings,
        action.dest,
        action.default,
        action.type,
        action.choices,
        action.help,
    )


def _subparsers(parser: argparse.ArgumentParser) -> argparse._SubParsersAction:
    (action,) = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    return action


def test_top_level_parser_identity_and_options() -> None:
    parser = build_parser()
    assert parser.prog == "agent-while-true"
    assert parser.description == DESCRIPTION
    described = [
        _describe(a)
        for a in parser._actions
        if not isinstance(a, argparse._SubParsersAction | argparse._VersionAction)
    ]
    assert described == TOP_LEVEL


def test_version_option_prints_product_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        build_parser().parse_args(["--version"])
    assert raised.value.code == 0
    assert capsys.readouterr().out == f"Agent While True {__version__}\n"


def test_subcommands_and_their_help() -> None:
    action = _subparsers(build_parser())
    assert action.dest == "command"
    assert {choice.dest: choice.help for choice in action._choices_actions} == SUBCOMMAND_HELP
    assert list(action.choices) == list(SUBCOMMAND_HELP)


@pytest.mark.parametrize("name", list(SUBCOMMAND_OPTIONS))
def test_subcommand_options(name: str) -> None:
    sub = _subparsers(build_parser()).choices[name]
    assert sub.prog == f"agent-while-true {name}"
    described = [_describe(a) for a in sub._actions[1:]]
    assert described == SUBCOMMAND_OPTIONS[name]


def test_no_subcommand_leaves_command_unset() -> None:
    args = build_parser().parse_args([])
    assert args.command is None
    assert args.config is None
    assert args.log_file is None
    assert args.allow_root is False
    assert args.verbose is False


@pytest.mark.parametrize(
    "pair", [("--observe", "--ask"), ("--observe", "--auto"), ("--ask", "--auto")]
)
def test_run_modes_are_mutually_exclusive(
    pair: tuple[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as raised:
        build_parser().parse_args(["run", *pair])
    assert raised.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_summary_rejects_unsupported_window(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(["summary", "--days", "3"])
    assert "argument --days: invalid choice: '3'" in capsys.readouterr().err


def test_parsed_values_are_typed() -> None:
    args = build_parser().parse_args(
        ["--config", "a.conf", "--log-file", "b.log", "logs", "-n", "5"]
    )
    assert args.config == Path("a.conf")
    assert args.log_file == Path("b.log")
    assert args.lines == 5
    args = build_parser().parse_args(["simulate", "--all"])
    assert args.run_all is True
    assert args.scenario is None
