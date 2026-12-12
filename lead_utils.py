"""Pure helper functions for the customer chat.

This module deliberately imports nothing from Streamlit, the database,
Gemini or SMTP, so it can be unit-tested without any external service.
"""
import re

MAX_USER_MESSAGE_CHARS = 2000
MAX_USER_MESSAGES_PER_SESSION = 60
RATE_LIMIT_MAX_MESSAGES = 6
RATE_LIMIT_WINDOW_SECONDS = 60

INTENTS = ("INQUIRY", "ORDER")

_FIELD_LIMITS = {
    "customer_name": 100,
    "business_type": 100,
    "business_name": 150,
    "requirement": 1000,
    "email": 254,
    "phone": 30,
}

_EMPTY_VALUES = {"", "null", "none", "n/a", "na", "unknown", "not provided"}

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\s\-().]{5,28}$")

# Phrases that show buying intent. Matched from a word start.
# Removed vs. the original list because they also match plain questions:
# "ai chatbot", "ecommerce website", "ai ecommerce website",
# "product recommendations".
_ORDER_PHRASES = [
    "i want to order",
    "i want an ai",
    "i need an ai",
    "i want to build",
    "i need to build",
    "build an ai website",
    "create an ai website",
    "develop an ai website",
    "website for my ecommerce business",
    "i want a chatbot",
    "i need a chatbot",
    "hire you",
    "get your services",
    "looking to build",
    "looking for an ai website",
    "purchase",
    "quotation",
    "price for",
    "cost of",
]

_ORDER_PHRASE_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(p) for p in _ORDER_PHRASES) + r")"
)
# Whole words only, so "border", "reorder" or "recorder" do not match.
_ORDER_WORD_RE = re.compile(
    r"\b(?:orders?|ordered|ordering|delivery|shipments?|tracking|refunds?|payments?)\b"
)
_NOT_ORDER_RE = re.compile(r"\bin order to\b")


def classify_message(message):
    """Return 'ORDER' or 'INQUIRY' for one customer message."""
    text = str(message or "").lower()
    text = _NOT_ORDER_RE.sub(" ", text)

    if _ORDER_PHRASE_RE.search(text) or _ORDER_WORD_RE.search(text):
        return "ORDER"

    return "INQUIRY"


def validate_user_message(text):
    """Return (cleaned_text, problem). problem is None when the text is fine."""
    if not isinstance(text, str) or not text.strip():
        return None, "empty"

    cleaned = text.strip()

    if len(cleaned) > MAX_USER_MESSAGE_CHARS:
        return None, "too_long"

    return cleaned, None


def is_rate_limited(timestamps, now,
                    max_events=RATE_LIMIT_MAX_MESSAGES,
                    window_seconds=RATE_LIMIT_WINDOW_SECONDS):
    """Sliding-window limiter. Returns (limited, updated_timestamps)."""
    recent = [t for t in (timestamps or []) if now - t < window_seconds]

    if len(recent) >= max_events:
        return True, recent

    recent.append(now)
    return False, recent


def _clean_text(value, limit):
    if value is None or isinstance(value, (bool, list, dict, tuple, set)):
        return None

    text = re.sub(r"\s+", " ", str(value)).strip()

    if text.lower() in _EMPTY_VALUES:
        return None

    return text[:limit]


def sanitize_lead(raw):
    """Turn untrusted model output into a safe lead dict with fixed keys."""
    if not isinstance(raw, dict):
        raw = {}

    lead = {
        key: _clean_text(raw.get(key), limit)
        for key, limit in _FIELD_LIMITS.items()
    }

    email = lead["email"]
    if email is not None and not _EMAIL_RE.match(email):
        lead["email"] = None

    phone = lead["phone"]
    if phone is not None:
        digits = re.sub(r"\D", "", phone)
        if not _PHONE_RE.match(phone) or not 7 <= len(digits) <= 15:
            lead["phone"] = None

    intent = str(raw.get("intent") or "").strip().upper()
    lead["intent"] = intent if intent in INTENTS else "INQUIRY"

    return lead


def has_lead_data(lead):
    """True when at least one customer detail was found."""
    return any(lead.get(key) for key in _FIELD_LIMITS)


def display_text(value, fallback):
    """Text for the UI. Missing values (None, NaN, blank) become the fallback."""
    if value is None:
        return fallback
    text = str(value).strip()
    if not text or text.lower() in ("nan", "none", "nat"):
        return fallback
    return text


def exclude_test_proposals(records, test_lead_ids):
    """Drop proposals that belong to test leads. Position 2 of a record is lead_id.

    Proposals without a usable lead id are kept, so nothing disappears by accident.
    """
    hidden = set()
    for value in test_lead_ids:
        try:
            hidden.add(int(value))
        except (TypeError, ValueError):
            continue

    kept = []
    for record in records:
        try:
            lead_id = int(record[2])
        except (TypeError, ValueError, IndexError):
            kept.append(record)
            continue
        if lead_id not in hidden:
            kept.append(record)
    return kept
