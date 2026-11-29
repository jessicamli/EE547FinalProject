"""Submit a product snapshot for background recall matching."""

import argparse
import json

from backend.app.task_queue import submit_matching_job


def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--product-name", required=True)
    parser.add_argument("--brand", default="")
    parser.add_argument("--package-size", default="")
    parser.add_argument("--lot-code", default="")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--job-id", default=None)

    args = parser.parse_args()

    food_item = {
        "product_name": args.product_name,
        "brand": args.brand or None,
        "package_size": args.package_size or None,
        "lot_code": args.lot_code or None,
    }

    result = submit_matching_job(
        food_item,
        top_k=args.top_k,
        limit=args.limit,
        job_id=args.job_id,
    )

    print(json.dumps(result, indent=2))
    print(f"\nAfter completion, use this Run ID: {result['job_id']}")


if __name__ == "__main__":
    main()