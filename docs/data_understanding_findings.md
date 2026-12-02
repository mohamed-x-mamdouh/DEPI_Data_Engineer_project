# Data Understanding & Profiling – Findings

**Project:** E-Commerce Data Integration & Analytics Pipeline  
**Stage:** Data Understanding & Profiling  
**Status:** Initial profiling and exploratory investigation completed; no source data has been modified.

## 1. Purpose

The purpose of this stage is to understand the supplied raw e-commerce data before defining cleaning rules, designing the warehouse, or implementing ETL transformations. The investigation identifies dataset structure, missing values, duplicates, data-type issues, and broken references between datasets.

## 2. Input datasets

The investigation used the following files from `data/raw/`:

| File | Rows | Columns | Description inferred from its fields |
|---|---:|---:|---|
| `products.json` | 194 | 7 | Product catalog |
| `customers.csv` | 3,855 | 8 | Customer records |
| `customers_update.csv` | 302 | 9 | Updated customer records, including `updated_at` |
| `orders.json` | 19,615 | 5 | Order headers |
| `order_items.csv` | 34,016 | 6 | Product lines belonging to orders |

The `batches/` directory contains 47 order batch files and 47 order-item batch files. Their row totals match the corresponding main files (19,615 orders and 34,016 order items). Therefore, the main files and their batch partitions must not both be loaded as independent copies in the same pipeline run.

## 3. Methodology and reproducibility

The analysis was performed with Python and Pandas using three scripts:

1. `profile_raw_data.py` – inspected file sizes, columns, Pandas data types, missing values, distinct values, exact duplicate rows, duplicate business keys, date formats, negative quantities, and batch totals.
2. `explore_relationships.py` – compared ID sets across datasets to find references that do not have a matching parent record.
3. `inspect_data_issues.py` – investigated negative quantities by order status and compared missing order-item prices with the product catalog.

Example commands (run from the project root with the project virtual environment activated):

```powershell
python profile_raw_data.py .\data\raw --out .\docs\data_profile.md
python explore_relationships.py
python inspect_data_issues.py
```

Key techniques used:

- `DataFrame.shape`, `DataFrame.dtypes`, `DataFrame.info()` – dataset dimensions and data types.
- `isna().sum()` – count missing values.
- `duplicated()` and `duplicated(subset=...)` – exact duplicate rows and duplicate keys.
- `set(parent_ids)` and set difference – identify IDs referenced by a child dataset but absent from the parent dataset.
- `pd.to_numeric(..., errors="coerce")` – convert numeric text for analysis while marking unparseable values as missing.
- `merge(..., how="left")` – compare order-item product IDs with the product catalog.
- ID columns were converted to a common string type before joining, to avoid string-versus-integer merge errors.

## 4. Key findings from initial profiling

### 4.1 Duplicate records

| Dataset | Exact duplicate rows | Duplicate-key rows/groups reported |
|---|---:|---:|
| `customers.csv` | 75 | 150 rows across 75 `customer_id` groups |
| `orders.json` | 384 | 768 rows across 384 `order_id` groups |
| `order_items.csv` | 336 | 672 rows across 336 (`order_id`, `order_line`) groups |
| `products.json` | 0 | 0 duplicate `id` rows |
| `customers_update.csv` | 0 | 0 duplicate `customer_id` rows |

For the duplicate-key columns above, each reported group contains two rows. The duplicate-key row count includes both records in each duplicate group, while the exact duplicate count represents the repeated copies beyond the first.

### 4.2 Missing values from initial profiling

| Dataset | Column | Missing / blank values |
|---|---|---:|
| Products | `brand` | 92 |
| Customers | `email` | 104 |
| Customers | `city` | 76 |
| Orders | `order_date` | 593 |
| Order Items | `unit_price` | 319 |

These are observations, not cleaning decisions. A missing optional attribute (for example, a product brand) may be handled differently from a missing value needed for a sales calculation (for example, unit price).

### 4.3 Data types and format inconsistencies

The initial profile reported several fields as strings even though they represent dates or numeric measures:

- `orders.order_date` – string; values include ISO dates and `DD/MM/YYYY` dates.
- `order_items.quantity` – string.
- `order_items.unit_price` – string.
- `order_items.discount` – string.

The initial date-format counts were:

| Order date format | Rows |
|---|---:|
| `YYYY-MM-DD` | 17,072 |
| `DD/MM/YYYY` | 1,950 |
| Blank | 593 |

The parsed date range for available order dates was 2023-01-01 through 2026-10-31.

Other observed inconsistencies included variations in country spelling/capitalization and inconsistent capitalization in names and order statuses.

### 4.4 Broken references (referential integrity)

| Relationship checked | Rows with missing parent reference | Distinct missing IDs |
|---|---:|---:|
| Orders → Customers (`customer_id`) | 243 | 231 |
| Order Items → Products (`product_id`) | 190 | 166 |
| Order Items → Orders (`order_id`) | 0 | 0 |

A missing reference means a child record contains an ID that could not be found in the corresponding parent dataset. These records have not been deleted or changed.

## 5. Detailed investigation: negative quantities

The investigation script first removed exact duplicate rows from an in-memory copy of `order_items.csv` for analysis only. It did not change the raw CSV file.

After this in-memory deduplication, the investigation found **151 distinct order-item rows with negative quantities**. Their associated order statuses were:

| Normalized order status | Negative-quantity rows |
|---|---:|
| Delivered | 109 |
| Shipped | 19 |
| Cancelled | 14 |
| Processing | 6 |
| Returned | 3 |
| **Total** | **151** |

Examples included negative quantities associated with `delivered` and `shipped` orders, not only `returned` orders. Therefore, a negative quantity must **not** automatically be interpreted as a return. It is currently classified as a suspicious/invalid data condition pending a business rule.

## 6. Detailed investigation: missing unit prices

The same investigation removed exact duplicate rows from an in-memory copy before analyzing missing prices. It found **314 distinct order-item rows with missing or non-numeric `unit_price` values**:

| Product catalog match | Missing-price rows |
|---|---:|
| Product ID found in `products.json` | 312 |
| Product ID not found in `products.json` | 2 |
| **Total** | **314** |

One example of a missing catalog match in the investigation output was product ID `9402`. The two unmatched rows cannot be assigned a product price from the supplied product catalog.

For the 312 matched rows, the catalog price is a possible candidate for imputation, but it should not be filled automatically until the project documents that the catalog snapshot represents the applicable order-time price. In a real e-commerce system, a product's price may change over time.

## 7. Why some detailed counts differ from the initial profile

The initial profiling examined the raw files without removing duplicates. The detailed issue investigation used `drop_duplicates()` on an in-memory copy of `order_items` before examining negative quantities and missing prices.

| Finding | Initial raw-file profile | Detailed investigation after exact-row deduplication |
|---|---:|---:|
| Negative quantities | 152 | 151 |
| Missing unit prices | 319 | 314 |

The differences (one negative-quantity row and five missing-price rows) are exact duplicate copies excluded from the detailed investigation. The raw files remain unchanged. The two sets of counts answer different questions and should always be labeled accordingly in project reports.

## 8. Preliminary conclusions (not yet cleaning rules)

1. Exact duplicate rows exist in customers, orders, and order items. Their removal/deduplication policy should be documented before transformation.
2. Orders and order items contain references to missing customers and products. These records need an explicit reject, quarantine, or unknown-dimension policy.
3. Order dates need parsing and standardization; blank dates need a documented handling rule.
4. Negative quantities cannot be treated as returns based on status alone.
5. Missing prices for catalog-matched products may be recoverable from the product snapshot, subject to confirmation of price semantics. Two rows have no matching product in the supplied catalog.
6. The batch partitions and main files represent the same row totals; only one input representation should be selected for a given load run.
7. `customers_update.csv` should be investigated separately as a changing-customer-record scenario before defining a Slowly Changing Dimension (SCD) policy.

## 9. Decisions still required before cleaning

The following rules are not specified in the ministry brief and must be agreed/documented by the project team or instructor:

- Whether cancelled and returned orders are excluded from net sales, reported separately, or handled using another rule.
- Whether missing order dates are quarantined or assigned to an unknown date member.
- Whether records with missing customer/product references are quarantined or linked to an unknown dimension member.
- Whether catalog prices can be used to fill missing order-item prices for this dataset.
- How negative quantities should be handled, especially for delivered, shipped, and processing orders.
- How customer updates should be represented (overwrite current values or preserve history using an SCD approach).

## 10. Scope and limitations

This stage is **profiling and investigation only**. No source files were cleaned, overwritten, standardized, or loaded into SQL Server. The counts in this report are based on the outputs supplied from the local scripts. They should be reproducible by keeping the scripts, raw input files, Python environment, and dependency versions with the project.
