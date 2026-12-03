"""Load Customer, Product, and Date dimensions into SQL Server.

Run from the project root:
    python etl/load_dimensions.py --dry-run
    python etl/load_dimensions.py

The script never modifies files under data/raw. It is safe to re-run:
- customers/products are inserted when absent and updated by their source IDs;
- dates are inserted only when their DateKey is absent;
- Unknown dimension members with key 0 are preserved.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import text

from database import get_engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
BATCH_DIR = RAW_DIR / "batches"
API_PRODUCTS_FILE = RAW_DIR / "api" / "products.json"
CUSTOMERS_FILE = RAW_DIR / "customers.csv"
CUSTOMER_UPDATES_FILE = RAW_DIR / "customers_update.csv"

CUSTOMER_ATTRIBUTES = [
    "FirstName",
    "LastName",
    "Email",
    "Phone",
    "City",
    "Country",
    "SignupDate",
]

COUNTRY_ALIASES = {
    "eg": "Egypt",
    "egypt": "Egypt",
    "de": "Germany",
    "germany": "Germany",
    "ksa": "Saudi Arabia",
    "saudi arabia": "Saudi Arabia",
    "uae": "United Arab Emirates",
    "united arab emirates": "United Arab Emirates",
    "usa": "United States",
    "us": "United States",
    "united states": "United States",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
LOGGER = logging.getLogger("load_dimensions")


def clean_optional_text(value: Any) -> str | None:
    """Trim source text and convert empty values to None for SQL NULL."""
    if value is None or pd.isna(value):
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


def normalize_country(value: Any) -> str | None:
    cleaned = clean_optional_text(value)
    if cleaned is None:
        return None
    return COUNTRY_ALIASES.get(cleaned.casefold(), cleaned)


def parse_signup_date(value: Any) -> date | None:
    cleaned = clean_optional_text(value)
    if cleaned is None:
        return None
    parsed = pd.to_datetime(cleaned, format="%Y-%m-%d", errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"Invalid customer signup_date: {cleaned!r}")
    return parsed.date()


def to_decimal(value: Any, field_name: str) -> Decimal | None:
    if value is None or pd.isna(value):
        return None
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal value for {field_name}: {value!r}") from exc


def prepare_customers() -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Read, clean, deduplicate, and apply Type 1 customer updates in memory."""
    for path in (CUSTOMERS_FILE, CUSTOMER_UPDATES_FILE):
        if not path.is_file():
            raise FileNotFoundError(f"Required customer source not found: {path}")

    base = pd.read_csv(CUSTOMERS_FILE, dtype="string", keep_default_na=True)
    updates = pd.read_csv(CUSTOMER_UPDATES_FILE, dtype="string", keep_default_na=True)

    base_raw_rows = len(base)
    update_raw_rows = len(updates)
    base = base.drop_duplicates().copy()
    updates = updates.drop_duplicates().copy()

    required_base = {
        "customer_id", "first_name", "last_name", "email",
        "phone", "city", "country", "signup_date",
    }
    required_updates = required_base | {"updated_at"}
    if not required_base.issubset(base.columns):
        raise ValueError(f"customers.csv missing columns: {sorted(required_base - set(base.columns))}")
    if not required_updates.issubset(updates.columns):
        raise ValueError(
            "customers_update.csv missing columns: "
            f"{sorted(required_updates - set(updates.columns))}"
        )

    for frame in (base, updates):
        frame["customer_id"] = frame["customer_id"].map(clean_optional_text)
        if frame["customer_id"].isna().any():
            raise ValueError("Customer source contains a missing customer_id.")

    if base["customer_id"].duplicated().any():
        raise ValueError("Conflicting duplicate customer_id values remain after exact deduplication.")
    if updates["customer_id"].duplicated().any():
        raise ValueError("Duplicate customer update IDs remain after exact deduplication; review update ordering.")

    base_ids = set(base["customer_id"])
    unknown_update_ids = sorted(set(updates["customer_id"]) - base_ids)
    if unknown_update_ids:
        raise ValueError(
            "Customer updates reference IDs absent from the base customer file: "
            f"{unknown_update_ids[:10]}"
        )

    text_columns = ["first_name", "last_name", "email", "phone", "city", "country"]
    for frame in (base, updates):
        for column in text_columns:
            frame[column] = frame[column].map(clean_optional_text)
        frame["signup_date"] = frame["signup_date"].map(parse_signup_date)

    updates["updated_at_parsed"] = pd.to_datetime(
        updates["updated_at"], errors="coerce", utc=True
    )
    if updates["updated_at_parsed"].isna().any():
        raise ValueError("One or more customer updates have invalid updated_at values.")

    # All update IDs are unique in the inspected source. Sorting still makes the
    # latest-update rule explicit and protects future extensions of this loader.
    updates = updates.sort_values("updated_at_parsed")

    merged = base.set_index("customer_id").copy()
    update_indexed = updates.set_index("customer_id")
    for column in [*text_columns, "signup_date"]:
        non_null_updates = update_indexed[column].dropna()
        merged.loc[non_null_updates.index, column] = non_null_updates

    merged = merged.reset_index()
    merged["country"] = merged["country"].map(normalize_country)

    records: list[dict[str, Any]] = []
    for row in merged.to_dict(orient="records"):
        records.append(
            {
                "CustomerID": row["customer_id"],
                "FirstName": row["first_name"],
                "LastName": row["last_name"],
                "Email": row["email"],
                "Phone": row["phone"],
                "City": row["city"],
                "Country": row["country"],
                "SignupDate": row["signup_date"],
            }
        )

    stats = {
        "base_rows_read": base_raw_rows,
        "base_exact_duplicates_removed": base_raw_rows - len(base),
        "update_rows_read": update_raw_rows,
        "update_exact_duplicates_removed": update_raw_rows - len(updates),
        "customer_records_prepared": len(records),
    }
    return records, stats


def prepare_products() -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Read products from the saved DummyJSON API response."""
    if not API_PRODUCTS_FILE.is_file():
        raise FileNotFoundError(
            f"API extract not found: {API_PRODUCTS_FILE}. Run etl/extract.py first."
        )

    with API_PRODUCTS_FILE.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    products = payload.get("products") if isinstance(payload, dict) else None
    total = payload.get("total") if isinstance(payload, dict) else None
    if not isinstance(products, list) or not isinstance(total, int):
        raise ValueError("Invalid DummyJSON products response structure.")
    if len(products) != total:
        raise ValueError(f"API product count mismatch: {len(products)} received, {total} expected.")

    records: list[dict[str, Any]] = []
    product_ids: set[str] = set()
    for product in products:
        product_id = clean_optional_text(product.get("id"))
        if product_id is None:
            raise ValueError("API product is missing its ID.")
        if product_id in product_ids:
            raise ValueError(f"Duplicate API product ID: {product_id}")
        product_ids.add(product_id)

        product_name = clean_optional_text(product.get("title"))
        if product_name is None:
            raise ValueError(f"API product {product_id} is missing its title.")

        description = clean_optional_text(product.get("description"))
        if description is not None and len(description) > 500:
            raise ValueError(f"Product {product_id} description exceeds NVARCHAR(500).")

        records.append(
            {
                "ProductID": product_id,
                "ProductName": product_name,
                "Brand": clean_optional_text(product.get("brand")),
                "Category": clean_optional_text(product.get("category")),
                "Description": description,
                "SKU": clean_optional_text(product.get("sku")),
                "CatalogPrice": to_decimal(product.get("price"), "price"),
                "DiscountPercentage": to_decimal(
                    product.get("discountPercentage"), "discountPercentage"
                ),
                "Rating": to_decimal(product.get("rating"), "rating"),
                "Stock": int(product["stock"]) if product.get("stock") is not None else None,
            }
        )

    stats = {
        "api_total": total,
        "unique_product_ids": len(product_ids),
        "products_prepared": len(records),
    }
    return records, stats


def parse_order_date(value: Any, source_file: Path) -> date | None:
    """Parse the two approved order date formats; blank means Unknown Date."""
    cleaned = clean_optional_text(value)
    if cleaned is None:
        return None

    for date_format in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, date_format).date()
        except ValueError:
            continue

    raise ValueError(
        f"Unparseable non-empty order_date {cleaned!r} in {source_file.name}."
    )


def prepare_dates() -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Build a continuous calendar over valid dates in the 47 order batches."""
    if not BATCH_DIR.is_dir():
        raise FileNotFoundError(f"Batch folder not found: {BATCH_DIR}")

    order_files = sorted(BATCH_DIR.glob("orders_*.json"))
    if len(order_files) != 47:
        raise ValueError(f"Expected 47 order batch files, found {len(order_files)}.")

    valid_dates: list[date] = []
    blank_dates = 0
    records_read = 0

    for path in order_files:
        with path.open("r", encoding="utf-8") as file:
            rows = json.load(file)
        if not isinstance(rows, list):
            raise ValueError(f"Expected a JSON list in {path.name}.")

        for row in rows:
            records_read += 1
            order_date = parse_order_date(row.get("order_date"), path)
            if order_date is None:
                blank_dates += 1
            else:
                valid_dates.append(order_date)

    if not valid_dates:
        raise ValueError("No valid order dates found in the monthly batches.")

    start_date = min(valid_dates)
    end_date = max(valid_dates)
    calendar = pd.date_range(start=start_date, end=end_date, freq="D")

    records: list[dict[str, Any]] = []
    for timestamp in calendar:
        current = timestamp.date()
        weekday = current.weekday()  # Monday=0, Sunday=6
        records.append(
            {
                "DateKey": int(current.strftime("%Y%m%d")),
                "FullDate": current,
                "DayNumber": current.day,
                "MonthNumber": current.month,
                "MonthName": current.strftime("%B"),
                "QuarterNumber": ((current.month - 1) // 3) + 1,
                "YearNumber": current.year,
                "DayOfWeekNumber": weekday + 1,  # Monday=1, Sunday=7
                "DayName": current.strftime("%A"),
                # Generic Saturday/Sunday weekend convention; no country-specific holidays.
                "IsWeekend": weekday in (5, 6),
            }
        )

    stats = {
        "order_batches_read": len(order_files),
        "order_records_read": records_read,
        "blank_order_dates": blank_dates,
        "calendar_start": int(start_date.strftime("%Y%m%d")),
        "calendar_end": int(end_date.strftime("%Y%m%d")),
        "calendar_days_prepared": len(records),
    }
    return records, stats


def load_customer_dimension(connection, records: list[dict[str, Any]]) -> tuple[int, int]:
    existing_ids = set(
        connection.execute(
            text("SELECT CustomerID FROM dw.Dim_Customer WHERE CustomerID IS NOT NULL")
        ).scalars().all()
    )

    update_sql = text(
        """
        UPDATE dw.Dim_Customer
        SET FirstName = COALESCE(:FirstName, FirstName),
            LastName = COALESCE(:LastName, LastName),
            Email = COALESCE(:Email, Email),
            Phone = COALESCE(:Phone, Phone),
            City = COALESCE(:City, City),
            Country = COALESCE(:Country, Country),
            SignupDate = COALESCE(:SignupDate, SignupDate)
        WHERE CustomerID = :CustomerID
        """
    )
    insert_sql = text(
        """
        INSERT INTO dw.Dim_Customer
        (CustomerID, FirstName, LastName, Email, Phone, City, Country, SignupDate)
        VALUES
        (:CustomerID, :FirstName, :LastName, :Email, :Phone, :City, :Country, :SignupDate)
        """
    )

    existing_records = [row for row in records if row["CustomerID"] in existing_ids]
    new_records = [row for row in records if row["CustomerID"] not in existing_ids]
    if existing_records:
        connection.execute(update_sql, existing_records)
    if new_records:
        connection.execute(insert_sql, new_records)
    return len(new_records), len(existing_records)


def load_product_dimension(connection, records: list[dict[str, Any]]) -> tuple[int, int]:
    existing_ids = set(
        connection.execute(
            text("SELECT ProductID FROM dw.Dim_Product WHERE ProductID IS NOT NULL")
        ).scalars().all()
    )

    columns = [
        "ProductName", "Brand", "Category", "Description", "SKU",
        "CatalogPrice", "DiscountPercentage", "Rating", "Stock",
    ]
    set_clause = ",\n            ".join(f"{column} = :{column}" for column in columns)
    update_sql = text(
        f"UPDATE dw.Dim_Product SET {set_clause} WHERE ProductID = :ProductID"
    )
    insert_sql = text(
        """
        INSERT INTO dw.Dim_Product
        (ProductID, ProductName, Brand, Category, Description, SKU,
         CatalogPrice, DiscountPercentage, Rating, Stock)
        VALUES
        (:ProductID, :ProductName, :Brand, :Category, :Description, :SKU,
         :CatalogPrice, :DiscountPercentage, :Rating, :Stock)
        """
    )

    existing_records = [row for row in records if row["ProductID"] in existing_ids]
    new_records = [row for row in records if row["ProductID"] not in existing_ids]
    if existing_records:
        connection.execute(update_sql, existing_records)
    if new_records:
        connection.execute(insert_sql, new_records)
    return len(new_records), len(existing_records)


def load_date_dimension(connection, records: list[dict[str, Any]]) -> tuple[int, int]:
    existing_keys = set(
        connection.execute(text("SELECT DateKey FROM dw.Dim_Date")).scalars().all()
    )
    new_records = [row for row in records if row["DateKey"] not in existing_keys]

    insert_sql = text(
        """
        INSERT INTO dw.Dim_Date
        (DateKey, FullDate, DayNumber, MonthNumber, MonthName,
         QuarterNumber, YearNumber, DayOfWeekNumber, DayName, IsWeekend)
        VALUES
        (:DateKey, :FullDate, :DayNumber, :MonthNumber, :MonthName,
         :QuarterNumber, :YearNumber, :DayOfWeekNumber, :DayName, :IsWeekend)
        """
    )
    if new_records:
        connection.execute(insert_sql, new_records)
    return len(new_records), len(records) - len(new_records)


def verify_dimension_counts(
    connection, expected_counts: dict[str, int]
) -> dict[str, int]:
    counts = {}
    for table, key_column in (
        ("Dim_Customer", "CustomerKey"),
        ("Dim_Product", "ProductKey"),
        ("Dim_Date", "DateKey"),
    ):
        count = connection.execute(
            text(f"SELECT COUNT(*) FROM dw.{table}")
        ).scalar_one()
        unknown = connection.execute(
            text(f"SELECT COUNT(*) FROM dw.{table} WHERE {key_column} = 0")
        ).scalar_one()
        if unknown != 1:
            raise RuntimeError(f"Expected exactly one Unknown member in {table}; found {unknown}.")
        if int(count) != expected_counts[table]:
            raise RuntimeError(
                f"Unexpected row count in {table}: found {count}, "
                f"expected {expected_counts[table]}."
            )
        counts[table] = int(count)
    return counts


def run(dry_run: bool = False) -> None:
    customer_records, customer_stats = prepare_customers()
    product_records, product_stats = prepare_products()
    date_records, date_stats = prepare_dates()

    LOGGER.info("Customer preparation: %s", customer_stats)
    LOGGER.info("Product preparation: %s", product_stats)
    LOGGER.info("Date preparation: %s", date_stats)

    if dry_run:
        LOGGER.info("DRY RUN: no SQL Server changes were made.")
        return

    engine = get_engine()
    try:
        with engine.begin() as connection:
            customer_inserted, customer_updated = load_customer_dimension(
                connection, customer_records
            )
            product_inserted, product_updated = load_product_dimension(
                connection, product_records
            )
            date_inserted, date_existing = load_date_dimension(
                connection, date_records
            )
            expected_counts = {
                "Dim_Customer": len(customer_records) + 1,
                "Dim_Product": len(product_records) + 1,
                "Dim_Date": len(date_records) + 1,
            }
            counts = verify_dimension_counts(connection, expected_counts)

        LOGGER.info(
            "Customer dimension: inserted=%s, updated=%s, total=%s",
            customer_inserted, customer_updated, counts["Dim_Customer"]
        )
        LOGGER.info(
            "Product dimension: inserted=%s, updated=%s, total=%s",
            product_inserted, product_updated, counts["Dim_Product"]
        )
        LOGGER.info(
            "Date dimension: inserted=%s, already_present=%s, total=%s",
            date_inserted, date_existing, counts["Dim_Date"]
        )
        LOGGER.info("All three dimensions loaded and verified successfully.")
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load E-Commerce DWH dimensions.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Prepare and validate dimension records without writing to SQL Server.",
    )
    args = parser.parse_args()

    try:
        run(dry_run=args.dry_run)
    except Exception as exc:
        LOGGER.exception("Dimension loading failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
