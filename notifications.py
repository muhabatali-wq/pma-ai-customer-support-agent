import os
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# One plain address only (no spaces, commas or semicolons), so a customer
# can never turn one email into a message for several recipients.
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")


def _company_name():
    return os.getenv("COMPANY_NAME", "P&MA AI Systems")


def _sender_name():
    return os.getenv("SENDER_NAME", "Muhabat Ali Panhwar")


def _contact_email():
    return os.getenv("CONTACT_EMAIL", "muhabatali762@gmail.com")


def _gmail_credentials():
    sender = os.getenv("GMAIL_SENDER")
    app_password = os.getenv("GMAIL_APP_PASSWORD")

    if not sender or not app_password:
        raise ValueError("Gmail settings are missing from .env")

    return sender, app_password


def _clean_customer_email(customer_email):
    address = str(customer_email or "").strip()

    if len(address) > 254 or not _EMAIL_RE.match(address):
        raise ValueError("Invalid customer email address")

    return address


def _display_name(customer_name):
    name = str(customer_name or "").strip()
    return name[:100] if name else "there"


def _deliver(message, sender, app_password, timeout=20):
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=timeout) as smtp:
        smtp.starttls()
        smtp.login(sender, app_password)
        smtp.send_message(message)

    return True


def send_notification(subject, body):
    sender = os.getenv("GMAIL_SENDER")
    app_password = os.getenv("GMAIL_APP_PASSWORD")
    recipient = os.getenv("NOTIFICATION_EMAIL")

    if not sender or not app_password or not recipient:
        raise ValueError("Gmail settings are missing from .env")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(body)

    return _deliver(message, sender, app_password, timeout=20)


def send_customer_followup(customer_email, subject, body):
    sender, app_password = _gmail_credentials()
    recipient = _clean_customer_email(customer_email)

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(body)

    return _deliver(message, sender, app_password, timeout=20)


def send_reminder_email(customer_email, customer_name):
    subject = f"Follow-up Reminder - {_company_name()}"

    body = f"""
Hello {_display_name(customer_name)},

We hope you are doing well.

We are following up regarding your previous inquiry with {_company_name()}.

Please let us know if you are still interested in our AI services.

We would be happy to discuss your requirements.

Best regards,
{_company_name()}
{_sender_name()}
"""

    return send_customer_followup(
        customer_email,
        subject,
        body
    )


def send_proposal_email(
    customer_email,
    customer_name,
    proposal_code,
    price,
    currency,
    pdf_path
):
    sender, app_password = _gmail_credentials()
    recipient = _clean_customer_email(customer_email)

    if not pdf_path or not os.path.isfile(pdf_path):
        raise FileNotFoundError("Proposal PDF file not found.")

    subject = f"Project Proposal {proposal_code} - {_company_name()}"

    body = f"""
Hello {_display_name(customer_name)},

Thank you for your interest in {_company_name()}.

Please find your project proposal attached.

Proposal Reference: {proposal_code}
Project Investment: {currency} {float(price):,.2f}

Please review the attached proposal and let us know if you have
any questions or would like to discuss the next steps.

We look forward to working with you.

Best regards,
{_company_name()}
{_sender_name()}
Email: {_contact_email()}
"""

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message.set_content(body)

    with open(pdf_path, "rb") as pdf_file:
        pdf_data = pdf_file.read()

    message.add_attachment(
        pdf_data,
        maintype="application",
        subtype="pdf",
        filename=os.path.basename(pdf_path)
    )

    return _deliver(message, sender, app_password, timeout=30)
