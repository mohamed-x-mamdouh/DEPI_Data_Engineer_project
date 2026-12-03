"""Reusable validation and preparation for one order batch pair."""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
BATCH_DIR = RAW_DIR / "batches"
CUSTOMERS_FILE = RAW_DIR / "customers.csv"
PRODUCTS_FILE = RAW_DIR / "api" / "products.json"
ALLOWED_STATUSES = {"delivered", "shipped", "processing", "cancelled", "returned"}


@dataclass
class BatchResult:
    batch_name: str
    summary: dict[str, Any]
    fact_candidates: pd.DataFrame
    order_quarantine: pd.DataFrame
    item_quarantine: pd.DataFrame
    non_delivered: pd.DataFrame


def clean_text(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    value = str(value).strip()
    return value if value else None


def parse_order_date(value: Any) -> date | None:
    value = clean_text(value)
    if value is None:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unsupported non-empty order_date: {value!r}")


def parse_numeric(series: pd.Series) -> pd.Series:
    cleaned = series.astype("string").str.strip().replace("", pd.NA)
    return pd.to_numeric(cleaned, errors="coerce")


def _read_orders(path: Path) -> pd.DataFrame:
    with path.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    if isinstance(payload, list):
        return pd.DataFrame(payload)
    if isinstance(payload, dict):
        for key in ("orders", "data", "results"):
            if isinstance(payload.get(key), list):
                return pd.DataFrame(payload[key])
    raise ValueError(f"Unsupported orders JSON structure: {path}")


def _load_customer_and_product_ids() -> tuple[set[str], dict[str, Any]]:
    customers = pd.read_csv(CUSTOMERS_FILE, dtype="string")
    customer_ids = {
        value for value in customers["customer_id"].map(clean_text).dropna().tolist()
    }
    with PRODUCTS_FILE.open("r", encoding="utf-8") as file:
        payload = json.load(file)
    products = payload.get("products", [])
    product_prices = {str(p["id"]).strip(): p.get("price") for p in products}
    return customer_ids, product_prices


def _quarantine_frame(frame: pd.DataFrame, reasons: dict[int, list[str]], source_file: str,
                      batch_name: str) -> pd.DataFrame:
    if not reasons:
        return pd.DataFrame(columns=[*frame.columns, "source_file", "batch_name", "quarantine_reason"])
    indexes = sorted(reasons)
    quarantined = frame.loc[indexes].copy()
    quarantined["source_file"] = source_file
    quarantined["batch_name"] = batch_name
    quarantined["quarantine_reason"] = [";".join(reasons[idx]) for idx in indexes]
    return quarantined.reset_index(drop=True)


def prepare_batch(batch_name: str) -> BatchResult:
    """Validate one batch pair, recover eligible missing prices, and return frames.

    No source files are modified and no SQL Server writes occur.
    """
    orders_path = BATCH_DIR / f"orders_{batch_name}.json"
    items_path = BATCH_DIR / f"order_items_{batch_name}.csv"
    for path in (orders_path, items_path, CUSTOMERS_FILE, PRODUCTS_FILE):
        if not path.is_file():
            raise FileNotFoundError(f"Required input file not found: {path}")

    orders_raw = _read_orders(orders_path)
    items_raw = pd.read_csv(items_path, dtype="string", keep_default_na=True)
    required_order_cols = {"order_id", "customer_id", "order_date", "status", "payment_method"}
    required_item_cols = {"order_id", "order_line", "product_id", "quantity", "unit_price", "discount"}
    if not required_order_cols.issubset(orders_raw.columns):
        raise ValueError(f"Orders file missing columns: {sorted(required_order_cols - set(orders_raw.columns))}")
    if not required_item_cols.issubset(items_raw.columns):
        raise ValueError(f"Order-items file missing columns: {sorted(required_item_cols - set(items_raw.columns))}")

    orders_input_count, items_input_count = len(orders_raw), len(items_raw)
    orders = orders_raw.drop_duplicates().copy().reset_index(drop=True)
    items = items_raw.drop_duplicates().copy().reset_index(drop=True)
    orders_dupes = orders_input_count - len(orders)
    items_dupes = items_input_count - len(items)

    for column in ("order_id", "customer_id", "order_date", "status", "payment_method"):
        orders[column] = orders[column].map(clean_text)
    orders["status_normalized"] = orders["status"].map(lambda v: v.casefold() if v else None)
    # Pre-create the object column so Pandas does not warn when assigning dates.
    orders["parsed_order_date"] = pd.Series([None] * len(orders), dtype="object")

    order_reasons: dict[int, list[str]] = {}
    def add_order_reason(idx: int, reason: str) -> None:
        order_reasons.setdefault(idx, []).append(reason)

    for idx, row in orders.iterrows():
        if row["order_id"] is None:
            add_order_reason(idx, "missing_order_id")
        if row["status_normalized"] not in ALLOWED_STATUSES:
            add_order_reason(idx, "missing_or_unrecognized_status")
        try:
            orders.at[idx, "parsed_order_date"] = parse_order_date(row["order_date"])
        except ValueError:
            add_order_reason(idx, "unparseable_order_date")

    duplicated_order_mask = orders["order_id"].notna() & orders["order_id"].duplicated(keep=False)
    for idx in orders.index[duplicated_order_mask]:
        add_order_reason(int(idx), "conflicting_duplicate_order_id")

    valid_orders = orders.loc[~orders.index.isin(order_reasons)].copy()
    quarantined_order_ids = set(orders.loc[list(order_reasons), "order_id"].dropna().tolist()) if order_reasons else set()
    all_order_ids = set(orders["order_id"].dropna().tolist())

    for column in ("order_id", "order_line", "product_id", "quantity", "unit_price", "discount"):
        items[column] = items[column].map(clean_text)
    item_reasons: dict[int, list[str]] = {}
    def add_item_reason(idx: int, reason: str) -> None:
        item_reasons.setdefault(idx, []).append(reason)

    duplicate_line_mask = items.duplicated(subset=["order_id", "order_line"], keep=False)
    for idx in items.index[duplicate_line_mask]:
        add_item_reason(int(idx), "conflicting_duplicate_order_line_key")

    order_line_num = parse_numeric(items["order_line"])
    quantity_num = parse_numeric(items["quantity"])
    unit_price_num = parse_numeric(items["unit_price"])
    discount_num = parse_numeric(items["discount"])

    for idx, row in items.iterrows():
        if row["order_id"] is None:
            add_item_reason(idx, "missing_order_id")
        if row["order_line"] is None or pd.isna(order_line_num.loc[idx]):
            add_item_reason(idx, "missing_or_non_numeric_order_line")
        elif (not math.isfinite(float(order_line_num.loc[idx]))
              or not float(order_line_num.loc[idx]).is_integer()
              or order_line_num.loc[idx] <= 0):
            add_item_reason(idx, "order_line_must_be_positive_integer")
        if row["product_id"] is None:
            add_item_reason(idx, "missing_product_id")
        if row["quantity"] is None or pd.isna(quantity_num.loc[idx]):
            add_item_reason(idx, "missing_or_non_numeric_quantity")
        elif not math.isfinite(float(quantity_num.loc[idx])):
            add_item_reason(idx, "quantity_must_be_finite")
        elif not float(quantity_num.loc[idx]).is_integer():
            add_item_reason(idx, "quantity_must_be_integer")
        elif quantity_num.loc[idx] <= 0:
            add_item_reason(idx, "quantity_must_be_positive")

        raw_price = row["unit_price"]
        price_missing = raw_price is None or pd.isna(raw_price) or str(raw_price).strip() == ""
        if not price_missing:
            price_value = unit_price_num.loc[idx]
            if (pd.isna(price_value) or not math.isfinite(float(price_value)) or price_value <= 0):
                add_item_reason(idx, "invalid_unit_price")

        if row["discount"] is None or pd.isna(discount_num.loc[idx]):
            add_item_reason(idx, "missing_or_non_numeric_discount")
        elif not math.isfinite(float(discount_num.loc[idx])) or not 0 <= discount_num.loc[idx] <= 100:
            add_item_reason(idx, "discount_outside_0_100")

        if row["order_id"] is not None and row["order_id"] not in all_order_ids:
            add_item_reason(idx, "order_header_not_found")
        elif row["order_id"] in quarantined_order_ids:
            add_item_reason(idx, "parent_order_quarantined")

    valid_items = items.loc[~items.index.isin(item_reasons)].copy()
    if valid_items.empty:
        joined = valid_items.copy()
    else:
        joined = valid_items.merge(
            valid_orders[["order_id", "status", "status_normalized", "customer_id", "order_date", "parsed_order_date", "payment_method"]],
            on="order_id", how="left", validate="many_to_one"
        )

    if joined.empty:
        delivered = joined.copy()
        non_delivered = joined.copy()
    else:
        delivered = joined.loc[joined["status_normalized"] == "delivered"].copy()
        non_delivered = joined.loc[joined["status_normalized"] != "delivered"].copy()

    # Price imputation is applied only to otherwise valid Delivered candidates.
    customer_ids, catalog_prices = _load_customer_and_product_ids()
    missing_price_mask = delivered["unit_price"].isna() if not delivered.empty else pd.Series(dtype=bool)
    missing_prices_pending = int(missing_price_mask.sum())
    recoverable = 0
    unrecoverable = 0
    unrecoverable_reasons: dict[int, list[str]] = {}
    delivered["IsPriceImputed"] = False
    for idx in delivered.index[missing_price_mask] if not delivered.empty else []:
        product_id = str(delivered.at[idx, "product_id"])
        catalog_price = catalog_prices.get(product_id)
        try:
            price = float(catalog_price) if catalog_price is not None else None
        except (TypeError, ValueError):
            price = None
        if price is not None and math.isfinite(price) and price > 0:
            delivered.at[idx, "unit_price"] = str(price)
            delivered.at[idx, "IsPriceImputed"] = True
            recoverable += 1
        else:
            unrecoverable_reasons[idx] = ["missing_price_not_recoverable_from_catalog"]
            unrecoverable += 1

    # Preserve unrecoverable rows for quarantine before removing them from fact candidates.
    failed_price_rows = (
        delivered.loc[sorted(unrecoverable_reasons)].copy()
        if unrecoverable_reasons else pd.DataFrame()
    )
    if unrecoverable_reasons:
        delivered = delivered.loc[~delivered.index.isin(unrecoverable_reasons)].copy()
    if not delivered.empty:
        delivered["IsPriceImputed"] = delivered["IsPriceImputed"].astype(bool)
        for column in ("order_line", "quantity", "unit_price", "discount"):
            delivered[column] = pd.to_numeric(delivered[column], errors="raise")
        delivered["order_line"] = delivered["order_line"].astype("int64")

    order_quarantine = _quarantine_frame(orders, order_reasons, orders_path.name, batch_name)
    item_quarantine = _quarantine_frame(items, item_reasons, items_path.name, batch_name)
    if unrecoverable_reasons:
        # These are joined rows with order context plus the original item columns.
        failed_price_rows["source_file"] = items_path.name
        failed_price_rows["batch_name"] = batch_name
        failed_price_rows["quarantine_reason"] = [
            ";".join(unrecoverable_reasons[i]) for i in sorted(unrecoverable_reasons)
        ]
        item_quarantine = pd.concat(
            [item_quarantine, failed_price_rows], ignore_index=True, sort=False
        )

    blank_dates = int(orders["order_date"].isna().sum())
    non_delivered_count = len(non_delivered)
    unknown_customer_ids = set(delivered.get("customer_id", pd.Series(dtype="string")).dropna().astype(str)) - customer_ids
    known_product_ids = set(catalog_prices)
    unknown_product_ids = set(delivered.get("product_id", pd.Series(dtype="string")).dropna().astype(str)) - known_product_ids
    summary = {
        "batch_name": batch_name,
        "orders_rows_read": orders_input_count,
        "orders_exact_duplicates_removed": orders_dupes,
        "orders_quarantined": len(order_quarantine),
        "order_quarantine_reasons": dict(Counter(r for reasons in order_reasons.values() for r in reasons)),
        "order_items_rows_read": items_input_count,
        "order_items_exact_duplicates_removed": items_dupes,
        "order_items_quarantined": len(item_quarantine),
        "order_item_quarantine_reasons": dict(Counter(
            [r for reasons in item_reasons.values() for r in reasons]
            + ["missing_price_not_recoverable_from_catalog"] * unrecoverable
        )),
        "blank_order_dates_use_unknown_date": blank_dates,
        "valid_non_delivered_lines_excluded_from_fact": non_delivered_count,
        "delivered_candidate_lines_before_price_resolution": len(delivered) + unrecoverable,
        "missing_prices_pending_recovery": missing_prices_pending,
        "missing_prices_recoverable_from_catalog": recoverable,
        "missing_prices_unrecoverable": unrecoverable,
        "distinct_unknown_customer_ids_in_delivered_candidates": len(unknown_customer_ids),
        "distinct_unknown_product_ids_in_delivered_candidates": len(unknown_product_ids),
    }
    return BatchResult(batch_name, summary, delivered.reset_index(drop=True),
                       order_quarantine, item_quarantine, non_delivered.reset_index(drop=True))
