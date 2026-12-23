# SPDX-FileCopyrightText: 2026 Marcel Petrick
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A spent Codex limit is renewed by the provider's word, never by its reset clock."""

from dataclasses import replace
from datetime import timedelta

import pytest

from agent_while_true import providers
from agent_while_true.classify import Classification, Confidence, ProcessClass
from agent_while_true.config import Config, Mode, Policy
from agent_while_true.policy import Authorization, ResumeRequest, authorization_for, evaluate
from agent_while_true.proc import ProcessIdentity
from agent_while_true.quota import Availability, QuotaSnapshot
from agent_while_true.terminal.base import SessionRef
from tests import screens
from tests.test_quota_codex_limits_and_accounts import (  # noqa: F401 - clock is a fixture
    NOW,
    PAST,
    _event,
    _rollout,
    _source,
    clock,
)


def _snapshot(tmp_path, monkeypatch, *lines: str) -> QuotaSnapshot:
    return _source(monkeypatch, _rollout(tmp_path, "a", *lines)).snapshot(pid=1)


def test_a_passed_reset_leaves_the_spent_limit_unconfirmed(tmp_path, monkeypatch) -> None:
    snapshot = _snapshot(
        tmp_path,
        monkeypatch,
        _event("20:50:00", 100, reset=PAST),
        _event("20:59:59", 0, limit="other"),
    )
    assert not snapshot.is_stale(NOW)
    assert snapshot.availability is Availability.UNKNOWN
    assert snapshot.note == "reset-not-confirmed"
    # The expired window must not keep naming a limit or a reset to wait for.
    assert [window.used_percent for window in snapshot.windows] == [0.0]
    assert snapshot.exhausted_scopes == frozenset()
    assert snapshot.next_reset is None


def test_only_a_newer_event_of_the_spent_limit_renews_it(tmp_path, monkeypatch) -> None:
    snapshot = _snapshot(
        tmp_path,
        monkeypatch,
        _event("20:50:00", 100, reset=PAST),
        _event("20:59:58", 1),
        _event("20:59:59", 0, limit="other"),
    )
    assert snapshot.availability is Availability.AVAILABLE


def test_a_spent_newest_limit_outranks_an_unconfirmed_one(tmp_path, monkeypatch) -> None:
    snapshot = _snapshot(
        tmp_path,
        monkeypatch,
        _event("20:50:00", 100, reset=PAST),
        _event("20:59:59", 100, limit="other"),
    )
    assert snapshot.availability is Availability.EXHAUSTED
    assert len(snapshot.windows) == 1


@pytest.mark.parametrize("timed_retry", [True, False])
def test_an_unconfirmed_renewal_is_time_only_evidence_to_the_gate(
    tmp_path, monkeypatch, timed_retry: bool
) -> None:
    snapshot = _snapshot(
        tmp_path,
        monkeypatch,
        _event("20:50:00", 100, reset=PAST),
        _event("20:59:59", 0, limit="other"),
    )
    recognition = providers.CODEX.recognise(screens.CODEX_USAGE_LIMIT, now=NOW)
    assert recognition.reset_at is not None
    ref = SessionRef("konsole", "org.kde.konsole-1", "/Sessions/1")
    identity = ProcessIdentity(pid=1, start_time=2, tty="pts/3", exe="/opt/codex")
    config = Config(mode=Mode.AUTO, policy=Policy(allow_codex_auto_resume=True))
    # One second after the first moment at which either path may act at all.
    delay = config.retry_schedule[0] if timed_retry else config.reset_grace
    request = ResumeRequest(
        now=recognition.reset_at + timedelta(seconds=delay + 1),
        config=config,
        selected=True,
        selected_ref=ref,
        live_ref=ref,
        selected_identity=identity,
        live_identity=identity,
        classification=Classification(ProcessClass.CODEX, Confidence.HIGH, ("comm=codex",)),
        recognition=recognition,
        quota=replace(snapshot, observed_at=recognition.reset_at),
        limit_seen=True,
        timed_retry=timed_retry,
    )
    assert authorization_for(request) == (Authorization.TIME_ONLY, None)
    # Only the bounded retry may act on that; everything else needs the provider.
    assert evaluate(request).allowed is timed_retry
