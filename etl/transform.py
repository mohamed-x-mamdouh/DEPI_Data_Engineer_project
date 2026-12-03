"""Transform one validated batch into Fact_Sales-ready rows (no writes)."""
from __future__ import annotations

import argparse
import logging
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import pandas as pd
from sqlalchemy import text

try:  # Support both `python etl/transform.py` and package imports.
    from .batch_processing import BatchResult, prepare_batch
    from .database import get_engine
except ImportError:  # Direct script execution from the project root.
    from batch_processing import BatchResult, prepare_batch
    from database import get_engine

LOGGER = logging.getLogger("fact_transform")
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
CENT = Decimal("0.01")
FACT_COLUMNS = [
    "Order_ID", "Order_Line", "SourceCustomerID", "SourceProductID", "PaymentMethod",
    "CustomerKey", "ProductKey", "DateKey", "Quantity", "UnitPrice",
    "DiscountPercent", "GrossSales", "DiscountAmount", "NetSales", "IsPriceImputed",
]


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def load_dimension_maps() -> tuple[dict[str, int], dict[str, int], dict[Any, int]]:
    """Read surrogate-key lookups from the already-loaded dimensions."""
    engine = get_engine()
    try:
        with engine.connect() as conn:
            customers = conn.execute(text(
                "SELECT CustomerID, CustomerKey FROM dw.Dim_Customer WHERE CustomerID IS NOT NULL"
            )).all()
            products = conn.execute(text(
                "SELECT ProductID, ProductKey FROM dw.Dim_Product WHERE ProductID IS NOT NULL"
            )).all()
            dates = conn.execute(text(
                "SELECT FullDate, DateKey FROM dw.Dim_Date WHERE FullDate IS NOT NULL"
            )).all()
        return (
            {str(row.CustomerID): int(row.CustomerKey) for row in customers},
            {str(row.ProductID): int(row.ProductKey) for row in products},
            {row.FullDate: int(row.DateKey) for row in dates},
        )
    finally:
        engine.dispose()


def build_fact_dataframe(
    result: BatchResult,
    customer_map: dict[str, int],
    product_map: dict[str, int],
    date_map: dict[Any, int],
) -> pd.DataFrame:
    """Build rows matching dw.Fact_Sales without writing them to SQL Server."""
    frame = result.fact_candidates.copy()
    if frame.empty:
        return pd.DataFrame(columns=FACT_COLUMNS)

    frame["CustomerKey"] = frame["customer_id"].map(customer_map).fillna(0).astype("int64")
    frame["ProductKey"] = frame["product_id"].map(product_map).fillna(0).astype("int64")

    def normalize_date_key(value: Any) -> int:
        if value is None or pd.isna(value):
            return 0
        if isinstance(value, pd.Timestamp):
            value = value.date()
        elif isinstance(value, datetime):
            value = value.date()
        if not isinstance(value, date):
            raise ValueError(f"Unexpected parsed order date type: {type(value).__name__}")
        return int(date_map.get(value, 0))

    frame["DateKey"] = frame["parsed_order_date"].map(normalize_date_key).astype("int64")

    fact_rows: list[dict[str, Any]] = []
    for row in frame.to_dict(orient="records"):
        quantity = money(row["quantity"])
        unit_price = money(row["unit_price"])
        discount_percent = money(row["discount"])
        gross = (quantity * unit_price).quantize(CENT, rounding=ROUND_HALF_UP)
        discount_amount = (gross * discount_percent / Decimal("100")).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        net = (gross - discount_amount).quantize(CENT, rounding=ROUND_HALF_UP)
        fact_rows.append({
            "Order_ID": str(row["order_id"]),
            "Order_Line": int(row["order_line"]),
            "SourceCustomerID": str(row["customer_id"]),
            "SourceProductID": str(row["product_id"]),
            "PaymentMethod": row.get("payment_method"),
            "CustomerKey": int(row["CustomerKey"]),
            "ProductKey": int(row["ProductKey"]),
            "DateKey": int(row["DateKey"]),
            "Quantity": quantity,
            "UnitPrice": unit_price,
            "DiscountPercent": discount_percent,
            "GrossSales": gross,
            "DiscountAmount": discount_amount,
            "NetSales": net,
            "IsPriceImputed": bool(row.get("IsPriceImputed", False)),
        })

    fact = pd.DataFrame(fact_rows, columns=FACT_COLUMNS)
    if fact.duplicated(subset=["Order_ID", "Order_Line"]).any():
        raise ValueError("Transformed fact contains duplicate (Order_ID, Order_Line) keys.")
    if (fact["Quantity"] <= 0).any() or (fact["UnitPrice"] <= 0).any():
        raise ValueError("Transformed fact contains non-positive quantity or unit price.")
    if not fact["DiscountPercent"].between(0, 100).all():
        raise ValueError("Transformed fact contains discount outside 0..100.")
    if fact[["Order_ID", "SourceCustomerID", "SourceProductID"]].isna().any().any():
        raise ValueError("Fact source business identifiers cannot be NULL.")
    return fact


def transform_batch(batch_name: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    result = prepare_batch(batch_name)
    customer_map, product_map, date_map = load_dimension_maps()
    fact = build_fact_dataframe(result, customer_map, product_map, date_map)

    summary = dict(result.summary)
    summary.update({
        "fact_rows_ready": len(fact),
        "unknown_customer_fact_rows": int((fact["CustomerKey"] == 0).sum()) if not fact.empty else 0,
        "unknown_product_fact_rows": int((fact["ProductKey"] == 0).sum()) if not fact.empty else 0,
        "unknown_date_fact_rows": int((fact["DateKey"] == 0).sum()) if not fact.empty else 0,
        "price_imputed_fact_rows": int(fact["IsPriceImputed"].sum()) if not fact.empty else 0,
        "gross_sales_total": str(sum(fact["GrossSales"], Decimal("0.00"))) if not fact.empty else "0.00",
        "discount_amount_total": str(sum(fact["DiscountAmount"], Decimal("0.00"))) if not fact.empty else "0.00",
        "net_sales_total": str(sum(fact["NetSales"], Decimal("0.00"))) if not fact.empty else "0.00",
    })
    return fact, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare Fact_Sales rows for one batch without loading them.")
    parser.add_argument("--batch", default="2023_01", help="Batch suffix, e.g. 2023_01 or unknown")
    args = parser.parse_args()
    fact, summary = transform_batch(args.batch)
    LOGGER.info("Transformation completed for batch: %s", args.batch)
    for key, value in summary.items():
        LOGGER.info("%s: %s", key, value)
    LOGGER.info("No SQL Server rows or source files were modified.")


if __name__ == "__main__":
    main()
