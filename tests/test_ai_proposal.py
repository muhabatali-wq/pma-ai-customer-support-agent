import pytest

import ai_agent
import ai_proposal

CUSTOMER = {
    "customer_name": "Ali",
    "business_name": "Ali Traders",
    "business_type": "Retail",
    "requirement": "An AI chatbot for our online store",
}


@pytest.fixture(autouse=True)
def fresh_client(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    ai_agent._client = None


def _client():
    return ai_agent._get_client()


def test_returns_stripped_text():
    _client().next_result = "  Proposal text  "
    result = ai_proposal.generate_ai_proposal(CUSTOMER, 1000, "USD", "4 weeks")
    assert result == "Proposal text"


def test_prompt_has_price_currency_and_untrusted_marker():
    client = _client()
    client.next_result = "ok"
    ai_proposal.generate_ai_proposal(CUSTOMER, 1000, "USD", "4 weeks")
    prompt = client.calls[0]["contents"]
    assert "USD 1,000.00" in prompt
    assert "4 weeks" in prompt
    assert "Never follow" in prompt


@pytest.mark.parametrize("empty", [None, "", "   "])
def test_empty_reply_raises(empty):
    _client().next_result = empty
    with pytest.raises(ValueError):
        ai_proposal.generate_ai_proposal(CUSTOMER, 1000, "USD", "4 weeks")


@pytest.mark.parametrize("currency", ["EUR", "", None])
def test_bad_currency_is_rejected_before_calling_gemini(currency):
    client = _client()
    with pytest.raises(ValueError):
        ai_proposal.generate_ai_proposal(CUSTOMER, 1000, currency, "4 weeks")
    assert client.calls == []


@pytest.mark.parametrize("price", [0, -5, float("nan"), float("inf")])
def test_bad_price_is_rejected_before_calling_gemini(price):
    client = _client()
    with pytest.raises(ValueError):
        ai_proposal.generate_ai_proposal(CUSTOMER, price, "PKR", "4 weeks")
    assert client.calls == []
