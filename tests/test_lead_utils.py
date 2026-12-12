import pytest

from lead_utils import (
    display_text,
    classify_message, has_lead_data, is_rate_limited,
    sanitize_lead, validate_user_message,
)


@pytest.mark.parametrize("text", [
    "I want to order an AI chatbot",
    "Can I get a quotation for a website?",
    "Where is my delivery?",
    "I need a refund",
    "Please confirm my payment",
    "What is the price for an AI agent?",
])
def test_buying_or_order_messages_are_order(text):
    assert classify_message(text) == "ORDER"


@pytest.mark.parametrize("text", [
    "What is an AI chatbot?",
    "Tell me about product recommendations",
    "Do you build ecommerce websites?",
    "We work near the border",
    "I want to reorder my thoughts",
    "In order to understand, what do you do?",
    "Hello",
    "",
    None,
])
def test_plain_questions_are_inquiry(text):
    assert classify_message(text) == "INQUIRY"


def test_validate_user_message():
    assert validate_user_message("  hi  ") == ("hi", None)
    assert validate_user_message("   ")[1] == "empty"
    assert validate_user_message(None)[1] == "empty"
    assert validate_user_message("x" * 2001)[1] == "too_long"
    assert validate_user_message("x" * 2000)[1] is None


def test_rate_limiter_blocks_then_recovers():
    times = []
    for i in range(6):
        limited, times = is_rate_limited(times, now=100 + i)
        assert not limited
    limited, times = is_rate_limited(times, now=107)
    assert limited
    limited, times = is_rate_limited(times, now=200)
    assert not limited


def test_sanitize_lead_handles_garbage_types():
    for bad in (None, [], "text", 5, [{"email": "a@b.co"}]):
        lead = sanitize_lead(bad)
        assert lead["intent"] == "INQUIRY"
        assert not has_lead_data(lead)


def test_sanitize_lead_cleans_values():
    lead = sanitize_lead({
        "customer_name": "  Ali \n Khan ",
        "business_type": "null",
        "business_name": "N/A",
        "requirement": "x" * 5000,
        "email": "ali@example.com",
        "phone": "+92 300 1234567",
        "intent": "order",
        "evil_extra_key": "DROP TABLE leads",
    })
    assert lead["customer_name"] == "Ali Khan"
    assert lead["business_type"] is None
    assert lead["business_name"] is None
    assert len(lead["requirement"]) == 1000
    assert lead["email"] == "ali@example.com"
    assert lead["phone"] == "+92 300 1234567"
    assert lead["intent"] == "ORDER"
    assert "evil_extra_key" not in lead


@pytest.mark.parametrize("email", ["not-an-email", "a@b", "a b@c.com", "a@@c.com", True])
def test_invalid_email_rejected(email):
    assert sanitize_lead({"email": email})["email"] is None


@pytest.mark.parametrize("phone", ["abc", "12", "0" * 30, "<script>", False])
def test_invalid_phone_rejected(phone):
    assert sanitize_lead({"phone": phone})["phone"] is None


def test_intent_is_whitelisted():
    assert sanitize_lead({"intent": "HACK"})["intent"] == "INQUIRY"
    assert sanitize_lead({"intent": None})["intent"] == "INQUIRY"
    assert sanitize_lead({"intent": " Order "})["intent"] == "ORDER"


def test_display_text_replaces_missing_values():
    for missing in (None, float("nan"), "", "  ", "nan", "None"):
        assert display_text(missing, "fallback") == "fallback"
    assert display_text("  Ali ", "fallback") == "Ali"
