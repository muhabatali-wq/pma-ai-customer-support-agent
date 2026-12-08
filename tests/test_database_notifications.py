import pytest

import database


class FakeCursor:
    def __init__(self, log, row):
        self.log, self.row = log, row

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.log.append((" ".join(sql.split()), params))

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, log, row):
        self.log, self.row = log, row

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return FakeCursor(self.log, self.row)


@pytest.fixture
def db(monkeypatch):
    state = {"log": [], "row": (1,)}
    monkeypatch.setattr(
        database, "get_connection",
        lambda: FakeConnection(state["log"], state["row"]),
    )
    return state


def test_claim_true_when_flag_changed(db):
    assert database.claim_lead_notification(7, "ORDER") is True
    sql, params = db["log"][0]
    assert "order_notified = 1" in sql and "COALESCE(order_notified, 0) = 0" in sql
    assert params == (7,)


def test_claim_false_when_already_taken(db):
    db["row"] = None
    assert database.claim_lead_notification(7, "INQUIRY") is False


@pytest.mark.parametrize("bad", ["order", "x", None, "ORDER; DROP TABLE leads"])
def test_unknown_category_rejected_without_touching_db(db, bad):
    with pytest.raises(ValueError):
        database.claim_lead_notification(1, bad)
    with pytest.raises(ValueError):
        database.release_lead_notification(1, bad)
    assert db["log"] == []


def test_release_keeps_email_flag_if_other_category_sent(db):
    database.release_lead_notification(3, "INQUIRY")
    sql, params = db["log"][0]
    assert "inquiry_notified = 0" in sql
    assert "COALESCE(order_notified, 0) = 1" in sql
    assert params == (3,)


def test_get_lead_for_notification_uses_parameter(db):
    db["row"] = (1, "Ali", None, None, "req", "a@b.co", None, "ORDER")
    assert database.get_lead_for_notification("sess-1")[7] == "ORDER"
    assert db["log"][0][1] == ("sess-1",)
