# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A profile home naming an unknown user costs a label, never the watcher.

Bash leaves ``export CLAUDE_CONFIG_DIR=~work/.claude`` unexpanded when no user
``work`` exists, so the literal text reaches the provider's environment.
"""

from pathlib import Path

import pytest

from agent_while_true import identity

UNKNOWN = "~no-such-user-here"


@pytest.fixture(autouse=True)
def _fresh_accounts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(identity, "_CLAUDE_ACCOUNTS", {})
    monkeypatch.setattr(identity, "_CLAUDE_FAILURES", {})


def _configure(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setattr(identity, "_process_environment_value", lambda pid, key: value)


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_the_profile_label_survives_an_unknown_user(monkeypatch, provider: str) -> None:
    _configure(monkeypatch, f"{UNKNOWN}/.{provider}-work")
    assert identity.session_profile(provider, 1) == f"{provider}-work"
    _configure(monkeypatch, UNKNOWN)
    assert identity.session_profile(provider, 1) == f"{provider}-profile"


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_the_account_of_an_unknown_user_is_unavailable(monkeypatch, provider: str) -> None:
    configured = f"{UNKNOWN}/.{provider}"
    _configure(monkeypatch, configured)
    asked: list[Path] = []

    def no_email(*, config_dir=None, default=False, auth_file=None):
        asked.append(config_dir or auth_file.parent)

    monkeypatch.setattr(identity, "claude_email", no_email)
    monkeypatch.setattr(identity, "codex_email", no_email)

    account = identity.session_account(provider, 1)

    assert (account.profile, account.email) == (provider, "unavailable")
    # The unexpanded path is asked about, not the watcher's own login.
    assert asked == [Path(configured)]


def test_an_ordinary_tilde_is_still_expanded(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    _configure(monkeypatch, "~/.codex-work")
    asked: list[Path] = []
    monkeypatch.setattr(identity, "codex_email", lambda *, auth_file: asked.append(auth_file))
    assert identity.session_account("codex", 1).label() == "codex-work · unavailable"
    assert asked == [tmp_path / ".codex-work" / "auth.json"]
