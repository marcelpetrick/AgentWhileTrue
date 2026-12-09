# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The badge metrics gate line, branch and mutation results from real reports."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "quality_metrics.py"
_spec = importlib.util.spec_from_file_location("quality_metrics", SCRIPT)
assert _spec is not None
assert _spec.loader is not None
quality_metrics = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(quality_metrics)


def _coverage(tmp_path: Path, lines: tuple[int, int], branches: tuple[int, int]) -> Path:
    report = tmp_path / "coverage.json"
    report.write_text(
        json.dumps(
            {
                "totals": {
                    "covered_lines": lines[0],
                    "num_statements": lines[1],
                    "covered_branches": branches[0],
                    "num_branches": branches[1],
                }
            }
        )
    )
    return report


def _stats(tmp_path: Path, **overrides: int) -> Path:
    stats = {
        "killed": 85,
        "survived": 10,
        "total": 105,
        "no_tests": 3,
        "skipped": 5,
        "suspicious": 0,
        "timeout": 2,
        "check_was_interrupted_by_user": 0,
        "segfault": 0,
    } | overrides
    path = tmp_path / "mutmut-cicd-stats.json"
    path.write_text(json.dumps(stats))
    return path


def test_coverage_gates_lines_and_branches_separately(tmp_path: Path, capsys) -> None:
    out = tmp_path / "artifacts" / "quality-metrics.json"
    report = _coverage(tmp_path, (100, 100), (99, 100))
    arguments = ["coverage", str(report), "--line-min", "100", "--out", str(out)]

    assert quality_metrics.main([*arguments, "--branch-min", "100"]) == 1
    assert "branch coverage 99.0000% is below 100.0%" in capsys.readouterr().err
    assert not out.exists()  # a failed gate publishes nothing

    assert quality_metrics.main([*arguments, "--branch-min", "99"]) == 0
    assert "line coverage 100.00% (100/100), branch coverage 99.00% (99/100)" in (
        capsys.readouterr().out
    )
    metrics = json.loads(out.read_text())
    assert metrics["line_coverage"] == "100.00"
    assert metrics["branch_coverage"] == "99.00"
    assert (metrics["branch_covered"], metrics["branch_total"]) == (99, 100)


def test_line_gate_fails_on_its_own(tmp_path: Path, capsys) -> None:
    report = _coverage(tmp_path, (98, 100), (10, 10))
    out = tmp_path / "metrics.json"
    status = quality_metrics.main(
        ["coverage", str(report), "--line-min", "99", "--branch-min", "99", "--out", str(out)]
    )

    assert status == 1
    assert capsys.readouterr().err.count("is below") == 1


def test_a_shown_percentage_never_rounds_up() -> None:
    metrics = quality_metrics.coverage_metrics(
        {
            "totals": {
                "covered_lines": 99999,
                "num_statements": 100000,
                "covered_branches": 0,
                "num_branches": 0,
            }
        }
    )

    assert metrics["line_coverage"] == "99.99"
    assert metrics["branch_coverage"] == "100.00"  # no branches: nothing missed


def test_mutation_counts_only_killed_mutants_as_detected(tmp_path: Path, capsys) -> None:
    out = tmp_path / "metrics.json"
    out.write_text(json.dumps({"line_coverage": "100.00"}))

    status = quality_metrics.main(
        ["mutation", str(_stats(tmp_path)), "--min", "80", "--out", str(out)]
    )

    assert status == 0
    metrics = json.loads(out.read_text())
    # 85 killed of 100 eligible (105 total minus 5 skipped); the timeouts,
    # survivors and untested mutants all count against the score.
    assert metrics["mutation_score"] == "85.00"
    assert (metrics["mutation_killed"], metrics["mutation_eligible"]) == (85, 100)
    assert metrics["line_coverage"] == "100.00"  # merged, not replaced
    assert "skipped 5)" in capsys.readouterr().out


def test_mutation_gate_fails_below_the_minimum(tmp_path: Path, capsys) -> None:
    out = tmp_path / "metrics.json"
    stats = _stats(tmp_path, killed=79, survived=16)

    assert quality_metrics.main(["mutation", str(stats), "--min", "80", "--out", str(out)]) == 1
    assert "mutation score 79.0000% is below 80.0%" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"check_was_interrupted_by_user": 1}, "interrupted"),
        ({"total": 5, "skipped": 5}, "no eligible mutants"),
    ],
)
def test_an_unusable_mutation_run_is_an_error(
    tmp_path: Path, capsys, overrides: dict[str, int], message: str
) -> None:
    out = tmp_path / "metrics.json"
    stats = _stats(tmp_path, **overrides)

    assert quality_metrics.main(["mutation", str(stats), "--min", "80", "--out", str(out)]) == 2
    assert message in capsys.readouterr().err


def test_a_missing_or_malformed_report_is_an_error(tmp_path: Path, capsys) -> None:
    out = tmp_path / "metrics.json"
    missing = tmp_path / "absent.json"
    malformed = tmp_path / "coverage.json"
    malformed.write_text(json.dumps({"totals": []}))

    for report in (missing, malformed):
        status = quality_metrics.main(
            ["coverage", str(report), "--line-min", "0", "--branch-min", "0", "--out", str(out)]
        )
        assert status == 2
    assert capsys.readouterr().err.count("quality metrics:") == 2
