# Create the login and pantry tables (users, sessions, food_items).
# NOTE: For re-running, tables that already exist are skipped, and no other tables (recalls, matching, etc.) are touched.

from sqlalchemy import inspect
from backend.app.database import engine
from backend.app.models import FoodItem, User, UserSession

# Order matters: sessions and food_items point to users, so users must be created first
TABLES = [User.__table__, UserSession.__table__, FoodItem.__table__]

def main():
    # Check which tables already exist
    existing = set(inspect(engine).get_table_names())

    # Create only the missing ones
    User.metadata.create_all(engine, tables=TABLES)

    # Report what happened
    for table in TABLES:
        if table.name in existing:
            print(f"Already existed: {table.name}")
        else:
            print(f"Created: {table.name}")

if __name__ == "__main__":
    main()