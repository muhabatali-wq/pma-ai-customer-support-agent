import sqlite3

connection = sqlite3.connect("data/customer_support.db")

result = connection.execute(
    """
    SELECT customer_name, lead_score, lead_priority, ai_recommendation
    FROM leads
    WHERE session_id = ?
    """,
    ("AUTO_SCORE_TEST_001",)
).fetchone()

print("Automatic Lead Scoring Result:")
print(result)

connection.close()
