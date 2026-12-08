import os
import sqlite3

import psycopg
from psycopg import sql
from dotenv import load_dotenv

PROJECT = r"D:\Currency-Note-Recognition\AI-Customer-Support-Agent"
SQLITE_PATH = os.path.join(PROJECT, "data", "customer_support.db")
ENV_PATH = os.path.join(PROJECT, ".env")

load_dotenv(dotenv_path=ENV_PATH)

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing")

TABLES = [
    "messages",
    "leads",
    "followups",
    "proposals",
    "conversation_verifications",
]

COPY_ORDER = [
    "messages",
    "leads",
    "conversation_verifications",
    "followups",
    "proposals",
]

ID_TABLES = ["messages", "leads", "followups", "proposals"]

ORDER_COLUMNS = {
    "messages": "id",
    "leads": "id",
    "followups": "id",
    "proposals": "id",
    "conversation_verifications": "session_id",
}

source = sqlite3.connect(
    "file:" + SQLITE_PATH.replace("\\", "/") + "?mode=ro",
    uri=True
)
source.row_factory = sqlite3.Row

try:
    integrity = source.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":
        raise RuntimeError(
            f"SQLite integrity check failed: {integrity}"
        )

    fk_errors = source.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if fk_errors:
        raise RuntimeError(
            f"SQLite foreign key errors: {fk_errors}"
        )

    source_counts = {
        table: source.execute(
            f'SELECT COUNT(*) FROM "{table}"'
        ).fetchone()[0]
        for table in TABLES
    }

    print("SOURCE COUNTS:")
    for table, count in source_counts.items():
        print(f"{table}: {count}")

    with psycopg.connect(DATABASE_URL) as target:
        with target.cursor() as cur:

            # Safety: refuse to migrate into non-empty tables.
            for table in TABLES:
                cur.execute(
                    sql.SQL("SELECT COUNT(*) FROM {}").format(
                        sql.Identifier(table)
                    )
                )

                if cur.fetchone()[0] != 0:
                    raise RuntimeError(
                        f"Neon table {table} is not empty. "
                        "Migration stopped."
                    )

            # Copy records in dependency-safe order.
            for table in COPY_ORDER:
                rows = source.execute(
                    f'SELECT * FROM "{table}"'
                ).fetchall()

                if not rows:
                    continue

                columns = list(rows[0].keys())

                statement = sql.SQL(
                    "INSERT INTO {} ({}) VALUES ({})"
                ).format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(
                        sql.Identifier(col) for col in columns
                    ),
                    sql.SQL(", ").join(
                        sql.Placeholder() for _ in columns
                    ),
                )

                cur.executemany(
                    statement,
                    [tuple(row) for row in rows]
                )

            # Preserve SQLite AUTOINCREMENT sequence values.
            for table in ID_TABLES:
                max_id = source.execute(
                    f'SELECT MAX(id) FROM "{table}"'
                ).fetchone()[0]

                sequence_row = source.execute(
                    "SELECT seq FROM sqlite_sequence WHERE name = ?",
                    (table,)
                ).fetchone()

                sqlite_sequence = (
                    sequence_row[0] if sequence_row else 0
                )

                sequence_value = max(
                    max_id or 0,
                    sqlite_sequence or 0
                )

                cur.execute(
                    """
                    SELECT setval(
                        pg_get_serial_sequence(%s, 'id'),
                        %s,
                        %s
                    )
                    """,
                    (
                        f"public.{table}",
                        max(sequence_value, 1),
                        sequence_value > 0,
                    )
                )

            # Verify counts and exact record values.
            print("\nEXACT DATA VERIFICATION:")

            for table in TABLES:
                column_info = source.execute(
                    f'PRAGMA table_info("{table}")'
                ).fetchall()

                columns = [info[1] for info in column_info]
                order_column = ORDER_COLUMNS[table]

                source_rows = source.execute(
                    f'SELECT * FROM "{table}" '
                    f'ORDER BY "{order_column}"'
                ).fetchall()

                select_columns = sql.SQL(", ").join(
                    sql.Identifier(col) for col in columns
                )

                cur.execute(
                    sql.SQL("SELECT {} FROM {} ORDER BY {}").format(
                        select_columns,
                        sql.Identifier(table),
                        sql.Identifier(order_column),
                    )
                )

                target_rows = cur.fetchall()

                if len(source_rows) != len(target_rows):
                    raise RuntimeError(
                        f"{table}: record count mismatch during "
                        "exact verification."
                    )

                for index, (source_row, target_row) in enumerate(
                    zip(source_rows, target_rows), start=1
                ):
                    source_values = tuple(source_row)

                    if source_values != tuple(target_row):
                        different_columns = [
                            columns[i]
                            for i, (a, b) in enumerate(
                                zip(source_values, target_row)
                            )
                            if a != b
                        ]

                        raise RuntimeError(
                            f"{table}: data mismatch at record "
                            f"{index}. Columns: {different_columns}"
                        )

                print(
                    f"{table}: EXACT MATCH "
                    f"({len(source_rows)} records)"
                )

            # Verify followup references.
            cur.execute("""
                SELECT COUNT(*)
                FROM followups f
                LEFT JOIN leads l ON l.id = f.lead_id
                WHERE l.id IS NULL
            """)

            orphan_followups = cur.fetchone()[0]

            if orphan_followups:
                raise RuntimeError(
                    f"Found {orphan_followups} orphan followups."
                )

            print("Followup foreign keys: VERIFIED")

    print(
        "\nMIGRATION SUCCESS: all records copied, "
        "exactly verified, and transaction committed."
    )

finally:
    source.close()
