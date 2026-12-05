
import sqlite3
import os
from datetime import datetime, timedelta
from lead_scoring import calculate_lead_score

DB_NAME = "data/customer_support.db"


def get_connection():
    os.makedirs("data", exist_ok=True)
    return sqlite3.connect(DB_NAME)


def init_db():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            message TEXT NOT NULL,
            category TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            customer_name TEXT,
            business_type TEXT,
            requirement TEXT,
            intent TEXT,
            created_at TEXT NOT NULL
        )
    """)

    cursor.execute("PRAGMA table_info(leads)")
    existing_columns = [
        column[1] for column in cursor.fetchall()
    ]

    new_columns = {
        "email": "TEXT",
        "phone": "TEXT",
        "business_name": "TEXT",
        "lead_status": "TEXT DEFAULT 'New'",
        "email_notified": "INTEGER DEFAULT 0",
        "inquiry_notified": "INTEGER DEFAULT 0",
        "order_notified": "INTEGER DEFAULT 0",
        "reminder_due_at": "TEXT",
        "reminder_sent": "INTEGER DEFAULT 0",
        "lead_score": "INTEGER DEFAULT 0",
        "lead_priority": "TEXT DEFAULT 'Low'",
        "ai_recommendation": "TEXT",
        "revenue_amount": "REAL DEFAULT 0",
        "revenue_currency": "TEXT DEFAULT 'PKR'",
        "converted_at": "TEXT"
    }

    for column_name, column_type in new_columns.items():
        if column_name not in existing_columns:
            cursor.execute(
                f"ALTER TABLE leads ADD COLUMN {column_name} {column_type}"
            )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS followups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lead_id INTEGER NOT NULL,
            customer_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            sent_at TEXT NOT NULL,
            FOREIGN KEY (lead_id) REFERENCES leads(id)
        )
    """)

    connection.commit()
    connection.close()



def init_conversation_verification_table():
    """Create a separate table for manual conversation verification."""
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversation_verifications (
            session_id TEXT PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'unverified'
                CHECK(status IN ('unverified', 'real', 'test')),
            updated_at TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


def get_conversation_verification(session_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT status
        FROM conversation_verifications
        WHERE session_id = ?
    """, (session_id,))

    result = cursor.fetchone()
    connection.close()

    return result[0] if result else "unverified"


def set_conversation_verification(session_id, status):
    allowed_statuses = {"unverified", "real", "test"}

    if status not in allowed_statuses:
        raise ValueError("Invalid conversation verification status.")

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO conversation_verifications
            (session_id, status, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(session_id) DO UPDATE SET
            status = excluded.status,
            updated_at = excluded.updated_at
    """, (
        session_id,
        status,
        datetime.now().isoformat(timespec="seconds")
    ))

    connection.commit()
    connection.close()


def save_message(session_id, role, message, category=None):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO messages
        (session_id, role, message, category, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session_id,
        role,
        message,
        category,
        datetime.now().isoformat(timespec="seconds")
    ))

    connection.commit()
    connection.close()


def get_chat_history(session_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT role, message, category, created_at
        FROM messages
        WHERE session_id = ?
        ORDER BY id ASC
    """, (session_id,))

    history = cursor.fetchall()
    connection.close()

    return history


def save_lead(
    session_id,
    customer_name=None,
    business_type=None,
    requirement=None,
    intent="INQUIRY",
    email=None,
    phone=None,
    business_name=None
):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            id, customer_name, business_type, requirement,
            intent, email, phone, business_name
        FROM leads
        WHERE session_id = ?
    """, (session_id,))

    existing_lead = cursor.fetchone()

    if existing_lead:
        lead_id = existing_lead[0]

        lead_data = {
            "customer_name": customer_name or existing_lead[1],
            "business_type": business_type or existing_lead[2],
            "requirement": requirement or existing_lead[3],
            "intent": intent or existing_lead[4],
            "email": email or existing_lead[5],
            "phone": phone or existing_lead[6],
            "business_name": business_name or existing_lead[7]
        }

    else:
        lead_data = {
            "customer_name": customer_name,
            "business_type": business_type,
            "requirement": requirement,
            "intent": intent,
            "email": email,
            "phone": phone,
            "business_name": business_name
        }

    score_result = calculate_lead_score(lead_data)

    if existing_lead:
        cursor.execute("""
            UPDATE leads
            SET customer_name = ?,
                business_type = ?,
                requirement = ?,
                intent = ?,
                email = ?,
                phone = ?,
                business_name = ?,
                lead_score = ?,
                lead_priority = ?,
                ai_recommendation = ?,
                created_at = ?
            WHERE id = ?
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
            datetime.now().isoformat(timespec="seconds"),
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
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'New', ?, ?, ?)
        """, (
            session_id,
            lead_data["customer_name"],
            lead_data["business_type"],
            lead_data["requirement"],
            lead_data["intent"],
            datetime.now().isoformat(timespec="seconds"),
            lead_data["email"],
            lead_data["phone"],
            lead_data["business_name"],
            score_result["score"],
            score_result["priority"],
            score_result["recommendation"]
        ))

    connection.commit()
    connection.close()


def save_followup(lead_id, customer_email, subject, message):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO followups (
            lead_id,
            customer_email,
            subject,
            message,
            sent_at
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        lead_id,
        customer_email,
        subject,
        message,
        datetime.now().isoformat(timespec="seconds")
    ))

    connection.commit()
    connection.close()


def schedule_reminder(lead_id, days=2):
    connection = get_connection()
    cursor = connection.cursor()

    due_date = (
        datetime.now() + timedelta(days=days)
    ).isoformat(timespec="seconds")

    cursor.execute("""
        UPDATE leads
        SET reminder_due_at = ?,
            reminder_sent = 0
        WHERE id = ?
    """, (due_date, lead_id))

    connection.commit()
    connection.close()


def get_due_reminders():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, customer_name, email
        FROM leads
        WHERE reminder_due_at IS NOT NULL
        AND reminder_due_at <= ?
        AND reminder_sent = 0
        AND email IS NOT NULL
        AND email != ''
        AND lead_status NOT IN ('Converted', 'Lost')
    """, (datetime.now().isoformat(timespec="seconds"),))

    reminders = cursor.fetchall()
    connection.close()

    return reminders


def mark_reminder_sent(lead_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE leads
        SET reminder_sent = 1
        WHERE id = ?
    """, (lead_id,))

    connection.commit()
    connection.close()


def update_lead_revenue(lead_id, amount, currency):
    currency = str(currency).upper()

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    amount = float(amount)

    if amount <= 0:
        raise ValueError("Revenue amount must be greater than zero.")

    connection = get_connection()
    cursor = connection.cursor()

    converted_at = datetime.now().isoformat(timespec="seconds")

    cursor.execute("""
        UPDATE leads
        SET
            lead_status = 'Converted',
            revenue_amount = ?,
            revenue_currency = ?,
            converted_at = ?
        WHERE id = ?
    """, (
        amount,
        currency,
        converted_at,
        lead_id
    ))

    if cursor.rowcount == 0:
        connection.close()
        raise ValueError("Lead not found.")

    connection.commit()
    connection.close()

# ==========================================
# PROPOSAL MANAGEMENT SYSTEM
# ==========================================

def init_proposals_table():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS proposals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            proposal_code TEXT UNIQUE NOT NULL,
            lead_id INTEGER NOT NULL,
            customer_name TEXT,
            business_name TEXT,
            customer_email TEXT,
            proposal_text TEXT NOT NULL,
            price REAL NOT NULL,
            currency TEXT NOT NULL,
            timeline TEXT,
            pdf_path TEXT,
            status TEXT DEFAULT 'Draft',
            created_at TEXT NOT NULL,
            sent_at TEXT
        )
    """)

    connection.commit()
    connection.close()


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
    from datetime import datetime
    import uuid

    currency = str(currency).upper()
    price = float(price)

    if currency not in ("PKR", "USD"):
        raise ValueError("Currency must be PKR or USD.")

    if price <= 0:
        raise ValueError("Price must be greater than zero.")

    if not str(proposal_text).strip():
        raise ValueError("Proposal content cannot be empty.")

    init_proposals_table()

    proposal_code = "PMA-" + uuid.uuid4().hex[:8].upper()
    created_at = datetime.now().isoformat(timespec="seconds")

    connection = get_connection()
    cursor = connection.cursor()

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
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Draft', ?)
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

    connection.commit()
    proposal_id = cursor.lastrowid
    connection.close()

    return proposal_id, proposal_code


def get_all_proposals():
    init_proposals_table()

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT *
        FROM proposals
        ORDER BY id DESC
    """)

    proposals = cursor.fetchall()
    connection.close()

    return proposals


def update_proposal_status(proposal_id, status):
    from datetime import datetime

    allowed_statuses = (
        "Draft",
        "Sent",
        "Accepted",
        "Rejected"
    )

    if status not in allowed_statuses:
        raise ValueError("Invalid proposal status.")

    connection = get_connection()
    cursor = connection.cursor()

    if status == "Sent":
        cursor.execute("""
            UPDATE proposals
            SET status = ?, sent_at = ?
            WHERE id = ?
        """, (
            status,
            datetime.now().isoformat(timespec="seconds"),
            proposal_id
        ))
    else:
        cursor.execute("""
            UPDATE proposals
            SET status = ?
            WHERE id = ?
        """, (status, proposal_id))

    if cursor.rowcount == 0:
        connection.close()
        raise ValueError("Proposal not found.")

    connection.commit()
    connection.close()
