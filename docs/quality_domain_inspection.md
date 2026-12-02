# Data Quality Domain Inspection

Data folder: `D:\My Work\DEPI_Data Engineer\Final project\E-Commerce-Pipeline\data\raw`

> This script is read-only. Exact duplicates are removed from in-memory copies for investigation only; the raw files are not changed.

## 1. Exact duplicate counts in source files

| File | Exact duplicate rows | Rows after removing exact duplicates |
|---|---:|---:|
| customers.csv | 75 | 3780 |
| orders.json | 384 | 19231 |
| order_items.csv | 336 | 33680 |

## 2. Order status values

| Value | Count |
|---|---:|
| `'delivered'` | 13391 |
| `'shipped'` | 2264 |
| `'processing'` | 1501 |
| `'cancelled'` | 1345 |
| `'returned'` | 547 |
| `'DELIVERED'` | 381 |
| `'SHIPPED'` | 68 |
| `'CANCELLED'` | 49 |
| `'PROCESSING'` | 45 |
| `'RETURNED'` | 24 |

## 3. Payment method values

| Value | Count |
|---|---:|
| `'wallet'` | 3994 |
| `'bank_transfer'` | 3937 |
| `'paypal'` | 3921 |
| `'credit_card'` | 3911 |
| `'cash_on_delivery'` | 3852 |

## 4. Country values (repr exposes whitespace)

| Value | Count |
|---|---:|
| `'Egypt'` | 1548 |
| `'United Arab Emirates'` | 460 |
| `'Saudi Arabia'` | 435 |
| `'Germany'` | 322 |
| `'United States'` | 320 |
| `'EG'` | 102 |
| `'egypt'` | 101 |
| `'EGYPT'` | 97 |
| `'Egypt '` | 97 |
| `'uae'` | 70 |
| `'UAE'` | 60 |
| `'KSA'` | 42 |
| `'DE'` | 35 |
| `'United States '` | 32 |
| `'Saudi Arabia '` | 31 |
| `'saudi arabia'` | 30 |
| `'germany'` | 26 |
| `'USA'` | 24 |
| `'us'` | 23 |

## 5. Quantity values after exact duplicate removal

| Value | Count |
|---|---:|
| `'1'` | 18285 |
| `'2'` | 8491 |
| `'3'` | 3383 |
| `'4'` | 1982 |
| `'5'` | 1388 |
| `'-1'` | 89 |
| `'-2'` | 34 |
| `'-4'` | 13 |
| `'-3'` | 10 |
| `'-5'` | 5 |

### Negative quantity rows by normalized order status

| Status | Negative quantity rows |
|---|---:|
| `delivered` | 109 |
| `shipped` | 19 |
| `cancelled` | 14 |
| `processing` | 6 |
| `returned` | 3 |
| **Total** | **151** |

## 6. Discount values

| Value | Count |
|---|---:|
| `'0'` | 16793 |
| `'20'` | 4348 |
| `'5'` | 4248 |
| `'15'` | 4196 |
| `'10'` | 4095 |

## 7. Missing unit price and catalog comparison

- Rows after exact duplicate removal: **33,680**
- Missing unit price rows: **314**
- Missing-price rows whose product exists in catalog: **312**
- Missing-price rows whose product is absent from catalog: **2**
- Rows with a supplied unit price and a matching catalog product: **33,181**
- Price mismatches among those comparable rows: **0**
- Rows with a supplied unit price but no matching catalog product: **185**

### Missing-price examples

| Order ID | Product ID | Catalog title | Catalog price |
|---|---|---|---:|
| ORD009564 | 51 | Boxed Blender | 39.99 |
| ORD000798 | 188 | Pampi Shoes | 29.99 |
| ORD010947 | 98 | Rolex Submariner Watch | 13999.99 |
| ORD011087 | 163 | Girl Summer Dress | 19.99 |
| ORD005719 | 120 | Vaseline Men Body and Face Lotion | 9.99 |
| ORD016161 | 159 | iPad Mini 2021 Starlight | 499.99 |
| ORD003336 | 153 | Volleyball | 11.99 |
| ORD005033 | 76 | Wooden Rolling Pin | 11.99 |
| ORD006382 | 155 | Classic Sun Glasses | 24.99 |
| ORD008161 | 6 | Calvin Klein CK One | 49.99 |
| ORD009958 | 9402 | <not found> | — |
| ORD008433 | 170 | Durango SXT RWD | 36999.99 |
| ORD008203 | 100 | Apple Airpods | 129.99 |
| ORD010472 | 20 | Cooking Oil | 4.99 |
| ORD016547 | 1 | Essence Mascara Lash Princess | 9.99 |

## 8. Customer update file comparison

- Update rows: **302**
- Update IDs found in customers.csv: **302 / 302**

| Field | Changed values among matching IDs |
|---|---:|
| `first_name` | 15 |
| `last_name` | 0 |
| `email` | 8 |
| `phone` | 0 |
| `city` | 302 |
| `country` | 43 |
| `signup_date` | 0 |

## 9. Interpretation notes

1. A value appearing in uppercase/lowercase or with surrounding spaces may represent the same business value; normalize only after defining an alias map.
2. Negative quantity rows are not automatically returns. Their order status must be reviewed; a returned status alone does not explain all negative quantities.
3. Catalog price backfill is dataset-specific. The comparison above checks whether supplied order-item prices match the catalog snapshot before proposing it.
4. `customers_update.csv` is an update feed candidate, not an independent set of new customers; all its IDs should be matched against the baseline first.

## 10. Important

This report is diagnostic only. It does not clean, overwrite, or load any raw data.
