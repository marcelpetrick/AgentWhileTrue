# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Structured event logging that structurally cannot leak terminal content.

Terminal output routinely contains API keys, passwords, customer data and
source code (vision DANGER 15). The rule is "log events, not content", and here
that rule is enforced by the log API rather than by reviewer discipline: an
event is a set of key/value fields, and the helper that turns screen text into a
loggable value returns a SHA-256 fingerprint, never the text.
"""

import contextlib
import fcntl
import hashlib
import logging
import logging.handlers
import os
import re
import time
from collections.abc import Iterator, Mapping
from datetime import datetime
from io import TextIOWrapper
from pathlib import Path
from typing import Any, cast

from agent_while_true.version import __version__

LOGGER_NAME = "agent_while_true"

#: Vision section 31.
MAX_LOG_BYTES = 10 * 1024 * 1024
LOG_BACKUPS = 5

#: The mode every log file is created with. The log records which sessions the
#: supervisor controls, which is not something other local users need to read.
LOG_FILE_MODE = 0o600

#: How often, and how far apart, one record tries for the shared log lock. A
#: writer holds it for microseconds; only a stopped process holds it longer.
_LOCK_ATTEMPTS = 20
_LOCK_RETRY_SECONDS = 0.005


class OwnerOnlyRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """A rotating handler whose every file is created owner-only.

    The stock handler creates each successor with the process umask, so a log
    chmodded once at startup silently becomes world-readable at the first
    rollover - as observed on 2026-09-20, where the live log and its backup were
    both ``-rw-r--r--`` while the file written before the rotation was not. The
    permission has to be a property of how the file is opened, not a one-off.

    Several watchers share one log. Each record therefore first follows a
    rotation another watcher made, and only the holder of a lock on the log's
    directory rotates; the lock cannot be on a file that rotation renames.
    """

    _may_rotate = False

    def emit(self, record: logging.LogRecord) -> None:
        with self._shared_lock() as self._may_rotate:
            self._follow_rotation()
            super().emit(record)

    def shouldRollover(self, record: logging.LogRecord) -> bool:  # noqa: N802 - stdlib name
        """Decide by the shared file's size, not by what this process wrote."""
        if not self._may_rotate or self.maxBytes <= 0 or self.stream is None:
            return False
        size = os.fstat(self.stream.fileno()).st_size
        added = len(f"{self.format(record)}{self.terminator}".encode(errors="replace"))
        return size > 0 and size + added >= self.maxBytes

    @contextlib.contextmanager
    def _shared_lock(self) -> Iterator[bool]:
        """Yield whether the lock is held; a record is written either way."""
        try:
            directory = os.open(Path(self.baseFilename).parent, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            yield False
            return
        try:
            yield _try_lock(directory)
        finally:
            os.close(directory)

    def _follow_rotation(self) -> None:
        # Without a readable log directory the open stream is all there is.
        with contextlib.suppress(OSError):
            if self.stream is not None and self._is_current(self.stream):
                return
            # Assigned before the old stream closes: on a full disk that close
            # fails, and the next record would meet a closed stream.
            stale, self.stream = self.stream, self._open()
            if stale is not None:
                stale.close()

    def _is_current(self, stream: TextIOWrapper) -> bool:
        try:
            return os.path.samestat(os.fstat(stream.fileno()), Path(self.baseFilename).stat())
        except FileNotFoundError, ValueError:  # ValueError: the stream is closed
            return False

    def _open(self) -> TextIOWrapper:
        def opener(path: str, flags: int) -> int:
            return os.open(path, flags, LOG_FILE_MODE)

        return cast(
            TextIOWrapper,
            open(
                self.baseFilename,
                self.mode,
                encoding=self.encoding,
                errors=self.errors,
                opener=opener,
            ),
        )


def _try_lock(descriptor: int) -> bool:
    for attempt in range(_LOCK_ATTEMPTS):
        if attempt:
            time.sleep(_LOCK_RETRY_SECONDS)
        with contextlib.suppress(OSError):
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
    return False


#: Field values are single-token by construction; anything with whitespace or a
#: quote is quoted so a parser can still split the line on spaces.
_NEEDS_QUOTING = re.compile(r'[\s"=]')

#: Length of the screen fingerprint kept in logs. Twelve hex characters is ample
#: to distinguish prompts within one session and far too little to be inverted.
FINGERPRINT_CHARS = 12


def fingerprint(lines: list[str] | str) -> str:
    """Return a short, stable fingerprint of screen content.

    This is the *only* sanctioned way for terminal text to influence a log line.
    Trailing whitespace is stripped per line so that a redraw with different
    padding does not look like a different prompt.
    """
    text = "\n".join(lines) if isinstance(lines, list) else lines
    normalised = "\n".join(line.rstrip() for line in text.splitlines())
    digest = hashlib.sha256(normalised.encode("utf-8", errors="replace")).hexdigest()
    return digest[:FINGERPRINT_CHARS]


def _format_value(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    text = str(value)
    if not text:
        return '""'
    if _NEEDS_QUOTING.search(text):
        escaped = text.replace('"', '\\"')
        return f'"{escaped}"'
    return text


def format_event(event: str, fields: Mapping[str, Any]) -> str:
    """Render one event as ``event=… key=value …``."""
    parts = [f"event={_format_value(event)}"]
    parts.extend(f"{key}={_format_value(value)}" for key, value in fields.items())
    return " ".join(parts)


class EventLogger:
    """Thin wrapper that only ever emits key/value events.

    There is intentionally no ``log(message)`` method: free text is how terminal
    content ends up in a log file by accident.
    """

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def event(self, level: int, event: str, /, **fields: Any) -> None:
        # Read at emission (also correct after fork); callers cannot impersonate
        # a different controller when several watchers share one event file.
        fields.update(controller_pid=os.getpid(), controller_version=__version__)
        self._logger.log(level, format_event(event, fields))

    def debug(self, event: str, /, **fields: Any) -> None:
        self.event(logging.DEBUG, event, **fields)

    def info(self, event: str, /, **fields: Any) -> None:
        self.event(logging.INFO, event, **fields)

    def warning(self, event: str, /, **fields: Any) -> None:
        self.event(logging.WARNING, event, **fields)

    def error(self, event: str, /, **fields: Any) -> None:
        self.event(logging.ERROR, event, **fields)


def setup(
    log_file: Path,
    *,
    level: int = logging.INFO,
    to_stderr: bool = False,
    max_bytes: int = MAX_LOG_BYTES,
    backups: int = LOG_BACKUPS,
) -> EventLogger:
    """Configure and return the event logger.

    The log directory is created with owner-only permissions, and every log
    file is *opened* 0600 rather than chmodded once, so the permission survives
    rotation. A file that already existed is chmodded as well, which is what
    repairs a log left world-readable by an earlier version.
    """
    log_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False
    for existing in list(logger.handlers):
        logger.removeHandler(existing)
        existing.close()

    handler = OwnerOnlyRotatingFileHandler(
        log_file, maxBytes=max_bytes, backupCount=backups, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    with contextlib.suppress(OSError):  # an exotic filesystem may refuse chmod
        log_file.chmod(0o600)

    if to_stderr:
        stderr_handler = logging.StreamHandler()
        stderr_handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(stderr_handler)

    return EventLogger(logger)


def get_logger() -> EventLogger:
    """Return an event logger over the already-configured handlers."""
    return EventLogger(logging.getLogger(LOGGER_NAME))


def read_history(path: Path, *, limit: int = 10) -> list[str]:
    """Read only the tail needed for recent structured events."""
    if limit <= 0:
        return []
    try:
        with path.open("rb") as stream:
            stream.seek(0, 2)
            remaining = stream.tell()
            chunks: list[bytes] = []
            newlines = 0
            while remaining and newlines <= limit:
                size = min(8192, remaining)
                remaining -= size
                stream.seek(remaining)
                chunk = stream.read(size)
                chunks.append(chunk)
                newlines += chunk.count(b"\n")
    except OSError:
        return []
    rows = b"".join(reversed(chunks)).decode("utf-8", errors="replace").splitlines()
    return rows[-limit:]
