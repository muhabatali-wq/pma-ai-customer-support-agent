import sys

from database import get_connection
from lead_scoring import calculate_lead_score


def main():
    apply_changes = "--apply" in sys.argv

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT id, intent, email, phone,
                       business_name, requirement
                FROM leads
                ORDER BY id
            """)

            columns = [column.name for column in cursor.description]
            leads = [
                dict(zip(columns, row))
                for row in cursor.fetchall()
            ]

            print(f"Found {len(leads)} customer leads.")

            for lead in leads:
                result = calculate_lead_score(lead)

                print(
                    f"Lead #{lead['id']}: "
                    f"Score {result['score']}/100 | "
                    f"Priority: {result['priority']}"
                )

                if apply_changes:
                    cursor.execute("""
                        UPDATE leads
                        SET lead_score = %s,
                            lead_priority = %s,
                            ai_recommendation = %s
                        WHERE id = %s
                    """, (
                        result["score"],
                        result["priority"],
                        result["recommendation"],
                        lead["id"]
                    ))

    if apply_changes:
        print("Successfully updated lead scores in PostgreSQL.")
    else:
        print("PREVIEW ONLY: No database records were changed.")
        print("Use --apply to save these scores.")


if __name__ == "__main__":
    main()
