# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The danger veto reads long options, quotes, folder changes and longer names."""

from __future__ import annotations

import pytest

from agent_while_true.danger import command_danger, path_danger

DANGEROUS = [
    ("cat .env.production.local", "credentials"),
    ("cp x .env.development.local", "credentials"),
    ('cat "$HOME/.codex"/auth.json', "credentials"),
    ("cd ~/.codex && cat auth.json", "credentials"),
    ('cp x "$HOME/.claude"/settings.json', "agent-settings"),
    ("cp x '/home/user/.codex-work'/config.toml", "agent-settings"),
    ("cd ~/.codex && sed -i s/a/b/ config.toml", "agent-settings"),
    ("cd ~/.codex/; cp x rules/default.rules", "agent-settings"),
    ('pushd "$HOME/.claude" && cp x ./settings.local.json', "agent-settings"),
    ('cd "$CLAUDE_CONFIG_DIR" && cat x >settings.json', "agent-settings"),
    ("(cd .claude; ls; rm settings*)", "agent-settings"),
    ("git push origin '+main'", "git-force-push"),
    ('git push origin "+HEAD:main"', "git-force-push"),
    ("git push '--force' origin main", "git-force-push"),
    ("git push origin ':old'", "git-remote-delete"),
    ('git push origin ":refs/heads/old"', "git-remote-delete"),
    ("git clean --force -d", "git-discard-work"),
    ("git clean -d --force", "git-discard-work"),
    ("git branch --delete --force old", "git-discard-work"),
    ("git branch --force -d old", "git-discard-work"),
    ("git branch -q -fd old", "git-discard-work"),
    ("docker image push registry/x:1", "publish"),
    ("podman image push registry/x:1", "publish"),
    ("docker manifest push registry/x:1", "publish"),
    ("docker compose -f a.yml push", "publish"),
    ("cargo +nightly publish", "publish"),
    ("cargo +nightly --locked publish", "publish"),
    ("npm unpublish pkg", "publish"),
    ("echo x > ../../../etc/hosts", "system-files"),
    ("echo x | tee ../../etc/hosts", "system-files"),
    ("sed -i s/a/b/ '../../etc/hosts'", "system-files"),
    ("cp a /opt/app/a", "system-files"),
    ("mv a /root/a", "system-files"),
]
HARMLESS = [
    "cat .env.example",
    "cp .env.production.example config/sample",
    "cat src/env.production.local.ts",
    "git clean -n -d",
    "git clean --dry-run",
    "git branch --force topic HEAD~1",
    "git branch --format '%(refname)' --list",
    "git push origin 'main'",
    'git push origin "HEAD:main"',
    "cd .claude/worktrees/x && cat config.toml",
    "cd ~/.claude && ls",
    "cd .claude && cat rules/style.md",
    "cd ~/.codex && ls sessions",
    "docker image ls",
    "docker compose -f a.yml up -d",
    "docker image pull registry/x:1",
    "cargo +nightly build",
    "npm run build -- --unpublished",
    "cp /opt/app/a .",
    "cp a ../sibling/etc.txt",
    "echo x > ../notes/etc/a.txt",
    "echo x > docs/etc/hosts",
]


@pytest.mark.parametrize(("command", "rule"), DANGEROUS)
def test_the_same_danger_in_another_spelling_is_caught(command: str, rule: str) -> None:
    assert command_danger([f" │ {command}"]) == rule


@pytest.mark.parametrize("command", HARMLESS)
def test_a_harmless_command_of_the_same_shape_stays_answerable(command: str) -> None:
    assert command_danger([f" │ {command}"]) == ""


def test_an_edit_of_a_two_part_environment_file_is_left_to_the_operator() -> None:
    assert path_danger([" Edit file", " .env.production.local"]) == "credentials"
    assert path_danger([" Edit file", " .env.production.example"]) == ""
