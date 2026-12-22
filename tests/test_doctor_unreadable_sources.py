# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Doctor reports a source that breaks while it is read instead of raising."""

from pathlib import Path

from agent_while_true.doctor import Check, Status, check_claude_bridge, check_konsole
from agent_while_true.terminal.base import TerminalUnavailableError


def test_settings_that_are_not_utf8_are_reported(tmp_path: Path) -> None:
    settings = tmp_path / "settings.json"
    settings.write_bytes(b"\xff")
    assert check_claude_bridge(settings, tmp_path / "proxy") == Check(
        "Claude quota bridge", Status.WARN, "settings unreadable or malformed"
    )


class _VanishingBus:
    """The bus answers the service listing and is gone for the session listing."""

    def is_available(self) -> bool:
        return True

    def services(self) -> list[str]:
        return ["org.kde.konsole-1"]

    def list_sessions(self):
        raise TerminalUnavailableError("cannot list D-Bus services")


def test_a_bus_lost_before_the_session_listing_gives_failure_rows() -> None:
    assert check_konsole(_VanishingBus()) == (  # type: ignore[arg-type]
        Check("Konsole D-Bus", Status.FAIL, "TerminalUnavailableError"),
        Check("Konsole sessions", Status.FAIL, "cannot enumerate"),
        Check("Konsole input", Status.FAIL, "cannot probe"),
    )
