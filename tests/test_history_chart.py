# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

import importlib.util
import itertools
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("history_chart", ROOT / "scripts/history_chart.py")
assert _spec is not None
assert _spec.loader is not None
history = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = history
_spec.loader.exec_module(history)


@pytest.mark.parametrize(
    ("path", "area"),
    [
        ("src/agent_while_true/policy.py", "core"),
        ("src/agent_while_true/terminal/konsole.py", "core"),
        ("src/older_name/fsm.py", "core"),
        ("src/agent_while_true/notes.txt", None),
        ("src/agent_while_true/providers/claude.py", "providers"),
        ("src/older_name/providers/codex.py", "providers"),
        ("src/agent_while_true/tui.py", "ui"),
        ("src/agent_while_true/terminal/ui.py", "core"),
        ("tests/test_policy.py", "tests"),
        ("tests/fixtures/screen.txt", "tests"),
        ("scripts/profile_app.py", "tooling"),
        (".github/workflows/release.yml", "tooling"),
        ("systemd/agent-while-true.service", "tooling"),
        ("localPipeline.sh", "tooling"),
        ("pyproject.toml", "tooling"),
        ("Dockerfile", "tooling"),
        ("AGENTS.md", "docs"),
        ("README.md", "docs"),
        ("docs/USAGE.md", "docs"),
        ("docs/project-history/loc-history.svg", None),
        ("docs/project-history/loc-current.md", None),
        ("media/tour.gif", None),
        ("LICENSE", None),
    ],
)
def test_files_are_assigned_to_stable_areas(path: str, area: str | None) -> None:
    assert history.classify(path) == area


def test_line_count_ignores_blank_and_source_comments_but_keeps_markdown_headings() -> None:
    assert history.count_lines("thing.py", b"# comment\n\nvalue = 1\n  # another\n") == 1
    assert history.count_lines("README.md", b"# Heading\n\ntext\n<!-- comment -->\n") == 3


def test_history_reads_unchanged_blobs_once_and_keeps_version(monkeypatch, tmp_path: Path) -> None:
    reads = []

    def git(*args: str, root: Path) -> bytes:
        if args[0] == "rev-list":
            return b"a\nb\n"
        if args[0] == "show":
            return b"2026-01-01T00:00:00+00:00\0subject\n"
        if args[0] == "cat-file":
            reads.append(args[-1])
            return b'__version__ = "1.0.0"\n' if args[-1] == "version" else b"value = 1\n"
        raise AssertionError(args)

    monkeypatch.setattr(history, "_git", git)
    monkeypatch.setattr(
        history,
        "_tree",
        lambda commit, root: [
            ("version", "src/agent_while_true/version.py"),
            ("code", "src/agent_while_true/a.py"),
        ],
    )
    points = history.measure_history(tmp_path)
    assert [point.version for point in points] == ["1.0.0", "1.0.0"]
    assert [point.total for point in points] == [2, 2]
    assert reads == ["version", "code"]


def point(version: str, values: tuple[int, ...], commit: str = "a") -> object:
    lines = {area.key: value for area, value in zip(history.AREAS, values, strict=True)}
    files = {area.key: 1 for area in history.AREAS}
    return history.Point(commit * 40, "2026-10-07", "subject", version, lines, files)


def test_svg_is_deterministic_valid_and_describes_both_axes() -> None:
    points = [point("0.1.0", (10, 2, 5, 8, 3, 2)), point("0.2.0", (20, 4, 8, 18, 6, 4))]
    tag = "agentwhiletrue-v0.1.0"
    first = history.render_svg(points, [(0, tag)])
    assert history.render_svg(points, [(0, tag)]) == first
    ET.fromstring(first)
    assert first.startswith("<!--\nSPDX-FileCopyrightText:")
    assert "Lines of code per area" in first
    assert "test / product-code ratio" in first
    assert f"release {tag}" in first
    assert ">v0.1.0</text>" in first
    assert "v0.2.0" in first


def test_crowded_release_labels_keep_their_distance() -> None:
    points = [point(f"0.{n}.0", (n, 1, 1, 1, 1, 1), str(n % 10)) for n in range(100)]
    releases = [(n, f"agentwhiletrue-v0.{n}.0") for n in range(99)]
    svg = history.render_svg(points, releases)
    assert svg.count('stroke="#cf222e" stroke-width="0.8"') == 99
    labels = [
        float(match) for match in re.findall(r'<text x="([\d.]+)" y="47" text-anchor="middle"', svg)
    ]
    assert 1 < len(labels) < 99
    assert all(b - a >= history.RELEASE_LABEL_GAP for a, b in itertools.pairwise(labels))
    assert max(labels) <= 72 + 828 - history.RELEASE_LABEL_GAP


def test_a_tag_on_head_does_not_change_the_stable_current_marker(monkeypatch) -> None:
    points = [point("0.1.0", (1, 1, 1, 1, 1, 1)), point("0.2.0", (2, 2, 2, 2, 2, 2), "b")]

    def git(*args: str, root: Path) -> bytes:
        if args[0] == "tag":
            assert args[2] == "agentwhiletrue-v*"
            return b"agentwhiletrue-v0.1.0\nagentwhiletrue-v0.2.0\n"
        return (points[0].commit if args[-1].endswith("v0.1.0") else points[1].commit).encode()

    monkeypatch.setattr(history, "_git", git)
    assert history.release_positions(points) == [(0, "agentwhiletrue-v0.1.0")]


def test_current_table_adds_up_and_reports_the_test_ratio() -> None:
    text = history.render_current(point("0.2.0", (10, 5, 15, 30, 5, 5)))
    assert "**70**" in text
    assert "**1.00x**" in text
    assert "`terminal UI`" in text
    assert "`provider recognizers`" in text


def test_a_version_file_without_a_version_keeps_the_last_known_one(monkeypatch, tmp_path) -> None:
    def git(*args: str, root: Path) -> bytes:
        if args[0] == "rev-list":
            return b"a\n"
        if args[0] == "show":
            return b"2026-01-01T00:00:00+00:00\0subject\n"
        return b'__version__ = "0.1.0"\n' if args[-1] == "v" else b"nothing here\n"

    monkeypatch.setattr(history, "_git", git)
    monkeypatch.setattr(
        history,
        "_tree",
        lambda commit, root: [
            ("v", "src/older_name/version.py"),
            ("i", "src/older_name/__init__.py"),
        ],
    )
    assert [point.version for point in history.measure_history(tmp_path)] == ["0.1.0"]


def test_every_pipeline_workflow_checks_out_the_full_history() -> None:
    for name in ("quality.yml", "release.yml"):
        workflow = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
        assert "fetch-depth: 0" in workflow, name


def test_the_canonical_pipeline_checks_the_chart_in_a_complete_clone() -> None:
    pipeline = (ROOT / "localPipeline.sh").read_text(encoding="utf-8")
    assert "scripts/history_chart.py --check" in pipeline
    assert "--is-shallow-repository" in pipeline
