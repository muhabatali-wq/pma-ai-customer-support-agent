import sqlite3

connection = sqlite3.connect("data/customer_support.db")
cursor = connection.cursor()

cursor.execute(
    "DELETE FROM leads WHERE session_id = ?",
    ("AUTO_SCORE_TEST_001",)
)

print("Deleted test leads:", cursor.rowcount)

connection.commit()
connection.close()
