# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The documents state how the watcher behaves."""

from pathlib import Path

import pytest

from agent_while_true.providers.claude import VERIFIED_VERSIONS

ROOT = Path(__file__).resolve().parent.parent


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


USAGE = "docs/USAGE.md"
ARCHITECTURE = "docs/ARCHITECTURE.md"

STATED = [
    # Quota.
    (USAGE, "including by a token refresh"),
    (USAGE, "`reset-not-confirmed`"),
    (USAGE, "0s to 24h"),
    (USAGE, "1 to 1000"),
    (USAGE, "`LOG_FILE` may be relative"),
    (USAGE, "A relative `XDG_STATE_HOME`, `XDG_CONFIG_HOME` or `XDG_RUNTIME_DIR` is ignored"),
    (USAGE, "Configuration error"),
    (USAGE, "a dangling link"),
    # Command line.
    (USAGE, "`--config PATH`"),
    (USAGE, "`--log-file PATH`"),
    (USAGE, "`run --reset-grace"),
    (USAGE, "`--verbose`"),
    (USAGE, "`--allow-root`"),
    (USAGE, "is discarded and cannot answer it"),
    (USAGE, "`Ctrl+C` quits it like `q`"),
    (USAGE, "retries it every 5 seconds"),
    (USAGE, "`control_unavailable`"),
    (USAGE, "`view_unavailable`"),
    (USAGE, "begins no further phase of the scan"),
    (USAGE, "attaches to a background service"),
    (USAGE, "An attached dashboard still animates"),
    # Permission prompts and vetoes.
    (USAGE, "`xargs rm`"),
    (USAGE, "`rm -rf ..`"),
    (USAGE, "`cd ~/project && rm"),
    (USAGE, "`cd /home/user/project && rm"),
    (USAGE, "`<.env`"),
    (USAGE, "`$CODEX_HOME/config.toml`"),
    (USAGE, "`$CLAUDE_CONFIG_DIR/settings.json`"),
    (USAGE, "`.codex*/rules`"),
    (USAGE, "`pnpm -r publish`"),
    (USAGE, "`docker build --push`"),
    (USAGE, "`gh pr -R owner/repo merge`"),
    (USAGE, "`system-path`"),
    (USAGE, "`../../etc/hosts`"),
    (USAGE, "once per box and reason"),
    (USAGE, "`patterns=`"),
    (USAGE, "`process-identity-changed`"),
    (USAGE, "`not-automatable:<reason>`"),
    # Retries and saved history.
    (USAGE, "time is missing or unreadable"),
    (USAGE, "removed together"),
    (USAGE, "do not count towards `MAX_RESUME_ATTEMPTS`"),
    (ARCHITECTURE, "serves it whenever it is free"),
    (ARCHITECTURE, "only a refused connection or a missing file"),
    (ARCHITECTURE, "retries the view socket every 5 seconds"),
    (ARCHITECTURE, "with and without the continuation backslash"),
    (ARCHITECTURE, "a second approval title"),
    (ARCHITECTURE, "always `APPROVAL_PENDING` without a reset time"),
    (ARCHITECTURE, "more than 180 days ahead"),
    (ARCHITECTURE, "whole-window reread"),
    (ARCHITECTURE, "logged once per box and reason"),
    (ARCHITECTURE, "A raised resume send spends one attempt"),
    (ARCHITECTURE, "settled on the episode that reserved it"),
    ("AGENTS.md", "one whole-window reread"),
    ("README.md", "| Observe | `run --standalone --observe` |"),
    ("docs/DEVELOPMENT.md", "exits 1 if any failed"),
    ("fullAutoMode.sh", "opening a dashboard that does not type"),
]

WITHDRAWN = [
    (USAGE, "separates scans with a blank line"),
    (USAGE, "current Claude Code release"),
    (ARCHITECTURE, "for its whole run"),
    (ARCHITECTURE, "stays unsettled and is never repeated blindly"),
    (ARCHITECTURE, "nothing drawn or read"),
    ("docs/DEVELOPMENT.md", "first failing check"),
    ("fullAutoMode.sh", "keys act on that watcher;"),
]


@pytest.mark.parametrize(("name", "statement"), STATED)
def test_document_states(name: str, statement: str) -> None:
    assert statement in _text(name)


@pytest.mark.parametrize(("name", "claim"), WITHDRAWN)
def test_document_no_longer_claims(name: str, claim: str) -> None:
    assert claim not in _text(name)


def test_auto_yes_names_the_one_verified_claude_release() -> None:
    usage = _text(USAGE)

    assert f"validated against Claude Code {VERIFIED_VERSIONS[0]}" in usage
    assert "OPEN_ISSUES.md#f10-and-f11" in usage
