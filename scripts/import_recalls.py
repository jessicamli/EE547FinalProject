"""Import normalized recall JSON into PostgreSQL."""

import argparse
import json
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.database import engine
from backend.app.models import Recall


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "processed" / "recalls.json"

DATE_FIELDS = {
    "report_date",
    "recall_initiation_date",
    "center_classification_date",
    "termination_date",
}


def load_rows(input_path):
    with Path(input_path).open("r", encoding="utf-8") as file:
        document = json.load(file)

    records = document.get("recalls")

    if not isinstance(records, list):
        raise ValueError(
            "Expected normalized JSON with a 'recalls' list. "
            "Run ingestion.py first."
        )

    columns = [
        column.name
        for column in Recall.__table__.columns
        if column.name not in {"id", "created_at", "updated_at"}
    ]

    rows_by_number = {}

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Every recall must be an object.")

        number = record.get("recall_number")

        if not isinstance(number, str) or not number.strip():
            raise ValueError("A recall is missing recall_number.")

        if record.get("source") != "openFDA":
            raise ValueError(f"Unexpected source for {number}.")

        if not isinstance(record.get("raw_data"), dict):
            raise ValueError(f"Missing original source data for {number}.")

        row = {name: record.get(name) for name in columns}
        row["recall_number"] = number.strip()

        for field in DATE_FIELDS:
            value = row[field]
            row[field] = date.fromisoformat(value) if value else None

        rows_by_number[row["recall_number"]] = row

    return list(rows_by_number.values())


def import_recalls(input_path):
    # Validate the input before changing the database.
    rows = load_rows(input_path)
    table = Recall.__table__

    # Initial development setup: create only the recalls table if absent.
    # Future schema changes should use database migrations.
    table.create(bind=engine, checkfirst=True)

    statement = insert(table)

    update_values = {
        column.name: statement.excluded[column.name]
        for column in table.columns
        if column.name not in {
            "id",
            "recall_number",
            "created_at",
            "updated_at",
        }
    }
    update_values["updated_at"] = func.now()

    statement = statement.on_conflict_do_update(
        index_elements=[table.c.recall_number],
        set_=update_values,
    )

    # Commit all batches together; roll back the import on failure.
    with engine.begin() as connection:
        for start in range(0, len(rows), 500):
            connection.execute(statement, rows[start:start + 500])

        total = connection.execute(
            select(func.count()).select_from(table)
        ).scalar_one()

    print(f"Records inserted or updated: {len(rows)}")
    print(f"Total records in recalls table: {total}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    args = parser.parse_args()

    import_recalls(args.input)


if __name__ == "__main__":
    main()