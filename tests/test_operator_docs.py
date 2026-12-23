# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Operator instructions that must match how the watcher behaves."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def test_read_only_observe_commands_cannot_attach_to_a_service() -> None:
    """A plain interactive `run` attaches and ignores the mode flag."""
    for name in ("README.md", "docs/USAGE.md"):
        text = _text(name)
        assert "run --standalone --observe --all" in text
        assert "run --observe --all" not in text, name


def test_no_instruction_blindly_presses_a_switch_that_starts_on() -> None:
    """Full-auto starts auto-yes on, so pressing `y` would turn it off."""
    for name in ("README.md", "docs/USAGE.md"):
        text = _text(name)
        for claim in ("Press `y`", "`y` separately", "enable `y` again", "re-enable A/y"):
            assert claim not in text, f"{name}: {claim}"


def test_usage_guide_describes_the_service_and_attached_view() -> None:
    usage = _text("docs/USAGE.md")

    assert "restarts a running service" in usage
    assert "run once more with the same flags as before" in usage
    assert "account labels after the first dashboard attaches" in usage
    assert "outside Codex and Claude timed retries" in usage


def test_contributor_documents_require_the_pipeline_before_a_commit() -> None:
    assert "required pre-commit set" not in _text("docs/DEVELOPMENT.md")
    assert "Before every commit, run `./localPipeline.sh --noRun`" in _text("docs/PLAN.md")


def test_current_baseline_names_the_verified_codex_release() -> None:
    for name in ("docs/PLAN.md", "docs/OPEN_ISSUES.md"):
        assert "0.162.1" not in _text(name), name
