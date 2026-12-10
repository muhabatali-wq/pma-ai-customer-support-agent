"""Proposal database tests (mocked connection, nothing real is touched)."""
import pytest

import database
from test_reminders import FakeConnection


@pytest.fixture
def db(monkeypatch):
    state = {"log": [], "row": None, "rows": []}
    monkeypatch.setattr(database, "init_proposals_table", lambda: None)
    monkeypatch.setattr(database, "get_connection", lambda: FakeConnection(state))
    return state


def test_get_all_proposals_uses_explicit_column_order(db):
    database.get_all_proposals()
    sql = db["log"][0][0]
    assert "SELECT *" not in sql
    columns = sql.split("SELECT")[1].split("FROM")[0].replace(" ", "").split(",")
    assert columns == [
        "id", "proposal_code", "lead_id", "customer_name",
        "business_name", "customer_email", "proposal_text",
        "price", "currency", "timeline", "pdf_path", "status",
        "created_at", "sent_at",
    ]
    assert "ORDER BY id DESC" in sql


@pytest.mark.parametrize("status", ["Sentt", "", None, "draft"])
def test_update_status_rejects_unknown_values(db, status):
    with pytest.raises(ValueError):
        database.update_proposal_status(1, status)
    assert db["log"] == []


# ---- lead status -----------------------------------------------------------

@pytest.mark.parametrize("status", ["converted", "Won", "", None])
def test_update_lead_status_rejects_unknown_values(db, status):
    with pytest.raises(ValueError):
        database.update_lead_status(1, status)
    assert db["log"] == []


def test_update_lead_status_unknown_lead(db):
    db["row"] = None
    with pytest.raises(ValueError):
        database.update_lead_status(99, "Contacted")


@pytest.mark.parametrize("status", database.LEAD_STATUSES)
def test_update_lead_status_is_parameterized(db, status):
    db["row"] = (1,)
    database.update_lead_status(1, status)
    sql, params = db["log"][0]
    assert "%s" in sql and status not in sql
    assert params == (status, 1)
