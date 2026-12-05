
import os
import smtplib
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv()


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

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(sender, app_password)
        smtp.send_message(message)

    return True


def send_customer_followup(customer_email, subject, body):
    sender = os.getenv("GMAIL_SENDER")
    app_password = os.getenv("GMAIL_APP_PASSWORD")

    if not sender or not app_password:
        raise ValueError("Gmail settings are missing from .env")

    if not customer_email or "@" not in customer_email:
        raise ValueError("Invalid customer email address")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = customer_email
    message.set_content(body)

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(sender, app_password)
        smtp.send_message(message)

    return True
def send_reminder_email(customer_email, customer_name):
    subject = "Follow-up Reminder - P&MA AI Systems"

    body = f"""
Hello {customer_name},

We hope you are doing well.

We are following up regarding your previous inquiry with P&MA AI Systems.

Please let us know if you are still interested in our AI services.

We would be happy to discuss your requirements.

Best regards,
P&MA AI Systems
Muhabat Ali Panhwar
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
    sender = os.getenv("GMAIL_SENDER")
    app_password = os.getenv("GMAIL_APP_PASSWORD")

    if not sender or not app_password:
        raise ValueError("Gmail settings are missing from .env")

    if not customer_email or "@" not in customer_email:
        raise ValueError("Invalid customer email address")

    if not pdf_path or not os.path.isfile(pdf_path):
        raise FileNotFoundError("Proposal PDF file not found.")

    subject = f"Project Proposal {proposal_code} - P&MA AI Systems"

    body = f"""
Hello {customer_name},

Thank you for your interest in P&MA AI Systems.

Please find your project proposal attached.

Proposal Reference: {proposal_code}
Project Investment: {currency} {float(price):,.2f}

Please review the attached proposal and let us know if you have
any questions or would like to discuss the next steps.

We look forward to working with you.

Best regards,
P&MA AI Systems
Muhabat Ali Panhwar
Email: muhabatali762@gmail.com
"""

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = customer_email
    message.set_content(body)

    with open(pdf_path, "rb") as pdf_file:
        pdf_data = pdf_file.read()

    message.add_attachment(
        pdf_data,
        maintype="application",
        subtype="pdf",
        filename=os.path.basename(pdf_path)
    )

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(sender, app_password)
        smtp.send_message(message)

    return True
