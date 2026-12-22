#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

set -euo pipefail

PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON:-python3}"
TOOLCHAIN_VENV="${AGENT_WHILE_TRUE_TOOLCHAIN_VENV:-$PROJECT_ROOT/.venv}"
CONTAINER_MODE="${AGENT_WHILE_TRUE_CONTAINER:-auto}"
CONTAINER_ENGINE="${AGENT_WHILE_TRUE_CONTAINER_ENGINE:-docker}"
declare -a PIPELINE_RESULTS=()
TEMP_ROOT=""

usage() {
    cat <<'EOF'
Usage: ./localPipeline.sh [--noRun]

Runs the same complete gate used by GitHub Actions:
  1. Require Python 3.14 and verify the pinned quality toolchain, and in a
     complete Git clone that the README's project-history chart is current
  2. Ruff lint/format, strict mypy, ShellCheck, tests and coverage
  3. Run every safety simulation
  4. Build the source distribution and wheel
  5. Build and smoke the offline container image when Docker is available
  6. Install the wheel in an isolated environment
  7. Smoke-test the canonical command, doctor, status, quota, and all simulations

A fresh clone has none of the pinned tools, so step 1 provisions them once in
.venv (override with AGENT_WHILE_TRUE_TOOLCHAIN_VENV). An environment that
already provides exactly the pinned versions, such as CI after
`pip install .[dev]`, is used unchanged; any other installed version of a tool
is reported and the pinned .venv is used instead.

AGENT_WHILE_TRUE_CONTAINER controls the image gate: auto (the default) runs it
when the configured engine is reachable, require fails when it is not, and
skip omits it. AGENT_WHILE_TRUE_CONTAINER_ENGINE defaults to docker.

--noRun is accepted for consistency with this repository's other local
pipelines. Agent While True has no final interactive launch, so it is a no-op.
EOF
}

for argument in "$@"; do
    case "$argument" in
        --noRun | --no-run) ;;
        -h | --help)
            usage
            exit 0
            ;;
        *)
            printf 'unknown option: %s\n' "$argument" >&2
            usage >&2
            exit 2
            ;;
    esac
done

case "$CONTAINER_MODE" in
    auto | require | skip) ;;
    *)
        printf 'AGENT_WHILE_TRUE_CONTAINER must be auto, require, or skip; got %s\n' \
            "$CONTAINER_MODE" >&2
        exit 2
        ;;
esac

cleanup() {
    if [[ -n "$TEMP_ROOT" && -d "$TEMP_ROOT" ]]; then
        rm -rf -- "$TEMP_ROOT"
    fi
}

# The pinned lint, test, build and SBOM tools declared in pyproject.toml. They
# are the gate's single source of truth, so this bootstrap cannot drift from CI.
toolchain_requirements() {
    "$PYTHON_BIN" - "$PROJECT_ROOT/pyproject.toml" <<'REQUIREMENTS'
import pathlib
import sys
import tomllib

project = tomllib.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
print("\n".join(project["project"]["optional-dependencies"]["dev"]))
REQUIREMENTS
}

# Present is not enough: a stray ~/.local/bin/ruff 0.15.20 once linted every
# local run while the pin said 0.16.9. Every installed tool must have exactly
# the pinned version; quality.sh runs them as modules of that interpreter, so
# same-named commands elsewhere take no part.
toolchain_complete() {
    "$PYTHON_BIN" "$PROJECT_ROOT/scripts/check_toolchain.py" "$PROJECT_ROOT/pyproject.toml"
}

# Without this a fresh clone failed with "missing tool: reuse" and an SBOM
# import error, which reads like a broken repository rather than a machine that
# has never installed the tools.
ensure_toolchain() {
    if toolchain_complete; then
        PIPELINE_RESULTS+=("Quality toolchain: PASS (pinned tools already available)")
        return
    fi

    local -a requirements=()
    mapfile -t requirements < <(toolchain_requirements)
    [[ "${#requirements[@]}" -gt 0 ]]

    printf '[INFO] Provisioning the pinned quality toolchain in %s\n' "$TOOLCHAIN_VENV"
    if [[ -x "$TOOLCHAIN_VENV/bin/python" ]] \
        && ! "$TOOLCHAIN_VENV/bin/python" -c \
            'import sys; raise SystemExit(sys.version_info[:2] != (3, 14))'; then
        if [[ -n "${AGENT_WHILE_TRUE_TOOLCHAIN_VENV:-}" ]]; then
            printf '[ERROR] custom toolchain venv must use Python 3.14: %s\n' \
                "$TOOLCHAIN_VENV" >&2
            return 1
        fi
        printf '[INFO] Recreating managed toolchain venv with Python 3.14\n'
        "$PYTHON_BIN" -m venv --clear "$TOOLCHAIN_VENV"
    elif [[ ! -x "$TOOLCHAIN_VENV/bin/python" ]]; then
        "$PYTHON_BIN" -m venv "$TOOLCHAIN_VENV"
    fi
    local stamp="$TOOLCHAIN_VENV/.toolchain-requirements"
    local wanted
    wanted="$(printf '%s\n' "${requirements[@]}")"
    if [[ ! -f "$stamp" || "$(cat -- "$stamp")" != "$wanted" ]]; then
        if ! "$TOOLCHAIN_VENV/bin/python" -m pip install --disable-pip-version-check \
            --quiet "${requirements[@]}"; then
            printf '[ERROR] cannot install the pinned quality tools; this step needs\n' >&2
            printf '        network access once, or a pre-populated %s\n' "$TOOLCHAIN_VENV" >&2
            return 1
        fi
        printf '%s\n' "$wanted" > "$stamp"
    fi

    PATH="$TOOLCHAIN_VENV/bin:$PATH"
    export PATH
    PYTHON_BIN="$TOOLCHAIN_VENV/bin/python"
    if ! toolchain_complete; then
        printf '[ERROR] the provisioned quality toolchain is still incomplete\n' >&2
        return 1
    fi
    PIPELINE_RESULTS+=("Quality toolchain: PASS (provisioned in $TOOLCHAIN_VENV)")
}

smoke_command() {
    local output status
    set +e
    output="$("$@" 2>&1)"
    status=$?
    set -e
    if [[ "$status" -gt 1 || "$output" == *Traceback* ]]; then
        printf '%s\n' "$output" >&2
        return 1
    fi
}

finish() {
    local status=$?
    printf '\n========== Agent While True Pipeline =========='
    printf '\n'
    for result in "${PIPELINE_RESULTS[@]}"; do
        printf '%s\n' "$result"
    done
    if [[ "$status" -eq 0 ]]; then
        printf 'Overall          : PASS\n'
    else
        printf 'Overall          : FAIL (exit %d)\n' "$status" >&2
    fi
    printf '================================================\n'
    cleanup
}

trap finish EXIT
cd -- "$PROJECT_ROOT"

printf '[INFO] Project root: %s\n' "$PROJECT_ROOT"
"$PYTHON_BIN" - <<'PY'
import sys

if sys.version_info[:2] != (3, 14):
    raise SystemExit(f"Python 3.14 required, found {sys.version.split()[0]}")
print(f"[INFO] Python {sys.version.split()[0]}")
PY
PIPELINE_RESULTS+=("Python baseline  : PASS (3.14 only)")

ensure_toolchain
# quality.sh and the tools it starts read PYTHON, which may still name the
# interpreter whose tools did not match the pins.
export PYTHON="$PYTHON_BIN"

# The project-history chart in the README is generated from Git history, so it
# is checked only in a complete clone; the source archive below has no history.
if git rev-parse --is-inside-work-tree > /dev/null 2>&1 \
    && [[ "$(git rev-parse --is-shallow-repository)" == false ]]; then
    "$PYTHON_BIN" scripts/history_chart.py --check
    PIPELINE_RESULTS+=("Project history  : PASS (chart matches Git history)")
else
    PIPELINE_RESULTS+=("Project history  : SKIP (no complete Git history)")
fi

scripts/quality.sh
PIPELINE_RESULTS+=("Quality gate     : PASS (Ruff, mypy, ShellCheck, pytest coverage)")

PYTHONPATH=src "$PYTHON_BIN" -m agent_while_true.cli simulate --all
PIPELINE_RESULTS+=("Safety scenarios : PASS (all)")

mkdir -p artifacts
"$PYTHON_BIN" scripts/profile_app.py --iterations 1 --profile artifacts/app.prof > artifacts/profile.txt
PIPELINE_RESULTS+=("Synthetic profile: PASS (privacy-safe workload)")

TEMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/agent-while-true-pipeline.XXXXXX")"
ARTIFACT_DIR="$TEMP_ROOT/dist"
"$PYTHON_BIN" -m build --outdir "$ARTIFACT_DIR"
mkdir -p dist
cp -- "$ARTIFACT_DIR"/* dist/
PIPELINE_RESULTS+=("Package build    : PASS (sdist and wheel)")

if [[ "$CONTAINER_MODE" == "skip" ]]; then
    PIPELINE_RESULTS+=("Container image  : SKIP (disabled)")
elif command -v "$CONTAINER_ENGINE" > /dev/null 2>&1 \
    && "$CONTAINER_ENGINE" info > /dev/null 2>&1; then
    AGENT_WHILE_TRUE_CONTAINER_ENGINE="$CONTAINER_ENGINE" \
        PYTHON="$PYTHON_BIN" scripts/container-smoke.sh
    PIPELINE_RESULTS+=("Container image  : PASS (non-root offline simulator)")
elif [[ "$CONTAINER_MODE" == "require" ]]; then
    printf '[ERROR] required container engine is unavailable: %s\n' "$CONTAINER_ENGINE" >&2
    exit 1
else
    PIPELINE_RESULTS+=("Container image  : SKIP ($CONTAINER_ENGINE unavailable)")
fi

# Prove the shipped source, tests, scripts and licensing are usable without Git
# or files accidentally borrowed from the checkout.
mkdir -p "$TEMP_ROOT/source"
"$PYTHON_BIN" - "$ARTIFACT_DIR"/*.tar.gz "$TEMP_ROOT/source" <<'PY'
import sys
import tarfile

with tarfile.open(sys.argv[1]) as archive:
    archive.extractall(sys.argv[2], filter="data")
PY
source_roots=("$TEMP_ROOT/source"/*)
[[ "${#source_roots[@]}" -eq 1 ]]
(
    cd -- "${source_roots[0]}"
    unset PYTHONPATH
    scripts/quality.sh
)
PIPELINE_RESULTS+=("Source archive   : PASS (quality gate outside Git)")

"$PYTHON_BIN" scripts/sbom.py generate --wheel "$ARTIFACT_DIR"/*.whl \
    --sdist "$ARTIFACT_DIR"/*.tar.gz --output-dir dist/sbom
"$PYTHON_BIN" scripts/sbom.py validate --spdx dist/sbom/agent-while-true.spdx.json \
    --cyclonedx dist/sbom/agent-while-true.cdx.json
PIPELINE_RESULTS+=("Release SBOMs    : PASS (SPDX 2.3 and CycloneDX 1.6 validated)")

"$PYTHON_BIN" -m venv "$TEMP_ROOT/smoke"
"$TEMP_ROOT/smoke/bin/python" -m pip install --disable-pip-version-check --no-deps \
    "$ARTIFACT_DIR"/*.whl
expected_version="$(PYTHONPATH=src "$PYTHON_BIN" -c 'from agent_while_true.version import __version__; print(__version__)')"
# Neither the checkout nor an inherited PYTHONPATH may satisfy these imports.
pushd "$TEMP_ROOT" > /dev/null
unset PYTHONPATH
[[ "$("$TEMP_ROOT/smoke/bin/agent-while-true" --version)" == *"$expected_version"* ]]
"$TEMP_ROOT/smoke/bin/agent-while-true" simulate --all
smoke_command "$TEMP_ROOT/smoke/bin/agent-while-true" doctor
smoke_command "$TEMP_ROOT/smoke/bin/agent-while-true" status
smoke_command "$TEMP_ROOT/smoke/bin/agent-while-true" quota
"$TEMP_ROOT/smoke/bin/agent-while-true" --log-file "$TEMP_ROOT/no-events.log" summary
"$TEMP_ROOT/smoke/bin/agent-while-true" --log-file "$TEMP_ROOT/no-events.log" summary --days 7
PIPELINE_RESULTS+=("Installed wheel  : PASS (commands, diagnostics, simulations)")
popd > /dev/null
