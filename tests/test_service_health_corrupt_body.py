# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A damaged compressed status body is unreachable, never a dead polling thread."""

import gzip
import io
from datetime import UTC, datetime

import pytest

from agent_while_true.service_health import HealthState, StatusPageClient

NOW = datetime(2026, 9, 5, 20, 50, tzinfo=UTC)
#: A valid gzip header followed by a reserved deflate block type.
CORRUPT = gzip.compress(b"{}")[:10] + b"\xff" * 16


class _Response(io.BytesIO):
    status = 200
    headers = {"Content-Encoding": "gzip"}  # noqa: RUF012 - read-only stand-in


@pytest.mark.parametrize("body", [gzip.compress(b"{}")[:-4], CORRUPT], ids=["truncated", "corrupt"])
def test_a_damaged_gzip_body_is_unreachable(body: bytes) -> None:
    client = StatusPageClient("openai", opener=lambda *_args, **_kwargs: _Response(body))
    health = client.fetch(now=NOW)
    assert (health.state, health.detail) == (HealthState.UNKNOWN, "status-unreachable")
    assert health.checked_at == NOW
