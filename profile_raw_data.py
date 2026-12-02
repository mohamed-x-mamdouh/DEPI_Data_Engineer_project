"""Profile the e-commerce raw dataset and write a Markdown report.

Usage:
    python profile_raw_data.py /path/to/extracted/project_data

Requires pandas. The script reads the main source files and checks batch totals.
It does not clean, modify, or overwrite any source data.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd


def read_json_records(path: Path) -> pd.DataFrame:
    with path.open(encoding="utf-8") as handle:
        data: Any = json.load(handle)
    if isinstance(data, dict) and "products" in data:
        data = data["products"]
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list or a products wrapper in {path}")
    return pd.DataFrame(data)


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype="string", keep_default_na=True)


def count_blank(series: pd.Series) -> int:
    as_text = series.astype("string")
    return int((as_text.isna() | as_text.str.strip().eq("")).sum())


def profile_frame(name: str, frame: pd.DataFrame, key: list[str] | None = None) -> list[str]:
    lines = [f"### {name}", "", f"- Rows: **{len(frame):,}**", f"- Columns: **{len(frame.columns)}**",
             f"- Exact duplicate rows: **{int(frame.duplicated().sum()):,}**"]
    if key:
        duplicate_rows = int(frame.duplicated(key, keep=False).sum())
        duplicate_groups = int((frame.groupby(key, dropna=False).size() > 1).sum())
        lines.append(f"- Duplicate key `{', '.join(key)}`: **{duplicate_rows:,} rows across {duplicate_groups:,} groups**")
    lines.extend(["", "| Column | Pandas type | Missing/blank | Distinct non-null |", "|---|---|---:|---:|"])
    for column in frame.columns:
        lines.append(
            f"| `{column}` | `{frame[column].dtype}` | {count_blank(frame[column]):,} | "
            f"{frame[column].nunique(dropna=True):,} |"
        )
    lines.append("")
    return lines


def parse_order_date(series: pd.Series) -> pd.Series:
    """Parse ISO dates and DD/MM/YYYY dates without guessing ambiguous formats."""
    raw = series.fillna("").astype("string").str.strip()
    slash = raw.str.contains("/", regex=False)
    parsed = pd.Series(pd.NaT, index=raw.index, dtype="datetime64[ns]")
    iso_mask = ~slash & raw.ne("")
    parsed.loc[iso_mask] = pd.to_datetime(raw.loc[iso_mask], format="%Y-%m-%d", errors="coerce")
    parsed.loc[slash] = pd.to_datetime(raw.loc[slash], format="%d/%m/%Y", errors="coerce")
    return parsed


def build_report(data_dir: Path) -> str:
    required = ["products.json", "customers.csv", "customers_update.csv", "orders.json", "order_items.csv"]
    missing = [name for name in required if not (data_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required files in {data_dir}: {', '.join(missing)}")

    products = read_json_records(data_dir / "products.json")
    customers = read_csv(data_dir / "customers.csv")
    updates = read_csv(data_dir / "customers_update.csv")
    orders = read_json_records(data_dir / "orders.json")
    items = read_csv(data_dir / "order_items.csv")

    lines = ["# Raw Data Profiling Report", "", f"Data folder: `{data_dir}`", ""]
    lines += profile_frame("products.json → products", products, ["id"])
    lines += profile_frame("customers.csv", customers, ["customer_id"])
    lines += profile_frame("customers_update.csv", updates, ["customer_id"])
    lines += profile_frame("orders.json", orders, ["order_id"])
    lines += profile_frame("order_items.csv", items, ["order_id", "order_line"])

    # Cross-file relationship checks.
    customer_ids = set(customers["customer_id"].dropna().astype(str))
    order_ids = set(orders["order_id"].dropna().astype(str))
    product_ids = set(products["id"].dropna().astype(str))
    item_product_ids = pd.to_numeric(items["product_id"], errors="coerce").astype("Int64").astype("string")

    missing_customer = ~orders["customer_id"].astype("string").isin(customer_ids)
    missing_order = ~items["order_id"].astype("string").isin(order_ids)
    missing_product = ~item_product_ids.isin(product_ids)

    lines += ["## Relationship checks", "",
              f"- Orders with missing customer reference: **{int(missing_customer.sum()):,} rows / {orders.loc[missing_customer, 'customer_id'].nunique():,} IDs**",
              f"- Order items with missing order reference: **{int(missing_order.sum()):,} rows**",
              f"- Order items with missing product reference: **{int(missing_product.sum()):,} rows / {items.loc[missing_product, 'product_id'].nunique():,} IDs**",
              ""]

    order_dates = parse_order_date(orders["order_date"])
    raw_dates = orders["order_date"].fillna("").astype("string").str.strip()
    lines += ["## Date and numeric checks", "",
              f"- Blank order dates: **{count_blank(orders['order_date']):,}**",
              f"- ISO order dates: **{int((raw_dates.ne('') & ~raw_dates.str.contains('/', regex=False)).sum()):,}**",
              f"- DD/MM/YYYY order dates: **{int(raw_dates.str.contains('/', regex=False).sum()):,}**",
              f"- Parsed order date range: **{order_dates.min()}** to **{order_dates.max()}**",
              f"- Negative quantities: **{int((pd.to_numeric(items['quantity'], errors='coerce') < 0).sum()):,}**",
              f"- Missing unit prices: **{count_blank(items['unit_price']):,}**",
              ""]

    batch_dir = data_dir / "batches"
    if batch_dir.is_dir():
        batch_orders = sorted(batch_dir.glob("orders_*.json"))
        batch_items = sorted(batch_dir.glob("order_items_*.csv"))
        order_batch_rows = sum(len(read_json_records(path)) for path in batch_orders)
        item_batch_rows = sum(len(read_csv(path)) for path in batch_items)
        lines += ["## Batch checks", "",
                  f"- Order batch files: **{len(batch_orders)}**, total rows: **{order_batch_rows:,}** (main orders: {len(orders):,})",
                  f"- Order-item batch files: **{len(batch_items)}**, total rows: **{item_batch_rows:,}** (main order items: {len(items):,})",
                  "- Do not load both the main files and their batch partitions in the same run.", ""]

    lines += ["## Important note", "", "This script only profiles the data. It does not clean, delete, standardize, or load records.",
              "All cleaning decisions should be documented separately before implementation.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Profile the e-commerce raw data folder.")
    parser.add_argument("data_dir", type=Path, help="Path to the extracted raw data folder")
    parser.add_argument("--out", type=Path, default=Path("data_profile.md"), help="Markdown output path")
    args = parser.parse_args()

    report = build_report(args.data_dir.resolve())
    args.out.write_text(report, encoding="utf-8")
    print(f"Profile written to: {args.out.resolve()}")


if __name__ == "__main__":
    main()
