
import json
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data" / "raw"


def read_json_records(filename):
    with open(DATA_DIR / filename, encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, dict) and "products" in data:
        data = data["products"]

    return pd.DataFrame(data)


# Read data
orders = read_json_records("orders.json")
items = pd.read_csv(DATA_DIR / "order_items.csv", dtype="string")
products = read_json_records("products.json")

# Remove exact duplicate rows for this investigation only.
# Original raw files remain unchanged.
orders = orders.drop_duplicates()
items = items.drop_duplicates()

# Convert quantity to numeric for analysis
items["quantity_num"] = pd.to_numeric(
    items["quantity"], errors="coerce"
)

# Normalize status for grouping
orders["status_normalized"] = (
    orders["status"].astype("string").str.strip().str.lower()
)

# 1. Investigate negative quantities
negative_items = items[items["quantity_num"] < 0].copy()

negative_with_status = negative_items.merge(
    orders[["order_id", "status_normalized"]],
    on="order_id",
    how="left"
)

print("NEGATIVE QUANTITIES")
print("Total rows:", len(negative_items))
print("\nBy order status:")
print(negative_with_status["status_normalized"].value_counts(dropna=False))

print("\nExamples:")
print(
    negative_with_status[
        ["order_id", "order_line", "product_id",
         "quantity", "status_normalized"]
    ].head(15).to_string(index=False)
)



# 2. Investigate missing prices

items["unit_price_num"] = pd.to_numeric(
    items["unit_price"], errors="coerce"
)

missing_prices = items[
    items["unit_price_num"].isna()
].copy()

# Normalize product IDs to the same data type
missing_prices["product_id"] = (
    missing_prices["product_id"]
    .astype("string")
    .str.strip()
)

products["id"] = (
    products["id"]
    .astype("string")
    .str.strip()
)

# Match missing prices with the product catalog
price_comparison = missing_prices.merge(
    products[["id", "title", "price"]],
    left_on="product_id",
    right_on="id",
    how="left",
    validate="many_to_one"
)

found = price_comparison["title"].notna().sum()
not_found = price_comparison["title"].isna().sum()

print("\n\nMISSING UNIT PRICES")
print("Total rows:", len(missing_prices))
print("Product found in catalog:", found)
print("Product not found in catalog:", not_found)

print("\nExamples:")
print(
    price_comparison[
        ["order_id", "product_id", "unit_price", "title", "price"]
    ].head(15).to_string(index=False)
)
