# Raw Data Profiling Report

Data folder: `D:\My Work\DEPI_Data Engineer\Final project\E-Commerce-Pipeline\data\raw`

### products.json → products

- Rows: **194**
- Columns: **7**
- Exact duplicate rows: **0**
- Duplicate key `id`: **0 rows across 0 groups**

| Column | Pandas type | Missing/blank | Distinct non-null |
|---|---|---:|---:|
| `id` | `int64` | 0 | 194 |
| `title` | `str` | 0 | 193 |
| `price` | `float64` | 0 | 76 |
| `category` | `str` | 0 | 24 |
| `brand` | `str` | 92 | 63 |
| `stock` | `int64` | 0 | 86 |
| `rating` | `float64` | 0 | 138 |

### customers.csv

- Rows: **3,855**
- Columns: **8**
- Exact duplicate rows: **75**
- Duplicate key `customer_id`: **150 rows across 75 groups**

| Column | Pandas type | Missing/blank | Distinct non-null |
|---|---|---:|---:|
| `customer_id` | `string` | 0 | 3,780 |
| `first_name` | `string` | 0 | 58 |
| `last_name` | `string` | 0 | 20 |
| `email` | `string` | 104 | 3,680 |
| `phone` | `string` | 0 | 3,780 |
| `city` | `string` | 76 | 19 |
| `country` | `string` | 0 | 19 |
| `signup_date` | `string` | 0 | 696 |

### customers_update.csv

- Rows: **302**
- Columns: **9**
- Exact duplicate rows: **0**
- Duplicate key `customer_id`: **0 rows across 0 groups**

| Column | Pandas type | Missing/blank | Distinct non-null |
|---|---|---:|---:|
| `customer_id` | `string` | 0 | 302 |
| `first_name` | `string` | 0 | 29 |
| `last_name` | `string` | 0 | 20 |
| `email` | `string` | 0 | 302 |
| `phone` | `string` | 0 | 302 |
| `city` | `string` | 0 | 19 |
| `country` | `string` | 0 | 5 |
| `signup_date` | `string` | 0 | 252 |
| `updated_at` | `string` | 0 | 30 |

### orders.json

- Rows: **19,615**
- Columns: **5**
- Exact duplicate rows: **384**
- Duplicate key `order_id`: **768 rows across 384 groups**

| Column | Pandas type | Missing/blank | Distinct non-null |
|---|---|---:|---:|
| `order_id` | `str` | 0 | 19,231 |
| `customer_id` | `str` | 0 | 3,988 |
| `order_date` | `str` | 593 | 2,467 |
| `status` | `str` | 0 | 10 |
| `payment_method` | `str` | 0 | 5 |

### order_items.csv

- Rows: **34,016**
- Columns: **6**
- Exact duplicate rows: **336**
- Duplicate key `order_id, order_line`: **672 rows across 336 groups**

| Column | Pandas type | Missing/blank | Distinct non-null |
|---|---|---:|---:|
| `order_id` | `string` | 0 | 19,231 |
| `order_line` | `string` | 0 | 4 |
| `product_id` | `string` | 0 | 360 |
| `quantity` | `string` | 0 | 10 |
| `unit_price` | `string` | 319 | 76 |
| `discount` | `string` | 0 | 5 |

## Relationship checks

- Orders with missing customer reference: **243 rows / 231 IDs**
- Order items with missing order reference: **0 rows**
- Order items with missing product reference: **190 rows / 166 IDs**

## Date and numeric checks

- Blank order dates: **593**
- ISO order dates: **17,072**
- DD/MM/YYYY order dates: **1,950**
- Parsed order date range: **2023-01-01 00:00:00** to **2026-10-31 00:00:00**
- Negative quantities: **152**
- Missing unit prices: **319**

## Batch checks

- Order batch files: **47**, total rows: **19,615** (main orders: 19,615)
- Order-item batch files: **47**, total rows: **34,016** (main order items: 34,016)
- Do not load both the main files and their batch partitions in the same run.

## Important note

This script only profiles the data. It does not clean, delete, standardize, or load records.
All cleaning decisions should be documented separately before implementation.
