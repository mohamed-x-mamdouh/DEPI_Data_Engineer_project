import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BATCHES = RAW / "batches"


def load_json_records(path: Path, preferred_key: str):
    with path.open("r", encoding="utf-8-sig") as file:
        payload = json.load(file)

    if isinstance(payload, list):
        return payload, "<root-list>", None

    if not isinstance(payload, dict):
        raise ValueError(f"Unsupported JSON root type: {type(payload).__name__}")

    candidate_keys = [preferred_key, "data", "results"]
    for key in candidate_keys:
        value = payload.get(key)
        if isinstance(value, list):
            return value, key, list(payload.keys())

    for key, value in payload.items():
        if isinstance(value, list) and (not value or isinstance(value[0], dict)):
            return value, key, list(payload.keys())

    raise ValueError(f"Could not find a records list in {path.name}")


def inspect_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, None)
        row_count = sum(1 for _ in reader)

    if not header:
        raise ValueError(f"CSV has no header: {path}")

    return header, row_count


def describe_types(record: dict):
    return {key: type(value).__name__ for key, value in record.items()}


def inspect_json_file(label: str, path: Path, preferred_key: str):
    records, record_key, root_keys = load_json_records(path, preferred_key)
    fields = sorted(records[0].keys()) if records else []

    print(f"\n{label}: {path.relative_to(ROOT)}")
    print(f"  records container: {record_key}")
    print(f"  record count: {len(records)}")
    if root_keys is not None:
        print(f"  root keys: {root_keys}")
    print(f"  record fields ({len(fields)}): {fields}")
    if records:
        print(f"  first-record field types: {describe_types(records[0])}")

    return tuple(fields)


def inspect_json_batch_schemas(paths, preferred_key: str, label: str):
    signatures = {}
    failed = []

    for path in sorted(paths):
        try:
            records, _, _ = load_json_records(path, preferred_key)
            signature = tuple(sorted(records[0].keys())) if records else tuple()
            signatures.setdefault(signature, []).append(path.name)
        except Exception as error:
            failed.append((path.name, str(error)))

    print(f"\n{label} schema consistency:")
    print(f"  files checked: {len(paths)}")
    print(f"  distinct record schemas: {len(signatures)}")

    for index, (signature, filenames) in enumerate(signatures.items(), start=1):
        print(f"  schema {index}: {len(filenames)} file(s); fields={list(signature)}")
        if len(filenames) > 1:
            print(f"    examples: {filenames[:3]}")

    for filename, error in failed:
        print(f"  ERROR {filename}: {error}")

    return len(signatures) <= 1 and not failed


def inspect_csv_batch_schemas(paths, label: str):
    signatures = {}
    failed = []

    for path in sorted(paths):
        try:
            header, _ = inspect_csv(path)
            signature = tuple(header)
            signatures.setdefault(signature, []).append(path.name)
        except Exception as error:
            failed.append((path.name, str(error)))

    print(f"\n{label} schema consistency:")
    print(f"  files checked: {len(paths)}")
    print(f"  distinct CSV headers: {len(signatures)}")

    for index, (header, filenames) in enumerate(signatures.items(), start=1):
        print(f"  schema {index}: {len(filenames)} file(s); columns={list(header)}")
        if len(filenames) > 1:
            print(f"    examples: {filenames[:3]}")

    for filename, error in failed:
        print(f"  ERROR {filename}: {error}")

    return len(signatures) <= 1 and not failed


def main():
    print("=== CUSTOMER CSV SCHEMAS ===")
    for filename in ("customers.csv", "customers_update.csv"):
        path = RAW / filename
        header, rows = inspect_csv(path)
        print(f"\n{filename}: {rows} rows")
        print(f"  columns ({len(header)}): {header}")

    print("\n=== CONSOLIDATED FILE SCHEMAS (REFERENCE ONLY) ===")
    inspect_json_file("Consolidated orders", RAW / "orders.json", "orders")
    header, rows = inspect_csv(RAW / "order_items.csv")
    print(f"\nConsolidated order items: {rows} rows")
    print(f"  columns ({len(header)}): {header}")

    print("\n=== PRODUCT JSON SCHEMAS ===")
    inspect_json_file("DummyJSON API products", RAW / "api" / "products.json", "products")
    inspect_json_file("Original local products reference", RAW / "products.json", "products")

    print("\n=== REPRESENTATIVE BATCH SCHEMAS ===")
    inspect_json_file("Orders monthly example", BATCHES / "orders_2023_01.json", "orders")
    inspect_json_file("Orders unknown example", BATCHES / "orders_unknown.json", "orders")
    header, rows = inspect_csv(BATCHES / "order_items_2023_01.csv")
    print(f"\nOrder items monthly example: {rows} rows")
    print(f"  columns ({len(header)}): {header}")
    header, rows = inspect_csv(BATCHES / "order_items_unknown.csv")
    print(f"\nOrder items unknown example: {rows} rows")
    print(f"  columns ({len(header)}): {header}")

    orders_ok = inspect_json_batch_schemas(
        list(BATCHES.glob("orders_*.json")), "orders", "Orders JSON batches"
    )
    items_ok = inspect_csv_batch_schemas(
        list(BATCHES.glob("order_items_*.csv")), "Order items CSV batches"
    )

    print("\n=== FINAL RESULT ===")
    if orders_ok and items_ok:
        print("All batch files were readable and each source type has a consistent schema.")
    else:
        print("Review the schema differences or errors above before designing SQL tables.")


if __name__ == "__main__":
    main()
