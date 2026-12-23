# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The reset grace and the screen tail stay within values the watcher can use."""

from pathlib import Path

import pytest

from agent_while_true.config import Config, ConfigError, load


@pytest.mark.parametrize("grace", [-1.0, 86400.1, float("inf"), float("nan"), "60", True, None])
def test_an_unusable_reset_grace_is_refused(grace) -> None:
    with pytest.raises(ConfigError, match="RESET_GRACE needs a period between 0s and 24h"):
        Config(reset_grace=grace)


@pytest.mark.parametrize("lines", [0, -5, 1001, 40.0, True, None])
def test_an_unusable_line_count_is_refused(lines) -> None:
    """Zero would read the whole window, a negative count all but its top rows."""
    with pytest.raises(ConfigError, match="VISIBLE_LINES needs a whole number between 1 and 1000"):
        Config(visible_lines=lines)


def test_the_limits_themselves_are_accepted() -> None:
    assert Config(reset_grace=0, visible_lines=1).reset_grace == 0
    assert Config(reset_grace=86400, visible_lines=1000).visible_lines == 1000


@pytest.mark.parametrize(("key", "value"), [("RESET_GRACE", "100000000h"), ("VISIBLE_LINES", "0")])
def test_a_configured_value_out_of_range_is_refused(tmp_path: Path, key: str, value: str) -> None:
    with pytest.raises(ConfigError, match=key):
        load(config_path=tmp_path / "none", environ={f"AGENT_WHILE_TRUE_{key}": value})
