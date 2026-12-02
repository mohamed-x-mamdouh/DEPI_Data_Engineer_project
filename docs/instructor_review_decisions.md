# Instructor Review — Data Quality & DWH Decisions

**Project:** E-Commerce Data Integration & Analytics Pipeline  
**Purpose:** Confirm the decisions below before starting data cleaning and implementation.

| Priority | Problem | Evidence | Decision Needed |
|---|---|---|---|
| **Critical** | Negative Quantities | 151 unique rows | Quarantine or preserve as negative transactions? |
| **Critical** | Cancelled / Returned | Existing order statuses | How should they affect Revenue? |
| **Critical** | Missing Unit Price | 312 catalog matches + 2 unmatched | Impute or quarantine? |
| **Critical** | Missing References | 243 missing customers + 190 missing products | Unknown members or quarantine? |
| **Critical** | Missing Dates | 593 orders | Unknown Date or quarantine? |
| **Critical** | Fact Grain | Order items available | One row per order line? |
| **Important** | Customer Updates | 302 updated customers | SCD Type 1 or Type 2? |
| **Important** | Incremental Loading | 47 monthly batches | Batches only or update handling too? |
| **Important** | Revenue Formula | Discount is percentage | Approve Gross / Discount / Net formulas? |

---

**Note:** These are the open decisions identified during Data Understanding & Profiling. No cleaning or imputation should be applied to the affected records until the rules are confirmed.
