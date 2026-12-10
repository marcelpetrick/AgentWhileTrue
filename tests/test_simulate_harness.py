# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scenario runner, its report layout and its simulated world behave as documented."""

import io
from datetime import UTC, datetime
from pathlib import Path

import pytest

from agent_while_true import simulate
from agent_while_true.classify import ProcessClass, classify
from agent_while_true.cli import EXIT_ERROR, EXIT_OK, main
from agent_while_true.quota import Availability


def test_report_layout_numbers_pads_and_marks_a_failure() -> None:
    steps = [simulate.Step(f"step {n}", f"reason-{n}", n // 10) for n in range(1, 11)]
    steps.append(simulate.Step("x" * 50, "long-label", 3))
    result = simulate.Result("demo", "What it shows.", "what it expects", False, steps)
    lines = result.render().split("\n")
    assert lines[:4] == [
        "scenario   demo",
        "about      What it shows.",
        "expects    what it expects",
        "",
    ]
    assert lines[4] == "   1. step 1" + " " * 38 + " -> reason-1 (sent=0)"
    assert lines[13] == "  10. step 10" + " " * 37 + " -> reason-10 (sent=1)"
    assert lines[14] == "  11. " + "x" * 50 + " -> long-label (sent=3)"
    assert lines[15:] == ["", "keystrokes none", "result     FAIL"]


def test_report_without_steps_still_has_its_frame() -> None:
    result = simulate.Result("a", "b", "c", True, sent=[("/S", "\r")])
    assert result.render() == (
        "scenario   a\nabout      b\nexpects    c\n\n\nkeystrokes [('/S', '\\r')]\nresult     PASS"
    )


def test_result_defaults_to_no_steps_and_no_keystrokes() -> None:
    result = simulate.Result("a", "b", "c", True)
    assert result.steps == []
    assert result.sent == []
    assert result.steps is not simulate.Result("d", "e", "f", True).steps


def test_run_uses_a_subdirectory_named_after_the_scenario(tmp_path: Path) -> None:
    simulate.run("observe-mode", tmp_path)
    assert (tmp_path / "observe-mode" / "simulate.log").is_file()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["observe-mode"]


def test_run_without_a_directory_leaves_nothing_behind() -> None:
    result = simulate.run("observe-mode")
    assert result.name == "observe-mode"
    assert result.passed


def test_run_rejects_an_unknown_name(tmp_path: Path) -> None:
    with pytest.raises(KeyError):
        simulate.run("no-such-scenario", tmp_path)


def test_run_all_runs_every_scenario_in_catalogue_order(tmp_path: Path) -> None:
    results = simulate.run_all(tmp_path)
    assert [result.name for result in results] == list(simulate.SCENARIOS)
    assert all(result.passed for result in results)
    assert sorted(path.name for path in tmp_path.iterdir()) == sorted(simulate.SCENARIOS)


def test_catalogue_pairs_each_name_with_its_report_description() -> None:
    catalogue = simulate.catalogue()
    assert [name for name, _ in catalogue] == list(simulate.SCENARIOS)
    assert dict(catalogue)["reset-and-resume"] == (
        "The ordinary happy path: the window resets after 30 seconds and the session continues."
    )
    assert dict(catalogue)["observe-mode"] == simulate.run("observe-mode").description


def test_cli_lists_every_scenario_in_aligned_columns() -> None:
    out = io.StringIO()
    assert main(["simulate"], stream=out) == EXIT_OK
    lines = out.getvalue().split("\n")
    assert lines[0] == "Available scenarios:"
    assert lines[-1] == ""
    assert lines[1:-1] == [
        f"  {name:<31} {description}" for name, description in simulate.catalogue()
    ]
    # A name longer than the column pushes its description right instead of truncating.
    assert lines[1] == (
        "  claude-approval-capture-boundary A normal terminal tail can clip a complete,"
        " already-tested permission frame."
    )
    assert lines[5].startswith("  quota-cache-invalidation        File-version caching")


def test_cli_all_prints_one_padded_pass_line_per_scenario() -> None:
    out = io.StringIO()
    assert main(["simulate", "--all"], stream=out) == EXIT_OK
    assert out.getvalue() == "".join(f"{name:<31} PASS\n" for name in simulate.SCENARIOS)


def test_cli_prints_one_report_and_a_trailing_newline() -> None:
    out = io.StringIO()
    assert main(["simulate", "observe-mode"], stream=out) == EXIT_OK
    assert out.getvalue() == simulate.run("observe-mode").render() + "\n"


def test_cli_names_an_unknown_scenario() -> None:
    out = io.StringIO()
    assert main(["simulate", "no-such-thing"], stream=out) == EXIT_ERROR
    assert out.getvalue() == "Unknown scenario: no-such-thing\n"


def test_simulated_clock_moves_wall_and_monotonic_time() -> None:
    clock = simulate._Clock()
    assert clock.wall == datetime(2026, 9, 5, 19, 30, tzinfo=UTC)
    assert clock.monotonic == 1000.0
    clock.advance(90)
    assert clock.wall == datetime(2026, 9, 5, 19, 31, 30, tzinfo=UTC)
    assert clock.monotonic == 1090.0
    clock.suspend(3600)
    assert clock.wall == datetime(2026, 9, 5, 20, 31, 30, tzinfo=UTC)
    assert clock.monotonic == 1091.0
    assert clock.wall.tzinfo is simulate.START.tzinfo


def test_simulated_quota_reports_fresh_stale_and_unknown_snapshots() -> None:
    clock = simulate._Clock()
    quota = simulate._Quota(clock=clock, provider="codex")
    fresh = quota.snapshot(pid=1)
    assert (fresh.provider, fresh.availability, fresh.source) == (
        "codex",
        Availability.AVAILABLE,
        "simulated",
    )
    assert fresh.observed_at == clock.wall
    assert fresh.windows == ()
    quota.fresh = False
    quota.availability = Availability.EXHAUSTED
    stale = quota.snapshot()
    assert stale.observed_at is None
    assert stale.availability is Availability.EXHAUSTED
    quota.availability = Availability.UNKNOWN
    missing = quota.snapshot()
    assert (missing.provider, missing.availability, missing.source, missing.note) == (
        "codex",
        Availability.UNKNOWN,
        "simulated",
        "simulated-unavailable",
    )
    assert missing.observed_at is None


def test_simulated_processes_are_classified_as_their_provider() -> None:
    processes = simulate._Processes()
    claude = processes.agent(10)
    codex = processes.agent(11, provider="codex", start_time=222)
    shell = processes.shell(12)
    assert claude.identity == simulate.ProcessIdentity(10, 111, "pts/3", simulate.CLAUDE_EXE)
    assert (claude.ppid, claude.comm, claude.cmdline) == (1, "claude", ("claude", "--resume"))
    assert codex.identity == simulate.ProcessIdentity(11, 222, "pts/3", simulate.CODEX_EXE)
    assert (codex.comm, codex.cmdline) == ("codex", (simulate.CODEX_EXE, "resume"))
    assert shell.identity == simulate.ProcessIdentity(12, 777, "pts/3", "/usr/bin/zsh")
    assert (shell.ppid, shell.comm, shell.cmdline) == (1, "zsh", ("zsh",))
    for info in (claude, codex, shell):
        assert info.cwd == "/home/user/project"
        assert info.environ_keys == frozenset({"HOME"})
    assert classify(claude).process_class is ProcessClass.CLAUDE
    assert classify(codex).process_class is ProcessClass.CODEX
    assert classify(shell).process_class is ProcessClass.SHELL
    assert classify(claude).automatable
    assert classify(codex).automatable
    assert not classify(shell).automatable
    assert processes.inspect(11) is codex
    assert processes.identify(12) == shell.identity
    assert processes.inspect(13) is None
    assert processes.identify(13) is None


def test_simulated_world_selects_its_one_agent_session(tmp_path: Path) -> None:
    world = simulate._world(tmp_path, provider="codex")
    ref = world.terminal.ref(simulate.SESSION)
    assert world.terminal.read_visible_text(ref) == simulate.BLOCKED_SCREEN
    assert world.terminal.foreground_pid(ref) == simulate.AGENT_PID
    assert list(world.supervisor.sessions) == [ref.key()]
    assert world.processes.inspect(simulate.AGENT_PID).comm == "codex"
    assert sorted(world.quota) == ["claude", "codex"]
    assert world.quota["codex"].provider == "codex"
    assert world.quota["claude"].provider == "claude"
    world.screen(["changed"])
    assert world.terminal.read_visible_text(ref) == ["changed"]
