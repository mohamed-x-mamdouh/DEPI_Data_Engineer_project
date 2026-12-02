
import json
from pathlib import Path

import pandas as pd


# Project paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "raw"


def read_json_records(file_path):
    """Read a JSON list, including the products wrapper format."""

    with file_path.open(encoding="utf-8") as file:
        data = json.load(file)

    # products.json stores records inside a "products" key
    if isinstance(data, dict) and "products" in data:
        data = data["products"]

    if not isinstance(data, list):
        raise ValueError(f"Expected a list of records in {file_path}")

    return pd.DataFrame(data)


def get_ids(series):
    """Return normalized, non-empty IDs as strings."""

    values = series.astype("string").str.strip()
    return set(values.dropna().loc[lambda x: x.ne("")])


def find_missing_references(child_series, parent_ids):
    """Find rows whose referenced ID does not exist in the parent."""

    values = child_series.astype("string").str.strip().fillna("")

    return values.eq("") | ~values.isin(parent_ids)


# Read files
customers = pd.read_csv(DATA_DIR / "customers.csv", dtype="string")
orders = read_json_records(DATA_DIR / "orders.json")
products = read_json_records(DATA_DIR / "products.json")
order_items = pd.read_csv(DATA_DIR / "order_items.csv", dtype="string")


# 1. Orders -> Customers
customer_ids = get_ids(customers["customer_id"])

missing_customer_mask = find_missing_references(
    orders["customer_id"], customer_ids
)

missing_customer_values = (
    orders.loc[missing_customer_mask, "customer_id"]
    .astype("string")
    .str.strip()
)

missing_customer_ids = set(
    missing_customer_values.dropna()
) - {""}

print("CUSTOMER REFERENCES")
print("Missing rows:", int(missing_customer_mask.sum()))
print("Missing unique IDs:", len(missing_customer_ids))
print("Examples:", sorted(missing_customer_ids)[:10])


# 2. Order Items -> Products
product_ids = get_ids(products["id"])

missing_product_mask = find_missing_references(
    order_items["product_id"], product_ids
)

missing_product_values = (
    order_items.loc[missing_product_mask, "product_id"]
    .astype("string")
    .str.strip()
)

missing_product_ids = set(
    missing_product_values.dropna()
) - {""}

print("\nPRODUCT REFERENCES")
print("Missing rows:", int(missing_product_mask.sum()))
print("Missing unique IDs:", len(missing_product_ids))
print("Examples:", sorted(missing_product_ids)[:10])


# 3. Order Items -> Orders
order_ids = get_ids(orders["order_id"])

missing_order_mask = find_missing_references(
    order_items["order_id"], order_ids
)

missing_order_values = (
    order_items.loc[missing_order_mask, "order_id"]
    .astype("string")
    .str.strip()
)

missing_order_ids = set(
    missing_order_values.dropna()
) - {""}

print("\nORDER REFERENCES")
print("Missing rows:", int(missing_order_mask.sum()))
print("Missing unique IDs:", len(missing_order_ids))
print("Examples:", sorted(missing_order_ids)[:10])
