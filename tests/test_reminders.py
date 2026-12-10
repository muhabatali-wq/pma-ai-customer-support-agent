"""Reminder tests. Database and email are fully mocked: nothing is sent."""
from datetime import datetime, timedelta, timezone

import pytest

import database
import reminder_worker


class FakeCursor:
    def __init__(self, state):
        self.state = state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.state["log"].append((" ".join(sql.split()), params))

    def fetchone(self):
        return self.state["row"]

    def fetchall(self):
        return self.state["rows"]


class FakeConnection:
    def __init__(self, state):
        self.state = state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return FakeCursor(self.state)


@pytest.fixture
def db(monkeypatch):
    state = {"log": [], "row": (1,), "rows": []}
    monkeypatch.setattr(database, "get_connection", lambda: FakeConnection(state))
    return state


# ---- scheduling -----------------------------------------------------------

@pytest.mark.parametrize("bad", [0, -1, 31, 100, True, "x", None, 1.5, float("nan")])
def test_schedule_rejects_invalid_days(db, bad):
    with pytest.raises(ValueError):
        database.schedule_reminder(5, bad)
    assert db["log"] == []


def test_schedule_accepts_1_to_30(db):
    database.schedule_reminder(5, 1)
    database.schedule_reminder(5, 30)
    assert len(db["log"]) == 2


def test_schedule_sql_excludes_test_and_closed_leads(db):
    database.schedule_reminder(5, 2)
    sql, params = db["log"][0]
    assert "COALESCE(is_test, 0) = 0" in sql
    assert "BTRIM(email) <> ''" in sql
    assert "'Converted', 'Lost'" in sql
    assert "reminder_claimed_at = NULL" in sql
    assert params[1] == 5


def test_schedule_raises_when_lead_not_eligible(db):
    db["row"] = None
    with pytest.raises(ValueError):
        database.schedule_reminder(5, 2)


def test_due_time_is_utc_based(db):
    before = datetime.now(timezone.utc).replace(tzinfo=None)
    database.schedule_reminder(5, 2)
    due = datetime.fromisoformat(db["log"][0][1][0])
    assert timedelta(days=1, hours=23) < due - before < timedelta(days=2, hours=1)


# ---- claiming -------------------------------------------------------------

def test_get_due_reminders_claims_atomically_with_filters(db):
    db["rows"] = [(7, "Ali", "ali@example.com")]
    result = database.get_due_reminders()
    sql, params = db["log"][0]

    assert result == [(7, "Ali", "ali@example.com")]
    assert "FOR UPDATE SKIP LOCKED" in sql
    assert "reminder_sent = 0" in sql
    assert "COALESCE(is_test, 0) = 0" in sql
    assert "BTRIM(email) <> ''" in sql
    assert "'Converted', 'Lost'" in sql
    assert "reminder_claimed_at IS NULL OR reminder_claimed_at <= %s" in sql
    assert "RETURNING" in sql


def test_claim_expiry_is_15_minutes(db):
    database.get_due_reminders()
    now_text, expiry_text, claim_text = db["log"][0][1]
    now = datetime.fromisoformat(now_text)
    expiry = datetime.fromisoformat(expiry_text)
    assert timedelta(minutes=14) < now - expiry <= timedelta(minutes=16)
    assert claim_text == now_text


def test_mark_sent_requires_an_active_claim(db):
    database.mark_reminder_sent(3)
    sql, params = db["log"][0]
    assert "reminder_claimed_at IS NOT NULL" in sql
    assert "reminder_sent = 0" in sql
    assert params == (3,)


def test_mark_sent_fails_when_nothing_updated(db):
    db["row"] = None
    with pytest.raises(RuntimeError):
        database.mark_reminder_sent(3)


def test_release_only_touches_unsent(db):
    database.release_reminder_claim(3)
    sql, params = db["log"][0]
    assert "reminder_sent = 0" in sql
    assert params == (3,)


# ---- worker (email and database both mocked) ------------------------------

class WorkerSpy:
    def __init__(self, monkeypatch, reminders, send=None, mark=None):
        self.sent, self.marked, self.released = [], [], []
        self.reminders = reminders
        monkeypatch.setattr(reminder_worker, "get_due_reminders",
                            lambda: self.reminders)
        monkeypatch.setattr(reminder_worker, "send_reminder_email",
                            send or self._send)
        monkeypatch.setattr(reminder_worker, "mark_reminder_sent",
                            mark or self.marked.append)
        monkeypatch.setattr(reminder_worker, "release_reminder_claim",
                            self.released.append)
        monkeypatch.setattr(reminder_worker.time, "sleep", lambda s: None)

    def _send(self, email, name):
        self.sent.append(email)
        return True


def test_worker_no_reminders(monkeypatch):
    spy = WorkerSpy(monkeypatch, [])
    assert reminder_worker.process_reminders() == 0
    assert spy.sent == []


def test_worker_success_marks_sent(monkeypatch):
    spy = WorkerSpy(monkeypatch, [(1, "Ali", "ali@example.com")])
    assert reminder_worker.process_reminders() == 0
    assert spy.sent == ["ali@example.com"]
    assert spy.marked == [1]
    assert spy.released == []


def test_worker_email_failure_releases_claim(monkeypatch):
    def boom(email, name):
        raise RuntimeError("smtp down")

    spy = WorkerSpy(monkeypatch, [(1, "Ali", "ali@example.com")], send=boom)
    assert reminder_worker.process_reminders() == 1
    assert spy.marked == []
    assert spy.released == [1]


def test_worker_unconfirmed_email_releases_claim(monkeypatch):
    spy = WorkerSpy(monkeypatch, [(1, "Ali", "a@example.com")],
                    send=lambda e, n: None)
    assert reminder_worker.process_reminders() == 1
    assert spy.marked == []
    assert spy.released == [1]


def test_worker_one_failure_does_not_stop_the_rest(monkeypatch):
    def flaky(email, name):
        if email == "bad@example.com":
            raise RuntimeError("fail")
        return True

    spy = WorkerSpy(
        monkeypatch,
        [(1, "Bad", "bad@example.com"), (2, "Ok", "ok@example.com")],
        send=flaky,
    )
    assert reminder_worker.process_reminders() == 1
    assert spy.marked == [2]
    assert spy.released == [1]


def test_worker_mark_failure_is_retried_and_never_releases(monkeypatch):
    attempts = []

    def failing_mark(lead_id):
        attempts.append(lead_id)
        raise RuntimeError("db down")

    spy = WorkerSpy(monkeypatch, [(1, "Ali", "a@example.com")],
                    mark=failing_mark)
    assert reminder_worker.process_reminders() == 1
    assert len(attempts) == reminder_worker.MARK_SENT_ATTEMPTS
    assert spy.released == []


def test_main_is_disabled_without_switch(monkeypatch):
    monkeypatch.delenv("REMINDERS_ENABLED", raising=False)
    called = []
    monkeypatch.setattr(reminder_worker, "process_reminders",
                        lambda: called.append(1) or 0)
    assert reminder_worker.main() == 0
    assert called == []


def test_main_runs_only_when_switch_is_1(monkeypatch):
    monkeypatch.setenv("REMINDERS_ENABLED", "1")
    monkeypatch.setattr(reminder_worker, "process_reminders", lambda: 2)
    assert reminder_worker.main() == 1
