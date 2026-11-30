"""Create the dedicated ingestion queue and its dead-letter queue."""

import json

from backend.app.task_queue import get_sqs_client


def main():
    client = get_sqs_client()

    dlq_url = client.create_queue(
        QueueName="ee547-ingestion-jobs-dlq",
        Attributes={
            "MessageRetentionPeriod": "1209600",
            "SqsManagedSseEnabled": "true",
        },
    )["QueueUrl"]

    dlq_arn = client.get_queue_attributes(
        QueueUrl=dlq_url,
        AttributeNames=["QueueArn"],
    )["Attributes"]["QueueArn"]

    queue_url = client.create_queue(
        QueueName="ee547-ingestion-jobs",
    )["QueueUrl"]

    client.set_queue_attributes(
        QueueUrl=queue_url,
        Attributes={
            "VisibilityTimeout": "300",
            "ReceiveMessageWaitTimeSeconds": "20",
            "SqsManagedSseEnabled": "true",
            "RedrivePolicy": json.dumps({
                "deadLetterTargetArn": dlq_arn,
                "maxReceiveCount": "5",
            }),
        },
    )

    print("Ingestion queue:", queue_url)
    print("Dead-letter queue:", dlq_url)


if __name__ == "__main__":
    main()