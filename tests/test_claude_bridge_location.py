# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Claude bridge is read where the status-line proxy writes, whatever STATE_DIR says."""

from agent_while_true import quota
from agent_while_true.quota import ClaudeStatuslineSource


def test_a_custom_state_dir_does_not_move_the_claude_bridge(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    claude = quota.default_sources(tmp_path / "custom")["claude"]
    assert isinstance(claude, ClaudeStatuslineSource)
    assert claude.path == tmp_path / "xdg" / "agent-while-true" / "quota" / "claude.json"


def test_an_unset_or_empty_state_home_means_the_proxy_default(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    expected = tmp_path / ".local/state/agent-while-true/quota/claude.json"
    monkeypatch.setenv("XDG_STATE_HOME", "")
    empty = quota.default_sources()["claude"]
    monkeypatch.delenv("XDG_STATE_HOME")
    unset = quota.default_sources()["claude"]
    assert isinstance(empty, ClaudeStatuslineSource)
    assert isinstance(unset, ClaudeStatuslineSource)
    assert (empty.path, unset.path) == (expected, expected)
