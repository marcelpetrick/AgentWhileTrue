# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The session-bus socket is closed by its owner, not by garbage collection."""

import io
from pathlib import Path

import pytest

from agent_while_true import cli, doctor
from agent_while_true.config import Config
from agent_while_true.terminal import dbus, konsole
from agent_while_true.terminal.dbus import BusError, SessionBus
from agent_while_true.terminal.konsole import KonsoleAdapter
from tests.harness import FakeInspector


class FakeSocket:
    """A bus peer that authenticates and then hangs up on the first message."""

    opened: list[FakeSocket]

    def __init__(self, *args: object) -> None:
        self.closed = False
        self.incoming = b"OK 1234\r\n"
        # A reconnect may only happen once the previous socket is closed.
        assert all(earlier.closed for earlier in self.opened)
        self.opened.append(self)

    def settimeout(self, timeout: float) -> None:
        pass

    def connect(self, path: str) -> None:
        pass

    def sendall(self, data: bytes) -> None:
        pass

    def recv(self, size: int) -> bytes:
        data, self.incoming = self.incoming[:size], self.incoming[size:]
        return data

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def sockets(monkeypatch: pytest.MonkeyPatch) -> list[FakeSocket]:
    opened: list[FakeSocket] = []
    monkeypatch.setattr(FakeSocket, "opened", opened, raising=False)
    monkeypatch.setattr(dbus.socket, "socket", FakeSocket)
    return opened


@pytest.fixture
def connected(sockets: list[FakeSocket], monkeypatch: pytest.MonkeyPatch) -> list[FakeSocket]:
    """The production adapter on a fake bus that answers with no Konsole."""

    def reply(bus: SessionBus, serial: int) -> tuple[str, list[object]]:
        return "as", [["org.freedesktop.DBus"]]

    monkeypatch.setattr(SessionBus, "_await_reply", reply)
    monkeypatch.setattr(konsole, "find_qdbus", lambda: "/nonexistent/qdbus6")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent/bus")
    monkeypatch.setattr(cli, "SystemInspector", FakeInspector)
    return sockets


def _config(tmp_path: Path) -> Config:
    return Config(
        state_dir=tmp_path / "state",
        runtime_dir=tmp_path / "run",
        log_file=tmp_path / "logs" / "a.log",
    )


def test_a_failed_connection_is_closed_before_the_reconnect(sockets: list[FakeSocket]) -> None:
    bus = SessionBus(path="/nonexistent/bus")
    for _ in range(3):
        with pytest.raises(BusError, match="closed the connection"):
            bus.call("svc", "/p", "iface", "m")
    assert [sock.closed for sock in sockets] == [True, True, True]


def test_disconnecting_closes_the_socket_and_a_later_read_reopens_it(
    connected: list[FakeSocket],
) -> None:
    adapter = KonsoleAdapter()
    adapter.disconnect()  # nothing was opened yet
    assert adapter.is_available()
    assert adapter.services() == []
    assert [sock.closed for sock in connected] == [False]
    adapter.disconnect()
    assert [sock.closed for sock in connected] == [True]
    assert adapter.is_available()
    adapter.disconnect()
    assert [sock.closed for sock in connected] == [True, True]


@pytest.mark.parametrize("command", [cli.command_status, cli.command_quota])
def test_one_shot_commands_close_their_connection(
    connected: list[FakeSocket], tmp_path: Path, command
) -> None:
    assert command(_config(tmp_path), io.StringIO()) == cli.EXIT_OK
    assert [sock.closed for sock in connected] == [True]


def test_doctor_closes_its_connection(
    connected: list[FakeSocket], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    doctor.run(_config(tmp_path))
    assert [sock.closed for sock in connected] == [True]


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        (["run", "--once", "--observe"], cli.EXIT_ERROR),  # no session to pick
        (["run", "--all", "--once", "--observe"], cli.EXIT_OK),  # the watcher ran
    ],
)
def test_a_watcher_closes_its_connection_when_it_ends(
    connected: list[FakeSocket],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    arguments: list[str],
    code: int,
) -> None:
    for name in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    assert cli.main(arguments, stream=io.StringIO()) == code
    assert [sock.closed for sock in connected] == [True]


def test_a_crashing_watcher_still_closes_its_connection(
    connected: list[FakeSocket], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(*args: object, **kwargs: object) -> int:
        raise KeyboardInterrupt

    for name in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setattr(cli, "_loop", crash)
    with pytest.raises(KeyboardInterrupt):
        cli.main(["run", "--all", "--once", "--observe"], stream=io.StringIO())
    assert [sock.closed for sock in connected] == [True]
