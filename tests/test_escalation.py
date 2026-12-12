import pytest

import escalation

POSITIVE = [
    "I want a refund",
    "Please refund me",
    "I want my money back",
    "This is a scam!",
    "I need to talk to a human",
    "Can I speak with your manager?",
    "I have a complaint about the service",
    "I was charged twice",
    "I haven\u2019t received my project",
    "My payment failed yesterday",
    "paisay wapas chahiye",
    "mera refund chahiye",
    "mujhe apne payment ka masla hai",
    "mera order nahi aaya",
    "paise kat gaye lekin order nahi mila",
    "mujhe manager se baat karni hai",
    "mujhe complaint karni hai",
    "yeh to fraud hai",
]

NEGATIVE = [
    "I want an AI chatbot for my store",
    "How much does a website cost?",
    "I want a human-like chatbot",
    "Tell me about your services",
    "In order to start, what do you need?",
    "I need a chatbot to handle customer complaints",
    "I need an AI chatbot for fraud detection",
    "mujhe apne store ke liye chatbot chahiye",
    "mujhe website chahiye",
    "payment gateway ke saath website banani hai",
    "mujhe fraud detection wala chatbot chahiye",
    "aap ki services kya hain",
    "",
    None,
]

LEAD = (7, "Ali", "Ali Traders", "Retail", "AI chatbot",
        "ali@example.com", "+923001234567", "ORDER")
LEAD_NO_CONTACT = (7, "Ali", None, None, None, None, None, "INQUIRY")
LEAD_PHONE_ONLY = (7, "Ali", None, None, None, "", "+923001234567", "INQUIRY")


class Sender:
    def __init__(self, fail_times=0):
        self.calls = []
        self.fail_times = fail_times

    def __call__(self, subject, body):
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("smtp down")
        self.calls.append((subject, body))
        return True


def _pending():
    return {"escalation_pending": True, "escalation_message": "I want a refund"}


@pytest.mark.parametrize("text", POSITIVE)
def test_escalation_phrases_are_detected(text):
    assert escalation.is_escalation_request(text)


@pytest.mark.parametrize("text", NEGATIVE)
def test_normal_sales_messages_are_not_escalations(text):
    assert not escalation.is_escalation_request(text)


def test_note_escalation_sets_state():
    state = {}
    assert escalation.note_escalation(state, "I want a refund") is True
    assert state["escalation_pending"] is True
    assert state["escalation_message"] == "I want a refund"


def test_note_escalation_keeps_the_first_message():
    state = {}
    escalation.note_escalation(state, "I want a refund")
    assert escalation.note_escalation(state, "This is a scam") is False
    assert state["escalation_message"] == "I want a refund"


def test_note_escalation_ignores_normal_messages():
    state = {}
    assert escalation.note_escalation(state, "Tell me about your services") is False
    assert state == {}


def test_note_escalation_truncates_long_messages():
    state = {}
    escalation.note_escalation(state, "I want a refund " + "x" * 1000)
    assert len(state["escalation_message"]) == escalation.MAX_STORED_MESSAGE_CHARS


def test_note_escalation_does_nothing_after_the_alert_was_sent():
    state = {"escalation_sent": True}
    assert escalation.note_escalation(state, "I want a refund") is False
    assert "escalation_pending" not in state


def test_nothing_is_sent_when_no_escalation_is_pending():
    sender = Sender()
    assert escalation.send_pending_escalation({}, LEAD, sender) is False
    assert sender.calls == []


def test_nothing_is_sent_without_a_lead():
    sender = Sender()
    state = _pending()
    assert escalation.send_pending_escalation(state, None, sender) is False
    assert sender.calls == []
    assert state["escalation_pending"] is True


def test_nothing_is_sent_without_contact_details_but_stays_pending():
    sender = Sender()
    state = _pending()
    assert escalation.send_pending_escalation(state, LEAD_NO_CONTACT, sender) is False
    assert sender.calls == []
    assert state["escalation_pending"] is True


def test_alert_is_sent_once_the_lead_has_an_email():
    sender = Sender()
    state = _pending()
    assert escalation.send_pending_escalation(state, LEAD, sender) is True
    assert len(sender.calls) == 1
    assert state["escalation_sent"] is True
    assert state["escalation_pending"] is False


def test_alert_is_sent_with_a_phone_number_only():
    sender = Sender()
    state = _pending()
    assert escalation.send_pending_escalation(state, LEAD_PHONE_ONLY, sender) is True
    assert len(sender.calls) == 1


def test_alert_is_never_sent_twice():
    sender = Sender()
    state = _pending()
    escalation.send_pending_escalation(state, LEAD, sender)
    assert escalation.send_pending_escalation(state, LEAD, sender) is False
    assert len(sender.calls) == 1


def test_failed_send_stays_pending_and_is_retried():
    sender = Sender(fail_times=1)
    state = _pending()
    assert escalation.send_pending_escalation(state, LEAD, sender) is False
    assert state["escalation_pending"] is True
    assert not state.get("escalation_sent")
    assert escalation.send_pending_escalation(state, LEAD, sender) is True
    assert len(sender.calls) == 1


def test_alert_text_contains_customer_details_and_message():
    sender = Sender()
    escalation.send_pending_escalation(_pending(), LEAD, sender)
    subject, body = sender.calls[0]
    assert "follow-up" in subject
    for text in ("Ali", "ali@example.com", "+923001234567", "I want a refund"):
        assert text in body
