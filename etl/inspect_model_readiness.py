"""Read-only profiling checks before creating the E-Commerce star schema.

Reads consolidated source files as profiling references only. It does not
modify source files, insert data, or load the consolidated files into SQL Server.
Sensitive values (emails, phone numbers, names, IDs) are never printed.
"""
from __future__ import annotations

from pathlib import Path
import json
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
API_PRODUCTS = RAW / "api" / "products.json"


def clean_id(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})


def numeric_summary(df: pd.DataFrame, column: str) -> dict:
    raw = df[column]
    parsed = pd.to_numeric(raw, errors="coerce")
    nonempty = raw.notna() & raw.astype("string").str.strip().ne("")
    invalid = int((nonempty & parsed.isna()).sum())
    valid = parsed.dropna()
    return {
        "missing": int(raw.isna().sum()),
        "invalid_non_numeric": invalid,
        "min": None if valid.empty else float(valid.min()),
        "max": None if valid.empty else float(valid.max()),
        "zero": int((valid == 0).sum()),
        "negative": int((valid < 0).sum()),
    }


def max_text_lengths(df: pd.DataFrame, columns: list[str]) -> None:
    print("  Maximum text lengths (no actual values printed):")
    for col in columns:
        if col not in df.columns:
            continue
        lengths = df[col].dropna().astype(str).str.len()
        print(f"    {col}: {0 if lengths.empty else int(lengths.max())}")


def main() -> int:
    errors: list[str] = []

    # Customers
    print("=== CUSTOMER DIMENSION READINESS ===")
    customers_path = RAW / "customers.csv"
    updates_path = RAW / "customers_update.csv"
    customers = pd.read_csv(customers_path, dtype={"customer_id": "string"})
    updates = pd.read_csv(updates_path, dtype={"customer_id": "string"})
    customers["customer_id"] = clean_id(customers["customer_id"])
    updates["customer_id"] = clean_id(updates["customer_id"])
    customers_dedup = customers.drop_duplicates()
    updates_dedup = updates.drop_duplicates()
    print(f"Customers: raw_rows={len(customers)}, exact_duplicates={len(customers)-len(customers_dedup)}")
    print(f"Customers: missing_customer_id={int(customers_dedup['customer_id'].isna().sum())}, duplicate_customer_ids_after_exact_dedup={int(customers_dedup['customer_id'].duplicated(keep=False).sum())}")
    print(f"Customer updates: rows={len(updates)}, exact_duplicates={len(updates)-len(updates_dedup)}, missing_customer_id={int(updates_dedup['customer_id'].isna().sum())}, duplicate_customer_ids={int(updates_dedup['customer_id'].duplicated(keep=False).sum())}")
    print(f"Customer update IDs not found in base: {len(set(updates_dedup['customer_id'].dropna()) - set(customers_dedup['customer_id'].dropna()))}")
    max_text_lengths(customers_dedup, ["first_name", "last_name", "email", "phone", "city", "country"])
    if customers_dedup["customer_id"].isna().any():
        errors.append("Customer source contains missing customer_id values")
    if customers_dedup["customer_id"].duplicated().any():
        errors.append("Customer source has conflicting duplicate customer_id values")
    if updates_dedup["customer_id"].duplicated().any():
        errors.append("Customer updates contain duplicate customer_id values after exact deduplication")

    # Orders: consolidated file is reference-only for profiling.
    print("\n=== ORDER HEADER READINESS (CONSOLIDATED REFERENCE ONLY) ===")
    orders_path = RAW / "orders.json"
    with orders_path.open("r", encoding="utf-8") as f:
        orders_records = json.load(f)
    orders = pd.DataFrame(orders_records)
    for col in ["order_id", "customer_id"]:
        if col in orders.columns:
            orders[col] = clean_id(orders[col])
    orders_dedup = orders.drop_duplicates()
    print(f"Orders: raw_rows={len(orders)}, exact_duplicates={len(orders)-len(orders_dedup)}")
    print(f"Orders: missing_order_id={int(orders_dedup['order_id'].isna().sum())}, duplicate_order_ids_after_exact_dedup={int(orders_dedup['order_id'].duplicated(keep=False).sum())}")
    print(f"Orders: missing_customer_id={int(orders_dedup['customer_id'].isna().sum())}")
    print("Order status counts after trimming/case normalization:")
    status_counts = orders_dedup["status"].astype("string").str.strip().str.title().value_counts(dropna=False)
    for status, count in status_counts.items():
        print(f"  {status}: {count}")
    if orders_dedup["order_id"].isna().any() or orders_dedup["order_id"].duplicated().any():
        errors.append("Orders do not have a unique, non-null order_id after exact deduplication")

    # Order items: consolidated file is reference-only for profiling.
    print("\n=== ORDER ITEM / FACT GRAIN READINESS (CONSOLIDATED REFERENCE ONLY) ===")
    items_path = RAW / "order_items.csv"
    items = pd.read_csv(items_path, dtype={"order_id": "string", "product_id": "string"})
    items["order_id"] = clean_id(items["order_id"])
    items["product_id"] = clean_id(items["product_id"])
    items_dedup = items.drop_duplicates()
    print(f"Order items: raw_rows={len(items)}, exact_duplicates={len(items)-len(items_dedup)}")
    for key in ["order_id", "order_line", "product_id"]:
        print(f"  {key}: missing={int(items_dedup[key].isna().sum())}")

    key_cols = ["order_id", "order_line"]
    dup_mask = items_dedup.duplicated(key_cols, keep=False)
    duplicate_key_rows = items_dedup.loc[dup_mask]
    conflicting_key_rows = 0
    if not duplicate_key_rows.empty:
        compare_cols = [c for c in items_dedup.columns if c not in key_cols]
        per_key_nunique = duplicate_key_rows.groupby(key_cols, dropna=False)[compare_cols].nunique(dropna=False)
        conflict_groups = per_key_nunique.gt(1).any(axis=1)
        conflicting_key_rows = int(conflict_groups.sum())
    print(f"  duplicate (order_id, order_line) rows after exact dedup: {int(dup_mask.sum())}")
    print(f"  conflicting composite-key groups: {conflicting_key_rows}")

    for col in ["order_line", "quantity", "unit_price", "discount"]:
        print(f"  {col} numeric profile: {numeric_summary(items_dedup, col)}")

    # Check order_line integer-like and discount percentage domain.
    order_line_num = pd.to_numeric(items_dedup["order_line"], errors="coerce")
    non_integer_lines = int((order_line_num.dropna() % 1 != 0).sum())
    print(f"  order_line non-integer values: {non_integer_lines}")
    discount_num = pd.to_numeric(items_dedup["discount"], errors="coerce")
    out_of_range_discount = int(((discount_num < 0) | (discount_num > 100)).sum())
    print(f"  discount outside 0..100: {out_of_range_discount}")

    if items_dedup[key_cols].isna().any().any():
        errors.append("Order items contain missing order_id or order_line values")
    if conflicting_key_rows:
        errors.append("Order items contain conflicting (order_id, order_line) keys")
    if non_integer_lines:
        errors.append("order_line contains non-integer values")
    if out_of_range_discount:
        errors.append("Discount values exist outside the percentage range 0..100")

    # Referential checks on deduplicated references.
    print("\n=== REFERENTIAL INTEGRITY READINESS ===")
    customer_ids = set(customers_dedup["customer_id"].dropna())
    order_customer_ids = set(orders_dedup["customer_id"].dropna())
    missing_customer_refs = len(order_customer_ids - customer_ids)
    order_ids = set(orders_dedup["order_id"].dropna())
    item_order_ids = set(items_dedup["order_id"].dropna())
    missing_order_refs = len(item_order_ids - order_ids)
    print(f"Distinct order customer IDs not found in customer dimension source: {missing_customer_refs}")
    print(f"Distinct order IDs referenced by items but missing from orders: {missing_order_refs}")

    # API products
    print("\n=== PRODUCT DIMENSION READINESS (DUMMYJSON API) ===")
    with API_PRODUCTS.open("r", encoding="utf-8") as f:
        api_payload = json.load(f)
    products = pd.DataFrame(api_payload.get("products", []))
    print(f"Products: rows={len(products)}, duplicate_ids={int(products['id'].duplicated(keep=False).sum())}, missing_ids={int(products['id'].isna().sum())}")
    for col in ["id", "price", "stock", "weight", "minimumOrderQuantity", "discountPercentage"]:
        if col in products.columns:
            print(f"  {col} dtype={products[col].dtype}, missing={int(products[col].isna().sum())}")
    max_text_lengths(products, ["title", "brand", "category", "sku", "description", "warrantyInformation", "shippingInformation", "availabilityStatus", "returnPolicy"])
    product_ids = set(products["id"].dropna().astype("string"))
    item_product_ids = set(items_dedup["product_id"].dropna().astype("string"))
    missing_product_refs = len(item_product_ids - product_ids)
    print(f"Distinct product IDs referenced by items but missing from API catalog: {missing_product_refs}")
    print(f"Products with missing brand: {int(products['brand'].isna().sum())}")
    print(f"Products with missing price: {int(products['price'].isna().sum())}")

    print("\n=== MODEL READINESS RESULT ===")
    if errors:
        for error in errors:
            print(f"REVIEW: {error}")
        print("Result: review the listed items before finalizing DDL.")
        return 1

    print("No blocking key/domain issues detected by this read-only check.")
    print("Note: final SQL types/sizes must still be chosen from the printed profiles.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Inspection failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
