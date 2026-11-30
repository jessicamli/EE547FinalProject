"""Consume recall-refresh jobs from a dedicated SQS queue."""

import argparse
import json
import logging
import os
import threading
import time

from backend.app.database import engine
from backend.app.services.recall_refresh import refresh_recalls
from backend.app.task_queue import get_sqs_client


logger = logging.getLogger(__name__)


def keep_visible(client, queue_url, receipt_handle, stopped):
    while not stopped.wait(60):
        try:
            client.change_message_visibility(
                QueueUrl=queue_url,
                ReceiptHandle=receipt_handle,
                VisibilityTimeout=300,
            )
        except Exception:
            logger.warning("Could not extend ingestion message visibility.")


def process_message(client, queue_url, message):
    body = json.loads(message["Body"])

    if (
        not isinstance(body, dict)
        or type(body.get("schema_version")) is not int
        or body["schema_version"] != 1
        or body.get("job_type") != "refresh_recalls"
    ):
        raise ValueError("Unsupported ingestion message.")

    stopped = threading.Event()
    heartbeat = threading.Thread(
        target=keep_visible,
        args=(
            client,
            queue_url,
            message["ReceiptHandle"],
            stopped,
        ),
        daemon=True,
    )
    heartbeat.start()

    try:
        logger.info("Processing ingestion message: %s", message["MessageId"])
        result = refresh_recalls()
        logger.info("Recall refresh completed: %s", result)

        # Acknowledge only after the database import commits.
        client.delete_message(
            QueueUrl=queue_url,
            ReceiptHandle=message["ReceiptHandle"],
        )
        logger.info("Ingestion message acknowledged.")
    finally:
        stopped.set()
        heartbeat.join(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    queue_url = os.environ["INGESTION_QUEUE_URL"]

    if queue_url == os.getenv("MATCHING_QUEUE_URL"):
        raise RuntimeError("Ingestion and matching must use different queues.")

    client = get_sqs_client()
    attributes = client.get_queue_attributes(
        QueueUrl=queue_url,
        AttributeNames=["QueueArn", "RedrivePolicy"],
    )["Attributes"]

    if not attributes.get("RedrivePolicy"):
        raise RuntimeError("Configure an ingestion dead-letter queue first.")

    logger.info("Database host: %s", engine.url.host)
    logger.info("Database name: %s", engine.url.database)
    logger.info("Connected to ingestion SQS: %s", attributes["QueueArn"])
    logger.info("Ingestion worker ready.")

    try:
        while True:
            try:
                response = client.receive_message(
                    QueueUrl=queue_url,
                    MaxNumberOfMessages=1,
                    WaitTimeSeconds=20,
                    VisibilityTimeout=300,
                    MessageSystemAttributeNames=["ApproximateReceiveCount"],
                )

                messages = response.get("Messages", [])

                if not messages:
                    if args.once:
                        logger.info("No ingestion messages available.")
                        return 0
                    continue

                process_message(client, queue_url, messages[0])

                if args.once:
                    return 0

            except Exception as exc:
                logger.error(
                    "Ingestion failed (%s). Message was not acknowledged.",
                    type(exc).__name__,
                )
                logger.error("%s", str(exc))

                if args.once:
                    return 1

                time.sleep(5)

    except KeyboardInterrupt:
        logger.info("Ingestion worker stopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())