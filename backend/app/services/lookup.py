# Look up products in Open Food Facts using a UPC-A or EAN-13 barcode.
# Local development version: results are cached in memory. Caching in
# PostgreSQL and the SQS lookup worker will be added later, and they can
# call lookup_product() directly.

import json
import os
import time
import urllib.error
import urllib.request


# Open Food Facts asks every app to identify itself with a custom User-Agent (app name, version, and a contact email)
OFF_BASE_URL = os.getenv(
    "OFF_BASE_URL",
    "https://world.openfoodfacts.org",
)
OFF_USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "EE547FoodRecallChecker/0.1 (USC EE547 student project)",
)

# Only request the fields we display/need for recall matching
OFF_FIELDS = ",".join([
    "code",
    "product_name",
    "brands",
    "quantity",
    "categories",
    "ingredients_text",
    "allergens",
    "countries",
    "image_front_url",
])

MAX_REQUESTS_PER_MINUTE = 15 # Stay under the Open Food Facts limit of 15 product requests/min.
CACHE_SECONDS = 24 * 60 * 60 # Keep found products for one day before asking Open Food Facts again

# Live in memory so they reset when server restarts
_cache = {} # lookup code -> (time saved, product dict)
_request_times = [] # times of recent requests to Open Food Facts

# Error type
class ProductLookupError(Exception):
    """A lookup problem that the API should return to the user."""
    def __init__(self, message, status_code):
        super().__init__(message)
        self.message = message
        self.status_code = status_code

def clean_barcode(barcode):
    """Remove spaces and dashes that users often type."""
    return barcode.replace(" ", "").replace("-", "").strip()

def has_valid_check_digit(barcode):
    """Check the last digit using the standard GS1 check-digit rule.

    The same rule works for UPC-A (12 digits) and EAN-13 (13 digits):
    starting from the digit just left of the check digit, multiply the
    digits by 3, 1, 3, 1, ... and add them up.
    """
    digits = [int(d) for d in barcode]
    body = digits[:-1]
    check_digit = digits[-1]

    total = 0

    # Walk from right to left so the weights always start with 3
    for position, digit in enumerate(reversed(body)):
        if position % 2 == 0:
            total += digit * 3
        else:
            total += digit

    expected = (10 - total % 10) % 10
    return check_digit == expected


def get_barcode_type(barcode):
    """Return "UPC-A" or "EAN-13", or raise an error for anything else."""
    if not barcode.isdigit():
        raise ProductLookupError("The barcode can only contain digits.", 400)

    if len(barcode) == 12:
        barcode_type = "UPC-A"
    elif len(barcode) == 13:
        barcode_type = "EAN-13"
    else:
        raise ProductLookupError(
            "Enter a 12-digit UPC-A or 13-digit EAN-13 barcode.",
            400,
        )

    if not has_valid_check_digit(barcode):
        raise ProductLookupError(
            "The last digit does not match. Please check the barcode.",
            400,
        )

    return barcode_type

# Talking to Open Food Facts
def _wait_for_rate_limit():
    """Refuse the request if we already used this minute's allowance."""
    now = time.time()

    # Forget requests that are more than one minute old
    _request_times[:] = [t for t in _request_times if now - t < 60]

    if len(_request_times) >= MAX_REQUESTS_PER_MINUTE:
        raise ProductLookupError(
            "Too many lookups right now. Please wait a minute and try again.",
            429,
        )

    _request_times.append(now)


def _fetch_from_open_food_facts(code):
    """Ask Open Food Facts for one code. Returns None if not found."""
    url = f"{OFF_BASE_URL}/api/v2/product/{code}?fields={OFF_FIELDS}"
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": OFF_USER_AGENT, # Identifies our application
            "Accept": "application/json", # Want JSON
        },
    )

    _wait_for_rate_limit()

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        # Open Food Facts answers 404 when the product is not in its database
        if error.code == 404:
            return None
        if error.code == 429:
            raise ProductLookupError(
                "Open Food Facts is limiting requests. Try again in a minute.",
                429,
            )
        raise ProductLookupError(
            f"Open Food Facts returned an error (HTTP {error.code}).",
            502,
        )
    except (urllib.error.URLError, TimeoutError):
        raise ProductLookupError(
            "Cannot reach Open Food Facts. You can enter the details manually.",
            503,
        )

    # status is 1 when a product was found.
    if data.get("status") != 1:
        return None

    return data.get("product") or {}


def _text_or_none(value):
    """Turn empty strings into None so the frontend can show 'Not available'."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _standardize_product(raw):
    """Keep only the fields our app uses, with consistent names."""
    brands = _text_or_none(raw.get("brands"))

    # Open Food Facts lists brands as "Brand A, Brand B" (where the first one is the main brand)
    main_brand = brands.split(",")[0].strip() if brands else None

    # Rename Open Food Facts fields to the names our application uses
    return {
        "product_name": _text_or_none(raw.get("product_name")),
        "brand": main_brand,
        "all_brands": brands,
        "package_size": _text_or_none(raw.get("quantity")),
        "categories": _text_or_none(raw.get("categories")),
        "ingredients": _text_or_none(raw.get("ingredients_text")),
        "allergens": _text_or_none(raw.get("allergens")),
        "countries": _text_or_none(raw.get("countries")),
        "image_url": _text_or_none(raw.get("image_front_url")),
    }


def lookup_product(barcode):
    """Validate a barcode, look it up, and return standardized details."""
    # Step 1: clean and validate what the user typed or scanned
    barcode = clean_barcode(barcode)
    barcode_type = get_barcode_type(barcode)

    # Step 2: decide which codes to try
    # Note that Open Food Facts typically stores products as 13 digits (so leading 0 + UPC-A)
    if barcode_type == "UPC-A":
        codes_to_try = ["0" + barcode, barcode]
    else:
        codes_to_try = [barcode]

    # Step 3: try each code, using the cache first
    for code in codes_to_try:
        cached = _cache.get(code)
        if cached and time.time() - cached[0] < CACHE_SECONDS:
            product = cached[1]
            from_cache = True
        else:
            raw = _fetch_from_open_food_facts(code)
            if raw is None:
                continue
            product = _standardize_product(raw)
            _cache[code] = (time.time(), product)
            from_cache = False

        return {
            "barcode": barcode, # What user entered (cleaned)
            "barcode_type": barcode_type, # UPC-A or EAN-13
            "lookup_code": code, # Code that was found
            "source": "Open Food Facts",
            "source_url": f"{OFF_BASE_URL}/product/{code}", # Product page link
            "cached": from_cache, 
            "product": product,
        }

    # Step 4: nothing was found under any form of the code
    raise ProductLookupError(
        "This barcode is not in Open Food Facts. "
        "You can enter the product details manually.",
        404,
    )