# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mutation gate covers every module exactly once and is wired into CI and release."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "mutation_shards.py"
_spec = importlib.util.spec_from_file_location("mutation_shards", SCRIPT)
assert _spec is not None
assert _spec.loader is not None
mutation_shards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mutation_shards)

MUTATION_WORKFLOW = ROOT / ".github/workflows/mutation.yml"
RELEASE_WORKFLOW = ROOT / ".github/workflows/release.yml"


def _package(tmp_path: Path) -> Path:
    package = tmp_path / "src" / "pkg"
    (package / "sub").mkdir(parents=True)
    for name, size in (
        ("__init__.py", 10),
        ("big.py", 900),
        ("mid.py", 500),
        ("small.py", 300),
        ("sub/__init__.py", 5),
        ("sub/leaf.py", 400),
    ):
        (package / name).write_text("#" * size)
    return package


def _meta(mutants: Path, module: str, codes: dict[str, int | None]) -> None:
    meta = mutants / "src" / f"{module}.meta"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(json.dumps({"exit_code_by_key": codes}))


def test_every_module_lands_in_exactly_one_shard(tmp_path: Path) -> None:
    package = _package(tmp_path)

    shards = mutation_shards.assignment(2, package)

    # Largest first onto the lightest shard (the first one on a tie):
    # big | mid, leaf; then small breaks the 900/900 tie onto shard 0 and the
    # two package __init__ files go to the then lighter shard 1.
    assert [[str(path) for path in shard] for shard in shards] == [
        ["pkg/big.py", "pkg/small.py"],
        ["pkg/__init__.py", "pkg/mid.py", "pkg/sub/__init__.py", "pkg/sub/leaf.py"],
    ]
    flattened = sorted(path for shard in shards for path in shard)
    assert flattened == mutation_shards.modules(package)
    assert mutation_shards.assignment(1, package) == [mutation_shards.modules(package)]


def test_a_module_glob_cannot_reach_a_submodule() -> None:
    assert mutation_shards.glob_for(Path("pkg/big.py")) == "pkg.big.x*"
    assert mutation_shards.glob_for(Path("pkg/__init__.py")) == "pkg.x*"
    assert mutation_shards.glob_for(Path("pkg/sub/__init__.py")) == "pkg.sub.x*"
    assert mutation_shards.glob_for(Path("pkg/sub/leaf.py")) == "pkg.sub.leaf.x*"


def test_plan_prints_the_owned_globs(tmp_path: Path, capsys) -> None:
    package = _package(tmp_path)

    assert mutation_shards.main(["plan", "--shard", "0", "--shards", "2"], package) == 0
    assert capsys.readouterr().out == "pkg.big.x*\npkg.small.x*\n"
    assert mutation_shards.main(["plan", "--shard", "2", "--shards", "2"], package) == 2
    assert "shard 2 is outside 0..1" in capsys.readouterr().err
    assert mutation_shards.main(["plan", "--shard", "0", "--shards", "0"], package) == 2


def test_count_maps_every_mutmut_verdict_and_keeps_unchecked_in_the_total(
    tmp_path: Path,
) -> None:
    mutants = tmp_path / "mutants"
    _meta(
        mutants,
        "pkg/big.py",
        {
            "a": 1,
            "b": 3,
            "c": 0,
            "d": 33,
            "e": 5,
            "f": 34,
            "g": 36,
            "h": -24,
            "i": -11,
            "j": None,
            "k": 99,
            "l": 2,
        },
    )

    verdicts = mutation_shards.count(mutants, [Path("pkg/big.py")])

    assert verdicts == {
        "total": 12,
        "killed": 2,
        "survived": 1,
        "no_tests": 2,
        "skipped": 1,
        "timeout": 2,
        "segfault": 1,
        "not_checked": 1,
        "suspicious": 1,
        "check_was_interrupted_by_user": 1,
    }


def test_count_skips_only_a_module_without_mutants(tmp_path: Path) -> None:
    mutants = tmp_path / "mutants"
    plain = mutants / "src" / "pkg" / "version.py"
    plain.parent.mkdir(parents=True)
    plain.write_text('__version__ = "1"\n')
    mutated = mutants / "src" / "pkg" / "big.py"
    mutated.write_text("def x_f__mutmut_1(): ...\n")

    assert mutation_shards.count(mutants, [Path("pkg/version.py")]) == {}
    with pytest.raises(ValueError, match=r"no mutation results for pkg/big\.py"):
        mutation_shards.count(mutants, [Path("pkg/big.py")])
    with pytest.raises(ValueError, match="no mutation results"):
        mutation_shards.count(mutants, [Path("pkg/absent.py")])


def test_count_then_merge_produces_the_gate_input(tmp_path: Path, capsys) -> None:
    package = _package(tmp_path)
    mutants = tmp_path / "mutants"
    _meta(mutants, "pkg/big.py", {"a": 1, "b": 0})
    _meta(mutants, "pkg/sub/__init__.py", {"c": 1})
    _meta(mutants, "pkg/__init__.py", {"d": 1})
    _meta(mutants, "pkg/mid.py", {"e": None})
    _meta(mutants, "pkg/small.py", {"f": 36})
    _meta(mutants, "pkg/sub/leaf.py", {"g": 1})
    outputs = []
    for shard in (0, 1):
        out = tmp_path / f"shard-{shard}.json"
        arguments = ["count", "--shard", str(shard), "--shards", "2"]
        assert (
            mutation_shards.main(
                [*arguments, "--mutants", str(mutants), "--out", str(out)], package
            )
            == 0
        )
        outputs.append(str(out))
    assert "shard 1: {" in capsys.readouterr().out

    merged = tmp_path / "stats.json"
    assert mutation_shards.main(["merge", *outputs, "--shards", "2", "--out", str(merged)]) == 0

    assert json.loads(merged.read_text()) == {
        "total": 7,
        "killed": 4,
        "survived": 1,
        "no_tests": 0,
        "skipped": 0,
        "suspicious": 0,
        "timeout": 1,
        "segfault": 0,
        "not_checked": 1,
        "check_was_interrupted_by_user": 0,
    }


@pytest.mark.parametrize(
    "documents",
    [
        [{"shard": 0, "shards": 2, "verdicts": {}}],
        [{"shard": 0, "shards": 2, "verdicts": {}}, {"shard": 0, "shards": 2, "verdicts": {}}],
        [{"shard": 0, "shards": 2, "verdicts": {}}, {"shard": 1, "shards": 3, "verdicts": {}}],
        [{"shard": 0, "shards": 2, "verdicts": {}}, {"shard": 1, "shards": 2, "verdicts": []}],
    ],
)
def test_merge_refuses_a_missing_duplicate_or_foreign_shard(
    tmp_path: Path, capsys, documents: list[dict[str, object]]
) -> None:
    paths = []
    for index, document in enumerate(documents):
        path = tmp_path / f"shard-{index}.json"
        path.write_text(json.dumps(document))
        paths.append(str(path))

    out = tmp_path / "stats.json"
    assert mutation_shards.main(["merge", *paths, "--shards", "2", "--out", str(out)]) == 2
    assert "mutation shards:" in capsys.readouterr().err
    assert not out.exists()


def test_the_real_package_is_split_without_overlap() -> None:
    shards = mutation_shards.assignment(8)

    owned = [path for shard in shards for path in shard]
    assert len(owned) == len(set(owned)) == len(mutation_shards.modules())
    assert all(shards)


def test_ci_runs_every_shard_on_push_and_gates_80_percent() -> None:
    workflow = MUTATION_WORKFLOW.read_text(encoding="utf-8")

    assert "push:\n    branches: [master]" in workflow
    assert "workflow_call:" in workflow
    assert "SHARDS: 8" in workflow
    assert "shard: [0, 1, 2, 3, 4, 5, 6, 7]" in workflow
    assert "fail-fast: false" in workflow
    assert "--min 80" in workflow
    assert "needs: shard" in workflow


def test_release_publishes_the_gated_metrics() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")

    assert "uses: ./.github/workflows/mutation.yml" in workflow
    assert "needs: mutation" in workflow
    assert "--min 80 --out artifacts/quality-metrics.json" in workflow
    assert "artifacts/quality-metrics.json\n" in workflow.split("Publish GitHub release")[1]
