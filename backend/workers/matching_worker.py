"""Process recall matching jobs from Amazon SQS."""

import json
import logging
import threading
import time
from contextlib import contextmanager
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.database import SessionLocal, engine
from backend.app.models import MatchingRun, RecallMatch
from backend.app.services.matching import (
    find_matches,
    save_matching_results,
)
from backend.app.task_queue import (
    check_matching_queue,
    delete_matching_message,
    extend_matching_visibility,
    get_queue_url,
    get_sqs_client,
    receive_matching_messages,
)
from backend.app.services.matching_jobs import (
    register_task,
    set_task_status,
)

logger = logging.getLogger(__name__)


class FoodSnapshot(BaseModel):
    product_name: str = Field(min_length=1, max_length=500)
    brand: str | None = Field(default=None, max_length=300)
    package_size: str | None = Field(default=None, max_length=200)
    lot_code: str | None = Field(default=None, max_length=300)


class MatchingJob(BaseModel):
    schema_version: Literal[1]
    job_type: Literal["match_recalls"]
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    food_item: FoodSnapshot
    top_k: int = Field(default=5, strict=True, ge=1, le=50)
    limit: int | None = Field(default=None, strict=True, gt=0)


def configure_dead_letter_queue():
    """Keep messages that fail repeatedly for later inspection."""
    sqs = get_sqs_client()

    response = sqs.create_queue(
        QueueName="ee547-matching-jobs-dlq",
        Attributes={
            "MessageRetentionPeriod": "1209600",
            "SqsManagedSseEnabled": "true",
        },
    )

    attributes = sqs.get_queue_attributes(
        QueueUrl=response["QueueUrl"],
        AttributeNames=["QueueArn"],
    )

    sqs.set_queue_attributes(
        QueueUrl=get_queue_url(),
        Attributes={
            "RedrivePolicy": json.dumps({
                "deadLetterTargetArn": attributes["Attributes"]["QueueArn"],
                "maxReceiveCount": "5",
            }),
        },
    )


@contextmanager
def keep_message_visible_to_worker(receipt_handle):
    """Extend the processing window while matching is running."""
    stop = threading.Event()

    def heartbeat():
        while not stop.wait(60):
            try:
                extend_matching_visibility(
                    receipt_handle,
                    seconds=300,
                )
            except Exception:
                logger.exception(
                    "Could not extend message visibility."
                )

    thread = threading.Thread(
        target=heartbeat,
        daemon=True,
    )
    thread.start()

    try:
        yield
    finally:
        stop.set()
        thread.join()


def execute_matching_message(message):
    job = MatchingJob.model_validate_json(message["Body"])

    if not job.food_item.product_name.strip():
        raise ValueError("Product name cannot be blank.")

    # A committed MatchingRun means all its candidates were also committed.
    with SessionLocal() as session:
        existing = session.get(MatchingRun, job.job_id)

        if existing is not None:
            logger.info(
                "Already completed; keeping existing results. Run ID: %s",
                job.job_id,
            )
            return job.job_id

    logger.info("Processing job: %s", job.job_id)

    document = find_matches(
        job.food_item.model_dump(),
        top_k=job.top_k,
        limit=job.limit,
    )

    run_id = save_matching_results(
        document,
        run_id=job.job_id,
    )

    logger.info(
        "Completed. Run ID: %s | Candidates computed: %s",
        run_id,
        len(document["matches"]),
    )

    return run_id


def process_message(message):
    job = MatchingJob.model_validate_json(message["Body"])

    payload = {
        "food_item": job.food_item.model_dump(),
        "top_k": job.top_k,
        "limit": job.limit,
    }

    register_task(job.job_id, payload)
    set_task_status(job.job_id, "processing")

    try:
        run_id = execute_matching_message(message)
    except Exception:
        attempts = int(
            message.get("Attributes", {}).get(
                "ApproximateReceiveCount",
                "1",
            )
        )

        set_task_status(
            job.job_id,
            "failed" if attempts >= 5 else "retrying",
            "Matching failed. Check the worker logs for details.",
        )
        raise

    set_task_status(job.job_id, "succeeded")
    return run_id


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    # Initialize before consuming any messages.
    MatchingRun.__table__.create(bind=engine, checkfirst=True)
    RecallMatch.__table__.create(bind=engine, checkfirst=True)

    logger.info("Connected to SQS: %s", check_matching_queue())

    configure_dead_letter_queue()

    logger.info("Worker ready. Waiting for matching jobs...")

    try:
        while True:
            try:
                messages = receive_matching_messages()
            except Exception:
                logger.exception(
                    "Unable to receive messages; retrying in 5 seconds."
                )
                time.sleep(5)
                continue

            for message in messages:
                try:
                    with keep_message_visible_to_worker(
                        message["ReceiptHandle"]
                    ):
                        process_message(message)

                        # Only acknowledge after the database commit succeeds.
                        delete_matching_message(
                            message["ReceiptHandle"]
                        )

                    logger.info("Message acknowledged.")

                except Exception:
                    # Leave the message for retry.
                    # Repeated failures are handled by the dead-letter queue.
                    logger.exception(
                        "Job failed; message retained for retry. Message ID: %s",
                        message.get("MessageId"),
                    )

    except KeyboardInterrupt:
        logger.info("Worker stopped.")


if __name__ == "__main__":
    main()