#!/usr/bin/env bash

# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

#
# Mutation testing with mutmut over the complete runtime package.
#
# Usage:
#   scripts/mutation.sh                          # whole package, then gate >= 80%
#   scripts/mutation.sh --shard 3 --shards 8     # one CI shard; counts only
#   scripts/mutation.sh --max-children 4         # limit parallel mutant workers
#
# Requires the pinned mutmut from the `mutation` extra (pip install '.[mutation]').
# mutmut copies the project into ./mutants (git-ignored) and runs the test
# suite against each mutant there; the directory is recreated on every run so
# a stale result can never count. Each run writes its verdict counts to
# artifacts/mutation/shard-<I>.json. A whole-package run also merges them and
# gates the score with scripts/quality_metrics.py, recording it in
# artifacts/quality-metrics.json. Nothing outside the checkout is touched.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname -- "$SCRIPT_DIR")"
PYTHON_BIN="${PYTHON:-python3}"
MINIMUM_SCORE=80
SHARD=0
SHARDS=1
CHILDREN="$(nproc)"

while [ "$#" -gt 0 ]; do
    case "$1" in
        --shard) SHARD="$2"; shift 2 ;;
        --shards) SHARDS="$2"; shift 2 ;;
        --max-children) CHILDREN="$2"; shift 2 ;;
        -h | --help)
            sed -n '7,21p' "$0"
            exit 0
            ;;
        *)
            printf 'unknown option: %s\n' "$1" >&2
            exit 2
            ;;
    esac
done

cd -- "$PROJECT_ROOT"
if ! "$PYTHON_BIN" -c "import mutmut" > /dev/null 2>&1; then
    printf 'mutmut is not installed for %s; pip install .[mutation]\n' "$PYTHON_BIN" >&2
    exit 1
fi

mapfile -t globs < <("$PYTHON_BIN" scripts/mutation_shards.py plan --shard "$SHARD" --shards "$SHARDS")
if [ "${#globs[@]}" -eq 0 ]; then
    printf 'shard %s of %s owns no modules\n' "$SHARD" "$SHARDS" >&2
    exit 2
fi

rm -rf -- "$PROJECT_ROOT/mutants"
"$PYTHON_BIN" -m mutmut run --max-children "$CHILDREN" "${globs[@]}"

mkdir -p artifacts/mutation
"$PYTHON_BIN" scripts/mutation_shards.py count --shard "$SHARD" --shards "$SHARDS" \
    --mutants mutants --out "artifacts/mutation/shard-$SHARD.json"

if [ "$SHARDS" -eq 1 ]; then
    "$PYTHON_BIN" scripts/mutation_shards.py merge artifacts/mutation/shard-0.json \
        --shards 1 --out artifacts/mutation/mutmut-cicd-stats.json
    "$PYTHON_BIN" scripts/quality_metrics.py mutation artifacts/mutation/mutmut-cicd-stats.json \
        --min "$MINIMUM_SCORE" --out artifacts/quality-metrics.json
fi
