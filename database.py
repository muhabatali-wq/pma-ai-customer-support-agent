
import sqlite3
import os
from datetime import datetime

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
    "reminder_due_at": "TEXT",
    "reminder_sent": "INTEGER DEFAULT 0"
    }

    for column_name, column_type in new_columns.items():
        if column_name not in existing_columns:
            cursor.execute(
                f"ALTER TABLE leads ADD COLUMN {column_name} {column_type}"
            )

    # Follow-up Emails table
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
        SELECT id FROM leads WHERE session_id = ?
    """, (session_id,))

    existing_lead = cursor.fetchone()

    if existing_lead:
        cursor.execute("""
            UPDATE leads
            SET customer_name = COALESCE(?, customer_name),
                business_type = COALESCE(?, business_type),
                requirement = COALESCE(?, requirement),
                intent = ?,
                email = COALESCE(?, email),
                phone = COALESCE(?, phone),
                business_name = COALESCE(?, business_name),
                created_at = ?
            WHERE session_id = ?
        """, (
            customer_name,
            business_type,
            requirement,
            intent,
            email,
            phone,
            business_name,
            datetime.now().isoformat(timespec="seconds"),
            session_id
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
                lead_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'New')
        """, (
            session_id,
            customer_name,
            business_type,
            requirement,
            intent,
            datetime.now().isoformat(timespec="seconds"),
            email,
            phone,
            business_name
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

    from datetime import timedelta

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