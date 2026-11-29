"""Rank recall candidates using embeddings and structured evidence.

Supports lot-code checks and atomic PostgreSQL result persistence.
"""

import argparse
import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
import math
import re
from uuid import uuid4

from sentence_transformers import SentenceTransformer
from sqlalchemy import func, select

from ..database import SessionLocal
from ..models import Recall
from .lot_checks import check_lot_code


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "data" / "samples" / "matching_results.json"
)


def clean_text(value):
    if value is None:
        return ""

    return " ".join(str(value).split())


@lru_cache(maxsize=1)
def get_model():
    """Load the model once per Python process."""
    return SentenceTransformer(
        MODEL_NAME,
        device="cpu",
    )


def load_recalls(limit=None):
    """Read ongoing recalls that have product descriptions.

    A limit selects the newest report dates, not the most relevant products.
    """
    statement = (
        select(
            Recall.id,
            Recall.recall_number,
            Recall.product_description,
            Recall.recalling_firm,
            Recall.reason_for_recall,
            Recall.classification,
            Recall.status,
            Recall.code_info,
        )
        .where(
            func.lower(func.trim(Recall.status)) == "ongoing",
            Recall.product_description.is_not(None),
            func.length(func.trim(Recall.product_description)) > 0,
        )
        .order_by(
            Recall.report_date.desc().nulls_last(),
            Recall.id.asc(),
        )
    )

    if limit is not None:
        statement = statement.limit(limit)

    with SessionLocal() as session:
        records = session.execute(statement).mappings().all()
        return [dict(record) for record in records]


def build_food_text(food_item):
    """Build descriptive text without treating a barcode as semantic text."""
    product_name = clean_text(food_item.get("product_name"))

    if not product_name:
        raise ValueError("product_name is required.")

    parts = [
        clean_text(food_item.get("brand")),
        product_name,
        clean_text(food_item.get("package_size")),
    ]

    return " ".join(part for part in parts if part)

def check_brand(brand, description):
    """Check whether a brand is mentioned in the product description."""
    brand = clean_text(brand)

    if not brand:
        return {
            "status": "missing_user_brand",
            "explanation": "The user has not provided a brand.",
        }

    def normalize_words(value):
        return " ".join(
            re.findall(r"\w+", clean_text(value).casefold())
        )

    normalized_brand = normalize_words(brand)
    normalized_description = normalize_words(description)

    if not normalized_brand:
        return {
            "status": "unknown",
            "explanation": "The brand could not be interpreted.",
        }

    mentioned = (
        f" {normalized_brand} "
        in f" {normalized_description} "
    )

    return {
        "status": "mentioned" if mentioned else "unknown",
        "explanation": (
            "The brand text appears in the recall product description."
            if mentioned
            else "The brand could not be confirmed from the description."
        ),
    }


SIZE_PATTERN = re.compile(
    r"(?<![\w.])"
    r"(\d+(?:\.\d+)?)\s*"
    r"(fl\.?\s*oz\.?|fluid\s+ounces?|"
    r"kilograms?|kg|grams?|g|"
    r"millilit(?:er|re)s?|ml|lit(?:er|re)s?|l|"
    r"ounces?|oz|pounds?|lbs?|lb)"
    r"(?!\w)",
    flags=re.IGNORECASE,
)


def standardize_size(amount, unit):
    """Convert supported weights to grams and volumes to milliliters."""
    unit = re.sub(r"[\s.]", "", unit.casefold())
    amount = float(amount)

    if not math.isfinite(amount) or amount <= 0:
        return None

    if unit in {"g", "gram", "grams"}:
        return "mass", amount

    if unit in {"kg", "kilogram", "kilograms"}:
        return "mass", amount * 1000

    if unit in {"oz", "ounce", "ounces"}:
        return "mass", amount * 28.349523125

    if unit in {"lb", "lbs", "pound", "pounds"}:
        return "mass", amount * 453.59237

    if unit in {
        "ml", "milliliter", "milliliters",
        "millilitre", "millilitres",
    }:
        return "volume", amount

    if unit in {"l", "liter", "liters", "litre", "litres"}:
        return "volume", amount * 1000

    # Fluid ounces need a regional convention, so leave them unresolved.
    return None


def check_package_size(package_size, description):
    """Look for supporting size evidence; do not infer a size conflict."""
    package_size = clean_text(package_size)

    if not package_size:
        return {
            "status": "missing_user_size",
            "explanation": "The user has not provided a package size.",
        }

    user_match = SIZE_PATTERN.fullmatch(package_size)

    if not user_match:
        return {
            "status": "unknown",
            "explanation": (
                "The package size is not a supported single weight or volume."
            ),
        }

    user_size = standardize_size(*user_match.groups())

    if user_size is None:
        return {
            "status": "unknown",
            "explanation": "The package unit or amount requires review.",
        }

    for match in SIZE_PATTERN.finditer(clean_text(description)):
        recall_size = standardize_size(*match.groups())

        if recall_size is None:
            continue

        same_dimension = user_size[0] == recall_size[0]
        similar_amount = math.isclose(
            user_size[1],
            recall_size[1],
            rel_tol=0.01,
            abs_tol=0.01,
        )

        if same_dimension and similar_amount:
            return {
                "status": "mentioned",
                "matched_text": match.group(0),
                "explanation": (
                    "An approximately equivalent size appears in the "
                    "recall description. Package configuration still "
                    "requires review."
                ),
            }

    return {
        "status": "unknown",
        "explanation": (
            "The package size could not be confirmed from the description."
        ),
    }


def check_product_name(product_name, description):
    """Report lexical support without confirming product identity."""
    def words(value):
        return re.findall(
            r"\w+",
            str(value or "").casefold(),
        )

    name_words = words(product_name)
    description_words = words(description)

    if not name_words:
        return {
            "status": "missing_user_name",
            "explanation": "The user has not provided a product name.",
        }

    expected = set(name_words)
    present = set(description_words)

    matched = sorted(expected & present)
    missing = sorted(expected - present)

    phrase_found = (
        f" {' '.join(name_words)} "
        in f" {' '.join(description_words)} "
    )

    status = (
        "mentioned"
        if phrase_found
        else "partial" if matched else "unknown"
    )

    explanation = (
        "The normalized product-name phrase appears in the recall "
        "description; this does not confirm product identity."
        if phrase_found
        else "The complete product-name phrase was not found. "
        "Review missing words, flavor, and product type."
    )

    if missing:
        explanation += f" Missing name words: {', '.join(missing)}."

    return {
        "status": status,
        "token_coverage": round(len(matched) / len(expected), 4),
        "matched_tokens": matched,
        "missing_tokens": missing,
        "explanation": explanation,
    }

def build_evidence(food_item, record):
    return {
        "brand": check_brand(
            food_item.get("brand"),
            record["product_description"],
        ),
        "package_size": check_package_size(
            food_item.get("package_size"),
            record["product_description"],
        ),
        "lot": check_lot_code(
            food_item.get("lot_code"),
            record["code_info"],
        ),
        "product_name": check_product_name(
            food_item.get("product_name"),
            record["product_description"],
        ),
    }


def calculate_ranking_score(similarity, evidence):
    """Apply provisional ranking adjustments, not probability estimates."""
    adjustments = {
        "brand": (
            0.08 if evidence["brand"]["status"] == "mentioned" else 0.0
        ),
        "package_size": (
            0.05
            if evidence["package_size"]["status"] == "mentioned"
            else 0.0
        ),
        "lot": {
            "match": 0.20,
            "conflict": -0.20,
        }.get(evidence["lot"]["status"], 0.0),
    }

    score = similarity + sum(adjustments.values())
    return score, adjustments

def find_matches(food_item, top_k=5, limit=None, min_similarity=None):
    """Return ranked candidates, not confirmed affected products."""
    if top_k < 1:
        raise ValueError("top_k must be greater than zero.")

    if limit is not None and limit < 1:
        raise ValueError("limit must be greater than zero.")

    if min_similarity is not None:
        if (
            not math.isfinite(min_similarity)
            or not -1.0 <= min_similarity <= 1.0
        ):
            raise ValueError(
                "min_similarity must be a finite number between -1 and 1."
            )

    food_text = build_food_text(food_item)
    recalls = load_recalls(limit=limit)

    document = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL_NAME,
        "food_item": food_item,
        "search_scope": {
            "status": "Ongoing",
            "limit": limit,
            "compared_count": len(recalls),
            "min_similarity": min_similarity,
            "eligible_count": 0,
        },
        "matching_method": "text_similarity_with_structured_evidence",
        "matches": [],
    }

    if not recalls:
        return document

    model = get_model()

    recall_texts = [
        clean_text(record["product_description"])
        for record in recalls
    ]

    print(f"Encoding {len(recall_texts)} recall descriptions...")

    recall_embeddings = model.encode(
        recall_texts,
        batch_size=32,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    )

    food_embedding = model.encode(
        [food_text],
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )[0]

    # Dot products of unit-length vectors equal cosine similarities.
    scores = recall_embeddings @ food_embedding

    # Use recall_number to make tied scores deterministic.
    candidates = []
    for index, record in enumerate(recalls):
        similarity = float(scores[index])

        if (
            min_similarity is not None
            and similarity < min_similarity
        ):
            continue

        evidence = build_evidence(food_item, record)
        ranking_score, adjustments = calculate_ranking_score(
            similarity,
            evidence,
        )

        candidates.append({
            "recall_id": record["id"],
            "recall_number": record["recall_number"],
            "similarity_score": similarity,
            "ranking_score": ranking_score,
            "score_adjustments": adjustments,
            "product_description": record["product_description"],
            "recalling_firm": record["recalling_firm"],
            "reason_for_recall": record["reason_for_recall"],
            "classification": record["classification"],
            "status": record["status"],
            "code_info": record["code_info"],
            "evidence": evidence,
            "lot_check": evidence["lot"],
            "review_status": "needs_review",
        })

    document["search_scope"]["eligible_count"] = len(candidates)
    candidates.sort(
        key=lambda candidate: (
            -candidate["ranking_score"],
            -candidate["similarity_score"],
            candidate["recall_number"],
        )
    )

    document["matching_method"] = (
        "text_similarity_with_structured_evidence"
    )

    for rank, candidate in enumerate(candidates[:top_k], start=1):
        candidate["rank"] = rank
        candidate["similarity_score"] = round(
            candidate["similarity_score"], 6
        )
        candidate["ranking_score"] = round(
            candidate["ranking_score"], 6
        )
        document["matches"].append(candidate)

    return document

def save_matching_results(document, run_id=None):
    """Save results atomically; reuse an existing run without overwriting it."""
    from sqlalchemy.dialects.postgresql import insert

    from ..database import engine
    from ..models import MatchingRun, RecallMatch

    MatchingRun.__table__.create(bind=engine, checkfirst=True)
    RecallMatch.__table__.create(bind=engine, checkfirst=True)

    run_id = run_id or uuid4().hex

    with SessionLocal.begin() as session:
        statement = (
            insert(MatchingRun)
            .values(
                id=run_id,
                food_snapshot=document["food_item"],
                model_name=document["model"],
                matching_method=document["matching_method"],
                search_scope=document["search_scope"],
            )
            .on_conflict_do_nothing(
                index_elements=["id"],
            )
            .returning(MatchingRun.id)
        )

        inserted_id = session.execute(statement).scalar_one_or_none()

        if inserted_id is None:
            # A previous attempt already saved this run and its candidates.
            # Preserve all existing results and manual reviews.
            return run_id

        for match in document["matches"]:
            session.add(
                RecallMatch(
                    run_id=run_id,
                    recall_id=match["recall_id"],
                    rank=match["rank"],
                    similarity_score=match["similarity_score"],
                    ranking_score=match["ranking_score"],
                    result_snapshot=match,
                )
            )

    return run_id

def main():
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument("--product-name", required=True)
    parser.add_argument("--brand", default="")
    parser.add_argument("--package-size", default="")
    parser.add_argument("--lot-code", default="")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--min-similarity",
        type=float,
        default=None,
        help="Optional cosine-similarity cutoff between -1 and 1.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Compare only the latest N ongoing recall records.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
    )
    parser.add_argument(
        "--save-db",
        action="store_true",
        help="Save this matching execution and its results to PostgreSQL.",
    )

    args = parser.parse_args()

    food_item = {
        "product_name": args.product_name,
        "brand": args.brand or None,
        "package_size": args.package_size or None,
        "lot_code": args.lot_code or None,
    }

    if args.top_k < 1:
        parser.error("--top-k must be greater than zero.")

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be greater than zero.")

    document = find_matches(
        food_item,
        top_k=args.top_k,
        limit=args.limit,
        min_similarity=args.min_similarity,
    )

    if args.save_db:
        run_id = save_matching_results(document)
        document["run_id"] = run_id
        print(
            f"Matching results saved to PostgreSQL. Run ID: {run_id}"
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)

    with args.output.open("w", encoding="utf-8") as file:
        json.dump(document, file, ensure_ascii=False, indent=2)
        file.write("\n")

    print(f"\nCompared recalls: {document['search_scope']['compared_count']}")

    print(
        f"Candidates passing filter: "
        f"{document['search_scope']['eligible_count']}"
    )
    print(f"Candidates returned: {len(document['matches'])}")

    if not document["matches"]:
        print(
            "No candidates passed the current search settings. "
            "This does not establish that the product is unaffected."
        )


    for match in document["matches"]:
        print(
            f"\n#{match['rank']} "
            f"{match['recall_number']} "
            f"Similarity: {match['similarity_score']:.4f}"
        )
        print(match["product_description"][:200])

    print(f"\nResults saved to: {args.output.resolve()}")


if __name__ == "__main__":
    main()