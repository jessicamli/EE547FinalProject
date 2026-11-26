"""Conservative lot-code checks for clearly formatted recall information."""

import re


def normalize_lot(value):
    """Ignore case and outer whitespace; preserve leading zeros and punctuation."""
    if value is None:
        return ""

    return str(value).strip().upper()


def parse_lot_list(code_info):
    """Parse simple explicit lists such as 'Lot codes: A001, A002'.

    Return None when the format cannot be interpreted reliably.
    """
    if not code_info:
        return None

    text = str(code_info).strip()

    # Require an explicit lot/batch label.
    match = re.fullmatch(
        r"(?:lot|batch)"
        r"(?:\s+(?:codes?|numbers?|nos?\.?))?"
        r"\s*[:#]\s*(.+)",
        text,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    content = match.group(1).strip()

    # Ranges and other explanatory text require further review.
    if re.search(
        r"\b(?:to|through|between|all|except|best|expiry|expiration|use)\b",
        content,
        flags=re.IGNORECASE,
    ):
        return None

    # A purely numeric hyphenated value may represent a range or date.
    if re.search(r"\b\d+\s*[-/]\s*\d+\b", content):
        return None

    tokens = re.split(r"\s*[,;]\s*", content)

    if not tokens or any(not token for token in tokens):
        return None

    # This initial parser accepts only simple codes containing a digit.
    for token in tokens:
        if not re.fullmatch(r"[A-Za-z0-9-]+", token):
            return None

        if not any(character.isdigit() for character in token):
            return None

    return {normalize_lot(token) for token in tokens}


def check_lot_code(user_lot, code_info):
    """Return lot evidence without deciding whether the product is recalled."""
    lot = normalize_lot(user_lot)

    result = {
        "status": None,
        "user_lot": lot or None,
        "recall_code_info": code_info,
        "explanation": None,
    }

    if not lot:
        result["status"] = "missing_user_lot"
        result["explanation"] = (
            "The user has not provided a lot code."
        )
        return result

    if (
        code_info is None
        or str(code_info).strip().casefold()
        in {"", "none", "null", "n/a", "not available"}
    ):
        result["status"] = "missing_recall_lot"
        result["explanation"] = (
            "The recall record has no code information."
        )
        return result

    recalled_lots = parse_lot_list(code_info)

    if recalled_lots is None:
        result["status"] = "unknown"
        result["explanation"] = (
            "The recall code information requires manual review."
        )
        return result

    if lot in recalled_lots:
        result["status"] = "match"
        result["explanation"] = (
            "The provided lot appears in the parsed recall lot list."
        )
    else:
        result["status"] = "conflict"
        result["explanation"] = (
            "The provided lot does not appear in the parsed recall lot list. "
            "This alone does not establish that the item is unaffected."
        )

    return result


if __name__ == "__main__":
    examples = [
        ("A001", "Lot codes: A001, A002"),
        ("A003", "Lot codes: A001, A002"),
        (None, "Lot codes: A001, A002"),
        ("A001", None),
        ("105", "Lot codes: 100-200"),
        ("A001", "See package dates and production information."),
    ]

    for user_lot, code_info in examples:
        result = check_lot_code(user_lot, code_info)
        print(f"{user_lot!r} | {code_info!r} -> {result['status']}")