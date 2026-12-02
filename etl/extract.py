
import json
from pathlib import Path

import requests


API_URL = "https://dummyjson.com/products"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "data" / "raw" / "api"
OUTPUT_FILE = OUTPUT_DIR / "products.json"


def extract_products() -> Path:
    print("Starting product extraction...")

    response = requests.get(
        API_URL,
        params={"limit": 0},
        timeout=30,
    )
    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise ValueError("Invalid API response: expected a JSON object.")

    products = data.get("products")
    total = data.get("total")

    if not isinstance(products, list):
        raise ValueError("Invalid API response: 'products' must be a list.")

    if not isinstance(total, int):
        raise ValueError("Invalid API response: missing or invalid 'total'.")

    if len(products) != total:
        raise ValueError(
            f"Incomplete extraction: received {len(products)} "
            f"products, expected {total}."
        )

    product_ids = []

    for product in products:
        if not isinstance(product, dict):
            raise ValueError("Invalid product record.")

        if not isinstance(product.get("id"), int):
            raise ValueError("A product has a missing or invalid ID.")

        if not product.get("title"):
            raise ValueError(
                f"Product {product.get('id')} has no title."
            )

        product_ids.append(product["id"])

    if len(product_ids) != len(set(product_ids)):
        raise ValueError("Duplicate product IDs found in API response.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Write to a temporary file first to avoid leaving a partial JSON file.
    temp_file = OUTPUT_FILE.with_suffix(".json.tmp")

    with temp_file.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)

    temp_file.replace(OUTPUT_FILE)

    print("Product extraction completed successfully.")
    print(f"Products extracted: {len(products)}")
    print(f"Unique product IDs: {len(set(product_ids))}")
    print(f"API total: {total}")
    print(f"Raw file saved to: {OUTPUT_FILE}")

    return OUTPUT_FILE


if __name__ == "__main__":
    extract_products()
