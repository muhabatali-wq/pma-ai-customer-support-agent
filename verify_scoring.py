
from database import get_connection

TEST_SESSION_ID = "AUTO_SCORE_TEST_001"


def verify_scoring():
    print("Automatic Lead Scoring Result:")

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        customer_name,
                        lead_score,
                        lead_priority,
                        ai_recommendation
                    FROM leads
                    WHERE session_id = %s
                    """,
                    (TEST_SESSION_ID,)
                )

                result = cursor.fetchone()

                if result:
                    print("Customer Name:", result[0])
                    print("Lead Score:", result[1])
                    print("Lead Priority:", result[2])
                    print("AI Recommendation:", result[3])
                else:
                    print(
                        f"No lead found for session: {TEST_SESSION_ID}"
                    )

    except Exception as error:
        print("Verification failed:", error)


if __name__ == "__main__":
    verify_scoring()
