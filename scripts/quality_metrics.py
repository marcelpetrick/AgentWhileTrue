#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gate and publish the measured line coverage, branch coverage and mutation score.

The badges in ``README.md`` show these three numbers, so they must come from a
real run, never from a target. Each subcommand reads a machine-readable report,
fails when its gate is not met, and merges its numbers into one metrics file
that the release attaches as ``quality-metrics.json``::

    scripts/quality_metrics.py coverage coverage.json \\
        --line-min 100 --branch-min 100 --out artifacts/quality-metrics.json
    scripts/quality_metrics.py mutation mutants/mutmut-cicd-stats.json \\
        --min 80 --out artifacts/quality-metrics.json

Inputs are the ``coverage.json`` report of pytest-cov and the
``mutmut-cicd-stats.json`` of ``mutmut export-cicd-stats``. Gates compare the
exact ratio; the published percentage is rounded down to two decimals so a
badge never overstates a result. The mutation score counts only killed mutants
as detected: survived, untested, timed-out, suspicious, segfaulted and
unchecked mutants all stay in the denominator, and only mutants mutmut was told
to skip are left out. An interrupted mutation run fails. The script reads and
writes only the named files and never touches the network.
"""

import argparse
import json
import math
import sys
from pathlib import Path


def _percent(covered: int, total: int) -> float:
    """Return ``covered / total`` as a percentage; nothing to measure is complete."""
    if total == 0:
        return 100.0
    return 100.0 * covered / total


def _shown(percent: float) -> str:
    """Round down to two decimals, so 99.999 % is shown as 99.99, not 100."""
    return f"{math.floor(percent * 100) / 100:.2f}"


def coverage_metrics(report: dict[str, object]) -> dict[str, object]:
    """Separate line and branch coverage from a coverage.py JSON report."""
    totals = report["totals"]
    if not isinstance(totals, dict):
        raise ValueError("coverage report has no totals")
    lines = int(totals["covered_lines"]), int(totals["num_statements"])
    branches = int(totals["covered_branches"]), int(totals["num_branches"])
    return {
        "line_coverage": _shown(_percent(*lines)),
        "line_covered": lines[0],
        "line_total": lines[1],
        "line_percent": _percent(*lines),
        "branch_coverage": _shown(_percent(*branches)),
        "branch_covered": branches[0],
        "branch_total": branches[1],
        "branch_percent": _percent(*branches),
    }


def mutation_metrics(stats: dict[str, int]) -> dict[str, object]:
    """Score a mutmut CI/CD stats document conservatively."""
    if stats.get("check_was_interrupted_by_user"):
        raise ValueError("the mutation run was interrupted")
    killed = int(stats["killed"])
    eligible = int(stats["total"]) - int(stats.get("skipped", 0))
    if eligible <= 0:
        raise ValueError("the mutation run produced no eligible mutants")
    percent = 100.0 * killed / eligible
    return {
        "mutation_score": _shown(percent),
        "mutation_killed": killed,
        "mutation_eligible": eligible,
        "mutation_survived": int(stats["survived"]),
        "mutation_no_tests": int(stats["no_tests"]),
        "mutation_timeout": int(stats["timeout"]),
        "mutation_suspicious": int(stats["suspicious"]),
        "mutation_segfault": int(stats.get("segfault", 0)),
        "mutation_skipped": int(stats.get("skipped", 0)),
        "mutation_percent": percent,
    }


def _merge(out: Path, metrics: dict[str, object]) -> None:
    current: dict[str, object] = {}
    if out.is_file():
        current = json.loads(out.read_text(encoding="utf-8"))
    current.update(metrics)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    coverage = commands.add_parser("coverage", help="gate line and branch coverage")
    coverage.add_argument("report", type=Path)
    coverage.add_argument("--line-min", type=float, required=True)
    coverage.add_argument("--branch-min", type=float, required=True)
    coverage.add_argument("--out", type=Path, required=True)
    mutation = commands.add_parser("mutation", help="gate the mutation score")
    mutation.add_argument("stats", type=Path)
    mutation.add_argument("--min", type=float, required=True)
    mutation.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args(argv)

    try:
        if arguments.command == "coverage":
            metrics = coverage_metrics(json.loads(arguments.report.read_text(encoding="utf-8")))
            failures = [
                f"{name} coverage {metrics[f'{name}_percent']:.4f}% is below {minimum}%"
                for name, minimum in (
                    ("line", arguments.line_min),
                    ("branch", arguments.branch_min),
                )
                if float(str(metrics[f"{name}_percent"])) < minimum
            ]
            summary = (
                f"line coverage {metrics['line_coverage']}% "
                f"({metrics['line_covered']}/{metrics['line_total']}), "
                f"branch coverage {metrics['branch_coverage']}% "
                f"({metrics['branch_covered']}/{metrics['branch_total']})"
            )
        else:
            metrics = mutation_metrics(json.loads(arguments.stats.read_text(encoding="utf-8")))
            failures = []
            if float(str(metrics["mutation_percent"])) < arguments.min:
                failures.append(
                    f"mutation score {metrics['mutation_percent']:.4f}% is below {arguments.min}%"
                )
            summary = (
                f"mutation score {metrics['mutation_score']}% "
                f"({metrics['mutation_killed']} killed of {metrics['mutation_eligible']}; "
                f"survived {metrics['mutation_survived']}, "
                f"no tests {metrics['mutation_no_tests']}, "
                f"timeout {metrics['mutation_timeout']}, "
                f"suspicious {metrics['mutation_suspicious']}, "
                f"segfault {metrics['mutation_segfault']}, "
                f"skipped {metrics['mutation_skipped']})"
            )
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"quality metrics: {error}", file=sys.stderr)
        return 2
    print(summary)
    for failure in failures:
        print(f"quality metrics: {failure}", file=sys.stderr)
    if failures:
        return 1
    _merge(arguments.out, metrics)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
