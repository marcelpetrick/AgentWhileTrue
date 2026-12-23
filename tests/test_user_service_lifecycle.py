# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The user service comes back with the desktop and gives up on a broken setup."""

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIT = ROOT / "systemd" / "agent-while-true.service"
INSTALLER = ROOT / "scripts" / "install-user-service.sh"


def _values(section: str, key: str) -> list[str]:
    """Every value of ``key`` in ``section``; a unit file may repeat a key."""
    current = ""
    found: list[str] = []
    for line in UNIT.read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            current = line.strip("[]")
        elif current == section and line.startswith(f"{key}="):
            found.extend(line.partition("=")[2].split())
    return found


def test_whatever_stops_the_service_also_starts_it_again() -> None:
    """``PartOf=`` passes on a logout's stop, never the next login's start."""
    wanted = _values("Install", "WantedBy")

    assert set(_values("Unit", "PartOf")) <= set(wanted)
    # A lingering user manager, or a session without that target, still starts it.
    assert "default.target" in wanted


def test_a_start_that_always_fails_reaches_a_limit() -> None:
    (interval,) = _values("Unit", "StartLimitIntervalSec")
    (burst,) = _values("Unit", "StartLimitBurst")
    (delay,) = _values("Service", "RestartSec")

    # Twice the delay leaves every attempt as long to fail as it waits.
    assert int(burst) * int(delay.removesuffix("s")) * 2 <= int(interval)


def test_the_installer_clears_a_reached_limit_before_it_starts(tmp_path: Path) -> None:
    """A reached limit refuses manual starts too, also after the cause is fixed."""
    executable = tmp_path / ".local/bin/agent-while-true"
    executable.parent.mkdir(parents=True)
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    executable.chmod(0o700)
    fake = tmp_path / "fake-bin" / "systemctl"
    fake.parent.mkdir()
    calls = tmp_path / "calls"
    # reset-failed fails for a unit that systemd has not loaded as failed.
    fake.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n[ "$2" != reset-failed ]\n',
        encoding="utf-8",
    )
    fake.chmod(0o700)

    result = subprocess.run(
        [str(INSTALLER)],
        text=True,
        capture_output=True,
        timeout=5,
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "XDG_CONFIG_HOME": str(tmp_path / ".config"),
            "PATH": f"{fake.parent}:{os.environ['PATH']}",
            "CALLS": str(calls),
        },
    )

    assert result.returncode == 0, result.stderr
    made = calls.read_text(encoding="utf-8").splitlines()
    reset = made.index("--user reset-failed agent-while-true.service")
    assert reset < made.index("--user restart agent-while-true.service")
