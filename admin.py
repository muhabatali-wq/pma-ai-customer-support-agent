
import streamlit as st
import pandas as pd

from database import get_connection, save_followup, schedule_reminder
from notifications import send_customer_followup

st.set_page_config(
    page_title="P&MA Admin Dashboard",
    page_icon="📊",
    layout="wide"
)

st.title("📊 P&MA AI Systems")
st.subheader("Customer Support Admin Dashboard")
st.caption("Manage customer leads, follow-ups and business inquiries")


# ==========================================
# FETCH DATABASE RECORDS
# ==========================================

connection = get_connection()

leads = pd.read_sql_query(
    "SELECT * FROM leads ORDER BY id DESC",
    connection
)

messages = pd.read_sql_query(
    "SELECT * FROM messages ORDER BY id DESC",
    connection
)

connection.close()


# ==========================================
# DASHBOARD METRICS
# ==========================================

total_leads = len(leads)

if not leads.empty:
    total_orders = len(leads[leads["intent"] == "ORDER"])
    total_inquiries = len(leads[leads["intent"] == "INQUIRY"])
else:
    total_orders = 0
    total_inquiries = 0

total_messages = len(messages)

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Leads", total_leads)
col2.metric("Orders", total_orders)
col3.metric("Inquiries", total_inquiries)
col4.metric("Total Messages", total_messages)


# ==========================================
# CUSTOMER FOLLOW-UP EMAIL
# ==========================================

st.divider()
st.header("📧 Send Customer Follow-up Email")

if not leads.empty:

    eligible_leads = leads[
        leads["email"].notna() &
        (leads["email"].astype(str).str.strip() != "")
    ]

    if not eligible_leads.empty:

        def format_followup_lead(lead_id):
            row = eligible_leads[
                eligible_leads["id"] == lead_id
            ].iloc[0]

            name = row["customer_name"]
            email = row["email"]

            name = name if pd.notna(name) else "Unknown"

            return f"{name} - {email}"

        with st.form("customer_followup_form"):

            followup_lead_id = st.selectbox(
                "Select Customer",
                eligible_leads["id"].tolist(),
                format_func=format_followup_lead
            )

            followup_subject = st.text_input(
                "Email Subject",
                value="Follow-up from P&MA AI Systems"
            )

            followup_message = st.text_area(
                "Follow-up Message",
                placeholder="Write your follow-up message here..."
            )

            send_followup_button = st.form_submit_button(
                "📨 Send Follow-up Email"
            )

            if send_followup_button:

                customer = eligible_leads[
                    eligible_leads["id"] == followup_lead_id
                ].iloc[0]

                customer_email = str(
                    customer["email"]
                ).strip()

                if not followup_subject.strip():
                    st.error("Please enter an email subject.")

                elif not followup_message.strip():
                    st.error("Please enter a follow-up message.")

                else:
                    try:
                        send_customer_followup(
                            customer_email,
                            followup_subject.strip(),
                            followup_message.strip()
                        )

                        save_followup(
                            followup_lead_id,
                            customer_email,
                            followup_subject.strip(),
                            followup_message.strip()
                        )

                        st.success(
                            f"Follow-up email sent successfully to {customer_email}"
                        )

                    except Exception as error:
                        st.error(
                            f"Email operation failed: {error}"
                        )

    else:
        st.info(
            "No customers with email addresses are available."
        )

else:
    st.info("No customer leads available yet.")


# ==========================================
# FOLLOW-UP EMAIL HISTORY
# ==========================================

st.divider()
st.header("📨 Follow-up Email History")

connection = get_connection()

followups = pd.read_sql_query(
    """
    SELECT
        followups.id,
        leads.customer_name,
        leads.business_name,
        followups.customer_email,
        followups.subject,
        followups.message,
        followups.sent_at
    FROM followups
    LEFT JOIN leads ON followups.lead_id = leads.id
    ORDER BY followups.id DESC
    """,
    connection
)

connection.close()

if not followups.empty:

    st.dataframe(
        followups,
        use_container_width=True,
        hide_index=True
    )

    csv_followups = followups.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        "⬇️ Download Follow-up History",
        data=csv_followups,
        file_name="pma_followup_history.csv",
        mime="text/csv"
    )

else:
    st.info("No follow-up emails sent yet.")
# ==========================================
# REMINDER MANAGEMENT
# ==========================================

st.divider()
st.header("⏰ Customer Reminder Management")

if not leads.empty:

    reminder_leads = leads[
        leads["email"].notna() &
        (leads["email"].astype(str).str.strip() != "") &
        (~leads["lead_status"].isin(["Converted", "Lost"]))
    ]

    if not reminder_leads.empty:

        def format_reminder_lead(lead_id):
            row = reminder_leads[
                reminder_leads["id"] == lead_id
            ].iloc[0]

            name = row["customer_name"]
            email = row["email"]

            name = name if pd.notna(name) else "Unknown"

            return f"{name} - {email}"

        with st.form("schedule_reminder_form"):

            reminder_lead_id = st.selectbox(
                "Select Customer",
                reminder_leads["id"].tolist(),
                format_func=format_reminder_lead
            )

            reminder_days = st.number_input(
                "Reminder after how many days?",
                min_value=1,
                max_value=30,
                value=2
            )

            schedule_button = st.form_submit_button(
                "Schedule Reminder"
            )

            if schedule_button:

                schedule_reminder(
                    reminder_lead_id,
                    days=int(reminder_days)
                )

                st.success(
                    f"Reminder scheduled for Customer #{reminder_lead_id}"
                )

                st.rerun()

    else:
        st.info("No eligible customers available for reminders.")

    st.subheader("Reminder Status")

    reminder_columns = [
        "id",
        "customer_name",
        "email",
        "reminder_due_at",
        "reminder_sent"
    ]

    reminder_display = leads[reminder_columns].copy()

    reminder_display["reminder_sent"] = (
        reminder_display["reminder_sent"]
        .fillna(0)
        .map({1: "Sent", 0: "Pending"})
    )

    st.dataframe(
        reminder_display,
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("No customer leads available yet.")


# ==========================================
# CUSTOMER LEADS
# ==========================================

st.divider()
st.header("👥 Customer Leads")

if not leads.empty:

    search_query = st.text_input(
        "🔍 Search Customer",
        placeholder="Search by name, email or business name..."
    )

    filter_intent = st.selectbox(
        "Filter by Category",
        ["ALL", "ORDER", "INQUIRY"]
    )

    filtered_leads = leads.copy()

    if filter_intent != "ALL":
        filtered_leads = filtered_leads[
            filtered_leads["intent"] == filter_intent
        ]

    if search_query:
        searchable_columns = [
            "customer_name",
            "business_name",
            "email",
            "phone"
        ]

        search_mask = pd.Series(
            False,
            index=filtered_leads.index
        )

        for column in searchable_columns:
            search_mask |= (
                filtered_leads[column]
                .fillna("")
                .astype(str)
                .str.contains(
                    search_query,
                    case=False,
                    na=False
                )
            )

        filtered_leads = filtered_leads[search_mask]

    display_columns = [
        "id",
        "customer_name",
        "business_name",
        "business_type",
        "requirement",
        "email",
        "phone",
        "intent",
        "lead_status",
        "email_notified",
        "created_at"
    ]

    display_leads = filtered_leads[display_columns].copy()

    display_leads["email_notified"] = (
        display_leads["email_notified"]
        .fillna(0)
        .map({1: "Sent", 0: "Not Sent"})
    )

    st.dataframe(
        display_leads,
        use_container_width=True,
        hide_index=True
    )

    st.caption(
        f"Showing {len(filtered_leads)} customer leads"
    )

    csv_data = filtered_leads.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        "⬇️ Download Leads CSV",
        data=csv_data,
        file_name="pma_customer_leads.csv",
        mime="text/csv"
    )

    # LEAD STATUS MANAGEMENT

    st.divider()
    st.subheader("⚙️ Update Lead Status")

    def format_lead(lead_id):
        row = leads[
            leads["id"] == lead_id
        ].iloc[0]

        name = row["customer_name"]
        business = row["business_name"]

        name = name if pd.notna(name) else "Unknown"

        business = (
            business
            if pd.notna(business)
            else "No Business Name"
        )

        return f"#{lead_id} - {name} ({business})"

    selected_lead_id = st.selectbox(
        "Select Customer for Status Update",
        leads["id"].tolist(),
        format_func=format_lead
    )

    selected_lead = leads[
        leads["id"] == selected_lead_id
    ].iloc[0]

    current_status = selected_lead["lead_status"]

    if pd.isna(current_status):
        current_status = "New"

    statuses = [
        "New",
        "Contacted",
        "In Progress",
        "Converted",
        "Lost"
    ]

    if current_status not in statuses:
        current_status = "New"

    with st.form("update_lead_status_form"):

        new_status = st.selectbox(
            "Lead Status",
            statuses,
            index=statuses.index(current_status)
        )

        update_button = st.form_submit_button(
            "💾 Update Lead Status"
        )

        if update_button:

            connection = get_connection()
            cursor = connection.cursor()

            cursor.execute(
                """
                UPDATE leads
                SET lead_status = ?
                WHERE id = ?
                """,
                (new_status, selected_lead_id)
            )

            connection.commit()
            connection.close()

            st.success(
                f"Lead #{selected_lead_id} status updated to {new_status}!"
            )

            st.rerun()

else:
    st.info("No customer leads available yet.")


# ==========================================
# CUSTOMER CONVERSATIONS
# ==========================================

st.divider()
st.header("💬 Customer Conversations")

if not messages.empty:

    sessions = messages[
        "session_id"
    ].unique().tolist()

    selected_session = st.selectbox(
        "Select Customer Session",
        sessions
    )

    customer_messages = messages[
        messages["session_id"] == selected_session
    ].sort_values("id")

    for _, message in customer_messages.iterrows():

        with st.chat_message(
            "assistant"
            if message["role"] == "assistant"
            else "user"
        ):

            st.write(message["message"])

            if pd.notna(message["category"]):
                st.caption(
                    f"Category: {message['category']}"
                )

else:
    st.info("No customer conversations available.")


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "© P&MA AI Systems | Admin Dashboard"
)
