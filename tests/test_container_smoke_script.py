# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The image smoke test, driven by a fake container engine."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agent_while_true.simulate import SCENARIOS
from agent_while_true.version import __version__

ROOT = Path(__file__).parents[1]

ENGINE = f"""#!{sys.executable}
import os, sys

arguments = sys.argv[1:]
broken = os.environ.get("FAKE_BROKEN", "")
if arguments[0] in {{"info", "build"}}:
    raise SystemExit(0)
if arguments[:2] == ["image", "inspect"]:
    template = arguments[3]
    if "User" in template:
        print("10001:10001")
    elif "version" in template:
        print("{__version__}")
    else:
        print("GPL-3.0-or-later")
    raise SystemExit(0)
if "--entrypoint" in arguments:
    print("10001 None None")
    raise SystemExit(0)
command = arguments[arguments.index("agent-while-true-smoke:{__version__}") + 1 :]
if not command:
    if broken == "no-rows":
        print("nothing ran")
        raise SystemExit(0)
    for number in range({len(SCENARIOS)}):
        print(f"scenario-{{number}}  PASS")
    if broken == "scenario":
        print("scenario-broken  FAIL")
        raise SystemExit(1)
elif command == ["--version"]:
    print("Agent While True {__version__}")
elif command == ["--help"]:
    if broken == "help":
        raise SystemExit(1)
    print("usage: agent-while-true [-h]\\n  simulate  run a safety scenario")
elif command == ["doctor"] and broken == "doctor":
    print("all fine")
else:
    print("Container terminal supervision is unsupported", file=sys.stderr)
    raise SystemExit(64)
"""


def _smoke(tmp_path: Path, broken: str = "") -> subprocess.CompletedProcess[str]:
    (tmp_path / "scripts").mkdir()
    shutil.copy(ROOT / "scripts/container-smoke.sh", tmp_path / "scripts")
    (tmp_path / "src").symlink_to(ROOT / "src")
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / f"agent_while_true-{__version__}-py3-none-any.whl").touch()
    engine = tmp_path / "engine"
    engine.write_text(ENGINE, encoding="utf-8")
    engine.chmod(0o755)
    return subprocess.run(
        [str(tmp_path / "scripts/container-smoke.sh")],
        text=True,
        capture_output=True,
        timeout=30,
        env={
            **os.environ,
            "PYTHON": sys.executable,
            "PYTHONDONTWRITEBYTECODE": "1",
            "AGENT_WHILE_TRUE_CONTAINER_ENGINE": str(engine),
            "FAKE_BROKEN": broken,
        },
    )


def test_smoke_passes_a_sound_image(tmp_path: Path) -> None:
    result = _smoke(tmp_path)

    assert result.returncode == 0, result.stderr
    assert "container smoke passed" in result.stdout


@pytest.mark.parametrize(
    ("broken", "diagnostic"),
    [
        ("help", "--help"),
        ("doctor", "doctor was not refused"),
        ("scenario", "scenario-broken  FAIL"),
        ("no-rows", "0 passed, expected"),
    ],
)
def test_smoke_rejects_a_broken_image_and_says_why(
    tmp_path: Path, broken: str, diagnostic: str
) -> None:
    result = _smoke(tmp_path, broken)

    assert result.returncode == 1
    assert diagnostic in result.stderr
