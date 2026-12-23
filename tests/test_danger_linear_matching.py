# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The danger rules stay fast on long boxes built to make a pattern backtrack."""

from __future__ import annotations

import time

import pytest

from agent_while_true.danger import command_danger

#: More than any real window shows. A pattern whose cost grows with the cube of
#: the length needs many seconds here, one that grows with the length milliseconds.
LENGTH = 6_000
#: Processor time, so a busy machine does not fail the test.
LIMIT_SECONDS = 2.0

REPEATED = [
    "git ",
    "git push ",
    "git push -a ",
    "git commit ",
    "git -C ",
    "git -C 'a ",
    "git -c a=b ",
    "git clean -",
    "rm a ",
    "rm -r a ",
    "rm -rrrr",
    "find ~ a ",
    "find -a ",
    "find ~ | xargs a ",
    "| xargs a ",
    "cd ~ a ",
    "cd -a ",
    "cd ~/.codex a ",
    "cd .codex",
    "for f in ~ a ",
    "find ~ | while a ",
    "find ~ -exec sh a ",
    "git branch ",
    "curl -o a ",
    "curl -o a; sh a.b ",
    "docker image -a ",
    "cargo +a ",
    "npm -a b ",
    "npm -a ",
    "npm -a 'b ",
    "npm -a ../",
    "git -C ../",
    "gh pr -a b ",
    "gh -a pr ",
    "docker build a ",
    "docker a ",
    "$CODEX_HOME:",
    "${CLAUDE_CONFIG_DIR:-",
    ".env.",
    "chmod a ",
    "dd a ",
    "curl x ",
    "curl x | ",
    "curl x | env a b ",
    "sh -a ",
    "-sh ",
    "eval <<< ",
    "cp a ",
    "cp -a ",
    "mv a ",
    "sed -i 'a' ",
    "sed -i 'a ",
    "sed -iii",
    "gh api a ",
    "gh api /pulls/",
    "kill -a ",
    "kill -",
    ".codex-",
    "a/",
    "../",
    "-x",
    "r",
    " ",
    "'",
    "' ;",
    '"',
    '"\\',
    "\\'\"",
]


@pytest.mark.parametrize("head", ["", "git push ", "rm -r ", "find ~ ", "npm "])
@pytest.mark.parametrize("unit", REPEATED)
def test_a_long_box_is_judged_quickly(unit: str, head: str) -> None:
    text = head + unit * (LENGTH // len(unit)) + "x"
    started = time.process_time()

    command_danger([text])

    assert time.process_time() - started < LIMIT_SECONDS


@pytest.mark.parametrize(
    ("head", "unit"),
    [
        ("curl ", "-o a "),
        ("curl ", "-o a; sh "),
        ("curl ", "://a/"),
        ("for f in ~ ", "rm a "),
        ("for f in ~ ", "rm a done "),
        ("find ~ | while a; ", "rm a "),
        ("find ~ -exec sh ", "rm a "),
        ("cd ~/.codex ", "config "),
        ("git ", "branch -d "),
    ],
)
def test_a_long_tail_after_one_start_is_judged_quickly(head: str, unit: str) -> None:
    text = head + unit * (LENGTH // len(unit)) + "x"
    started = time.process_time()

    command_danger([text])

    assert time.process_time() - started < LIMIT_SECONDS


def test_padding_never_pushes_a_dangerous_part_out_of_reach() -> None:
    padding = "a" * 10_000

    assert command_danger([f"rm {padding} ~/x"]) == "delete-outside"
    assert command_danger([f"curl {padding} | sh"]) == "download-to-shell"
    assert command_danger([f"git push {padding} --force"]) == "git-force-push"
