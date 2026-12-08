
import streamlit as st
import uuid

from ai_agent import get_ai_response, extract_customer_lead
from database import (
    init_db,
    save_message,
    get_chat_history,
    save_lead,
    get_connection
)
from notifications import send_notification


st.set_page_config(
    page_title="P&MA AI Support",
    page_icon="🤖",
    layout="wide"
)

init_db()

st.title("🤖 P&MA AI Customer Support")
st.caption("Intelligent Customer Support powered by Gemini AI")


# Message Classification
def classify_message(message):
    message = message.lower()

    order_phrases = [
        "i want to order",
        "i want an ai",
        "i need an ai",
        "i want to build",
        "i need to build",
        "build an ai website",
        "create an ai website",
        "develop an ai website",
        "ai ecommerce website",
        "ecommerce website",
        "website for my ecommerce business",
        "ai chatbot",
        "product recommendations",
        "i want a chatbot",
        "i need a chatbot",
        "hire you",
        "get your services",
        "looking to build",
        "looking for an ai website",
        "purchase",
        "quotation",
        "price for",
        "cost of"
    ]

    order_words = [
        "order",
        "delivery",
        "shipment",
        "tracking",
        "refund",
        "payment"
    ]

    if any(phrase in message for phrase in order_phrases):
        return "ORDER"

    if any(word in message for word in order_words):
        return "ORDER"

    return "INQUIRY"


# Create chat session
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())

    saved_history = get_chat_history(
        st.session_state.session_id
    )

    st.session_state.messages = [
        {
            "role": role,
            "content": content,
            "category": category
        }
        for role, content, category, created_at in saved_history
    ]

if "messages" not in st.session_state:
    st.session_state.messages = []


# Sidebar
with st.sidebar:
    st.title("P&MA AI Systems")
    st.write("AI Customer Support Agent")

    st.divider()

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
        st.rerun()


# Display previous messages
st.subheader("Customer Conversation")

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.write(message["content"])

        if message["role"] == "user" and message.get("category"):
            st.caption(f"Category: {message['category']}")


# Customer input
prompt = st.chat_input("Type your customer message...")

if prompt:

    conversation_history = st.session_state.messages.copy()
    category = classify_message(prompt)

    # Save customer message
    save_message(
        st.session_state.session_id,
        "user",
        prompt,
        category
    )

    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "category": category
    })

    with st.chat_message("user"):
        st.write(prompt)
        st.caption(f"Category: {category}")

    # Generate AI response
    with st.chat_message("assistant"):
        try:
            with st.spinner("Gemini AI is thinking..."):
                answer = get_ai_response(
                    prompt,
                    conversation_history
                )

            st.write(answer)

            save_message(
                st.session_state.session_id,
                "assistant",
                answer
            )

            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })

        except Exception as error:
            st.error(f"AI Error: {error}")

    # Extract and save customer lead
    try:
        with st.spinner("Extracting customer lead..."):
            lead = extract_customer_lead(
                st.session_state.messages
            )

        if any([
            lead.get("customer_name"),
            lead.get("business_type"),
            lead.get("requirement"),
            lead.get("email"),
            lead.get("phone"),
            lead.get("business_name")
        ]):

            lead_intent = lead.get("intent") or category

            save_lead(
                session_id=st.session_state.session_id,
                customer_name=lead.get("customer_name"),
                business_type=lead.get("business_type"),
                requirement=lead.get("requirement"),
                intent=lead_intent,
                email=lead.get("email"),
                phone=lead.get("phone"),
                business_name=lead.get("business_name")
            )

            st.success("Customer lead saved successfully!")

            # Check whether this ORDER lead was already notified
            connection = get_connection()
            cursor = connection.cursor()


            cursor.execute("""
                SELECT id, customer_name, business_name,
                       business_type, requirement, email,
                       phone, intent, inquiry_notified,
                       order_notified
                FROM leads
                WHERE session_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (st.session_state.session_id,))

            saved_lead = cursor.fetchone()
            connection.close()

            # Send separate notifications for ORDER and INQUIRY
            if saved_lead and saved_lead[7] in ("ORDER", "INQUIRY"):

                lead_category = saved_lead[7]

                notified_column = (
                    "inquiry_notified"
                    if lead_category == "INQUIRY"
                    else "order_notified"
                )

                already_notified = (
                    saved_lead[8]
                    if lead_category == "INQUIRY"
                    else saved_lead[9]
                )

                if not already_notified:

                    customer_name = saved_lead[1] or "Not provided"
                    business_name = saved_lead[2] or "Not provided"
                    business_type = saved_lead[3] or "Not provided"
                    requirement = saved_lead[4] or "Not provided"
                    customer_email = saved_lead[5] or "Not provided"
                    customer_phone = saved_lead[6] or "Not provided"

                    email_body = f"""
New {lead_category} Lead Received - P&MA AI Systems

Category: {lead_category}

Customer Name: {customer_name}
Business Name: {business_name}
Business Type: {business_type}
Customer Email: {customer_email}
Customer Phone: {customer_phone}

Requirement:
{requirement}

Please contact this customer.
"""

                    try:
                        send_notification(
                            f"New {lead_category} Lead - P&MA AI Systems",
                            email_body
                        )

                        connection = get_connection()
                        cursor = connection.cursor()

                        cursor.execute(
                            f"""
                            UPDATE leads
                            SET {notified_column} = 1,
                                email_notified = 1
                            WHERE id = %s
                            """,
                            (saved_lead[0],)
                        )

                        connection.commit()
                        connection.close()

                        st.success(
                            f"{lead_category} notification sent to your Gmail!"
                        )

                    except Exception as email_error:
                        st.warning(
                            f"Lead saved, but email notification failed: {email_error}"
                        )



        else:
            st.info("Customer details not available yet.")

    except Exception as lead_error:
        st.warning(f"Lead extraction issue: {lead_error}")
