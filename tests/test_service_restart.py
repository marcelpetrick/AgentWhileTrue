# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Changing the service mode must replace the process that is already running."""

import subprocess
from pathlib import Path

from tests.test_scripts import SERVICE_INSTALLER, _service_installer_environment


def test_downgrade_restarts_the_running_service(tmp_path: Path) -> None:
    """`enable --now` leaves an active `run --auto` process typing."""
    environment, calls = _service_installer_environment(tmp_path)
    for arguments in (["--auto"], []):
        calls.unlink(missing_ok=True)
        subprocess.run([str(SERVICE_INSTALLER), *arguments], env=environment, check=True, timeout=5)
        assert calls.read_text().splitlines() == [
            "--user daemon-reload",
            "--user enable agent-while-true.service",
            "--user reset-failed agent-while-true.service",
            "--user restart agent-while-true.service",
        ]
