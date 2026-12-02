"""Inspect value domains and business-rule candidates for the e-commerce dataset.

Run from the project root:
    python scripts/inspect_quality_domains.py

The script does not modify source files. It reads data/raw and writes a report
under docs/quality_domain_inspection.md.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "raw"
OUTPUT_DIR = BASE_DIR / "docs"
OUTPUT_FILE = OUTPUT_DIR / "quality_domain_inspection.md"


def read_json_records(filename: str) -> pd.DataFrame:
    """Read a JSON list; also support products.json's {products: [...]} wrapper."""
    path = DATA_DIR / filename
    with path.open("r", encoding="utf-8") as file:
        payload: Any = json.load(file)

    if isinstance(payload, dict) and isinstance(payload.get("products"), list):
        payload = payload["products"]

    if not isinstance(payload, list):
        raise ValueError(f"Expected a JSON list in {path}")

    return pd.DataFrame(payload)


def value_counts_markdown(series: pd.Series) -> list[str]:
    counts = series.value_counts(dropna=False)
    lines = ["| Value | Count |", "|---|---:|"]
    for value, count in counts.items():
        if pd.isna(value):
            label = "`<NULL>`"
        else:
            # repr makes leading/trailing spaces visible (e.g. 'Egypt ').
            label = f"`{str(value)!r}`"
        lines.append(f"| {label} | {int(count)} |")
    return lines


def main() -> None:
    required = [
        "customers.csv",
        "customers_update.csv",
        "orders.json",
        "order_items.csv",
        "products.json",
    ]
    missing = [name for name in required if not (DATA_DIR / name).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing files in {DATA_DIR}: {', '.join(missing)}"
        )

    customers = pd.read_csv(DATA_DIR / "customers.csv", dtype="string")
    customers_update = pd.read_csv(
        DATA_DIR / "customers_update.csv", dtype="string"
    )
    orders = read_json_records("orders.json")
    items_raw = pd.read_csv(DATA_DIR / "order_items.csv", dtype="string")
    products = read_json_records("products.json")

    # Exact duplicates are removed only from in-memory investigation copies.
    # The files under data/raw are never modified.
    orders_clean_copy = orders.drop_duplicates().copy()
    items_clean_copy = items_raw.drop_duplicates().copy()

    # Normalize fields used for comparisons without changing source files.
    orders_clean_copy["status_normalized"] = (
        orders_clean_copy["status"].astype("string").str.strip().str.lower()
    )
    items_clean_copy["quantity_num"] = pd.to_numeric(
        items_clean_copy["quantity"], errors="coerce"
    )
    items_clean_copy["unit_price_num"] = pd.to_numeric(
        items_clean_copy["unit_price"], errors="coerce"
    )

    lines: list[str] = [
        "# Data Quality Domain Inspection",
        "",
        f"Data folder: `{DATA_DIR}`",
        "",
        "> This script is read-only. Exact duplicates are removed from in-memory "
        "copies for investigation only; the raw files are not changed.",
        "",
        "## 1. Exact duplicate counts in source files",
        "",
        "| File | Exact duplicate rows | Rows after removing exact duplicates |",
        "|---|---:|---:|",
        f"| customers.csv | {int(customers.duplicated().sum())} | {len(customers.drop_duplicates())} |",
        f"| orders.json | {int(orders.duplicated().sum())} | {len(orders_clean_copy)} |",
        f"| order_items.csv | {int(items_raw.duplicated().sum())} | {len(items_clean_copy)} |",
        "",
        "## 2. Order status values",
        "",
    ]
    lines.extend(value_counts_markdown(orders["status"]))

    lines.extend(["", "## 3. Payment method values", ""])
    lines.extend(value_counts_markdown(orders["payment_method"]))

    lines.extend(["", "## 4. Country values (repr exposes whitespace)", ""])
    lines.extend(value_counts_markdown(customers["country"]))

    lines.extend(["", "## 5. Quantity values after exact duplicate removal", ""])
    lines.extend(value_counts_markdown(items_clean_copy["quantity_num"]))

    negative_items = items_clean_copy[
        items_clean_copy["quantity_num"] < 0
    ].copy()
    negative_with_status = negative_items.merge(
        orders_clean_copy[["order_id", "status_normalized"]],
        on="order_id",
        how="left",
        validate="many_to_one",
    )
    status_counts = negative_with_status["status_normalized"].value_counts(
        dropna=False
    )
    lines.extend(
        [
            "",
            "### Negative quantity rows by normalized order status",
            "",
            "| Status | Negative quantity rows |",
            "|---|---:|",
        ]
    )
    for status, count in status_counts.items():
        lines.append(f"| `{status}` | {int(count)} |")
    lines.extend(
        [
            f"| **Total** | **{len(negative_items)}** |",
            "",
            "## 6. Discount values",
            "",
        ]
    )
    lines.extend(value_counts_markdown(items_clean_copy["discount"]))

    # Price lookup and catalog consistency check.
    products_for_join = products.copy()
    products_for_join["id"] = products_for_join["id"].astype("string").str.strip()
    products_for_join["catalog_price_num"] = pd.to_numeric(
        products_for_join["price"], errors="coerce"
    )
    items_for_join = items_clean_copy.copy()
    items_for_join["product_id"] = (
        items_for_join["product_id"].astype("string").str.strip()
    )
    comparison = items_for_join.merge(
        products_for_join[["id", "title", "catalog_price_num"]],
        left_on="product_id",
        right_on="id",
        how="left",
        validate="many_to_one",
    )

    missing_price = comparison[comparison["unit_price_num"].isna()]
    missing_price_found = int(missing_price["id"].notna().sum())
    missing_price_not_found = int(missing_price["id"].isna().sum())

    has_comparable_prices = (
        comparison["unit_price_num"].notna()
        & comparison["catalog_price_num"].notna()
        & comparison["id"].notna()
    )
    mismatches = comparison.loc[has_comparable_prices].copy()
    mismatches = mismatches[
        (mismatches["unit_price_num"] - mismatches["catalog_price_num"]).abs()
        > 0.000001
    ]
    known_price_missing_product = int(
        (comparison["unit_price_num"].notna() & comparison["id"].isna()).sum()
    )

    lines.extend(
        [
            "",
            "## 7. Missing unit price and catalog comparison",
            "",
            f"- Rows after exact duplicate removal: **{len(items_clean_copy):,}**",
            f"- Missing unit price rows: **{len(missing_price):,}**",
            f"- Missing-price rows whose product exists in catalog: **{missing_price_found:,}**",
            f"- Missing-price rows whose product is absent from catalog: **{missing_price_not_found:,}**",
            f"- Rows with a supplied unit price and a matching catalog product: **{int(has_comparable_prices.sum()):,}**",
            f"- Price mismatches among those comparable rows: **{len(mismatches):,}**",
            f"- Rows with a supplied unit price but no matching catalog product: **{known_price_missing_product:,}**",
            "",
            "### Missing-price examples",
            "",
            "| Order ID | Product ID | Catalog title | Catalog price |",
            "|---|---|---|---:|",
        ]
    )
    for _, row in missing_price.head(15).iterrows():
        title = "<not found>" if pd.isna(row["title"]) else str(row["title"])
        price = "—" if pd.isna(row["catalog_price_num"]) else str(row["catalog_price_num"])
        lines.append(
            f"| {row['order_id']} | {row['product_id']} | {title} | {price} |"
        )

    # Compare update feed rows with the baseline customer snapshot.
    base_customers = customers.drop_duplicates(subset=["customer_id"]).set_index(
        "customer_id"
    )
    update_customers = customers_update.set_index("customer_id")
    common_ids = update_customers.index.intersection(base_customers.index)
    lines.extend(
        [
            "",
            "## 8. Customer update file comparison",
            "",
            f"- Update rows: **{len(customers_update):,}**",
            f"- Update IDs found in customers.csv: **{len(common_ids):,} / {len(customers_update):,}**",
            "",
            "| Field | Changed values among matching IDs |",
            "|---|---:|",
        ]
    )
    for field in [
        "first_name",
        "last_name",
        "email",
        "phone",
        "city",
        "country",
        "signup_date",
    ]:
        left = update_customers.loc[common_ids, field].fillna("<NULL>").astype(str)
        right = base_customers.loc[common_ids, field].fillna("<NULL>").astype(str)
        changed = int(left.ne(right).sum())
        lines.append(f"| `{field}` | {changed} |")

    lines.extend(
        [
            "",
            "## 9. Interpretation notes",
            "",
            "1. A value appearing in uppercase/lowercase or with surrounding spaces "
            "may represent the same business value; normalize only after defining an alias map.",
            "2. Negative quantity rows are not automatically returns. Their order status "
            "must be reviewed; a returned status alone does not explain all negative quantities.",
            "3. Catalog price backfill is dataset-specific. The comparison above checks "
            "whether supplied order-item prices match the catalog snapshot before proposing it.",
            "4. `customers_update.csv` is an update feed candidate, not an independent "
            "set of new customers; all its IDs should be matched against the baseline first.",
            "",
            "## 10. Important",
            "",
            "This report is diagnostic only. It does not clean, overwrite, or load any raw data.",
        ]
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report written to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
