# P&MA AI Customer Support Agent

An AI-powered customer support, lead management and sales assistance system by **P&MA AI Systems**, built with Python, Streamlit, Google Gemini and PostgreSQL (Neon).

## Overview

The system chats with potential customers, classifies each request as an inquiry or an order, extracts lead details, scores and prioritises leads, and gives the team an admin dashboard for follow-ups, reminders, proposals and revenue tracking.

## Features

**Customer support**
- Gemini-powered chatbot with conversation memory
- ORDER / INQUIRY classification
- Automatic lead extraction (name, business, email, phone, requirement)
- Replies in the customer's language, including Roman Urdu written in Latin letters only
- Safe replies: the bot never invents prices, order status or payment confirmation, and never shows internal labels such as INQUIRY or ORDER
- Owner alert for refund requests, complaints, payment problems and requests for a person (English and common Roman Urdu phrases). The email is sent once per chat, as soon as the customer has given an email address or phone number. Without contact details no alert is sent.

**Lead management (admin dashboard)**
- Lead search, filtering and status management
- Automatic lead scoring and priority (High / Medium / Low)
- Real vs test customer separation, manual conversation verification
- Test and demo leads are hidden from the lead table by default (tick "Show test records" to see them)
- Quick links to every section at the top of the page
- Revenue tracking in PKR and USD (test records excluded). Recording a deal needs a chosen customer, an amount and a confirmation tick.
- CSV export, password-protected admin access with lockout

**Sales tools**
- AI sales assistant (analysis of real leads only)
- AI proposal generator, PDF proposals (ReportLab), proposal history and status

**Email**
- New lead notifications to the owner
- Customer follow-up emails with history
- Scheduled reminders (see "Reminder automation safety")

## Technology stack

| Technology | Purpose |
|---|---|
| Python 3.11+ | Application code |
| Streamlit | Customer app and admin dashboard |
| Google Gemini API (`google-genai`) | Chat, lead extraction, proposals |
| PostgreSQL (Neon) via `psycopg` | Main database |
| Pandas | Dashboard data processing |
| ReportLab | PDF proposals |
| Gmail SMTP | Notification and follow-up emails |
| pytest | Automated tests |

## Project structure

```text
app.py                   Customer chat application
admin.py                 Admin dashboard
admin_auth.py            Admin password checks
ai_agent.py              Gemini chat and lead extraction
ai_proposal.py           AI proposal text generation
proposal_generator.py    PDF proposal creation
sales_assistant.py       AI sales analysis
escalation.py            Escalation / safe-reply rules
lead_scoring.py          Lead score and priority
lead_utils.py            Lead helper functions
database.py              All PostgreSQL access
notifications.py         Email sending
reminder_worker.py       Reminder sender (disabled by default)
migrate_sqlite_to_neon.py  One-time SQLite -> Neon migration helper
mark_test_leads.py       Mark demo leads as Test (never deletes)
tests/                   Automated tests (no network, no real DB, no real email)
```

## Environment variables

Set these in a local `.env` file (never commit it) or in Streamlit Cloud Secrets. Only names are listed here; never put real values in the README or Git.

| Name | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Gemini access |
| `DATABASE_URL` | Yes | PostgreSQL (Neon) connection string |
| `ADMIN_PASSWORD` | Yes (admin) | Admin login, at least 12 characters |
| `GMAIL_SENDER` | For email | Sending Gmail address |
| `GMAIL_APP_PASSWORD` | For email | Gmail app password |
| `NOTIFICATION_EMAIL` | For email | Where new-lead alerts go |
| `REMINDERS_ENABLED` | No | Must be `1` for the reminder worker to send anything |
| `GEMINI_MODEL` | No | Override the default model |
| `COMPANY_NAME`, `CONTACT_EMAIL`, `SENDER_NAME` | No | Branding in emails and proposals |
| `SHOW_INTERNAL_UI` | No | `1` shows internal details in the customer app |

## Installation

```bash
git clone https://github.com/muhabatali-wq/pma-ai-customer-support-agent.git
cd pma-ai-customer-support-agent
python -m venv .venv
```

Activate: Windows PowerShell `.venv\Scripts\Activate.ps1`, Linux/macOS `source .venv/bin/activate`.

```bash
python -m pip install -r requirements.txt
```

## Database setup

The app expects these PostgreSQL tables to already exist: `messages`, `leads`, `followups`, `proposals`, `conversation_verifications`. On start, `init_db()` only **verifies** that the tables and columns exist and raises a clear error if something is missing. It never creates, alters or deletes anything.

To move old SQLite data into Neon, use `migrate_sqlite_to_neon.py` and read its header first. Always back up before migrating.

## Run locally

```bash
streamlit run app.py      # customer chat
streamlit run admin.py    # admin dashboard
```

## Deployment (Streamlit Cloud)

1. Deploy from the branch that contains the PostgreSQL version of the code.
2. Add `GEMINI_API_KEY`, `DATABASE_URL`, `ADMIN_PASSWORD` (and the Gmail values if you want email) in the app's Secrets.
3. Make sure Neon allows the connection and the tables exist.

Reminders do not run on Streamlit Cloud. They need a separate scheduled job.

## Safe testing

Tests never contact Gemini, PostgreSQL or SMTP: `tests/conftest.py` replaces them with stubs, ignores `.env`, and fails loudly if a real database connection is attempted.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Do not run tests with a real `DATABASE_URL` or Gmail credentials exported in your shell.

## Managing demo and test data

Demo leads should never be deleted. Mark them as Test instead: they then disappear from real analytics, the AI sales report, the proposal customer list and reminders, and the change can be undone.

Run these on your own computer with `DATABASE_URL` set in `.env`. Back up the database first (for example, create a Neon branch).

```bash
python mark_test_leads.py                      # list leads with example.com / example.org emails
python mark_test_leads.py --ids 3 5            # preview only, changes nothing
python mark_test_leads.py --ids 3 5 --apply    # asks you to type yes, then marks as Test
python mark_test_leads.py --ids 3 5 --undo --apply   # marks them as Real again
```

Use real lead numbers, not placeholders. Leads created by your own test chats (often with no name or email) must be marked the same way. Note that every test chat can create a new lead.

## Reminder automation safety

- `reminder_worker.py` does nothing unless `REMINDERS_ENABLED=1`.
- Keep the Windows Task Scheduler task (`PMA-AI-Customer-Reminders`) **disabled** until you have reviewed the due-reminder list and are ready.
- Never run `reminder_worker.py` for testing against the production database: it emails real customers.
- Reminders are only sent to real (non-test) leads with a valid email whose status is not Converted or Lost.
- Due reminders are claimed atomically (`FOR UPDATE SKIP LOCKED`); a claim expires after 15 minutes. If the email is sent but the database update fails, a duplicate reminder is possible after the claim expires.
- Scheduling accepts 1 to 30 days.

## Known limitations

- The owner alert for refunds and complaints is only sent after the customer shares an email or phone number. Check the Conversations section of the dashboard regularly.
- The Roman Urdu phrase list is not exhaustive. Some messages may not raise an alert.
- The dashboard loads whole tables, which will slow down when the data grows large.
- If a reminder email is sent but the database update fails, the reminder can be sent again after the 15-minute claim expires.
- Gemini, Gmail and the reminder worker are covered by mocked tests only. Real calls were never part of the automated tests.

## Security notes

- Secrets live only in `.env` or Streamlit Secrets; `.env*` is git-ignored.
- All SQL uses parameters; column names are never built from user input.
- Admin access is password protected with lockout after repeated failures.
- Do not publish customer data, generated proposals or database files.
