
import sqlite3

from lead_scoring import calculate_lead_score

DB_NAME = "data/customer_support.db"

connection = sqlite3.connect(DB_NAME)
connection.row_factory = sqlite3.Row

leads = connection.execute(
    "SELECT * FROM leads"
).fetchall()

updated = 0

for lead in leads:
    result = calculate_lead_score(dict(lead))

    connection.execute(
        """
        UPDATE leads
        SET lead_score = ?,
            lead_priority = ?,
            ai_recommendation = ?
        WHERE id = ?
        """,
        (
            result["score"],
            result["priority"],
            result["recommendation"],
            lead["id"]
        )
    )

    updated += 1

connection.commit()
connection.close()

print(f"Successfully scored {updated} customer leads!")
