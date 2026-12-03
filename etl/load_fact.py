"""Load one transformed order batch into dw.Fact_Sales safely.

The loader is idempotent at the batch and fact-row levels:
- batches already marked Success are skipped;
- the unique (Order_ID, Order_Line) key is checked before insertion;
- fact inserts and the Success batch-log update share one SQL transaction.

Quarantine records are written to data/quarantine/<batch_name>/.
"""
from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import bindparam, text

try:
    from .batch_processing import prepare_batch
    from .database import get_engine
    from .transform import build_fact_dataframe, load_dimension_maps
except ImportError:  # Support: python etl/load_fact.py from project root
    from batch_processing import prepare_batch
    from database import get_engine
    from transform import build_fact_dataframe, load_dimension_maps


PROJECT_ROOT = Path(__file__).resolve().parents[1]
QUARANTINE_ROOT = PROJECT_ROOT / "data" / "quarantine"
LOGGER = logging.getLogger("fact_loader")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)

FACT_INSERT_SQL = text(
    """
    INSERT INTO dw.Fact_Sales
    (
        Order_ID, Order_Line, SourceCustomerID, SourceProductID, PaymentMethod,
        CustomerKey, ProductKey, DateKey, Quantity, UnitPrice,
        DiscountPercent, GrossSales, DiscountAmount, NetSales, IsPriceImputed
    )
    VALUES
    (
        :Order_ID, :Order_Line, :SourceCustomerID, :SourceProductID, :PaymentMethod,
        :CustomerKey, :ProductKey, :DateKey, :Quantity, :UnitPrice,
        :DiscountPercent, :GrossSales, :DiscountAmount, :NetSales, :IsPriceImputed
    )
    """
)

def validate_batch_name(batch_name: str) -> None:
    if not re.fullmatch(r"(?:\d{4}_\d{2}|unknown)", batch_name):
        raise ValueError(
            "Invalid batch name. Use YYYY_MM (for example 2023_01) or unknown."
        )


def start_batch_log(engine, batch_name: str) -> bool:
    """Create/reset a batch-log row. Return False when already successful."""
    orders_file = f"orders_{batch_name}.json"
    items_file = f"order_items_{batch_name}.csv"

    with engine.begin() as conn:
        existing_status = conn.execute(
            text("SELECT Status FROM etl.ETL_Batch_Log WHERE BatchName = :batch"),
            {"batch": batch_name},
        ).scalar_one_or_none()

        if existing_status == "Success":
            return False

        if existing_status is None:
            conn.execute(
                text(
                    """
                    INSERT INTO etl.ETL_Batch_Log
                    (BatchName, OrdersFile, OrderItemsFile, Status,
                     OrdersRowsRead, OrderItemsRowsRead, RowsInserted,
                     RowsQuarantined, RowsSkipped, StartedAtUtc,
                     CompletedAtUtc, ErrorMessage)
                    VALUES
                    (:BatchName, :OrdersFile, :OrderItemsFile, 'Processing',
                     0, 0, 0, 0, 0, SYSUTCDATETIME(), NULL, NULL)
                    """
                ),
                {
                    "BatchName": batch_name,
                    "OrdersFile": orders_file,
                    "OrderItemsFile": items_file,
                },
            )
        else:
            conn.execute(
                text(
                    """
                    UPDATE etl.ETL_Batch_Log
                    SET Status = 'Processing',
                        OrdersFile = :OrdersFile,
                        OrderItemsFile = :OrderItemsFile,
                        OrdersRowsRead = 0,
                        OrderItemsRowsRead = 0,
                        RowsInserted = 0,
                        RowsQuarantined = 0,
                        RowsSkipped = 0,
                        StartedAtUtc = SYSUTCDATETIME(),
                        CompletedAtUtc = NULL,
                        ErrorMessage = NULL
                    WHERE BatchName = :BatchName
                    """
                ),
                {
                    "BatchName": batch_name,
                    "OrdersFile": orders_file,
                    "OrderItemsFile": items_file,
                },
            )

    return True


def _to_python_value(value: Any) -> Any:
    """Convert Pandas/numpy scalar values to DBAPI-friendly Python values."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def fact_records_for_insert(fact: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {column: _to_python_value(value) for column, value in row.items()}
        for row in fact.to_dict(orient="records")
    ]


def write_quarantine_files(batch_name: str, order_quarantine: pd.DataFrame,
                           item_quarantine: pd.DataFrame) -> tuple[Path, Path]:
    """Write deterministic per-batch quarantine CSV files without touching raw data."""
    batch_dir = QUARANTINE_ROOT / batch_name
    batch_dir.mkdir(parents=True, exist_ok=True)

    outputs = [
        (batch_dir / "invalid_orders.csv", order_quarantine),
        (batch_dir / "invalid_order_items.csv", item_quarantine),
    ]
    final_paths: list[Path] = []

    for path, frame in outputs:
        temp_path = path.with_suffix(path.suffix + ".tmp")
        frame.to_csv(temp_path, index=False, encoding="utf-8-sig")
        temp_path.replace(path)
        final_paths.append(path)

    return final_paths[0], final_paths[1]


def existing_fact_keys(conn, order_ids: list[str]) -> set[tuple[str, int]]:
    if not order_ids:
        return set()

    stmt = text(
        """
        SELECT Order_ID, Order_Line
        FROM dw.Fact_Sales
        WHERE Order_ID IN :order_ids
        """
    ).bindparams(bindparam("order_ids", expanding=True))

    rows = conn.execute(stmt, {"order_ids": order_ids}).all()
    return {(str(row.Order_ID), int(row.Order_Line)) for row in rows}


def mark_batch_failed(engine, batch_name: str, error: BaseException,
                      summary: dict[str, Any] | None = None) -> None:
    summary = summary or {}
    message = f"{type(error).__name__}: {error}"
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE etl.ETL_Batch_Log
                SET Status = 'Failed',
                    OrdersRowsRead = :OrdersRowsRead,
                    OrderItemsRowsRead = :OrderItemsRowsRead,
                    RowsQuarantined = :RowsQuarantined,
                    RowsSkipped = :RowsSkipped,
                    CompletedAtUtc = SYSUTCDATETIME(),
                    ErrorMessage = :ErrorMessage
                WHERE BatchName = :BatchName
                """
            ),
            {
                "BatchName": batch_name,
                "OrdersRowsRead": int(summary.get("orders_rows_read", 0)),
                "OrderItemsRowsRead": int(summary.get("order_items_rows_read", 0)),
                "RowsQuarantined": int(summary.get("orders_quarantined", 0))
                + int(summary.get("order_items_quarantined", 0)),
                "RowsSkipped": int(summary.get("valid_non_delivered_lines_excluded_from_fact", 0)),
                "ErrorMessage": message[:4000],
            },
        )


def load_batch(batch_name: str) -> dict[str, Any]:
    validate_batch_name(batch_name)
    engine = get_engine()
    summary: dict[str, Any] = {}

    try:
        should_process = start_batch_log(engine, batch_name)
        if not should_process:
            LOGGER.info("Batch %s is already marked Success; skipping.", batch_name)
            return {"batch_name": batch_name, "status": "Skipped (already Success)"}

        LOGGER.info("Preparing batch %s", batch_name)
        batch_result = prepare_batch(batch_name)
        summary = dict(batch_result.summary)

        customer_map, product_map, date_map = load_dimension_maps()
        fact = build_fact_dataframe(batch_result, customer_map, product_map, date_map)
        records = fact_records_for_insert(fact)

        order_q_path, item_q_path = write_quarantine_files(
            batch_name,
            batch_result.order_quarantine,
            batch_result.item_quarantine,
        )
        quarantine_count = (
            len(batch_result.order_quarantine) + len(batch_result.item_quarantine)
        )
        non_delivered_count = int(
            summary.get("valid_non_delivered_lines_excluded_from_fact", 0)
        )

        # Fact inserts and marking the batch Success are atomic.
        with engine.begin() as conn:
            order_ids = sorted({record["Order_ID"] for record in records})
            existing_keys = existing_fact_keys(conn, order_ids)
            new_records = [
                record for record in records
                if (record["Order_ID"], int(record["Order_Line"])) not in existing_keys
            ]

            if new_records:
                conn.execute(FACT_INSERT_SQL, new_records)

            rows_inserted = len(new_records)
            rows_skipped = non_delivered_count + (len(records) - rows_inserted)

            update_values = {
                "BatchName": batch_name,
                "Status": "Success",
                "OrdersRowsRead": int(summary.get("orders_rows_read", 0)),
                "OrderItemsRowsRead": int(summary.get("order_items_rows_read", 0)),
                "RowsInserted": rows_inserted,
                "RowsQuarantined": quarantine_count,
                "RowsSkipped": rows_skipped,
            }
            conn.execute(
                text(
                    """
                    UPDATE etl.ETL_Batch_Log
                    SET Status = :Status,
                        OrdersRowsRead = :OrdersRowsRead,
                        OrderItemsRowsRead = :OrderItemsRowsRead,
                        RowsInserted = :RowsInserted,
                        RowsQuarantined = :RowsQuarantined,
                        RowsSkipped = :RowsSkipped,
                        CompletedAtUtc = SYSUTCDATETIME(),
                        ErrorMessage = NULL
                    WHERE BatchName = :BatchName
                    """
                ),
                update_values,
            )

        summary.update({
            "fact_rows_ready": len(records),
            "rows_inserted": rows_inserted,
            "rows_skipped": rows_skipped,
            "rows_quarantined": quarantine_count,
            "invalid_orders_file": str(order_q_path.relative_to(PROJECT_ROOT)),
            "invalid_order_items_file": str(item_q_path.relative_to(PROJECT_ROOT)),
        })
        LOGGER.info("Batch %s loaded successfully", batch_name)
        for key, value in summary.items():
            LOGGER.info("%s: %s", key, value)
        return {"batch_name": batch_name, "status": "Success", **summary}

    except Exception as error:
        LOGGER.exception("Batch %s failed", batch_name)
        try:
            mark_batch_failed(engine, batch_name, error, summary)
        except Exception:
            LOGGER.exception("Could not update ETL_Batch_Log to Failed")
        raise
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate, transform, quarantine, and load one batch into Fact_Sales."
    )
    parser.add_argument("--batch", required=True, help="Batch suffix, e.g. 2023_01 or unknown")
    args = parser.parse_args()
    load_batch(args.batch)


if __name__ == "__main__":
    main()
