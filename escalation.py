"""Alert the owner when a customer needs a human.

A customer who asks for a person or a refund, or who complains or reports a
payment problem, is passed to the owner by email, once per chat session, as
soon as the lead has an email address or phone number. This module imports
no Streamlit, database or SMTP code, so it is easy to test.
"""
import logging
import os
import re

logger = logging.getLogger(__name__)

MAX_STORED_MESSAGE_CHARS = 500

# Deliberately narrow: a sales inquiry such as "a chatbot for fraud detection"
# or "a bot that handles customer complaints" must not raise an alert.
_PHRASES = [
    "my refund", "a refund", "refund me", "refund my", "money back",
    "chargeback", "charged twice", "double charged", "double-charged",
    "overcharged",
    "i have a complaint", "i want to complain", "i would like to complain",
    "i'd like to complain", "file a complaint", "make a complaint",
    "i am complaining", "i'm complaining", "my complaint",
    "scammed", "scammer", "a scam", "cheated", "fraudster",
    "payment problem", "payment issue", "payment failed", "paid but",
    "not received", "haven't received", "have not received",
    "didn't receive", "did not receive",
    "lawyer", "attorney", "legal action", "legal notice", "sue you",
    "cancel my order", "cancel the order", "cancel my project",
    "paisay wapas", "paise wapas", "paisa wapas", "shikayat", "shikayet",
    "dhoka", "insan se baat",
    # Roman Urdu: refunds, payment problems, complaints, asking for a person.
    "refund chahiye", "refund chahta", "refund chahti", "refund chahte",
    "refund do", "refund karo", "refund kar do", "refund wapas",
    "payment ka masla", "payment ka maslah", "payment mein masla",
    "payment me masla", "payment masla", "payment nahi",
    "paise kat", "paisay kat", "paisa kat",
    "order nahi aaya", "order nahi mila",
    "complaint karni", "complaint karna", "meri complaint",
    "insaan se baat", "manager se baat", "owner se baat", "team se baat",
    "fraud ho", "fraud hai", "scam ho", "scam hai",
]

_PHRASE_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(p) for p in _PHRASES) + r")"
)

_HUMAN_RE = re.compile(
    r"\b(?:talk|speak|chat)(?:ing)? (?:to|with) (?:(?:a|an|the|your|real) )*"
    r"(?:human|person|agent|manager|owner|representative|someone|somebody"
    r"|team member)\b"
)


def _normalize(message):
    text = str(message or "").lower().replace("\u2019", "'")
    return re.sub(r"\s+", " ", text)


def is_escalation_request(message):
    """True when the message asks for a human, a refund, or is a complaint."""
    text = _normalize(message)
    return bool(_PHRASE_RE.search(text) or _HUMAN_RE.search(text))


def note_escalation(state, message):
    """Remember that this session needs a human. The first trigger wins.
    Returns True only when a new request was recorded."""
    if state.get("escalation_sent") or state.get("escalation_pending"):
        return False

    if not is_escalation_request(message):
        return False

    state["escalation_pending"] = True
    state["escalation_message"] = str(message).strip()[:MAX_STORED_MESSAGE_CHARS]
    return True


def send_pending_escalation(state, lead, send_fn):
    """Send the owner alert once contact details are known.

    lead is the tuple from get_lead_for_notification:
    (id, name, business_name, business_type, requirement, email, phone, intent)
    or None. send_fn(subject, body) sends the email. Returns True only when
    the alert was sent now; on failure the request stays pending so the next
    message tries again.
    """
    if not state.get("escalation_pending") or state.get("escalation_sent"):
        return False

    if not lead:
        return False

    (lead_id, customer_name, business_name, business_type,
     requirement, customer_email, customer_phone, intent) = lead

    if not (customer_email or customer_phone):
        return False

    company = os.getenv("COMPANY_NAME", "P&MA AI Systems")

    subject = f"Action needed: customer asked for follow-up - {company}"

    body = f"""
A customer needs a human follow-up - {company}

The customer asked for a person or a refund, or raised a complaint or a
payment problem. The AI assistant told them a team member will follow up.

Customer Name: {customer_name or "Not provided"}
Business Name: {business_name or "Not provided"}
Customer Email: {customer_email or "Not provided"}
Customer Phone: {customer_phone or "Not provided"}
Lead ID: {lead_id}

Customer message that triggered this alert:
{state.get("escalation_message") or "Not available"}

Please contact this customer.
"""

    try:
        send_fn(subject, body)
    except Exception:
        logger.exception("Escalation email failed for lead %s.", lead_id)
        return False

    state["escalation_sent"] = True
    state["escalation_pending"] = False
    return True
