"""Mark demo leads as Test records (or undo it). Nothing is ever deleted.

Marked leads disappear from real analytics, the AI sales report, the
proposal customer list and reminders. The change is reversible.

Usage (run on your own PC, with DATABASE_URL set in .env):

    python mark_test_leads.py                  # list example.com / example.org leads
    python mark_test_leads.py --ids 11         # preview only, changes nothing
    python mark_test_leads.py --ids 11 --apply # asks for "yes", then marks as Test
    python mark_test_leads.py --ids 11 --undo --apply   # marks as Real again

This script never sends email and never deletes data.
"""
import argparse
import sys

import database

DEMO_EMAIL_PATTERNS = ("%@example.com", "%@example.org")


def _show(rows):
    if not rows:
        print("No matching leads.")
        return
    print(f"{'ID':>5}  {'Type':<5}  {'Name':<22} {'Business':<22} Email")
    for lead_id, name, business, email, is_test in rows:
        kind = "Test" if is_test == 1 else "Real"
        print(
            f"{lead_id:>5}  {kind:<5}  {str(name or '-')[:22]:<22} "
            f"{str(business or '-')[:22]:<22} {email or '-'}"
        )


def find_demo_leads(cursor):
    cursor.execute("""
        SELECT id, customer_name, business_name, email, is_test
        FROM leads
        WHERE email ILIKE %s OR email ILIKE %s
        ORDER BY id
    """, DEMO_EMAIL_PATTERNS)
    return cursor.fetchall()


def fetch_leads(cursor, ids):
    cursor.execute("""
        SELECT id, customer_name, business_name, email, is_test
        FROM leads
        WHERE id = ANY(%s)
        ORDER BY id
    """, (list(ids),))
    return cursor.fetchall()


def set_test_flag(cursor, ids, flag):
    if flag not in (0, 1):
        raise ValueError("flag must be 0 or 1")
    cursor.execute("""
        UPDATE leads
        SET is_test = %s
        WHERE id = ANY(%s)
        RETURNING id
    """, (flag, list(ids)))
    return [row[0] for row in cursor.fetchall()]


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Mark demo leads as Test records. Never deletes data."
    )
    parser.add_argument("--ids", type=int, nargs="+",
                        help="Lead IDs to change (see the list first).")
    parser.add_argument("--apply", action="store_true",
                        help="Really change the records (default: preview).")
    parser.add_argument("--undo", action="store_true",
                        help="Mark the leads as Real again.")
    return parser.parse_args(argv)


def main(argv=None, input_fn=input):
    args = parse_args(argv)

    if args.undo and not args.ids:
        print("--undo needs --ids.")
        return 2

    flag = 0 if args.undo else 1
    action = "Real" if args.undo else "Test"

    with database.get_connection() as connection:
        with connection.cursor() as cursor:
            if not args.ids:
                print("Leads with example.com / example.org emails:")
                _show(find_demo_leads(cursor))
                print("\nNext: python mark_test_leads.py --ids <ID> [<ID> ...]")
                return 0

            rows = fetch_leads(cursor, args.ids)
            found = {row[0] for row in rows}
            missing = [i for i in args.ids if i not in found]

            print(f"Leads that would be marked as {action}:")
            _show(rows)
            if missing:
                print(f"\nNot found (nothing will change for them): {missing}")

            if not rows:
                return 1

            if not args.apply:
                print("\nPREVIEW ONLY. Nothing was changed. "
                      "Add --apply to make the change.")
                return 0

            answer = input_fn(
                f"\nType yes to mark {len(rows)} lead(s) as {action}: "
            )
            if answer.strip().lower() != "yes":
                print("Cancelled. Nothing was changed.")
                return 0

            changed = set_test_flag(cursor, sorted(found), flag)
            print(f"Done. {len(changed)} lead(s) marked as {action}: "
                  f"{sorted(changed)}")
            return 0


if __name__ == "__main__":
    sys.exit(main())
