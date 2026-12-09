import logging
import os
import time
import uuid

import streamlit as st

from ai_agent import get_ai_response, extract_customer_lead
from database import (
    init_db,
    save_message,
    save_lead,
    get_lead_for_notification,
    claim_lead_notification,
    release_lead_notification,
)
from lead_utils import (
    MAX_USER_MESSAGE_CHARS,
    MAX_USER_MESSAGES_PER_SESSION,
    classify_message,
    has_lead_data,
    is_rate_limited,
    validate_user_message,
)
from notifications import send_notification
from escalation import note_escalation, send_pending_escalation

logger = logging.getLogger(__name__)

GENERIC_ERROR = "Sorry, something went wrong on our side. Please try again in a moment."

# Internal labels (message categories, feature list) are hidden from customers.
# Set SHOW_INTERNAL_UI=1 only for demos or debugging.
SHOW_INTERNAL_UI = os.getenv("SHOW_INTERNAL_UI", "").strip() == "1"


st.set_page_config(
    page_title="P&MA AI Support",
    page_icon="🤖",
    layout="wide"
)


@st.cache_resource
def _ensure_schema():
    init_db()
    return True


try:
    _ensure_schema()
except Exception:
    logger.exception("Database check failed.")
    st.error("The service is temporarily unavailable. Please try again later.")
    st.stop()

st.title("🤖 P&MA AI Customer Support")
st.caption("Intelligent Customer Support powered by Gemini AI")


# Chat session (a browser refresh starts a new session)
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())

if "messages" not in st.session_state:
    st.session_state.messages = []

if "message_times" not in st.session_state:
    st.session_state.message_times = []


def notify_owner_if_needed(session_id):
    """Send one INQUIRY or ORDER notification per lead, even if the page
    reruns quickly. The flag is claimed in the database before sending and
    released again if the email fails."""
    lead = get_lead_for_notification(session_id)

    if not lead:
        return

    (lead_id, customer_name, business_name, business_type,
     requirement, customer_email, customer_phone, category) = lead

    if category not in ("ORDER", "INQUIRY"):
        return

    # Wait for contact details: a notification is claimed once per lead,
    # so one without any way to reach the customer would waste it.
    if not (customer_email or customer_phone):
        return

    if not claim_lead_notification(lead_id, category):
        return

    email_body = f"""
New {category} Lead Received - P&MA AI Systems

Category: {category}

Customer Name: {customer_name or "Not provided"}
Business Name: {business_name or "Not provided"}
Business Type: {business_type or "Not provided"}
Customer Email: {customer_email or "Not provided"}
Customer Phone: {customer_phone or "Not provided"}

Requirement:
{requirement or "Not provided"}

Please contact this customer.
"""

    try:
        send_notification(
            f"New {category} Lead - P&MA AI Systems",
            email_body
        )
    except Exception:
        logger.exception("Lead notification email failed for lead %s.", lead_id)

        try:
            release_lead_notification(lead_id, category)
        except Exception:
            logger.exception("Could not release notification for lead %s.", lead_id)


def handle_customer_message(prompt):
    session_id = st.session_state.session_id
    conversation_history = st.session_state.messages.copy()
    category = classify_message(prompt)
    note_escalation(st.session_state, prompt)

    try:
        save_message(session_id, "user", prompt, category)
    except Exception:
        logger.exception("Could not save customer message.")
        st.error(GENERIC_ERROR)
        return

    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "category": category
    })

    with st.chat_message("user"):
        st.write(prompt)

        if SHOW_INTERNAL_UI:
            st.caption(f"Category: {category}")

    with st.chat_message("assistant"):
        try:
            with st.spinner("Gemini AI is thinking..."):
                answer = get_ai_response(prompt, conversation_history)

            st.write(answer)

            save_message(session_id, "assistant", answer)

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })

        except Exception:
            logger.exception("AI reply failed.")
            st.error(GENERIC_ERROR)
            return

    # Lead extraction and owner notification run silently:
    # the customer never sees internal details.
    try:
        lead = extract_customer_lead(st.session_state.messages)

        if has_lead_data(lead):
            save_lead(
                session_id=session_id,
                customer_name=lead["customer_name"],
                business_type=lead["business_type"],
                requirement=lead["requirement"],
                intent=lead["intent"] or category,
                email=lead["email"],
                phone=lead["phone"],
                business_name=lead["business_name"]
            )

            notify_owner_if_needed(session_id)

    except Exception:
        logger.exception("Lead extraction or saving failed.")

    # A customer who asked for a human, a refund or complained is passed to
    # the owner once contact details are known (once per chat session).
    if st.session_state.get("escalation_pending"):
        try:
            send_pending_escalation(
                st.session_state,
                get_lead_for_notification(session_id),
                send_notification
            )
        except Exception:
            logger.exception("Escalation check failed.")


# Sidebar
with st.sidebar:
    st.title("P&MA AI Systems")
    st.write("AI Customer Support Agent")

    st.divider()

    if SHOW_INTERNAL_UI:
        st.subheader("Features")
        st.write("✅ Gemini AI responses")
        st.write("✅ Improved order classification")
        st.write("✅ Customer inquiries")
        st.write("✅ PostgreSQL database storage")
        st.write("✅ Conversation memory")
        st.write("✅ Automatic lead extraction")
        st.write("✅ Gmail order notifications")

    if st.button("Clear Chat", width="stretch"):
        st.session_state.session_id = str(uuid.uuid4())
        st.session_state.messages = []
        for key in (
            "escalation_pending", "escalation_sent", "escalation_message"
        ):
            st.session_state.pop(key, None)
        st.rerun()


# Display previous messages
st.subheader("Customer Conversation")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.write(message["content"])

        if (
            SHOW_INTERNAL_UI
            and message["role"] == "user"
            and message.get("category")
        ):
            st.caption(f"Category: {message['category']}")


# Customer input
prompt = st.chat_input(
    "Type your customer message...",
    max_chars=MAX_USER_MESSAGE_CHARS
)

if prompt:
    cleaned, problem = validate_user_message(prompt)
    user_turns = sum(
        1 for m in st.session_state.messages if m["role"] == "user"
    )

    if problem == "too_long":
        st.warning(
            f"Please keep your message under {MAX_USER_MESSAGE_CHARS} characters."
        )
    elif problem:
        st.warning("Please type a message.")
    elif user_turns >= MAX_USER_MESSAGES_PER_SESSION:
        st.warning(
            "This conversation has reached its limit. "
            "Please contact P&MA AI Systems by email to continue."
        )
    else:
        limited, st.session_state.message_times = is_rate_limited(
            st.session_state.message_times, time.time()
        )

        if limited:
            st.warning(
                "You are sending messages very quickly. "
                "Please wait a moment and try again."
            )
        else:
            handle_customer_message(cleaned)
