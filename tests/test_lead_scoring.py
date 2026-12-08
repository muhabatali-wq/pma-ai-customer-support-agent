import pytest

from lead_scoring import calculate_lead_score


def test_empty_lead_is_low():
    result = calculate_lead_score({})
    assert result["score"] == 0
    assert result["priority"] == "Low"


def test_full_order_lead_is_high_and_capped_at_100():
    lead = {
        "intent": "ORDER",
        "email": "a@b.com",
        "phone": "+923001234567",
        "business_name": "Ali Traders",
        "requirement": "I want an AI chatbot for my online store with automation",
    }
    result = calculate_lead_score(lead)
    assert result["score"] == 100
    assert result["priority"] == "High"
    assert "Customer has buying intent" in result["reasons"]


def test_intent_is_case_insensitive():
    assert calculate_lead_score({"intent": "order"})["score"] == 30


def test_medium_boundary_is_40():
    result = calculate_lead_score({"intent": "ORDER", "email": "a@b.com"})
    assert result["score"] == 40
    assert result["priority"] == "Medium"


@pytest.mark.parametrize("length,score,priority", [
    (39, 50, "Medium"),
    (40, 70, "High"),
])
def test_high_boundary_is_70(length, score, priority):
    lead = {
        "intent": "ORDER",
        "email": "a@b.com",
        "phone": "+923001234567",
        "requirement": "x" * length,
    }
    result = calculate_lead_score(lead)
    assert result["score"] == score
    assert result["priority"] == priority
