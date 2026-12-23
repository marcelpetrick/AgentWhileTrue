# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A native Codex child confirms a Codex launcher; alone it names nobody."""

import pytest

from agent_while_true import classify as classify_module
from agent_while_true.classify import Classification, Confidence, ProcessClass, classify

CLAUDE_EXE = "/home/user/.local/share/claude/versions/2.1.341"
CODEX_SCRIPT = "/usr/lib/node_modules/@openai/codex/bin/codex.js"


@pytest.fixture(autouse=True)
def _codex_child(monkeypatch) -> None:
    """Every process in this file has started a native Codex binary."""
    monkeypatch.setattr(classify_module, "_child_comms", lambda pid: ("codex",))


def test_claude_running_codex_as_a_tool_server_stays_claude(info_factory) -> None:
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("claude",))
    assert classify(info) == Classification(
        ProcessClass.CLAUDE,
        Confidence.HIGH,
        ("comm=claude", "argv0=claude", "exe-under-claude-versions"),
        blocker=None,
    )


def test_a_codex_child_does_not_raise_weak_claude_evidence(info_factory) -> None:
    info = info_factory(comm="claude", exe="/opt/x", cmdline=("x",))
    result = classify(info)
    assert result.confidence is Confidence.LOW
    assert not result.automatable


def test_a_conflict_in_the_process_itself_still_refuses(info_factory) -> None:
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("codex",))
    result = classify(info)
    assert result.process_class is ProcessClass.UNKNOWN
    assert result.blocker == "ambiguous-provider-evidence"
    assert not result.automatable


@pytest.mark.parametrize(
    ("comm", "blocker"),
    [("zsh", "idle-shell"), ("node", "not-an-agent-process"), ("htop", "unrecognised-process")],
)
def test_a_codex_child_alone_does_not_make_its_parent_codex(info_factory, comm, blocker) -> None:
    result = classify(info_factory(comm=comm, exe=f"/usr/bin/{comm}", cmdline=(comm,)))
    assert result.process_class is not ProcessClass.CODEX
    assert result.blocker == blocker


@pytest.mark.parametrize("runtime", ["node", "bun"])
def test_the_child_still_confirms_the_published_launcher(info_factory, runtime) -> None:
    info = info_factory(comm=runtime, exe=f"/usr/bin/{runtime}", cmdline=(runtime, CODEX_SCRIPT))
    result = classify(info)
    assert result.signals == ("node-shim-script=codex.js", "native-child=codex")
    assert result.automatable
