#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

#
# The quality gate. The same entry point runs locally and in CI, so "it passed
# on my machine" and "it passed in CI" mean the same thing.
#
# Usage:
#   scripts/quality.sh            # lint, format check, shellcheck, tests
#   scripts/quality.sh --fix      # apply lint and format fixes first
#   scripts/quality.sh --no-cov   # skip coverage (faster inner loop)
#
# AGENT_WHILE_TRUE_DIFF_BASE=<commit> also checks the whitespace of the commits
# since it. CI sets it, because a clean checkout has no diff of its own.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname -- "$SCRIPT_DIR")"
PYTHON_BIN="${PYTHON:-python3}"
cd -- "$PROJECT_ROOT"

FIX=0
COVERAGE=1
for argument in "$@"; do
    case "$argument" in
        --fix) FIX=1 ;;
        --no-cov) COVERAGE=0 ;;
        -h | --help)
            sed -n '7,17p' "$SCRIPT_DIR/quality.sh"
            exit 0
            ;;
        *)
            printf 'unknown option: %s\n' "$argument" >&2
            exit 2
            ;;
    esac
done

if ! command -v "$PYTHON_BIN" > /dev/null 2>&1; then
    printf 'missing Python executable: %s\n' "$PYTHON_BIN" >&2
    exit 1
fi
"$PYTHON_BIN" - <<'PY'
import sys

if sys.version_info[:2] != (3, 14):
    raise SystemExit(f"Python 3.14 required, found {sys.version.split()[0]}")
PY

failures=0

step() {
    printf '\n\033[1m== %s ==\033[0m\n' "$1"
}

fail() {
    printf '\033[31mFAILED: %s\033[0m\n' "$1" >&2
    failures=$((failures + 1))
}

# Run every Python quality tool through the interpreter whose 3.14 version was
# validated above. A same-named executable elsewhere on PATH may belong to a
# different Python and must not silently weaken the release boundary.
run_tool() {
    local tool="$1"
    shift
    if "$PYTHON_BIN" -c "import $tool" > /dev/null 2>&1; then
        "$PYTHON_BIN" -m "$tool" "$@"
    else
        printf 'missing tool for %s: %s\n' "$PYTHON_BIN" "$tool" >&2
        return 127
    fi
}

step "SPDX license coverage (REUSE)"
run_tool reuse lint || fail "reuse lint"

step "ruff (lint)"
if [ "$FIX" -eq 1 ]; then
    run_tool ruff check --fix . || fail "ruff check"
else
    run_tool ruff check . || fail "ruff check"
fi

step "ruff (format)"
if [ "$FIX" -eq 1 ]; then
    run_tool ruff format . || fail "ruff format"
else
    run_tool ruff format --check . || fail "ruff format --check"
fi

step "mypy (strict)"
run_tool mypy || fail "mypy"

step "shellcheck"
if command -v shellcheck > /dev/null 2>&1; then
    # Every tracked shell script, including this one. `git ls-files` rather than
    # `find` so untracked scratch files never gate the build.
    if git rev-parse --is-inside-work-tree > /dev/null 2>&1; then
        mapfile -t scripts < <(git ls-files '*.sh')
    else
        # A source archive has no Git index, but its integration scripts still
        # need checking. Limit discovery to the shipped script directories.
        mapfile -t scripts < <(find . -maxdepth 1 -type f -name '*.sh'; find scripts -type f -name '*.sh')
    fi
    if [ "${#scripts[@]}" -gt 0 ]; then
        shellcheck --severity=style "${scripts[@]}" || fail "shellcheck"
    else
        printf 'no shell scripts tracked yet\n'
    fi
else
    fail "shellcheck (not installed)"
fi

step "git diff --check"
if git rev-parse --is-inside-work-tree > /dev/null 2>&1; then
    # --no-pager: a developer's LESS setting (anything without -F) otherwise
    # leaves the pager waiting for a keypress and the gate hangs forever.
    # Against HEAD, so staged changes are checked as well as unstaged ones.
    git --no-pager diff --check HEAD || fail "git diff --check"
    base="${AGENT_WHILE_TRUE_DIFF_BASE:-}"
    if [ -n "$base" ]; then
        if git cat-file -e "$base^{commit}" 2> /dev/null; then
            git --no-pager diff --check "$base...HEAD" || fail "git diff --check"
        else
            printf 'commit range not checked: %s is not in this clone\n' "$base"
        fi
    fi
else
    printf 'source archive: no Git diff to check\n'
fi

step "pytest"
if [ "$COVERAGE" -eq 1 ]; then
    run_tool pytest --cov=agent_while_true --cov-report=term-missing --cov-report=xml \
        --cov-report=json --cov-fail-under=100 \
        || fail "pytest"
    step "line and branch coverage (separate gates)"
    # The combined figure above could hide a branch gap behind line coverage;
    # gate each on its own and record the measured values for the badges.
    "$PYTHON_BIN" scripts/quality_metrics.py coverage coverage.json \
        --line-min 100 --branch-min 100 --out artifacts/quality-metrics.json \
        || fail "line and branch coverage"
else
    run_tool pytest || fail "pytest"
fi

step "version consistency"
"$PYTHON_BIN" - <<'PY' || fail "version consistency"
import pathlib
import re
import sys

sys.path.insert(0, "src")
from agent_while_true.version import __version__

changelog = pathlib.Path("CHANGELOG.md").read_text(encoding="utf-8")
match = re.search(r"^## \[([^\]]+)\]", changelog, flags=re.MULTILINE)
newest = match.group(1) if match else "<none>"
if newest != __version__:
    print(f"CHANGELOG.md newest entry is {newest}, __version__ is {__version__}")
    raise SystemExit(1)
print(f"version {__version__} matches the changelog")
PY

printf '\n'
if [ "$failures" -ne 0 ]; then
    printf '\033[31m%d check(s) failed\033[0m\n' "$failures" >&2
    exit 1
fi
printf '\033[32mall checks passed\033[0m\n'
