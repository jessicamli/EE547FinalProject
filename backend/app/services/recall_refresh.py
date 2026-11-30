"""Fetch all openFDA food recalls and import them into PostgreSQL."""

import json
import logging
import os
import re
import tempfile
import time
import hashlib

from .matching_jobs import queue_pantry_rematches
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from .ingestion import (
    API_URL,
    IngestionError,
    ingest_to_json,
    save_json,
    validate_payload,
)
from scripts.import_recalls import import_recalls


logger = logging.getLogger(__name__)


def fetch_page(url):
    for attempt in range(3):
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "EE547FoodRecall/0.1",
            },
        )

        try:
            with urlopen(request, timeout=30) as response:
                payload = validate_payload(json.load(response))
                link = response.headers.get("Link", "")

            return payload, link

        except HTTPError as exc:
            if (exc.code == 429 or exc.code >= 500) and attempt < 2:
                time.sleep(2 ** attempt)
                continue

            raise IngestionError(
                f"openFDA returned HTTP {exc.code}."
            ) from None

        except (URLError, TimeoutError, ConnectionError):
            if attempt < 2:
                time.sleep(2 ** attempt)
                continue

            raise IngestionError("Cannot reach openFDA.") from None

        except (ValueError, UnicodeError):
            raise IngestionError("openFDA returned invalid JSON.") from None


def fetch_all_recalls():
    params = {"limit": 1000, "sort": "report_date:asc"}

    api_key = os.getenv("OPENFDA_API_KEY")
    if api_key:
        params["api_key"] = api_key

    url = API_URL + "?" + urlencode(params)
    seen_urls = set()
    records = []
    first_meta = None
    expected_total = None

    while url:
        parsed = urlsplit(url)

        if (
            parsed.scheme != "https"
            or parsed.netloc != "api.fda.gov"
            or parsed.path != "/food/enforcement.json"
        ):
            raise IngestionError("Unexpected openFDA pagination URL.")

        if url in seen_urls:
            raise IngestionError("Repeated openFDA pagination URL.")

        seen_urls.add(url)
        payload, link = fetch_page(url)

        total = payload.get("meta", {}).get("results", {}).get("total")

        if type(total) is not int or total < 0:
            raise IngestionError("Missing or invalid openFDA record count.")

        if first_meta is None:
            first_meta = payload["meta"]
            expected_total = total
        elif total != expected_total:
            raise IngestionError(
                "openFDA data changed during download. Retry the import."
            )

        batch = payload["results"]
        records.extend(batch)

        logger.info(
            "Downloaded %s / %s recall records",
            len(records),
            expected_total,
        )

        next_link = re.search(
            r'<([^>]+)>\s*;\s*rel\s*=\s*"?next"?',
            link,
            flags=re.IGNORECASE,
        )

        url = next_link.group(1) if next_link else None

        if url:
            if not batch:
                raise IngestionError("Empty page before download completed.")

            # Keep requests spaced out when no API key is configured.
            time.sleep(2)

    if len(records) != expected_total:
        raise IngestionError(
            f"Incomplete download: {len(records)} / {expected_total}."
        )

    if not records:
        raise IngestionError("No recall records downloaded.")

    return {"meta": first_meta, "results": records}


def refresh_recalls():
    payload = fetch_all_recalls()

    with tempfile.TemporaryDirectory(prefix="ee547-recalls-") as directory:
        raw_path = Path(directory) / "raw.json"
        normalized_path = Path(directory) / "normalized.json"

        save_json(payload, raw_path)

        document = ingest_to_json(
            input_path=raw_path,
            output=normalized_path,
        )

        if document["skipped_count"]:
            logger.warning(
                "Skipped %s records without recall_number.",
                document["skipped_count"],
            )
        import_recalls(normalized_path)
        # Hash actual recall content, excluding processing timestamps.
        digest = hashlib.sha256()

        for record in sorted(
            document["recalls"],
            key=lambda row: row["recall_number"],
        ):
            digest.update(
                json.dumps(
                    record,
                    sort_keys=True,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
            )
            digest.update(b"\n")

        rematching = queue_pantry_rematches(digest.hexdigest())

        logger.info("Pantry rematching: %s", rematching)

    return {
        "downloaded": len(payload["results"]),
        "normalized": document["record_count"],
        "duplicates": document["duplicate_count"],
        "rematching": rematching,
    }