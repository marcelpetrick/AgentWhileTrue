# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Undecodable output of the account lookup is an unavailable account, not a crash."""

from pathlib import Path

from agent_while_true import identity


def test_undecodable_account_output_is_unavailable(tmp_path: Path, monkeypatch) -> None:
    executable = tmp_path / "claude"
    executable.write_text("#!/bin/sh\nprintf '\\377\\376'\n")
    executable.chmod(0o755)
    monkeypatch.setattr(identity.shutil, "which", lambda name: str(executable))
    assert identity.claude_email() is None
