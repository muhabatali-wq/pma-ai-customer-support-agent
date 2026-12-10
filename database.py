
import math
import os
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone

import psycopg
import streamlit as st
from dotenv import load_dotenv

from lead_scoring import calculate_lead_score


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _now():
    """Current time as naive UTC.

    All stored timestamps are naive UTC (what Streamlit Cloud already
    produced), so the cloud app and a local worker in another timezone
    compare reminder times on the same clock.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_connection():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        try:
            database_url = st.secrets.get("DATABASE_URL")
        except Exception:
            database_url = None

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing. Configure it in .env "
            "or Streamlit Cloud Secrets."
        )

    return psycopg.connect(database_url, connect_timeout=15)


def init_db():
    """Verify the existing Neon schema without modifying any tables."""
    required_tables = {
        "messages",
        "leads",
        "followups",
        "proposals",
        "conversation_verifications",
    }

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
            """)

            existing_tables = {row[0] for row in cursor.fetchall()}
            missing_tables = required_tables - existing_tables

            if missing_tables:
                raise RuntimeError(
                    f"Missing PostgreSQL tables: {sorted(missing_tables)}"
                )

            expected_columns = {
                "messages": {
                    "id", "session_id", "role", "message",
                    "category", "created_at"
                },
                "leads": {
                    "id", "session_id", "customer_name", "business_type",
                    "requirement", "intent", "created_at", "email",
                    "phone", "business_name", "lead_status",
                    "email_notified", "inquiry_notified", "order_notified",
                    "reminder_due_at", "reminder_sent",
                    "reminder_claimed_at",
                    "lead_score", "lead_priority", "ai_recommendation",
                    "revenue_amount", "revenue_currency",
                    "converted_at", "is_test"
                },
                "followups": {
                    "id", "lead_id", "customer_email",
                    "subject", "message", "sent_at"
                },
                "proposals": {
                    "id", "proposal_code", "lead_id", "customer_name",
                    "business_name", "customer_email", "proposal_text",
                    "price", "currency", "timeline", "pdf_path",
                    "status", "created_at", "sent_at"
                },
                "conversation_verifications": {
                    "session_id", "status", "updated_at"
                },
            }

            for table, expected in expected_columns.items():
                cursor.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                    AND table_name = %s
                """, (table,))

                actual = {row[0] for row in cursor.fetchall()}
                missing = expected - actual

                if missing:
                    raise RuntimeError(
                        f"Missing columns in {table}: {sorted(missing)}"
                    )

    print("PostgreSQL schema verification: PASSED")


def init_conversation_verification_table():
    """Verify the existing conversation verification table."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                AND table_name = 'conversation_verifications'
            """)
            columns = {row[0] for row in cursor.fetchall()}

            required = {"session_id", "status", "updated_at"}
            if not required.issubset(columns):
                raise RuntimeError(
                    "conversation_verifications schema is incomplete."
                )


def get_conversation_verification(session_id):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT status
                FROM conversation_verifications
                WHERE session_id = %s
            """, (session_id,))
            result = cursor.fetchone()

    return result[0] if result else "unverified"


def set_conversation_verification(session_id, status):
    allowed_statuses = {"unverified", "real", "test"}

    if status not in allowed_statuses:
        raise ValueError("Invalid conversation verification status.")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO conversation_verifications
                    (session_id, status, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (session_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    updated_at = EXCLUDED.updated_at
            """, (
                session_id,
                status,
                _now().isoformat(timespec="seconds")
            ))


def save_message(session_id, role, message, category=None):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO messages
                    (session_id, role, message, category, created_at)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                session_id,
                role,
                message,
                category,
                _now().isoformat(timespec="seconds")
            ))


def get_chat_history(session_id):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT role, message, category, created_at
                FROM messages
                WHERE session_id = %s
                ORDER BY id ASC
            """, (session_id,))
            history = cursor.fetchall()

    return history


def save_lead(
    session_id,
    customer_name=None,
    business_type=None,
    requirement=None,
    intent=None,
    email=None,
    phone=None,
    business_name=None
):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            # Serialize concurrent saves of the same session (no duplicate leads).
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))", (session_id,)
            )
            cursor.execute("""
                SELECT
                    id, customer_name, business_type, requirement,
                    intent, email, phone, business_name
                FROM leads
                WHERE session_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (session_id,))

            existing_lead = cursor.fetchone()

            if existing_lead:
                lead_id = existing_lead[0]

                lead_data = {
                    "customer_name": customer_name or existing_lead[1],
                    "business_type": business_type or existing_lead[2],
                    "requirement": requirement or existing_lead[3],
                    "intent": intent or existing_lead[4] or "INQUIRY",
                    "email": email or existing_lead[5],
                    "phone": phone or existing_lead[6],
                    "business_name": business_name or existing_lead[7]
                }

                # An order never goes back to a plain inquiry.
                if existing_lead[4] == "ORDER" and lead_data["intent"] == "INQUIRY":
                    lead_data["intent"] = "ORDER"
            else:
                lead_data = {
                    "customer_name": customer_name,
                    "business_type": business_type,
                    "requirement": requirement,
                    "intent": intent or "INQUIRY",
                    "email": email,
                    "phone": phone,
                    "business_name": business_name
                }

            score_result = calculate_lead_score(lead_data)
            created_at = _now().isoformat(timespec="seconds")

            if existing_lead:
                cursor.execute("""
                    UPDATE leads
                    SET customer_name = %s,
                        business_type = %s,
                        requirement = %s,
                        intent = %s,
                        email = %s,
                        phone = %s,
                        business_name = %s,
                        lead_score = %s,
                        lead_priority = %s,
                        ai_recommendation = %s
                    WHERE id = %s
                """, (
                    lead_data["customer_name"],
                    lead_data["business_type"],
                    lead_data["requirement"],
                    lead_data["intent"],
                    lead_data["email"],
                    lead_data["phone"],
                    lead_data["business_name"],
                    score_result["score"],
                    score_result["priority"],
                    score_result["recommendation"],
                    lead_id
                ))
            else:
                cursor.execute("""
                    INSERT INTO leads (
                        session_id,
                        customer_name,
                        business_type,
                        requirement,
                        intent,
                        created_at,
                        email,
                        phone,
                        business_name,
                        lead_status,
                        lead_score,
                        lead_priority,
                        ai_recommendation
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, 'New', %s, %s, %s
                    )
                """, (
                    session_id,
                    lead_data["customer_name"],
                    lead_data["business_type"],
                    lead_data["requirement"],
                    lead_data["intent"],
                    created_at,
                    lead_data["email"],
                    lead_data["phone"],
                    lead_data["business_name"],
                    score_result["score"],
                    score_result["priority"],
                    score_result["recommendation"]
                ))


# Fixed SQL per category: column names are never built from variables.
_NOTIFICATION_CLAIM_SQL = {
    "INQUIRY": """
        UPDATE leads
        SET inquiry_notified = 1,
            email_notified = 1
        WHERE id = %s
          AND COALESCE(inquiry_notified, 0) = 0
        RETURNING id
    """,
    "ORDER": """
        UPDATE leads
        SET order_notified = 1,
            email_notified = 1
        WHERE id = %s
          AND COALESCE(order_notified, 0) = 0
        RETURNING id
    """,
}

_NOTIFICATION_RELEASE_SQL = {
    "INQUIRY": """
        UPDATE leads
        SET inquiry_notified = 0,
            email_notified = CASE
                WHEN COALESCE(order_notified, 0) = 1 THEN 1 ELSE 0 END
        WHERE id = %s
    """,
    "ORDER": """
        UPDATE leads
        SET order_notified = 0,
            email_notified = CASE
                WHEN COALESCE(inquiry_notified, 0) = 1 THEN 1 ELSE 0 END
        WHERE id = %s
    """,
}


def get_lead_for_notification(session_id):
    """Latest lead of a session: (id, name, business_name, business_type,
    requirement, email, phone, intent), or None."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, customer_name, business_name, business_type,
                       requirement, email, phone, intent
                FROM leads
                WHERE session_id = %s
                ORDER BY id DESC
                LIMIT 1
            """, (session_id,))
            return cursor.fetchone()


def claim_lead_notification(lead_id, category):
    """Atomically mark a lead notification as taken.

    Returns True only for the one caller that changed the flag from 0 to 1,
    so two quick reruns can never both send the same notification.
    """
    sql = _NOTIFICATION_CLAIM_SQL.get(category)

    if sql is None:
        raise ValueError("Category must be INQUIRY or ORDER.")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, (lead_id,))
            return cursor.fetchone() is not None


def release_lead_notification(lead_id, category):
    """Undo claim_lead_notification after the email failed."""
    sql = _NOTIFICATION_RELEASE_SQL.get(category)

    if sql is None:
        raise ValueError("Category must be INQUIRY or ORDER.")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, (lead_id,))


def save_followup(lead_id, customer_email, subject, message):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO followups (
                    lead_id, customer_email, subject, message, sent_at
                )
                VALUES (%s, %s, %s, %s, %s)
            """, (
                lead_id,
                customer_email,
                subject,
                message,
                _now().isoformat(timespec="seconds")
            ))


def schedule_reminder(lead_id, days=2):
    """Schedule a reminder for an eligible real customer."""
    if isinstance(days, bool):
        raise ValueError("Reminder days must be a whole number between 1 and 30.")

    try:
        normalized_days = int(days)
    except (TypeError, ValueError):
        raise ValueError("Reminder days must be a whole number between 1 and 30.")

    if isinstance(days, float) and not days.is_integer():
        raise ValueError("Reminder days must be a whole number between 1 and 30.")

    if normalized_days < 1 or normalized_days > 30:
        raise ValueError("Reminder days must be between 1 and 30.")

    due_date = (
        _now() + timedelta(days=normalized_days)
    ).isoformat(timespec="seconds")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE leads
                SET reminder_due_at = %s,
                    reminder_sent = 0,
                    reminder_claimed_at = NULL
                WHERE id = %s
                  AND COALESCE(is_test, 0) = 0
                  AND email IS NOT NULL
                  AND BTRIM(email) <> ''
                  AND COALESCE(lead_status, '') NOT IN ('Converted', 'Lost')
                RETURNING id
            """, (due_date, lead_id))

            if cursor.fetchone() is None:
                raise ValueError("Lead not found or not eligible for reminders.")


def get_due_reminders():
    """Atomically claim due reminders for eligible real customers."""
    current_time = _now().isoformat(timespec="seconds")
    claim_expiry = (
        _now() - timedelta(minutes=15)
    ).isoformat(timespec="seconds")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                WITH eligible_reminders AS (
                    SELECT id
                    FROM leads
                    WHERE reminder_due_at IS NOT NULL
                      AND reminder_due_at <= %s
                      AND reminder_sent = 0
                      AND email IS NOT NULL
                      AND BTRIM(email) <> ''
                      AND COALESCE(is_test, 0) = 0
                      AND COALESCE(lead_status, '') NOT IN ('Converted', 'Lost')
                      AND (
                          reminder_claimed_at IS NULL
                          OR reminder_claimed_at <= %s
                      )
                    ORDER BY reminder_due_at, id
                    FOR UPDATE SKIP LOCKED
                )
                UPDATE leads AS leads
                SET reminder_claimed_at = %s
                FROM eligible_reminders
                WHERE leads.id = eligible_reminders.id
                RETURNING
                    leads.id,
                    leads.customer_name,
                    leads.email
            """, (current_time, claim_expiry, current_time))

            reminders = cursor.fetchall()

    return reminders


def mark_reminder_sent(lead_id):
    """Mark a claimed reminder as sent after confirmed email delivery."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE leads
                SET reminder_sent = 1,
                    reminder_claimed_at = NULL
                WHERE id = %s
                  AND reminder_sent = 0
                  AND reminder_claimed_at IS NOT NULL
                RETURNING id
            """, (lead_id,))

            if cursor.fetchone() is None:
                raise RuntimeError(
                    f"Could not mark reminder as sent for lead #{lead_id}."
                )


def release_reminder_claim(lead_id):
    """Release an unsent reminder claim after an unsuccessful attempt."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE leads
                SET reminder_claimed_at = NULL
                WHERE id = %s
                  AND reminder_sent = 0
            """, (lead_id,))


LEAD_STATUSES = ("New", "Contacted", "In Progress", "Converted", "Lost")


def update_lead_status(lead_id, status):
    """Change a lead status. Only known statuses are accepted."""
    if status not in LEAD_STATUSES:
        raise ValueError("Invalid lead status.")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE leads
                SET lead_status = %s
                WHERE id = %s
                RETURNING id
            """, (status, lead_id))

            if cursor.fetchone() is None:
                raise ValueError("Lead not found.")


def update_lead_revenue(lead_id, amount, currency):
    currency = str(currency).upper()

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    amount = float(amount)

    if not math.isfinite(amount):
        raise ValueError("Revenue amount must be a finite number.")

    if amount <= 0:
        raise ValueError("Revenue amount must be greater than zero.")

    converted_at = _now().isoformat(timespec="seconds")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                UPDATE leads
                SET lead_status = 'Converted',
                    revenue_amount = %s,
                    revenue_currency = %s,
                    converted_at = %s
                WHERE id = %s
            """, (amount, currency, converted_at, lead_id))

            if cursor.rowcount == 0:
                raise ValueError("Lead not found.")


def init_proposals_table():
    """Verify the existing proposals table without modifying it."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                AND table_name = 'proposals'
            """)
            columns = {row[0] for row in cursor.fetchall()}

            required = {
                "id", "proposal_code", "lead_id", "customer_name",
                "business_name", "customer_email", "proposal_text",
                "price", "currency", "timeline", "pdf_path",
                "status", "created_at", "sent_at"
            }

            if not required.issubset(columns):
                raise RuntimeError("Proposals table schema is incomplete.")


def save_proposal(
    lead_id,
    customer_name,
    business_name,
    customer_email,
    proposal_text,
    price,
    currency,
    timeline,
    pdf_path=None
):
    currency = str(currency).upper()
    price = float(price)

    if not math.isfinite(price):
        raise ValueError("Price must be a finite number.")

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    if price <= 0:
        raise ValueError("Price must be greater than zero.")

    if not str(proposal_text).strip():
        raise ValueError("Proposal content cannot be empty.")

    init_proposals_table()

    proposal_code = "PMA-" + uuid.uuid4().hex[:8].upper()
    created_at = _now().isoformat(timespec="seconds")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                INSERT INTO proposals (
                    proposal_code,
                    lead_id,
                    customer_name,
                    business_name,
                    customer_email,
                    proposal_text,
                    price,
                    currency,
                    timeline,
                    pdf_path,
                    status,
                    created_at
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, 'Draft', %s
                )
                RETURNING id
            """, (
                proposal_code,
                lead_id,
                customer_name,
                business_name,
                customer_email,
                proposal_text,
                price,
                currency,
                timeline,
                pdf_path,
                created_at
            ))

            proposal_id = cursor.fetchone()[0]

    return proposal_id, proposal_code


def get_all_proposals():
    init_proposals_table()

    with get_connection() as connection:
        with connection.cursor() as cursor:
            # Explicit columns: the dashboard reads rows by position.
            cursor.execute("""
                SELECT id, proposal_code, lead_id, customer_name,
                       business_name, customer_email, proposal_text,
                       price, currency, timeline, pdf_path, status,
                       created_at, sent_at
                FROM proposals
                ORDER BY id DESC
            """)
            proposals = cursor.fetchall()

    return proposals


def update_proposal_status(proposal_id, status):
    allowed_statuses = (
        "Draft",
        "Sent",
        "Accepted",
        "Rejected"
    )

    if status not in allowed_statuses:
        raise ValueError("Invalid proposal status.")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            if status == "Sent":
                cursor.execute("""
                    UPDATE proposals
                    SET status = %s, sent_at = %s
                    WHERE id = %s
                """, (
                    status,
                    _now().isoformat(timespec="seconds"),
                    proposal_id
                ))
            else:
                cursor.execute("""
                    UPDATE proposals
                    SET status = %s
                    WHERE id = %s
                """, (status, proposal_id))

            if cursor.rowcount == 0:
                raise ValueError("Proposal not found.")
