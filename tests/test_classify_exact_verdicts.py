# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pin the exact classification verdicts: class, confidence, signals and blocker."""

import pytest

from agent_while_true import classify as classify_module
from agent_while_true.classify import Classification, Confidence, ProcessClass, classify

#: The real helpers, captured before the autouse fixture in ``conftest`` stubs them.
_REAL_ANCESTOR_BLOCKER = classify_module._ancestor_blocker
_REAL_DETECT_CONTAINER = classify_module._detect_container
_REAL_CHILD_COMMS = classify_module._child_comms

CLAUDE_EXE = "/home/user/.local/share/claude/versions/2.1.261"
H = Confidence.HIGH
L = Confidence.LOW
N = Confidence.NONE


def test_native_claude_collects_every_independent_signal(info_factory) -> None:
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("claude", "--resume"))
    assert classify(info) == Classification(
        ProcessClass.CLAUDE,
        H,
        ("comm=claude", "argv0=claude", "exe-under-claude-versions"),
        blocker=None,
    )


@pytest.mark.parametrize(
    ("kwargs", "signals"),
    [
        ({"comm": "claude", "exe": "/opt/x", "cmdline": ("x",)}, ("comm=claude",)),
        ({"comm": "x", "exe": "/opt/x", "cmdline": ("/usr/bin/claude",)}, ("argv0=claude",)),
        ({"comm": "x", "exe": CLAUDE_EXE, "cmdline": ("x",)}, ("exe-under-claude-versions",)),
        (
            {"comm": "x", "exe": "/usr/local/bin/claude", "cmdline": ("x",)},
            ("exe-under-claude-versions",),
        ),
        ({"comm": "claude", "exe": "/opt/x", "cmdline": ()}, ("comm=claude",)),
    ],
)
def test_one_claude_signal_alone_is_low_confidence(info_factory, kwargs, signals) -> None:
    result = classify(info_factory(**kwargs))
    assert result == Classification(ProcessClass.CLAUDE, L, signals, blocker=None)
    assert not result.automatable


def test_only_the_first_argument_counts_as_a_claude_launcher(info_factory) -> None:
    info = info_factory(comm="node", exe="/usr/bin/node", cmdline=("node", "--x", "/opt/claude"))
    assert classify(info) == Classification(
        ProcessClass.UNKNOWN, N, ("comm=node",), blocker="not-an-agent-process"
    )


@pytest.mark.parametrize(
    ("kwargs", "signals"),
    [
        ({"comm": "codex", "exe": "/opt/x", "cmdline": ("x",)}, ("comm=codex",)),
        ({"comm": "codex", "exe": "/opt/x", "cmdline": ()}, ("comm=codex",)),
        ({"comm": "x", "exe": "/opt/x", "cmdline": ("/usr/bin/codex",)}, ("argv0=codex",)),
        (
            {"comm": "x", "exe": "/usr/local/bin/codex", "cmdline": ("x",)},
            ("exe-under-openai-codex",),
        ),
        (
            {"comm": "x", "exe": "/lib/@openai/codex/vendor/bin/native", "cmdline": ("x",)},
            ("exe-under-openai-codex",),
        ),
    ],
)
def test_one_codex_signal_alone_is_low_confidence(info_factory, kwargs, signals) -> None:
    result = classify(info_factory(**kwargs))
    assert result == Classification(ProcessClass.CODEX, L, signals, blocker=None)


def test_node_shim_and_native_child_are_both_named(info_factory, monkeypatch) -> None:
    monkeypatch.setattr(
        classify_module, "_child_comms", lambda pid: ("codex",) if pid == 4242 else ()
    )
    info = info_factory(
        pid=4242, comm="node", exe="/usr/bin/node", cmdline=("node", "/x/bin/codex", "resume")
    )
    assert classify(info) == Classification(
        ProcessClass.CODEX, H, ("node-shim-argv=codex", "native-child=codex"), blocker=None
    )


def test_a_genuine_agent_carries_the_ancestor_blocker(info_factory, monkeypatch) -> None:
    monkeypatch.setattr(
        classify_module,
        "_ancestor_blocker",
        lambda info: "remote-ancestor=sshd" if info.ppid == 999 else None,
    )
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("claude",))
    result = classify(info)
    assert result.blocker == "remote-ancestor=sshd"
    assert not result.automatable


def test_contradictory_evidence_lists_both_signal_sets(info_factory) -> None:
    info = info_factory(comm="claude", exe="/opt/x", cmdline=("codex",))
    assert classify(info) == Classification(
        ProcessClass.UNKNOWN,
        N,
        ("comm=claude", "argv0=codex"),
        blocker="ambiguous-provider-evidence",
    )


@pytest.mark.parametrize(
    ("comm", "expected"),
    [
        ("zsh", Classification(ProcessClass.SHELL, H, ("comm=zsh",), blocker="idle-shell")),
        ("nvim", Classification(ProcessClass.EDITOR, H, ("comm=nvim",), blocker="editor")),
        (
            "git",
            Classification(ProcessClass.UNKNOWN, N, ("comm=git",), blocker="not-an-agent-process"),
        ),
        (
            "htop",
            Classification(ProcessClass.UNKNOWN, N, ("comm=htop",), blocker="unrecognised-process"),
        ),
    ],
)
def test_non_agent_verdicts_are_exact(info_factory, comm, expected) -> None:
    assert classify(info_factory(comm=comm, exe=f"/usr/bin/{comm}", cmdline=(comm,))) == expected


def test_a_container_verdict_is_exact(info_factory, monkeypatch) -> None:
    monkeypatch.setattr(
        classify_module,
        "_detect_container",
        lambda info: "container-cgroup" if info.pid == 1000 else None,
    )
    info = info_factory(comm="claude", exe=CLAUDE_EXE, cmdline=("claude",))
    assert classify(info) == Classification(
        ProcessClass.CONTAINER, H, ("container-cgroup",), blocker="container-cgroup"
    )


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"comm": "ssh"}, "ssh-foreground-process"),
        ({"comm": "mosh-client"}, "ssh-foreground-process"),
        ({"environ_keys": frozenset({"SSH_TTY"})}, "ssh-environment-marker"),
        ({"environ_keys": frozenset({"SSH_CONNECTION"})}, "ssh-environment-marker"),
        ({"environ_keys": frozenset({"SSH_CLIENT"})}, "ssh-environment-marker"),
    ],
)
def test_remote_verdicts_are_exact(info_factory, kwargs, reason) -> None:
    assert classify(info_factory(**kwargs)) == Classification(
        ProcessClass.SSH, H, (reason,), blocker=reason
    )


@pytest.mark.parametrize(
    ("kwargs", "klass", "reason"),
    [
        ({"comm": "tmux"}, ProcessClass.TMUX, "tmux-foreground-process"),
        ({"comm": "screen"}, ProcessClass.SCREEN, "screen-foreground-process"),
        ({"environ_keys": frozenset({"TMUX_PANE"})}, ProcessClass.TMUX, "tmux-environment-marker"),
        ({"environ_keys": frozenset({"STY"})}, ProcessClass.SCREEN, "screen-environment-marker"),
    ],
)
def test_multiplexer_verdicts_are_exact(info_factory, kwargs, klass, reason) -> None:
    assert classify(info_factory(**kwargs)) == Classification(klass, H, (reason,), blocker=reason)


def test_an_undecodable_cgroup_is_still_scanned(info_factory, tmp_path, monkeypatch) -> None:
    (tmp_path / "1000").mkdir()
    (tmp_path / "1000" / "cgroup").write_bytes(b"0::/\xff\xfe/docker-abc.scope\n")
    monkeypatch.setattr(classify_module.proc, "PROC", tmp_path)
    monkeypatch.setattr(classify_module, "_CONTAINER_FILES", ())
    assert _REAL_DETECT_CONTAINER(info_factory()) == "container-cgroup"


def test_child_comms_are_read_for_the_given_pid(monkeypatch) -> None:
    monkeypatch.setattr(classify_module.proc, "children", lambda pid: (7,) if pid == 5 else ())
    monkeypatch.setattr(classify_module.proc, "read_comm", lambda pid: f"c{pid}")
    assert _REAL_CHILD_COMMS(5) == ("c7",)


def _ancestry(monkeypatch, chain: dict[int, tuple[str, int]]) -> None:
    monkeypatch.setattr(classify_module.proc, "exists", lambda pid: pid in chain)
    monkeypatch.setattr(classify_module.proc, "read_comm", lambda pid: chain[pid][0])
    monkeypatch.setattr(classify_module.proc, "read_ppid", lambda pid: chain[pid][1])


def test_the_walk_stops_at_init_without_reading_it(info_factory, monkeypatch) -> None:
    _ancestry(monkeypatch, {1: ("tmux", 0)})
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=1)) is None


def test_pid_two_is_still_walked(info_factory, monkeypatch) -> None:
    _ancestry(monkeypatch, {2: ("tmux", 1)})
    assert _REAL_ANCESTOR_BLOCKER(info_factory(ppid=2)) == "nested-terminal-ancestor=tmux"
