# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A tab title holding a line or paragraph separator stays inside its one row."""

from dataclasses import replace

import pytest

from agent_while_true import ui
from agent_while_true.config import Config
from tests.test_ui_cells_and_details import NOW
from tests.test_ui_rendered_dashboard import _claude


@pytest.mark.parametrize("separator", ["\u2028", "\u2029"])
def test_safe_text_removes_unicode_line_separators(separator: str) -> None:
    assert ui.safe_text(f"a{separator}b") == "ab"


@pytest.mark.parametrize("separator", ["\u2028", "\u2029"])
@pytest.mark.parametrize("width", [80, 200])
def test_a_separator_in_a_title_does_not_split_its_row(separator: str, width: int) -> None:
    session = replace(_claude(), title=f"left{separator}right")
    frame = ui.render_status([session], now=NOW, config=Config(), width=width)
    assert "leftright" in frame
    assert frame.splitlines() == frame.split("\n")
    assert all(ui._cell_width(row) == width for row in frame.splitlines())
