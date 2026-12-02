
import csv
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BATCH_DIR = RAW / "batches"


def read_order_count(path):
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, list):
        return len(data)

    if isinstance(data, dict):
        for key in ("orders", "data", "results"):
            if isinstance(data.get(key), list):
                return len(data[key])

        return f"Unknown structure: {list(data.keys())}"

    raise ValueError("Unexpected JSON structure")


def read_csv_info(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        row_count = sum(1 for _ in reader)

    if not header:
        raise ValueError("CSV has no header")

    return row_count, header


def main():
    errors = []

    print("=== CUSTOMER SOURCES ===")

    for filename in ("customers.csv", "customers_update.csv"):
        path = RAW / filename
        exists = path.is_file()
        print(f"{filename}: {'OK' if exists else 'MISSING'}")

        if not exists:
            errors.append(f"Missing source: {filename}")

    print("\n=== API PRODUCTS ===")

    api_file = RAW / "api" / "products.json"

    if api_file.is_file():
        with api_file.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        products = payload.get("products", [])
        total = payload.get("total")

        print(f"Products extracted: {len(products)}")
        print(f"API total: {total}")
        print(
            "Product fields:",
            sorted(products[0].keys()) if products else "No products"
        )

        if len(products) != total or not products:
            errors.append("API products count does not match total")
    else:
        errors.append("API products file is missing")

    print("\n=== MONTHLY BATCH INVENTORY ===")

    order_files = {
        p.stem.removeprefix("orders_"): p
        for p in BATCH_DIR.glob("orders_*.json")
    }

    item_files = {
        p.stem.removeprefix("order_items_"): p
        for p in BATCH_DIR.glob("order_items_*.csv")
    }

    order_keys = set(order_files)
    item_keys = set(item_files)

    missing_items = sorted(order_keys - item_keys)
    missing_orders = sorted(item_keys - order_keys)

    print(f"Orders batches: {len(order_files)}")
    print(f"Order items batches: {len(item_files)}")
    print(f"Missing item batches: {missing_items}")
    print(f"Missing order batches: {missing_orders}")

    if len(order_files) != 47 or len(item_files) != 47:
        errors.append("Expected 47 files for each batch source")

    if missing_items or missing_orders:
        errors.append("Batch pairs do not match")

    print("\n=== BATCH READABILITY ===")

    for key in sorted(order_keys & item_keys):
        try:
            order_count = read_order_count(order_files[key])
            item_count, _ = read_csv_info(item_files[key])

            print(
                f"{key}: orders={order_count}, "
                f"order_items={item_count}"
            )

        except Exception as error:
            errors.append(f"Batch {key}: {error}")
            print(f"{key}: FAILED - {error}")

    print("\n=== FINAL RESULT ===")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")

        print("Inventory check FAILED.")
        sys.exit(1)

    print("All sources and 47 batch pairs passed inventory checks.")


if __name__ == "__main__":
    main()
