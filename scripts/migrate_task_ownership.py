"""Add task ownership to an existing PostgreSQL database."""

from sqlalchemy import text

from backend.app.database import engine


def main():
    print("Host:", engine.url.host)
    print("Database:", engine.url.database)

    if engine.dialect.name != "postgresql":
        raise RuntimeError("This migration requires PostgreSQL.")

    with engine.begin() as connection:
        connection.execute(text("""
            ALTER TABLE matching_tasks
            ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id)
        """))

        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_matching_tasks_user_id
            ON matching_tasks (user_id)
        """))

        connection.execute(text("""
            ALTER TABLE matching_tasks
            ADD COLUMN IF NOT EXISTS food_item_id INTEGER
            REFERENCES food_items(id) ON DELETE SET NULL
        """))

        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_matching_tasks_food_item_id
            ON matching_tasks (food_item_id)
        """))

    print("Task ownership migration completed.")


if __name__ == "__main__":
    main()