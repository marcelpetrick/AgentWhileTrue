# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The PID in the lock file is diagnostics; failing to write it costs nothing."""

import errno
from pathlib import Path

import pytest

from agent_while_true.lock import LockHeldError, SingleInstanceLock


@pytest.mark.parametrize("call", ["ftruncate", "write"])
def test_a_full_runtime_directory_does_not_cost_the_lock(
    tmp_path: Path, monkeypatch, call: str
) -> None:
    def disk_full(*args: object) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    path = tmp_path / "agent-while-true.lock"
    lock = SingleInstanceLock(path=path)
    with monkeypatch.context() as patch:
        patch.setattr(f"agent_while_true.lock.os.{call}", disk_full)
        lock.acquire()

    assert lock.held
    with pytest.raises(LockHeldError):
        SingleInstanceLock(path=path).acquire()

    lock.release()
    with SingleInstanceLock(path=path) as successor:
        assert successor.held
