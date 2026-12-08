"""Runs the real app.py with Streamlit's AppTest. Gemini, the database and
SMTP are replaced by fakes, so nothing external is contacted."""
import sys
import types
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")

GOOD_LEAD = {
    "customer_name": "Ali", "business_type": "Retail", "business_name": None,
    "requirement": "AI chatbot", "email": "ali@example.com",
    "phone": None, "intent": "ORDER",
}


class World:
    """Holds the fakes and records every call."""

    def __init__(self):
        self.saved_messages, self.saved_leads = [], []
        self.sent, self.released, self.claims = [], [], []
        self.claim_result = True
        self.reply = "Happy to help!"
        self.reply_error = None
        self.lead = dict(GOOD_LEAD)
        self.lead_error = None
        self.send_error = None
        self.extract_calls = 0


@pytest.fixture
def world(monkeypatch):
    w = World()

    ai = types.ModuleType("ai_agent")

    def get_ai_response(message, history=None):
        if w.reply_error:
            raise w.reply_error
        return w.reply

    def extract_customer_lead(history):
        w.extract_calls += 1
        if w.lead_error:
            raise w.lead_error
        return dict(w.lead)

    ai.get_ai_response = get_ai_response
    ai.extract_customer_lead = extract_customer_lead

    db = types.ModuleType("database")
    db.init_db = lambda: None
    db.save_message = lambda *a: w.saved_messages.append(a)
    db.save_lead = lambda **kw: w.saved_leads.append(kw)
    db.get_lead_for_notification = lambda sid: (
        9, "Ali", None, "Retail", "AI chatbot", "ali@example.com", None,
        w.lead["intent"],
    )

    def claim(lead_id, category):
        w.claims.append((lead_id, category))
        return w.claim_result

    db.claim_lead_notification = claim
    db.release_lead_notification = lambda i, c: w.released.append((i, c))

    notif = types.ModuleType("notifications")

    def send_notification(subject, body):
        if w.send_error:
            raise w.send_error
        w.sent.append((subject, body))
        return True

    notif.send_notification = send_notification

    monkeypatch.setitem(sys.modules, "ai_agent", ai)
    monkeypatch.setitem(sys.modules, "database", db)
    monkeypatch.setitem(sys.modules, "notifications", notif)
    return w


def _run(text):
    at = AppTest.from_file(APP, default_timeout=15).run()
    assert not at.exception
    at.chat_input[0].set_value(text).run()
    return at


def _banner_texts(at):
    return [e.value for e in (list(at.error) + list(at.success)
                              + list(at.warning) + list(at.info))]


def test_happy_path_is_silent_for_the_customer(world):
    at = _run("I want to order an AI chatbot, I am Ali")
    assert not at.exception
    assert _banner_texts(at) == []
    roles = [m[1] for m in world.saved_messages]
    assert roles == ["user", "assistant"]
    assert world.saved_messages[0][3] == "ORDER"
    assert len(world.saved_leads) == 1
    assert world.saved_leads[0]["intent"] == "ORDER"
    assert len(world.sent) == 1
    assert world.sent[0][0] == "New ORDER Lead - P&MA AI Systems"
    assert world.released == []


def test_notification_not_sent_when_claim_lost(world):
    world.claim_result = False
    at = _run("hello I am Ali")
    assert not at.exception
    assert world.sent == []


def test_email_failure_releases_claim_and_shows_nothing(world):
    world.send_error = RuntimeError("smtp password wrong")
    at = _run("hello I am Ali")
    assert not at.exception
    assert world.released == [(9, "ORDER")]
    assert _banner_texts(at) == []


def test_ai_failure_shows_generic_error_without_details(world):
    world.reply_error = RuntimeError("psycopg connection string leaked")
    at = _run("hello")
    assert not at.exception
    errors = [e.value for e in at.error]
    assert len(errors) == 1 and "leaked" not in errors[0]
    assert world.extract_calls == 0
    assert [m[1] for m in world.saved_messages] == ["user"]


def test_lead_extraction_failure_is_silent(world):
    world.lead_error = ValueError("boom")
    at = _run("hello")
    assert not at.exception
    assert _banner_texts(at) == []
    assert world.saved_leads == []


def test_no_customer_details_means_no_lead(world):
    world.lead = {k: None for k in GOOD_LEAD} | {"intent": "INQUIRY"}
    _run("hello")
    assert world.saved_leads == [] and world.sent == []


def test_oversized_message_is_capped_at_the_limit(world):
    # Streamlit's chat_input(max_chars=...) trims the text itself. The
    # server-side check in validate_user_message is a second safety net
    # (unit-tested in test_lead_utils.py).
    _run("x" * 2500)
    user_rows = [m for m in world.saved_messages if m[1] == "user"]
    assert len(user_rows) == 1 and len(user_rows[0][2]) <= 2000


def test_blank_message_rejected(world):
    at = _run("   ")
    assert world.saved_messages == []


def test_rate_limit_after_six_quick_messages(world):
    at = AppTest.from_file(APP, default_timeout=15).run()
    for i in range(6):
        at.chat_input[0].set_value(f"message {i}").run()
    assert len(world.saved_messages) == 12
    at.chat_input[0].set_value("one too many").run()
    assert any("quickly" in w.value for w in at.warning)
    assert len(world.saved_messages) == 12
