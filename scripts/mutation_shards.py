#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Marcel Petrick
# SPDX-License-Identifier: GPL-3.0-or-later
"""Split the mutation run into shards, count each shard, and merge the counts.

A full mutmut run over the package takes hours on one CI runner, so the
mutation workflow runs it as parallel shards. Every shard owns whole modules,
assigned deterministically by source size, and every module belongs to exactly
one shard, so the merged result covers the complete package once::

    scripts/mutation_shards.py plan --shard 2 --shards 8
    scripts/mutation_shards.py count --shard 2 --shards 8 --mutants mutants \\
        --out mutation-shard-2.json
    scripts/mutation_shards.py merge mutation-shard-*.json --shards 8 \\
        --out mutmut-cicd-stats.json

``plan`` prints one mutmut name glob per owned module (``<module>.x*``, which
cannot reach a submodule). ``count`` reads mutmut's per-file ``.meta`` results
for the owned modules only and fails if one is missing. ``merge`` requires
every shard exactly once and writes the summed verdicts in the format of
``mutmut export-cicd-stats``, which ``scripts/quality_metrics.py mutation``
gates. A mutant mutmut did not check stays in the total, so it counts against
the score. Reads ``src/`` and the named files; writes only ``--out``.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "agent_while_true"
VERDICTS = (
    "killed",
    "survived",
    "no_tests",
    "skipped",
    "suspicious",
    "timeout",
    "segfault",
    "not_checked",
    "check_was_interrupted_by_user",
)
# mutmut 3's exit-code meanings (mutmut.stats.status_by_exit_code). Anything
# unlisted is suspicious, never a kill.
_STATUS = {
    1: "killed",
    3: "killed",
    0: "survived",
    5: "no_tests",
    33: "no_tests",
    34: "skipped",
    36: "timeout",
    24: "timeout",
    -24: "timeout",
    152: "timeout",
    255: "timeout",
    -11: "segfault",
    -9: "segfault",
    2: "check_was_interrupted_by_user",
}


def modules(package: Path = PACKAGE) -> list[Path]:
    """Every first-party source file, relative to ``src/``, in a stable order."""
    return sorted(path.relative_to(package.parent) for path in package.rglob("*.py"))


def assignment(shards: int, package: Path = PACKAGE) -> list[list[Path]]:
    """Distribute modules over shards, largest first onto the lightest shard."""
    if shards < 1:
        raise ValueError("there must be at least one shard")
    sizes = {path: (package.parent / path).stat().st_size for path in modules(package)}
    loads = [0] * shards
    owned: list[list[Path]] = [[] for _ in range(shards)]
    for path in sorted(sizes, key=lambda item: (-sizes[item], str(item))):
        lightest = loads.index(min(loads))
        owned[lightest].append(path)
        loads[lightest] += sizes[path]
    return [sorted(paths) for paths in owned]


def _owned(shard: int, shards: int, package: Path) -> list[Path]:
    if not 0 <= shard < shards:
        raise ValueError(f"shard {shard} is outside 0..{shards - 1}")
    return assignment(shards, package)[shard]


def glob_for(path: Path) -> str:
    """The mutmut name glob for one module's own functions and methods."""
    parts = list(path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) + ".x*"


def count(mutants: Path, owned: list[Path]) -> Counter[str]:
    """Sum the verdicts of the owned modules from mutmut's result files."""
    verdicts: Counter[str] = Counter()
    for path in owned:
        meta = mutants / "src" / f"{path}.meta"
        if not meta.is_file():
            # mutmut writes no result file for a module without mutants.
            source = mutants / "src" / path
            if source.is_file() and "__mutmut" not in source.read_text(encoding="utf-8"):
                continue
            raise ValueError(f"no mutation results for {path}")
        results = json.loads(meta.read_text(encoding="utf-8"))["exit_code_by_key"]
        for exit_code in results.values():
            verdict = "not_checked" if exit_code is None else _STATUS.get(exit_code, "suspicious")
            verdicts[verdict] += 1
        verdicts["total"] += len(results)
    return verdicts


def merge(documents: list[dict[str, object]], shards: int) -> dict[str, int]:
    """Sum shard counts after checking that every shard reported exactly once."""
    seen = sorted(int(str(document["shard"])) for document in documents)
    if seen != list(range(shards)) or any(
        int(str(document["shards"])) != shards for document in documents
    ):
        raise ValueError(f"expected shards 0..{shards - 1} once each, got {seen}")
    merged = dict.fromkeys(("total", *VERDICTS), 0)
    for document in documents:
        verdicts = document["verdicts"]
        if not isinstance(verdicts, dict):
            raise ValueError("a shard document has no verdicts")
        for name in merged:
            merged[name] += int(verdicts.get(name, 0))
    return merged


def main(argv: list[str] | None = None, package: Path = PACKAGE) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "count"):
        command = commands.add_parser(name)
        command.add_argument("--shard", type=int, required=True)
        command.add_argument("--shards", type=int, required=True)
        if name == "count":
            command.add_argument("--mutants", type=Path, required=True)
            command.add_argument("--out", type=Path, required=True)
    merging = commands.add_parser("merge")
    merging.add_argument("documents", type=Path, nargs="+")
    merging.add_argument("--shards", type=int, required=True)
    merging.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args(argv)

    try:
        if arguments.command == "plan":
            for path in _owned(arguments.shard, arguments.shards, package):
                print(glob_for(path))
            return 0
        if arguments.command == "count":
            owned = _owned(arguments.shard, arguments.shards, package)
            verdicts = count(arguments.mutants, owned)
            document: dict[str, object] = {
                "shard": arguments.shard,
                "shards": arguments.shards,
                "modules": [str(path) for path in owned],
                "verdicts": dict(sorted(verdicts.items())),
            }
            summary = f"shard {arguments.shard}: {dict(sorted(verdicts.items()))}"
        else:
            documents = [
                json.loads(path.read_text(encoding="utf-8")) for path in arguments.documents
            ]
            document = dict(merge(documents, arguments.shards))
            summary = f"merged {arguments.shards} shards: {document}"
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"mutation shards: {error}", file=sys.stderr)
        return 2
    arguments.out.parent.mkdir(parents=True, exist_ok=True)
    arguments.out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
