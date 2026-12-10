import types
from datetime import datetime
from pathlib import Path

from streamlit.testing.v1 import AppTest

ADMIN_FILE = str(Path(__file__).resolve().parents[1] / "admin.py")

LEAD_COLUMNS = [
    "id", "session_id", "customer_name", "business_type", "requirement",
    "intent", "created_at", "email", "phone", "business_name",
    "lead_status", "email_notified", "inquiry_notified", "order_notified",
    "reminder_due_at", "reminder_sent", "reminder_claimed_at",
    "lead_score", "lead_priority", "ai_recommendation", "revenue_amount",
    "revenue_currency", "converted_at", "is_test",
]

NOW = datetime(2026, 12, 9, 10, 0, 0)

LEAD_ROWS = [
    (12, "s-test", "Test Customer", "Retail", "test", "INQUIRY", NOW,
     "test@example.com", "000", "Test Fashion Store", "Contacted",
     False, False, False, None, False, None, 20, "Low", "-", None, None,
     None, 1),
    (11, "s-real", "Ahmed Khan", "Retail", "AI chatbot", "ORDER", NOW,
     "ahmed@example.com", "+923001234567", "Fashion Hub", "New",
     False, False, False, None, False, None, 80, "High", "Follow up",
     None, None, None, 0),
]

MESSAGE_COLUMNS = ["id", "session_id", "role", "message", "category", "created_at"]

MESSAGE_ROWS = [
    (3, "s-real", "assistant", "Hello Ahmed", "ORDER", NOW),
    (2, "s-real", "user", "I want a chatbot", "ORDER", NOW),
    (1, "s-test", "user", "test message", "INQUIRY", NOW),
]


class FakeCursor:
    def __init__(self):
        self.description = []
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=None):
        q = " ".join(str(query).split()).lower()
        columns, rows = [], []
        if q.startswith("select * from leads"):
            columns, rows = LEAD_COLUMNS, LEAD_ROWS
        elif q.startswith("select * from messages"):
            columns, rows = MESSAGE_COLUMNS, MESSAGE_ROWS
        elif "from conversation_verifications" in q:
            columns, rows = ["session_id", "status"], []
        elif "from followups" in q:
            columns = ["id", "customer_name", "business_name",
                       "customer_email", "subject", "message", "sent_at"]
        self.description = [types.SimpleNamespace(name=c) for c in columns]
        self._rows = list(rows)

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return FakeCursor()

    def commit(self):
        pass

    def close(self):
        pass


def test_dashboard_sections_run_with_data(monkeypatch):
    import database

    monkeypatch.setenv("ADMIN_PASSWORD", "test-only-password-123456")
    monkeypatch.setattr(database, "get_connection", lambda: FakeConnection())
    monkeypatch.setattr(database, "init_db", lambda: None)
    monkeypatch.setattr(database, "get_all_proposals", lambda: [])
    monkeypatch.setattr(database, "init_proposals_table", lambda: None)
    monkeypatch.setattr(database, "init_conversation_verification_table", lambda: None)

    at = AppTest.from_file(ADMIN_FILE, default_timeout=60)
    at.session_state["admin_authenticated"] = True
    at.run()

    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    headers = [h.value.strip() for h in at.header]
    assert "Customer Leads" in headers
    labels = [s.label for s in at.selectbox]
    assert "Select Customer for Status Update" in labels
