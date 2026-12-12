import logging
import os
import time

import streamlit as st
import pandas as pd

from database import (
    get_connection,
    init_db,
    save_followup,
    schedule_reminder,
    update_lead_revenue,
    update_lead_status,
    save_proposal,
    get_all_proposals,
    update_proposal_status,
    init_conversation_verification_table,
    get_conversation_verification,
    set_conversation_verification
)
from notifications import send_customer_followup, send_proposal_email
from sales_assistant import generate_sales_analysis
from ai_proposal import generate_ai_proposal
from proposal_generator import create_proposal_pdf
from theme import apply_theme
from lead_utils import display_text, exclude_test_proposals
from admin_auth import (
    MIN_PASSWORD_LENGTH,
    is_acceptable_password,
    is_locked_out,
    password_matches,
    resolve_admin_password
)

logger = logging.getLogger(__name__)


def query_to_dataframe(query, params=None):
    """Execute a PostgreSQL SELECT query and return a Pandas DataFrame."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, params or ())
            columns = [column.name for column in cursor.description]
            rows = cursor.fetchall()

    return pd.DataFrame(rows, columns=columns)


st.set_page_config(
    page_title="P&MA Admin Dashboard",
    page_icon="P",
    layout="wide"
)

def _secret_admin_password():
    try:
        return st.secrets.get("ADMIN_PASSWORD")
    except Exception:
        return None


def require_admin_login():
    # Runs before any database access, so nothing is read for a visitor
    # who is not logged in.
    expected = resolve_admin_password(
        os.getenv("ADMIN_PASSWORD"),
        _secret_admin_password()
    )

    if not expected:
        st.title("P&MA AI Systems")
        st.error(
            "The admin dashboard is locked because ADMIN_PASSWORD is not "
            "configured. Set it in .env or in the Streamlit Cloud Secrets."
        )
        st.stop()

    if not is_acceptable_password(expected):
        st.title("P&MA AI Systems")
        st.error(
            "ADMIN_PASSWORD is too short. Use at least "
            f"{MIN_PASSWORD_LENGTH} characters."
        )
        st.stop()

    if st.session_state.get("admin_authenticated"):
        return

    st.title("P&MA AI Systems")
    st.subheader("Admin login")

    failed_attempts = st.session_state.get("admin_failed_attempts", 0)

    if is_locked_out(failed_attempts):
        st.error("Too many incorrect attempts. Reload the page to try again.")
        st.stop()

    with st.form("admin_login_form"):
        entered_password = st.text_input("Admin password", type="password")
        login_submitted = st.form_submit_button("Log in")

    if login_submitted:
        if password_matches(entered_password, expected):
            st.session_state["admin_authenticated"] = True
            st.session_state["admin_failed_attempts"] = 0
            st.rerun()

        st.session_state["admin_failed_attempts"] = failed_attempts + 1
        time.sleep(1)
        st.error("Incorrect password.")

    st.stop()


require_admin_login()
apply_theme()

with st.sidebar:
    if st.button("Log out"):
        st.session_state.pop("admin_authenticated", None)
        st.rerun()

st.title("P&MA AI Systems")
st.subheader("Customer Support Admin Dashboard")
st.caption("Manage customer leads, follow-ups and business inquiries")

# Quick links to the main sections of this long page.
st.markdown(
    " &nbsp;|&nbsp; ".join([
        "[Analytics](#analytics)",
        "[Sales Assistant](#sales-assistant)",
        "[Proposals](#proposals)",
        "[Follow-ups](#followups)",
        "[Reminders](#reminders)",
        "[Leads](#leads)",
        "[Conversations](#conversations)",
    ]),
    unsafe_allow_html=True
)


# Verify the PostgreSQL schema once per server process, not on every rerun.
@st.cache_resource
def _ensure_schema():
    init_db()
    init_conversation_verification_table()
    return True


try:
    _ensure_schema()
except Exception:
    logger.exception("Database schema check failed.")
    st.error(
        "The dashboard could not reach the database. "
        "Check the DATABASE_URL setting and try again."
    )
    st.stop()

# ==========================================
# FETCH DATABASE RECORDS
# ==========================================

leads = query_to_dataframe(
    "SELECT * FROM leads ORDER BY id DESC"
)

messages = query_to_dataframe(
    "SELECT * FROM messages ORDER BY id DESC"
)


# ==========================================
# Separate real customer records from test records.
if "is_test" in leads.columns:
    real_leads = leads[
        pd.to_numeric(leads["is_test"], errors="coerce").fillna(0) == 0
    ].copy()
else:
    real_leads = leads.copy()

test_records_excluded = len(leads) - len(real_leads)

# Restore real and test lead session classifications.
if "is_test" in leads.columns:
    test_leads = leads[
        pd.to_numeric(leads["is_test"], errors="coerce").fillna(0) == 1
    ].copy()
else:
    test_leads = leads.iloc[0:0].copy()

real_session_ids = set(real_leads["session_id"].dropna().astype(str))
test_session_ids = set(test_leads["session_id"].dropna().astype(str))

# Prevent overlapping lead sessions from being counted twice.
test_session_ids -= real_session_ids

# Include manually verified conversation statuses in message analytics.
all_message_sessions = set(
    messages["session_id"].dropna().astype(str).unique()
)

manual_real_session_ids = set()
manual_test_session_ids = set()

# One query for all conversations instead of one database connection each.
verification_rows = query_to_dataframe(
    "SELECT session_id, status FROM conversation_verifications"
)
verification_by_session = dict(
    zip(
        verification_rows["session_id"].astype(str),
        verification_rows["status"]
    )
)

for session_id in all_message_sessions:
    verification_status = verification_by_session.get(
        session_id, "unverified"
    )

    if verification_status == "real":
        manual_real_session_ids.add(session_id)
    elif verification_status == "test":
        manual_test_session_ids.add(session_id)

# Existing lead classifications take precedence; avoid double counting.
manual_real_session_ids -= real_session_ids | test_session_ids
manual_test_session_ids -= real_session_ids | test_session_ids
manual_test_session_ids -= manual_real_session_ids

# Combine existing lead classifications with manual conversation verification.
all_real_session_ids = real_session_ids | manual_real_session_ids
all_test_session_ids = (
    test_session_ids | manual_test_session_ids
) - all_real_session_ids

real_messages = messages[
    messages["session_id"].astype(str).isin(all_real_session_ids)
].copy()

test_messages = messages[
    messages["session_id"].astype(str).isin(all_test_session_ids)
].copy()

unclassified_messages = (
    len(messages) - len(real_messages) - len(test_messages)
)

real_conversations = len(all_real_session_ids)
test_conversations = len(all_test_session_ids)


# DASHBOARD METRICS
# ==========================================

total_leads = len(real_leads)

if not real_leads.empty:
    total_orders = len(real_leads[real_leads["intent"] == "ORDER"])
    total_inquiries = len(real_leads[real_leads["intent"] == "INQUIRY"])
else:
    total_orders = 0
    total_inquiries = 0

total_real_messages = len(real_messages)

col1, col2, col3, col4 = st.columns(4)

col1.metric("Total Real Leads", total_leads)
col2.metric("Orders", total_orders)
col3.metric("Inquiries", total_inquiries)
col4.metric("Real Messages", total_real_messages)

st.caption(
    f"Test customer records excluded from business analytics: {test_records_excluded}"
)

st.divider()
st.subheader("Customer Message Analytics")

msg_col1, msg_col2, msg_col3 = st.columns(3)

msg_col1.metric("Real Customer Conversations", real_conversations)
msg_col2.metric("Test Customer Conversations", test_conversations)
msg_col3.metric("Test Messages Excluded", len(test_messages))

if unclassified_messages > 0:
    st.caption(
        f"Messages in Unverified Conversations (not linked to a known customer lead): {unclassified_messages}"
    )


# BUSINESS ANALYTICS DASHBOARD
# ==========================================

st.divider()
st.header("Business Analytics", anchor="analytics")

if not real_leads.empty:

    status_counts = (
        real_leads["lead_status"]
        .fillna("New")
        .value_counts()
    )

    converted_leads = int(status_counts.get("Converted", 0))

    conversion_rate = (
        converted_leads / total_leads * 100
        if total_leads > 0 else 0
    )

    col1, col2 = st.columns(2)

    col1.metric("Converted Leads", converted_leads)
    col2.metric("Conversion Rate", f"{conversion_rate:.1f}%")

    # AI LEAD PRIORITY OVERVIEW

    st.divider()
    st.subheader("AI Lead Priority Overview")

    priority_counts = (
        real_leads["lead_priority"]
        .fillna("Low")
        .str.title()
        .value_counts()
    )

    high_priority = int(priority_counts.get("High", 0))
    medium_priority = int(priority_counts.get("Medium", 0))
    low_priority = int(priority_counts.get("Low", 0))

    priority_col1, priority_col2, priority_col3 = st.columns(3)

    priority_col1.metric("High Priority", high_priority)
    priority_col2.metric("Medium Priority", medium_priority)
    priority_col3.metric("Low Priority", low_priority)

    st.subheader("AI Lead Priority Distribution")

    priority_chart = pd.Series({
        "High": high_priority,
        "Medium": medium_priority,
        "Low": low_priority
    })

    st.bar_chart(priority_chart)

    st.subheader("Lead Status Overview")
    st.bar_chart(status_counts)

    st.subheader("Orders vs Inquiries")

    intent_data = pd.Series({
        "Orders": total_orders,
        "Inquiries": total_inquiries
    })

    st.bar_chart(intent_data)

    st.subheader("Monthly Leads Growth")

    monthly_leads = real_leads.copy()

    monthly_leads["created_at"] = pd.to_datetime(
        monthly_leads["created_at"],
        errors="coerce"
    )

    monthly_leads = monthly_leads.dropna(
        subset=["created_at"]
    )

    if not monthly_leads.empty:

        monthly_leads["Month"] = (
            monthly_leads["created_at"]
            .dt.to_period("M")
            .astype(str)
        )

        monthly_counts = (
            monthly_leads.groupby("Month")
            .size()
            .sort_index()
        )

        st.line_chart(monthly_counts)

    else:
        st.info("Monthly growth data is not available yet.")

else:
    st.info("Analytics will appear when your first customer lead is received.")


# ==========================================
# REVENUE ANALYTICS
# ==========================================

if not real_leads.empty:

    st.divider()
    st.subheader("Revenue & Sales Analytics")

    revenue_data = real_leads.copy()

    revenue_data["revenue_amount"] = pd.to_numeric(
        revenue_data["revenue_amount"],
        errors="coerce"
    ).fillna(0)

    revenue_data["revenue_currency"] = (
        revenue_data["revenue_currency"]
        .fillna("")
        .astype(str)
        .str.upper()
    )

    converted_revenue_data = revenue_data[
        revenue_data["lead_status"] == "Converted"
    ].copy()

    pkr_revenue = converted_revenue_data.loc[
        converted_revenue_data["revenue_currency"] == "PKR",
        "revenue_amount"
    ].sum()

    usd_revenue = converted_revenue_data.loc[
        converted_revenue_data["revenue_currency"] == "USD",
        "revenue_amount"
    ].sum()

    revenue_deals = revenue_data[
        (revenue_data["revenue_amount"] > 0) &
        (revenue_data["lead_status"] == "Converted")
    ]

    revenue_col1, revenue_col2, revenue_col3 = st.columns(3)

    revenue_col1.metric(
        "Total Revenue (PKR)",
        f"PKR {pkr_revenue:,.2f}"
    )

    revenue_col2.metric(
        "Total Revenue (USD)",
        f"USD {usd_revenue:,.2f}"
    )

    revenue_col3.metric(
        "Revenue-Generating Deals",
        len(revenue_deals)
    )

    revenue_data["converted_at"] = pd.to_datetime(
        revenue_data["converted_at"],
        errors="coerce"
    )

    monthly_revenue = revenue_data[
        (revenue_data["revenue_amount"] > 0) &
        (revenue_data["lead_status"] == "Converted") &
        (revenue_data["converted_at"].notna())
    ].copy()

    if not monthly_revenue.empty:

        monthly_revenue["Month"] = (
            monthly_revenue["converted_at"]
            .dt.to_period("M")
            .astype(str)
        )

        st.subheader("Monthly Revenue")

        pkr_monthly = (
            monthly_revenue[
                monthly_revenue["revenue_currency"] == "PKR"
            ]
            .groupby("Month")["revenue_amount"]
            .sum()
            .sort_index()
        )

        usd_monthly = (
            monthly_revenue[
                monthly_revenue["revenue_currency"] == "USD"
            ]
            .groupby("Month")["revenue_amount"]
            .sum()
            .sort_index()
        )

        if not pkr_monthly.empty:
            st.caption("Monthly Revenue  PKR")
            st.line_chart(pkr_monthly)

        if not usd_monthly.empty:
            st.caption("Monthly Revenue  USD")
            st.line_chart(usd_monthly)

    else:
        st.info("Monthly revenue chart will appear after recording a deal.")

# ==========================================
# AI SALES ASSISTANT
# ==========================================

st.divider()
st.header("AI Sales Assistant", anchor="sales-assistant")
st.caption(
    "Use Gemini AI to analyze customer leads and generate "
    "practical sales recommendations."
)

if st.button(" Generate AI Sales Report", type="primary"):

    if leads.empty:
        st.warning("No customer leads available for analysis.")

    else:
        with st.spinner(
            "Gemini AI is analyzing your customer leads..."
        ):
            try:
                sales_report = generate_sales_analysis(leads)

                if sales_report:
                    st.session_state["sales_report"] = sales_report
                    st.success("AI Sales Report generated successfully!")
                else:
                    st.warning("AI returned an empty report.")

            except Exception as error:
                st.error(
                    f"AI Sales Report could not be generated: {error}"
                )

if st.session_state.get("sales_report"):
    st.subheader("AI-Generated Sales Report")
    st.markdown(st.session_state["sales_report"])



# ==========================================

# ==========================================
# AI PROPOSAL GENERATOR
# ==========================================

st.divider()
st.header("AI Proposal Generator", anchor="proposals")
st.caption(
    "Generate professional customer proposals using Gemini AI "
    "and download them as PDF."
)

if not leads.empty:

    proposal_leads = leads.copy()

    # Exclude test records from proposal generation
    if "is_test" in proposal_leads.columns:
        proposal_leads = proposal_leads[
            pd.to_numeric(
                proposal_leads["is_test"],
                errors="coerce"
            ).fillna(0) == 0
        ]

    # Leads without a name are left out of the proposal list
    proposal_leads = proposal_leads[
        ~proposal_leads["customer_name"].fillna("").astype(str).str.strip()
        .str.lower().isin(["", "nan", "none"])
    ]

    if not proposal_leads.empty:

        def format_proposal_lead(lead_id):
            row = proposal_leads[
                proposal_leads["id"] == lead_id
            ].iloc[0]

            customer = row["customer_name"]
            business = row.get("business_name")
            if pd.isna(business) or str(business).strip().lower() in ("", "nan", "none"):
                business = "No Business Name"

            return f"{customer} - {business} (ID: {lead_id})"

        selected_proposal_lead = st.selectbox(
            "Select Real Customer",
            proposal_leads["id"].tolist(),
            format_func=format_proposal_lead,
            key="proposal_customer_select"
        )

        selected_row = proposal_leads[
            proposal_leads["id"] == selected_proposal_lead
        ].iloc[0]

        st.write("**Customer Requirements:**")
        st.info(
            str(selected_row.get("requirement") or "No requirement recorded.")
        )

        proposal_col1, proposal_col2 = st.columns(2)

        with proposal_col1:
            proposal_price = st.number_input(
                "Project Price",
                min_value=0.0,
                value=0.0,
                step=500.0,
                key="proposal_price"
            )

            proposal_currency = st.selectbox(
                "Currency",
                ["PKR", "USD"],
                key="proposal_currency"
            )

        with proposal_col2:
            proposal_timeline = st.text_input(
                "Delivery Timeline",
                value="To be agreed with customer",
                key="proposal_timeline"
            )

        if st.button(
            "Generate AI Proposal",
            type="primary",
            key="generate_ai_proposal"
        ):

            if proposal_price <= 0:
                st.warning("Please enter a project price greater than zero.")

            elif not proposal_timeline.strip():
                st.warning("Please enter a delivery timeline.")

            elif not str(selected_row.get("requirement") or "").strip():
                st.warning(
                    "This customer has no recorded requirement. "
                    "Please update the lead before generating a proposal."
                )

            else:
                try:
                    customer_data = selected_row.fillna("").to_dict()

                    with st.spinner("Gemini is preparing your proposal..."):
                        generated_proposal = generate_ai_proposal(
                            customer=customer_data,
                            project_price=proposal_price,
                            currency=proposal_currency,
                            timeline=proposal_timeline
                        )

                    st.session_state["proposal_editor"] = generated_proposal
                    st.session_state["proposal_customer"] = customer_data
                    st.session_state["proposal_price_saved"] = proposal_price
                    st.session_state["proposal_currency_saved"] = proposal_currency
                    st.session_state["proposal_timeline_saved"] = proposal_timeline
                    st.session_state.pop("proposal_pdf_data", None)

                    st.success("AI proposal generated successfully!")

                except Exception as error:
                    st.error(f"Proposal generation failed: {error}")

        # Proposal preview and editing
        if (
            "proposal_editor" in st.session_state
            and "proposal_customer" in st.session_state
        ):

            st.subheader("Review and Edit Proposal")

            _proposal_customer = st.session_state["proposal_customer"]
            st.caption(
                "Proposal for: "
                f"{_proposal_customer.get('customer_name') or 'Customer'} - "
                f"{_proposal_customer.get('business_name') or 'Business'}"
            )

            edited_proposal = st.text_area(
                "You can edit the proposal before creating the PDF.",
                height=400,
                key="proposal_editor"
            )

            st.caption(
                f"Approved price: "
                f"{st.session_state['proposal_currency_saved']} "
                f"{st.session_state['proposal_price_saved']:,.2f}"
            )

            _approved_price = st.session_state["proposal_price_saved"]

            if (
                f"{_approved_price:,.2f}" not in edited_proposal
                and f"{_approved_price:,.0f}" not in edited_proposal
            ):
                st.warning(
                    "The approved price does not appear in the proposal text. "
                    "Check that the text shows the same price as the PDF table."
                )

            if st.button(
                "Create Proposal PDF",
                type="primary",
                key="create_proposal_pdf"
            ):

                try:
                    pdf_path = create_proposal_pdf(
                        customer=st.session_state["proposal_customer"],
                        proposal_text=edited_proposal,
                        price=st.session_state["proposal_price_saved"],
                        currency=st.session_state["proposal_currency_saved"],
                        timeline=st.session_state["proposal_timeline_saved"]
                    )

                    with open(pdf_path, "rb") as pdf_file:
                        st.session_state["proposal_pdf_data"] = pdf_file.read()

                    st.session_state["proposal_pdf_name"] = (
                        pdf_path.split("/")[-1].split("\\")[-1]
                    )
                    st.session_state["proposal_pdf_path"] = pdf_path

                    # A newly generated PDF needs a new history record
                    st.session_state.pop("proposal_history_saved", None)

                    st.success("PDF proposal created successfully!")

                except Exception as error:
                    st.error(f"PDF creation failed: {error}")

            if "proposal_pdf_data" in st.session_state:

                st.download_button(
                    label="Download Customer Proposal PDF",
                    data=st.session_state["proposal_pdf_data"],
                    file_name=st.session_state["proposal_pdf_name"],
                    mime="application/pdf",
                    key="download_customer_proposal"
                )

                if "proposal_history_saved" not in st.session_state:

                    if st.button(
                        "Save Proposal to History",
                        key="save_proposal_history"
                    ):
                        try:
                            customer = st.session_state["proposal_customer"]

                            proposal_id, proposal_code = save_proposal(
                                lead_id=int(customer["id"]),
                                customer_name=customer.get("customer_name", ""),
                                business_name=customer.get("business_name", ""),
                                customer_email=customer.get("email", ""),
                                proposal_text=st.session_state["proposal_editor"],
                                price=st.session_state["proposal_price_saved"],
                                currency=st.session_state["proposal_currency_saved"],
                                timeline=st.session_state["proposal_timeline_saved"],
                                pdf_path=st.session_state["proposal_pdf_path"]
                            )

                            st.session_state["proposal_history_saved"] = {
                                "id": proposal_id,
                                "code": proposal_code
                            }

                            st.success(
                                f"Proposal saved! Proposal Code: {proposal_code}"
                            )

                        except Exception as error:
                            st.error(f"Could not save proposal: {error}")

                else:
                    saved = st.session_state["proposal_history_saved"]
                    st.success(
                        f"Already saved in history: {saved['code']}"
                    )

    else:
        st.info("No real customer leads available. Test records are excluded.")

else:
    st.info("No customer leads available for proposal generation.")


# ==========================================
# PROPOSAL HISTORY DASHBOARD
# ==========================================

st.divider()
st.header("Proposal History")
st.caption("View saved proposals and manage their status.")

try:
    proposal_records = get_all_proposals()

    show_test_proposals = st.checkbox(
        "Show proposals of test records",
        value=False,
        key="show_test_proposals",
        help="Proposals saved for test or demo leads are hidden by default."
    )

    if not show_test_proposals:
        proposal_records = exclude_test_proposals(
            proposal_records,
            test_leads["id"].tolist()
        )

    if proposal_records:
        proposal_columns = [
            "ID", "Proposal Code", "Lead ID", "Customer",
            "Business", "Email", "Proposal", "Price",
            "Currency", "Timeline", "PDF Path", "Status",
            "Created At", "Sent At"
        ]

        proposal_history_df = pd.DataFrame(
            proposal_records,
            columns=proposal_columns
        )

        st.metric("Total Saved Proposals", len(proposal_history_df))

        st.dataframe(
            proposal_history_df[
                [
                    "Proposal Code", "Customer", "Business",
                    "Price", "Currency", "Status", "Created At"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        st.subheader("Update Proposal Status")

        for proposal in proposal_records:
            proposal_id = proposal[0]
            proposal_code = proposal[1]
            customer_name = proposal[3] or "Customer"
            current_status = proposal[11] or "Draft"

            with st.expander(
                f"{proposal_code} - {customer_name} ({current_status})"
            ):
                st.write(f"**Business:** {proposal[4] or 'N/A'}")
                st.write(f"**Customer Email:** {proposal[5] or 'N/A'}")
                st.write(
                    f"**Price:** {proposal[8]} {float(proposal[7]):,.2f}"
                )
                st.write(f"**Timeline:** {proposal[9] or 'N/A'}")
                st.write(f"**PDF:** {proposal[10] or 'Not available'}")

                # Only drafts can be emailed. Sent, Accepted or Rejected
                # proposals must not be sent again by accident.
                if current_status == "Draft":
                    if st.button(
                        "Send Proposal via Gmail",
                        key=f"send_proposal_email_{proposal_id}"
                    ):
                        try:
                            if not proposal[5]:
                                raise ValueError(
                                    "Customer email address is missing."
                                )

                            pdf_to_send = proposal[10]

                            # The saved PDF lives on the server disk, which
                            # can be wiped on Streamlit Cloud restarts.
                            # Rebuild it from the saved proposal text.
                            if not pdf_to_send or not os.path.isfile(pdf_to_send):
                                pdf_to_send = create_proposal_pdf(
                                    customer={
                                        "customer_name": proposal[3],
                                        "business_name": proposal[4]
                                    },
                                    proposal_text=proposal[6],
                                    price=proposal[7],
                                    currency=proposal[8],
                                    timeline=proposal[9] or "To be agreed"
                                )

                            send_proposal_email(
                                customer_email=proposal[5],
                                customer_name=customer_name,
                                proposal_code=proposal_code,
                                price=proposal[7],
                                currency=proposal[8],
                                pdf_path=pdf_to_send
                            )

                            update_proposal_status(proposal_id, "Sent")

                            st.success(
                                f"Proposal {proposal_code} emailed successfully!"
                            )
                            st.rerun()

                        except Exception as error:
                            st.error(f"Proposal email failed: {error}")
                else:
                    st.info("This proposal has already been sent.")

                status_options = [
                    "Draft", "Sent", "Accepted", "Rejected"
                ]

                selected_status = st.selectbox(
                    "Proposal Status",
                    status_options,
                    index=(
                        status_options.index(current_status)
                        if current_status in status_options else 0
                    ),
                    key=f"proposal_status_{proposal_id}"
                )

                if st.button(
                    "Update Status",
                    key=f"update_proposal_{proposal_id}"
                ):
                    try:
                        update_proposal_status(
                            proposal_id,
                            selected_status
                        )
                        st.success("Proposal status updated!")
                        st.rerun()
                    except Exception as error:
                        st.error(f"Status update failed: {error}")

    else:
        st.info(
            "No proposals saved yet. Generate a proposal and save it to history."
        )

except Exception as error:
    st.error(f"Could not load proposal history: {error}")

# CUSTOMER FOLLOW-UP EMAIL
# ==========================================

st.divider()
st.header("Send Customer Follow-up Email", anchor="followups")

if not real_leads.empty:

    eligible_leads = real_leads[
        real_leads["email"].notna() &
        (real_leads["email"].astype(str).str.strip() != "")
    ]

    if not eligible_leads.empty:

        def format_followup_lead(lead_id):
            row = eligible_leads[
                eligible_leads["id"] == lead_id
            ].iloc[0]

            name = row["customer_name"]
            email = row["email"]

            name = display_text(name, "Name not provided")

            business = display_text(row["business_name"], "No Business")

            return f"#{lead_id} - {name} ({business}) - {email}"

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
                " Send Follow-up Email"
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
                    email_sent = False

                    try:
                        send_customer_followup(
                            customer_email,
                            followup_subject.strip(),
                            followup_message.strip()
                        )
                        email_sent = True
                    except Exception as error:
                        st.error(
                            f"Email could not be sent: {error}"
                        )

                    if email_sent:
                        try:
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
                            logger.exception("Follow-up history save failed.")
                            st.warning(
                                f"The email WAS sent to {customer_email}, but it "
                                f"could not be saved to the history: {error}. "
                                "Do not send it again."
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
st.header("Follow-up Email History")

followups = query_to_dataframe(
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
    """
)


if not followups.empty:

    st.dataframe(
        followups,
        width="stretch",
        hide_index=True
    )

    csv_followups = followups.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        " Download Follow-up History",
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
st.header("Customer Reminder Management", anchor="reminders")

if not real_leads.empty:

    reminder_leads = real_leads[
        real_leads["email"].notna() &
        (real_leads["email"].astype(str).str.strip() != "") &
        (~real_leads["lead_status"].isin(["Converted", "Lost"]))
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

                try:
                    schedule_reminder(
                        reminder_lead_id,
                        days=int(reminder_days)
                    )
                except Exception as error:
                    logger.exception("Reminder scheduling failed.")
                    st.error(f"Reminder could not be scheduled: {error}")
                else:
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

    reminder_display = real_leads[reminder_columns].copy()

    def get_reminder_status(row):
        due_at = row["reminder_due_at"]

        if pd.isna(due_at) or not str(due_at).strip():
            return "Not Scheduled"

        sent_value = row["reminder_sent"]
        sent_value = 0 if pd.isna(sent_value) else int(sent_value)

        return "Sent" if sent_value == 1 else "Scheduled / Pending"

    reminder_display["reminder_sent"] = reminder_display.apply(
        get_reminder_status,
        axis=1
    )

    st.dataframe(
        reminder_display,
        width="stretch",
        hide_index=True
    )

else:
    st.info("No customer leads available yet.")


# ==========================================
# CUSTOMER LEADS
# ==========================================

st.divider()
st.header("Customer Leads", anchor="leads")

if not leads.empty:

    search_query = st.text_input(
        " Search Customer",
        placeholder="Search by name, email or business name..."
    )

    filter_intent = st.selectbox(
        "Filter by Category",
        ["ALL", "ORDER", "INQUIRY"]
    )

    filter_priority = st.selectbox(
        "Filter by AI Lead Priority",
        ["ALL", "High", "Medium", "Low"]
    )

    show_test_records = st.checkbox(
        "Show test records",
        value=False,
        help="Test and demo records are hidden by default."
    )

    filtered_leads = leads.copy()

    if not show_test_records and "is_test" in filtered_leads.columns:
        filtered_leads = filtered_leads[
            pd.to_numeric(
                filtered_leads["is_test"], errors="coerce"
            ).fillna(0) == 0
        ]

    if filter_intent != "ALL":
        filtered_leads = filtered_leads[
            filtered_leads["intent"] == filter_intent
        ]

    if filter_priority != "ALL":
        filtered_leads = filtered_leads[
            filtered_leads["lead_priority"] == filter_priority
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
                    regex=False,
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
        "lead_score",
        "lead_priority",
        "ai_recommendation",
        "lead_status",
        "email_notified",
        "created_at",
        "revenue_amount",
        "revenue_currency",
        "converted_at"
    ]

    display_leads = filtered_leads[display_columns].copy()

    if "is_test" in filtered_leads.columns:
        display_leads.insert(
            1,
            "record_type",
            pd.to_numeric(
                filtered_leads["is_test"], errors="coerce"
            ).fillna(0).map({1: "Test", 0: "Real"}).fillna("Real")
        )

    display_leads["email_notified"] = (
        display_leads["email_notified"]
        .fillna(0)
        .map({1: "Sent", 0: "Not Sent"})
    )

    st.dataframe(
        display_leads,
        width="stretch",
        hide_index=True
    )

    st.caption(
        f"Showing {len(filtered_leads)} customer leads"
    )

    csv_data = filtered_leads.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        " Download Leads CSV",
        data=csv_data,
        file_name="pma_customer_leads.csv",
        mime="text/csv"
    )

    if not real_leads.empty:

        # LEAD STATUS MANAGEMENT

        st.divider()
        st.subheader("Update Lead Status")

        def format_lead(lead_id):
            row = leads[
                leads["id"] == lead_id
            ].iloc[0]

            name = display_text(row["customer_name"], "Name not provided")
            business = display_text(row["business_name"], "No business name")

            return f"#{lead_id} - {name} ({business})"

        selected_lead_id = st.selectbox(
            "Select Customer for Status Update",
            real_leads["id"].tolist(),
            format_func=format_lead
        )

        selected_lead = real_leads[
            real_leads["id"] == selected_lead_id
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
                " Update Lead Status"
            )

            if update_button:

                try:
                    update_lead_status(selected_lead_id, new_status)
                except Exception as error:
                    logger.exception("Lead status update failed.")
                    st.error(f"Lead status update failed: {error}")
                else:
                    st.success(
                        f"Lead #{selected_lead_id} status updated to {new_status}!"
                    )
                    st.rerun()

        # RECORD CUSTOMER REVENUE

        st.divider()
        st.subheader("Record Customer Revenue")

        if "revenue_message" in st.session_state:
            st.success(st.session_state.pop("revenue_message"))

        with st.form("record_customer_revenue_form", clear_on_submit=True):

            revenue_lead_id = st.selectbox(
                "Select Customer for Revenue",
                real_leads["id"].tolist(),
                index=None,
                placeholder="Choose a customer",
                format_func=format_lead,
                key="revenue_customer_select"
            )

            revenue_amount = st.number_input(
                "Deal Amount",
                min_value=0.01,
                value=None,
                step=1.0,
                placeholder="Enter amount",
                key="revenue_amount_input"
            )

            revenue_currency = st.selectbox(
                "Currency",
                ["PKR", "USD"],
                key="revenue_currency_select"
            )

            revenue_confirmed = st.checkbox(
                "I confirm this deal is correct",
                key="revenue_confirm"
            )

            save_revenue_button = st.form_submit_button(
                " Save Customer Revenue"
            )

            if save_revenue_button:

                if revenue_lead_id is None or revenue_amount is None:
                    st.error("Please select a customer and enter an amount.")
                elif not revenue_confirmed:
                    st.error("Please tick the confirmation box.")
                else:
                    try:
                        update_lead_revenue(
                            revenue_lead_id,
                            revenue_amount,
                            revenue_currency
                        )

                        st.session_state.revenue_message = (
                            f"Revenue saved successfully: "
                            f"{revenue_currency} {revenue_amount:,.2f}"
                        )
                        st.rerun()

                    except Exception as error:
                        st.error(f"Revenue update failed: {error}")

    else:
        st.info("No real customer leads to update yet.")

else:
    st.info("No customer leads available yet.")


# ==========================================
# UNVERIFIED CONVERSATIONS
# ==========================================

st.divider()
st.header("Conversation Review & Verification")
st.caption(
    "Review unknown conversations and manually classify them as "
    "Unverified, Real Customer, or Test Conversation."
)

known_session_ids = real_session_ids | test_session_ids

review_messages = messages[
    ~messages["session_id"].astype(str).isin(known_session_ids)
].copy()

review_messages = review_messages[
    review_messages["session_id"].notna()
]

review_sessions = sorted(
    review_messages["session_id"].astype(str).unique().tolist()
)

if review_sessions:

    session_counts = (
        review_messages.groupby("session_id")
        .size()
        .to_dict()
    )

    st.metric("Conversations Available for Review", len(review_sessions))

    selected_session = st.selectbox(
        "Select Conversation",
        review_sessions,
        format_func=lambda session_id: (
            f"{session_id[:8]}... "
            f"({session_counts.get(session_id, 0)} messages)"
        ),
        key="verification_session_selector"
    )

    st.caption(f"Full Session ID: {selected_session}")

    status_options = ["unverified", "real", "test"]

    status_labels = {
        "unverified": "Unverified",
        "real": "Real Customer",
        "test": "Test Conversation"
    }

    current_status = get_conversation_verification(selected_session)

    selected_status = st.selectbox(
        "Conversation Verification Status",
        status_options,
        index=status_options.index(current_status),
        format_func=lambda status: status_labels[status],
        key=f"verification_status_{selected_session}"
    )

    if st.button(
        "Save Verification Status",
        key=f"save_verification_{selected_session}"
    ):
        set_conversation_verification(
            selected_session,
            selected_status
        )

        st.success(
            f"Conversation status saved: {status_labels[selected_status]}"
        )
        st.rerun()

    selected_messages = review_messages[
        review_messages["session_id"].astype(str) == selected_session
    ].sort_values("id")

    st.divider()
    st.write(f"**Messages in this conversation:** {len(selected_messages)}")

    for _, message in selected_messages.iterrows():

        with st.chat_message(
            "assistant"
            if message["role"] == "assistant"
            else "user"
        ):
            st.write(message["message"])

            if pd.notna(message["category"]):
                st.caption(f"Category: {message['category']}")

else:
    st.info("No conversations available for review.")


# CUSTOMER CONVERSATIONS
# ==========================================

st.divider()
st.header("Customer Conversations", anchor="conversations")

if not messages.empty:

    sessions = messages[
        "session_id"
    ].unique().tolist()

    _name_by_session = {}
    for _, _lead_row in leads.iterrows():
        _lead_name = _lead_row.get("customer_name")
        if pd.notna(_lead_name) and str(_lead_name).strip():
            _name_by_session[str(_lead_row["session_id"])] = str(_lead_name)

    _count_by_session = messages.groupby("session_id").size().to_dict()

    def format_conversation(session_id):
        sid = str(session_id)
        name = _name_by_session.get(sid, "Website visitor")
        count = _count_by_session.get(session_id, 0)
        test_tag = " (test)" if sid in all_test_session_ids else ""
        return f"{name}{test_tag} - {sid[:8]} - {count} messages"

    selected_session = st.selectbox(
        "Select Customer Session",
        sessions,
        format_func=format_conversation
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
    "Copyright (c) P&MA AI Systems | Admin Dashboard"
)
