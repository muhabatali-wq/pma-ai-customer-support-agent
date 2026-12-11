"""Tests for mark_test_leads.py. The database is fully mocked."""
import pytest

import database
import mark_test_leads
from test_reminders import FakeConnection


@pytest.fixture
def db(monkeypatch):
    state = {"log": [], "row": None, "rows": []}
    monkeypatch.setattr(database, "get_connection", lambda: FakeConnection(state))
    return state


LEAD = (11, "Ahmed Khan", "Fashion Hub", "ahmed@example.com", 0)


def _sql_kinds(state):
    return [sql.split()[0] for sql, _ in state["log"]]


def test_list_mode_only_selects(db, capsys):
    db["rows"] = [LEAD]
    assert mark_test_leads.main([]) == 0
    assert _sql_kinds(db) == ["SELECT"]
    assert "ahmed@example.com" in capsys.readouterr().out


def test_preview_never_updates(db, capsys):
    db["rows"] = [LEAD]
    assert mark_test_leads.main(["--ids", "11"]) == 0
    assert "UPDATE" not in _sql_kinds(db)
    assert "PREVIEW ONLY" in capsys.readouterr().out


def test_apply_without_yes_changes_nothing(db):
    db["rows"] = [LEAD]
    mark_test_leads.main(["--ids", "11", "--apply"], input_fn=lambda _: "no")
    assert "UPDATE" not in _sql_kinds(db)


def test_apply_with_yes_marks_only_given_ids(db):
    db["rows"] = [LEAD]
    mark_test_leads.main(["--ids", "11", "--apply"], input_fn=lambda _: "yes")
    update = [(s, p) for s, p in db["log"] if s.startswith("UPDATE")][0]
    assert "SET is_test = %s" in update[0]
    assert update[1] == (1, [11])


def test_undo_sets_flag_zero(db):
    db["rows"] = [LEAD]
    mark_test_leads.main(["--ids", "11", "--undo", "--apply"],
                         input_fn=lambda _: "yes")
    update = [(s, p) for s, p in db["log"] if s.startswith("UPDATE")][0]
    assert update[1] == (0, [11])


def test_unknown_id_changes_nothing(db, capsys):
    db["rows"] = []
    assert mark_test_leads.main(["--ids", "999", "--apply"],
                                input_fn=lambda _: "yes") == 1
    assert "UPDATE" not in _sql_kinds(db)


def test_undo_requires_ids(db):
    assert mark_test_leads.main(["--undo"]) == 2
    assert db["log"] == []


def test_script_never_deletes():
    source = open(mark_test_leads.__file__, encoding="utf-8").read().upper()
    assert "DELETE FROM" not in source
    assert "DROP " not in source
    assert "TRUNCATE" not in source
