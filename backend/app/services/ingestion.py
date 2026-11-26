"""Read openFDA food recalls from a local JSON file or the API."""

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_URL = "https://api.fda.gov/food/enforcement.json"

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "samples" / "recalls.json"


class IngestionError(RuntimeError):
    """Raised when recall data cannot be fetched or processed."""


def clean_text(value):
    """Normalize whitespace while preserving punctuation and case."""
    if value is None:
        return None

    return " ".join(str(value).split()) or None


def normalize_date(value):
    """Convert YYYYMMDD to YYYY-MM-DD."""
    value = clean_text(value)

    if not value:
        return None

    try:
        return datetime.strptime(value, "%Y%m%d").date().isoformat()
    except ValueError:
        return None


def validate_payload(payload):
    """Check the shared structure of API and downloaded JSON data."""
    if not isinstance(payload, dict):
        raise IngestionError("The JSON root must be an object.")

    records = payload.get("results")

    if not isinstance(records, list):
        raise IngestionError("The JSON must contain a 'results' list.")

    if not all(isinstance(record, dict) for record in records):
        raise IngestionError("Every record in 'results' must be an object.")

    return payload


def load_local_recalls(input_path):
    """Load an extracted openFDA JSON file without changing it."""
    path = Path(input_path)

    if not path.is_file():
        raise IngestionError(f"Input file not found: {path}")

    try:
        with path.open("r", encoding="utf-8-sig") as file:
            payload = json.load(file)
    except (ValueError, UnicodeError) as exc:
        raise IngestionError(
            "Cannot read the file as JSON. Use the extracted JSON file, "
            "not the ZIP archive."
        ) from exc

    return validate_payload(payload)


def fetch_recalls(limit=10, search=None):
    """Fetch one API batch, ordered by report date."""
    if not 1 <= limit <= 1000:
        raise IngestionError("API limit must be between 1 and 1000.")

    params = {
        "limit": limit,
        "sort": "report_date:desc",
    }

    if search:
        params["search"] = search

    api_key = os.getenv("OPENFDA_API_KEY")
    if api_key:
        params["api_key"] = api_key

    request = Request(
        API_URL + "?" + urlencode(params),
        headers={
            "Accept": "application/json",
            "User-Agent": "EE547FoodRecall/0.1",
        },
    )

    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.load(response)

            return validate_payload(payload)

        except HTTPError as exc:
            if exc.code == 404:
                try:
                    error_payload = json.loads(exc.read())
                except (ValueError, UnicodeError):
                    error_payload = {}

                if isinstance(error_payload, dict):
                    error = error_payload.get("error")
                    if (
                        isinstance(error, dict)
                        and error.get("code") == "NOT_FOUND"
                    ):
                        return {"meta": {}, "results": []}

            retryable = exc.code == 429 or 500 <= exc.code < 600

            if retryable and attempt < 2:
                time.sleep(2 ** attempt)
                continue

            # Do not print the URL, which may contain an API key.
            raise IngestionError(
                f"openFDA returned HTTP {exc.code}."
            ) from None

        except (URLError, TimeoutError, ConnectionError):
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue

            raise IngestionError(
                "Could not reach openFDA after three attempts."
            ) from None

        except (ValueError, UnicodeError):
            raise IngestionError(
                "openFDA returned invalid JSON."
            ) from None


def normalize_recall(record):
    """Standardize a recall while retaining its original source record."""
    recall_number = clean_text(record.get("recall_number"))

    if not recall_number:
        raise IngestionError("Record has no recall_number.")

    normalized = {
        "source": "openFDA",
        "recall_number": recall_number,
    }

    text_fields = (
        "event_id",
        "product_type",
        "product_description",
        "recalling_firm",
        "reason_for_recall",
        "classification",
        "status",
        "distribution_pattern",
        "product_quantity",
        "code_info",
        "more_code_info",
        "city",
        "state",
        "country",
    )

    for field in text_fields:
        normalized[field] = clean_text(record.get(field))

    date_fields = (
        "report_date",
        "recall_initiation_date",
        "center_classification_date",
        "termination_date",
    )

    for field in date_fields:
        normalized[field] = normalize_date(record.get(field))

    # Preserve original dates, code information, and other source fields.
    normalized["raw_data"] = record

    return normalized


def save_json(document, output_path):
    """Replace the output atomically to avoid partially written files."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            delete=False,
        ) as file:
            temporary_path = Path(file.name)
            json.dump(document, file, ensure_ascii=False, indent=2)
            file.write("\n")

        os.replace(temporary_path, output_path)

    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def ingest_to_json(
    output=DEFAULT_OUTPUT,
    limit=None,
    search=None,
    input_path=None,
):
    """Normalize local or API records and save a JSON snapshot.

    Local mode processes all records unless --limit is specified.
    API mode defaults to 10 records and supports at most 1000 per call.
    This does not write to PostgreSQL or merge previous output.
    """
    if limit is not None and limit < 1:
        raise IngestionError("limit must be greater than zero.")

    output_path = Path(output)

    if input_path is not None:
        if search:
            raise IngestionError(
                "--search is supported only in API mode."
            )

        input_path = Path(input_path)

        if input_path.resolve() == output_path.resolve():
            raise IngestionError(
                "Input and output must be different files."
            )

        payload = load_local_recalls(input_path)
        source_type = "local_file"
        source_file = input_path.name

    else:
        payload = fetch_recalls(
            limit=limit if limit is not None else 10,
            search=search,
        )
        source_type = "api"
        source_file = None

    source_records = payload["results"]
    selected_records = (
        source_records[:limit]
        if limit is not None
        else source_records
    )

    recalls_by_number = {}
    skipped_records = []
    duplicate_count = 0

    for record in selected_records:
        recall_number = clean_text(record.get("recall_number"))

        if not recall_number:
            skipped_records.append({
                "reason": "Missing recall_number",
                "raw_data": record,
            })
            continue

        normalized = normalize_recall(record)

        if recall_number in recalls_by_number:
            duplicate_count += 1

        # Keep the last occurrence within this input batch.
        recalls_by_number[recall_number] = normalized

    if selected_records and not recalls_by_number:
        raise IngestionError(
            "No records have a recall_number. "
            "The existing output was not replaced."
        )

    document = {
        "source": "openFDA",
        "source_url": API_URL,
        "source_type": source_type,
        "source_file": source_file,
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "source_meta": payload.get("meta", {}),
        "source_record_count": len(source_records),
        "processed_record_count": len(selected_records),
        "record_count": len(recalls_by_number),
        "duplicate_count": duplicate_count,
        "skipped_count": len(skipped_records),
        "recalls": list(recalls_by_number.values()),
        "skipped_records": skipped_records,
    }

    save_json(document, output_path)
    return document


def main():
    parser = argparse.ArgumentParser(
        description="Import openFDA recalls from a JSON file or the API."
    )

    parser.add_argument(
        "--input",
        type=Path,
        help="Path to an extracted openFDA JSON file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Destination for normalized JSON.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Local: first N records. API: batch size, default 10.",
    )
    parser.add_argument(
        "--search",
        help="Optional openFDA search expression; API mode only.",
    )

    args = parser.parse_args()

    try:
        result = ingest_to_json(
            output=args.output,
            limit=args.limit,
            search=args.search,
            input_path=args.input,
        )
    except (IngestionError, OSError) as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 1

    print(f"Source: {result['source_type']}")
    print(f"Processed: {result['processed_record_count']}")
    print(f"Saved: {result['record_count']}")
    print(f"Duplicates: {result['duplicate_count']}")
    print(f"Skipped: {result['skipped_count']}")
    print(f"Output: {args.output.resolve()}")

    return 0


if __name__ == "__main__":
    sys.exit(main())