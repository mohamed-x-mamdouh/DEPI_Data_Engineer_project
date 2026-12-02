# Source-to-Target Mapping — Draft 1

**Project:** E-Commerce Data Integration & Analytics Pipeline  
**Status:** Proposed mapping based on the actual raw-file columns and the ministry-required star schema.  
**Target database:** Microsoft SQL Server (project decision).

## 1. Mapping purpose

A source-to-target mapping documents where each source field goes, what type it should have, and what transformation is applied. The staging layer keeps source values available for validation; the warehouse layer contains the cleaned analytical model.

## 2. Source files to staging tables

| Source file | Staging table | Source role |
|---|---|---|
| `products.json` | `stg_products` | Product catalog snapshot |
| `customers.csv` | `stg_customers` | Baseline customer records |
| `customers_update.csv` | `stg_customers_update` | Customer change/update feed |
| `orders.json` | `stg_orders` | Order header records |
| `order_items.csv` | `stg_order_items` | Order line records |

For the first implementation, staging should preserve the incoming values as received (including source IDs, original text, and raw date/numeric representations). Cleaned typed columns can be produced in the validation/transformation layer. This makes it possible to audit what arrived before any conversion.

## 3. Field-level mapping

### 3.1 Products

| Source column | Staging column | Warehouse target | Proposed type | Transformation / rule |
|---|---|---|---|---|
| `id` | `product_id_raw` | `Dim_Product.product_id` | `NVARCHAR(50)` | Preserve source business ID as text; use it to look up `product_key`. |
| `title` | `title_raw` | `Dim_Product.product_title` | `NVARCHAR(255)` | Trim surrounding whitespace; preserve meaningful punctuation/case. |
| `price` | `catalog_price_raw` | `Dim_Product.catalog_price` | `DECIMAL(18,2)` | Parse numeric; this is catalog snapshot price, not automatically the historical transaction price. |
| `category` | `category_raw` | `Dim_Product.category` | `NVARCHAR(100)` | Trim; retain source category label. |
| `brand` | `brand_raw` | `Dim_Product.brand` | `NVARCHAR(100)` | Preserve NULL when missing. |
| `stock` | `stock_raw` | `Dim_Product.stock_quantity` | `INT` | Parse integer; validate nonnegative if stock is expected to represent available inventory. |
| `rating` | `rating_raw` | `Dim_Product.rating` | `DECIMAL(4,2)` | Parse decimal; validate domain only after confirming source rating scale. |

### 3.2 Customers

| Source column | Staging column | Warehouse target | Proposed type | Transformation / rule |
|---|---|---|---|---|
| `customer_id` | `customer_id_raw` | `Dim_Customer.customer_id` | `NVARCHAR(50)` | Source business key; preserve leading zeros/letters. |
| `first_name` | `first_name_raw` | `Dim_Customer.first_name` | `NVARCHAR(100)` | Trim whitespace; avoid blind title-casing. |
| `last_name` | `last_name_raw` | `Dim_Customer.last_name` | `NVARCHAR(100)` | Trim whitespace; avoid blind title-casing. |
| `email` | `email_raw` | `Dim_Customer.email` | `NVARCHAR(254)` | Keep NULL if missing; optional format validation. |
| `phone` | `phone_raw` | `Dim_Customer.phone` | `NVARCHAR(50)` | Keep as text to preserve `+`, leading zeros, and formatting. |
| `city` | `city_raw` | `Dim_Customer.city` | `NVARCHAR(100)` | Keep NULL if missing; trim whitespace. |
| `country` | `country_raw` | `Dim_Customer.country` | `NVARCHAR(100)` | Normalize using approved alias map; preserve raw value in staging. |
| `signup_date` | `signup_date_raw` | `Dim_Customer.signup_date` | `DATE` | Parse with explicit date formats after inspecting actual values. |

### 3.3 Customer updates

| Source column | Staging column | Warehouse target | Proposed type | Transformation / rule |
|---|---|---|---|---|
| `customer_id` | `customer_id_raw` | `Dim_Customer.customer_id` | `NVARCHAR(50)` | Match to existing business key; not a new customer row by default. |
| `first_name` | `first_name_raw` | `Dim_Customer.first_name` | `NVARCHAR(100)` | Apply only if changed and update policy is approved. |
| `last_name` | `last_name_raw` | `Dim_Customer.last_name` | `NVARCHAR(100)` | Apply only if changed. |
| `email` | `email_raw` | `Dim_Customer.email` | `NVARCHAR(254)` | Apply only if changed; preserve missing-value policy. |
| `phone` | `phone_raw` | `Dim_Customer.phone` | `NVARCHAR(50)` | Apply only if changed. |
| `city` | `city_raw` | `Dim_Customer.city` | `NVARCHAR(100)` | Observed changed for all 302 update records. |
| `country` | `country_raw` | `Dim_Customer.country` | `NVARCHAR(100)` | Normalize after matching; changed for 43 records. |
| `signup_date` | `signup_date_raw` | `Dim_Customer.signup_date` | `DATE` | Customer signup date, not the update effective date. |
| `updated_at` | `updated_at_raw` | `Dim_Customer.valid_from` (SCD Type 2 candidate) | `DATE` | Potential effective date for the changed version; requires SCD policy approval. |

### 3.4 Orders

| Source column | Staging column | Warehouse target | Proposed type | Transformation / rule |
|---|---|---|---|---|
| `order_id` | `order_id_raw` | `Fact_Sales.order_id` | `NVARCHAR(50)` | Retain as source identifier; part of the fact grain with `order_line`. |
| `customer_id` | `customer_id_raw` | `Fact_Sales.customer_key` lookup | `NVARCHAR(50)` → `BIGINT` surrogate key | Look up `Dim_Customer`; use an Unknown member if approved when missing. |
| `order_date` | `order_date_raw` | `Fact_Sales.date_key` lookup | `NVARCHAR(50)` → `INT` date key | Parse supported formats; missing date requires Unknown Date policy. |
| `status` | `status_raw` | `Fact_Sales.order_status` | `NVARCHAR(30)` | Trim and lowercase; retain only recognized values or flag unexpected values. |
| `payment_method` | `payment_method_raw` | `Fact_Sales.payment_method` | `NVARCHAR(50)` | Trim and normalize case. |

### 3.5 Order items

| Source column | Staging column | Warehouse target | Proposed type | Transformation / rule |
|---|---|---|---|---|
| `order_id` | `order_id_raw` | `Fact_Sales.order_id` | `NVARCHAR(50)` | Join to order header and retain source identifier. |
| `order_line` | `order_line_raw` | `Fact_Sales.order_line` | `INT` | Parse integer; together with `order_id` defines the proposed line-level grain. |
| `product_id` | `product_id_raw` | `Fact_Sales.product_key` lookup | `NVARCHAR(50)` → `BIGINT` surrogate key | Look up `Dim_Product`; unknown product member if approved. |
| `quantity` | `quantity_raw` | `Fact_Sales.quantity` | `INT` | Parse integer; negative values flagged pending business rule. |
| `unit_price` | `unit_price_raw` | `Fact_Sales.unit_price` | `DECIMAL(18,2)` | Parse decimal; missing value may fall back to catalog price for this supplied dataset, with imputation flag. |
| `discount` | `discount_raw` | `Fact_Sales.discount_pct` | `DECIMAL(5,2)` | Treat as percentage points based on the supplied generator comment; e.g. 10 means 10%. |

## 4. Proposed warehouse table structures

These are logical mappings, not final SQL DDL. Column names and types will be finalized during Database Design.

### Dim_Customer

- `customer_key` — surrogate primary key (`BIGINT IDENTITY`).
- `customer_id` — source/business key (`NVARCHAR(50)`).
- `first_name`, `last_name`, `email`, `phone`, `city`, `country`.
- `signup_date`.
- If SCD Type 2 is approved: `valid_from`, `valid_to`, `is_current`.

### Dim_Product

- `product_key` — surrogate primary key.
- `product_id` — source/business key.
- `product_title`, `category`, `brand`.
- `catalog_price`, `stock_quantity`, `rating`.

### Dim_Date

- `date_key` — integer key, usually `YYYYMMDD`; reserve a special key such as `-1` for unknown date if approved.
- `full_date`, `day`, `month`, `month_name`, `quarter`, `year`, and optional weekday attributes.

### Fact_Sales

**Proposed grain:** one row per order line, uniquely identified by `(order_id, order_line)` after exact duplicate handling.

- Dimension references: `customer_key`, `product_key`, `date_key`.
- Degenerate/source identifiers: `order_id`, `order_line`.
- Descriptors: `order_status`, `payment_method`.
- Measures: `quantity`, `unit_price`, `discount_pct`, `gross_amount`, `discount_amount`, `net_sales_amount`.
- Data-quality traceability: `unit_price_imputed`, and optional quality flags.

Calculation proposal (subject to confirmation of order-status treatment):

- `gross_amount = quantity * unit_price`
- `discount_amount = gross_amount * discount_pct / 100`
- `net_sales_amount = gross_amount - discount_amount`

The official sales KPI must separately define whether cancelled and returned orders are included, excluded, or represented as negative adjustments.

## 5. Star-schema grain and keys

- Fact grain: one record per order line, not one record per order.
- Proposed natural/business key: `(order_id, order_line)`.
- `customer_id` and `product_id` remain business identifiers from source systems.
- `customer_key`, `product_key`, and `date_key` are warehouse dimension keys used for joins.

## 6. Decisions still open

1. Final policy for negative quantities and returns.
2. Whether missing dates and missing customer/product references use Unknown dimension members.
3. Whether catalog price can be used as a fallback for missing order-item price.
4. Treatment of cancelled/returned orders in sales KPIs.
5. Whether customer updates use SCD Type 2 or overwrite current attributes.
6. Final SQL Server data types/lengths after validation and design review.
