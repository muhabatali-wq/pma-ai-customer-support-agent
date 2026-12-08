import os
import sys
import time

from database import (
    get_due_reminders,
    mark_reminder_sent,
    release_reminder_claim,
)
from notifications import send_reminder_email


MARK_SENT_ATTEMPTS = 3
MARK_SENT_RETRY_DELAY_SECONDS = 2


def _mark_sent_with_retry(lead_id):
    """Retry the sent-status update: the email is already out at this point."""
    last_error = None

    for attempt in range(1, MARK_SENT_ATTEMPTS + 1):
        try:
            mark_reminder_sent(lead_id)
            return
        except Exception as error:
            last_error = error
            if attempt < MARK_SENT_ATTEMPTS:
                time.sleep(MARK_SENT_RETRY_DELAY_SECONDS)

    raise last_error


def process_reminders():
    """Process due reminders. Returns the number of failed reminders."""
    reminders = get_due_reminders()

    if not reminders:
        print("No reminders are due.")
        return 0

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
            _mark_sent_with_retry(lead_id)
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

    return failed_count


def main():
    # Safety switch: sending stays off until REMINDERS_ENABLED=1 is set in .env.
    if os.getenv("REMINDERS_ENABLED", "").strip() != "1":
        print(
            "Reminder sending is disabled. "
            "Set REMINDERS_ENABLED=1 in .env to enable it."
        )
        return 0

    failed_count = process_reminders()
    return 1 if failed_count else 0


if __name__ == "__main__":
    sys.exit(main())
