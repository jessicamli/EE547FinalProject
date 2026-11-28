"""Send and receive recall matching jobs through Amazon SQS."""

import json
import os
from datetime import datetime, timezone
from functools import lru_cache
from uuid import uuid4

import boto3
from botocore.config import Config


@lru_cache(maxsize=1)
def get_sqs_client():
    region = os.getenv("AWS_DEFAULT_REGION") or os.getenv("AWS_REGION")

    if not region:
        raise RuntimeError("Please set AWS_DEFAULT_REGION.")

    return boto3.client(
        "sqs",
        region_name=region,
        config=Config(
            connect_timeout=10,
            read_timeout=30,
            retries={
                "mode": "standard",
                "max_attempts": 3,
            },
        ),
    )


def get_queue_url():
    queue_url = os.getenv("MATCHING_QUEUE_URL")

    if not queue_url:
        raise RuntimeError("Please set MATCHING_QUEUE_URL.")

    return queue_url


def submit_matching_job(food_item, *, top_k=5, limit=None, job_id=None):
    """Submit a product snapshot and return its job identifier."""
    product_name = str(food_item.get("product_name") or "").strip()

    if not product_name:
        raise ValueError("Product name is required.")

    if not isinstance(top_k, int) or isinstance(top_k, bool):
        raise ValueError("top_k must be an integer.")

    if not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50.")

    if limit is not None:
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or limit <= 0
        ):
            raise ValueError("limit must be a positive integer.")

    # Use the same field names as matching.py.
    snapshot = {"product_name": product_name}

    for field in ("brand", "package_size", "lot_code"):
        value = food_item.get(field)
        snapshot[field] = str(value).strip() if value is not None else None
        snapshot[field] = snapshot[field] or None

    job_id = job_id or uuid4().hex

    payload = {
        "schema_version": 1,
        "job_type": "match_recalls",
        "job_id": job_id,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "food_item": snapshot,
        "top_k": top_k,
        "limit": limit,
    }

    response = get_sqs_client().send_message(
        QueueUrl=get_queue_url(),
        MessageBody=json.dumps(payload, ensure_ascii=False),
    )

    return {
        "job_id": job_id,
        "message_id": response["MessageId"],
        "status": "submitted",
    }


def receive_matching_messages():
    """Wait up to 20 seconds and receive one job at a time."""
    response = get_sqs_client().receive_message(
        QueueUrl=get_queue_url(),
        MaxNumberOfMessages=1,
        WaitTimeSeconds=20,
        VisibilityTimeout=300,
        MessageSystemAttributeNames=["ApproximateReceiveCount"],
    )

    return response.get("Messages", [])


def delete_matching_message(receipt_handle):
    """Delete a message only after its result has been committed."""
    get_sqs_client().delete_message(
        QueueUrl=get_queue_url(),
        ReceiptHandle=receipt_handle,
    )


def extend_matching_visibility(receipt_handle, seconds=300):
    """Give a running job more time before it can be delivered again."""
    get_sqs_client().change_message_visibility(
        QueueUrl=get_queue_url(),
        ReceiptHandle=receipt_handle,
        VisibilityTimeout=seconds,
    )


def check_matching_queue():
    """Check queue access without submitting or consuming jobs."""
    response = get_sqs_client().get_queue_attributes(
        QueueUrl=get_queue_url(),
        AttributeNames=["QueueArn"],
    )

    return response["Attributes"]["QueueArn"]


if __name__ == "__main__":
    print(f"Connected to SQS: {check_matching_queue()}")