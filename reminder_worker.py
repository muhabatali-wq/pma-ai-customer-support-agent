
from database import get_due_reminders, mark_reminder_sent
from notifications import send_reminder_email


def process_reminders():
    reminders = get_due_reminders()

    if not reminders:
        print("No reminders are due.")
        return

    for lead_id, customer_name, customer_email in reminders:
        try:
            send_reminder_email(customer_email, customer_name)
            mark_reminder_sent(lead_id)

            print(f"Reminder sent to {customer_email}")

        except Exception as error:
            print(f"Failed for {customer_email}: {error}")


if __name__ == "__main__":
    process_reminders()
