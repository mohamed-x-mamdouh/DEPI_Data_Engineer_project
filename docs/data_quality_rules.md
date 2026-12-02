# Data Quality Rules — Draft 1

**Project:** E-Commerce Data Integration & Analytics Pipeline  
**Status:** Draft for review; no raw data has been modified.  
**Purpose:** Convert the findings from Data Understanding into explicit, testable rules for validation and cleaning.

## 1. Rule status meanings

- **Recommended:** proposed implementation based on the observed dataset and common warehouse practice.
- **Confirmed by source:** directly supported by the supplied data or its generation logic.
- **Needs approval:** requires confirmation from the instructor/business owner before implementation.

The ministry brief defines the project scope, but it does not define all business decisions below. Recommendations must not be presented as ministry requirements.

## 2. Rules

| ID | Data area | Observed issue | Proposed rule | Status |
|---|---|---|---|---|
| DQ-01 | File/schema | Five main source files are expected; batch partitions also exist | Check that required files and required columns exist before processing. Fail the task with a clear error if a required source is missing. | Recommended |
| DQ-02 | Duplicate rows | Exact duplicates exist in customers (75), orders (384), and order_items (336) | Preserve raw files unchanged. In the cleaned processing layer, keep one copy of an exact full-row duplicate. Record the number removed. | Recommended |
| DQ-03 | Duplicate business keys | Duplicate keys disappear after exact-row deduplication for the inspected files | After exact deduplication, validate uniqueness of `customer_id`, `order_id`, and `(order_id, order_line)`. If a key repeats with different attributes, quarantine it for review instead of choosing a row arbitrarily. | Recommended |
| DQ-04 | Customer email/city | `email` is missing in 104 customer rows; `city` in 76 | Keep missing optional descriptive attributes as NULL. Do not invent email or city values. | Recommended |
| DQ-05 | Product brand | `brand` is missing in 92 product rows | Keep missing brand as NULL; do not infer a brand from the title. | Recommended |
| DQ-06 | Order date | 593 `order_date` values are blank; other values use two formats | Parse `YYYY-MM-DD` and `DD/MM/YYYY` explicitly. Blank/invalid dates should map to an Unknown Date member (for example `date_key = -1`) so the sales row can be retained but excluded from date-based grouping. Confirm this warehouse policy with the instructor. | Needs approval |
| DQ-07 | Order status | Values include lowercase and uppercase variants of five labels | Trim surrounding whitespace and normalize case to lowercase. Allowed values in this dataset: `delivered`, `shipped`, `processing`, `cancelled`, `returned`. Any new value should be flagged for review, not silently accepted. | Recommended |
| DQ-08 | Payment method | Five observed values: wallet, bank_transfer, paypal, credit_card, cash_on_delivery | Trim whitespace and normalize case. Flag values outside the observed domain for review. | Recommended |
| DQ-09 | Country | Country names/codes/casing/whitespace variants represent five countries | Apply `strip()` and case-insensitive alias mapping: `EG` → `Egypt`; `UAE`/`uae` → `United Arab Emirates`; `KSA` → `Saudi Arabia`; `DE` → `Germany`; `USA`/`us` → `United States`. Preserve the original raw value in staging for traceability. | Recommended; verify aliases with instructor if needed |
| DQ-10 | Quantity | 152 negative quantity rows in raw data; 151 after exact duplicate removal | Convert to numeric integer. A negative quantity must be flagged and quarantined from the clean sales fact until its business meaning is confirmed. Do not take absolute value or assume it means a return. | Needs approval |
| DQ-11 | Unit price | 319 missing in raw data; 314 after exact duplicate removal | Convert to numeric decimal. If the price is missing and the product exists in the supplied product catalog, use the catalog snapshot price as a fallback only if we document that this generated dataset uses the same catalog price for order items. Add a flag such as `unit_price_imputed = 1`. | Recommended for this dataset; disclose as an assumption |
| DQ-12 | Unit price with unknown product | After exact deduplication, 2 missing-price rows reference product IDs absent from the catalog (`9402`, `9560`) | Do not invent a price. Quarantine these incomplete lines from revenue calculation, or retain them in an exception table pending instructor approval. | Needs approval |
| DQ-13 | Product reference | 190 order-item rows / 166 product IDs are absent from the catalog | Preserve the order-item row. Map it to an Unknown Product dimension member if the fact is otherwise usable; retain the source `product_id` and set a quality flag. Do not fabricate product attributes. | Recommended; confirm warehouse handling |
| DQ-14 | Customer reference | 243 order rows / 231 customer IDs are absent from customers.csv | Preserve the order/fact where possible and map to an Unknown Customer dimension member. Retain original source `customer_id` and flag the missing reference. Do not fabricate customer details. | Recommended; confirm warehouse handling |
| DQ-15 | Discount | Values are 0, 5, 10, 15, 20; supplied generator labels discount as percent | Treat the field as percentage points (`10` means 10%). Store in a numeric percentage column such as `discount_pct`; calculate `discount_amount = gross_amount * discount_pct / 100`. | Confirmed by supplied generation logic; not stated explicitly in ministry brief |
| DQ-16 | Order status in sales metric | Ministry brief does not define how cancelled/returned orders affect revenue | Keep status in the fact dataset. Do not finalize the official net-sales KPI until the instructor confirms whether cancelled/returned orders are excluded, netted, or handled separately. | Needs approval |
| DQ-17 | Customer updates | 302 update rows all match existing customer IDs; city differs in all 302, country in 43, first_name in 15, email in 8 | Treat `customers_update.csv` as an update feed, not as 302 new customers. Use `updated_at` to evaluate a Slowly Changing Dimension Type 2 implementation; do not overwrite the baseline until the SCD policy is approved. | Recommended |
| DQ-18 | Batch files | Monthly batch files plus `unknown` partitions sum to the same row counts as the main order/order-item files | Choose either the main files or their batch partitions for a given ingestion run. Never ingest both representations together. | Confirmed by observed counts |
| DQ-19 | Numeric parsing | quantity, unit_price, discount are read as strings in CSV | Parse explicitly with numeric conversion; send unparseable values to the data-quality exception output. Do not rely on implicit conversion. | Recommended |
| DQ-20 | Text normalization | Case and surrounding spaces can vary | Apply `strip()` to relevant text columns. Apply domain-specific case/alias normalization only where justified; do not blindly title-case personal names. | Recommended |

## 3. Important count reconciliation

Some detailed checks intentionally used `drop_duplicates()` on an in-memory copy before investigating records. This does not modify `data/raw`.

| Check | Original raw count | After exact duplicate removal | Explanation |
|---|---:|---:|---|
| Negative quantities | 152 | 151 | One negative-quantity row was part of an exact duplicate pair. |
| Missing unit prices | 319 | 314 | Five missing-price rows were part of exact duplicate pairs. |

Always state which count is being reported: raw source count or distinct-row investigation count.

## 4. Current proposed handling of exceptions

- Keep source files immutable.
- Create separate validated/clean outputs and a rejected/quarantine output.
- Include a `rejection_reason` or `quality_issue` field for rejected rows.
- Avoid silent data loss: every removed, imputed, or mapped record must be countable and explainable.
- Keep flags for imputed values and Unknown dimension members so analysts can judge report quality.

## 5. Decisions to confirm with instructor

1. Should rows with negative quantities be excluded from Fact Sales, or is there an explicit return/refund convention?
2. Should missing order dates be retained under an Unknown Date key or rejected from the sales fact?
3. Should missing customer/product references map to Unknown dimension members?
4. Is catalog-price fallback acceptable for this generated dataset when `unit_price` is missing?
5. How should `cancelled` and `returned` orders affect the official sales/revenue measure?
6. Should customer updates be implemented as SCD Type 2 (keeping history), or simply overwrite current attributes?

No cleaning or database loading should begin until these rules are reviewed and the approval-required items are settled.
