from database import (
    get_due_reminders,
    mark_reminder_sent,
    release_reminder_claim,
)
from notifications import send_reminder_email


def process_reminders():
    reminders = get_due_reminders()

    if not reminders:
        print("No reminders are due.")
        return

    sent_count = 0
    failed_count = 0

    for lead_id, customer_name, customer_email in reminders:

        try:
            result = send_reminder_email(
                customer_email,
                customer_name
            )

            if result is not True:
                failed_count += 1
                print(f"Email not confirmed for lead #{lead_id}")

                try:
                    release_reminder_claim(lead_id)
                except Exception as claim_error:
                    print(f"Could not release claim for lead #{lead_id}: {claim_error}")

                continue

        except Exception as email_error:
            failed_count += 1
            print(f"Email failed for lead #{lead_id}: {email_error}")

            try:
                release_reminder_claim(lead_id)
            except Exception as claim_error:
                print(f"Could not release claim for lead #{lead_id}: {claim_error}")

            continue

        try:
            mark_reminder_sent(lead_id)
            sent_count += 1
            print(f"Reminder sent successfully for lead #{lead_id}")

        except Exception as database_error:
            failed_count += 1
            print(
                f"Email may have been sent, but database update failed "
                f"for lead #{lead_id}: {database_error}"
            )
            print("Claim will expire automatically. A duplicate email may be possible.")

    print(
        f"Reminder summary: {sent_count} sent, "
        f"{failed_count} failed."
    )


if __name__ == "__main__":
    process_reminders()
