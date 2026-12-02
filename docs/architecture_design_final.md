# E-Commerce Data Integration & Analytics Pipeline

## System Architecture Design — Draft v1

| Item | Description |
|---|---|
| **Status** | Draft for instructor review |
| **Design basis** | Ministry project brief and supplied raw dataset |
| **Orchestration** | Apache Airflow (mandatory) |
| **ETL implementation** | Python |
| **Data transformation** | Pandas |
| **Data Warehouse** | Microsoft SQL Server |
| **Initial raw storage** | Local File System |

---

## 1. Architecture Objective

The objective is to build a modular, batch-oriented ETL pipeline that collects e-commerce data from multiple sources, preserves the original inputs, validates and transforms the records, loads the processed data into a relational Data Warehouse, and exposes analytical views for reporting.

The architecture separates the responsibilities of the main technologies:

- **Apache Airflow** orchestrates the workflow, task dependencies, scheduling, retries, and run monitoring.
- **Python** implements the extraction, validation, transformation, and loading logic in reusable modules.
- **Pandas** supports data cleaning, standardization, validation, and transformation.
- **Microsoft SQL Server** stores staging data, the dimensional Data Warehouse, ETL metadata, and analytical views.
- **Local File System** stores the original raw inputs and intermediate files during the initial local implementation.

The business logic will be kept outside the Airflow DAG. The DAG will call reusable Python modules rather than containing the complete ETL implementation itself.

## 2. High-Level Logical Architecture

The following diagram shows the main components and the direction of data movement. Airflow is shown as the orchestration layer: it schedules and monitors the pipeline tasks, while the data itself moves through the ETL components.

```mermaid
flowchart LR
    subgraph SOURCES["1. Data Sources"]
        API["Products REST API"]
        C["customers.csv"]
        CU["customers_update.csv"]
        O["orders.json"]
        I["order_items.csv"]
        B["Monthly Orders and Order Items Batches"]
    end

    subgraph ORCHESTRATION["2. Orchestration"]
        AF["Apache Airflow DAG"]
    end

    subgraph STORAGE["3. File Storage"]
        RAW["Raw Landing Zone<br/>Local File System"]
        Q["Rejected / Quarantined Records"]
    end

    subgraph ETL["4. Python ETL Layer"]
        EX["Extract<br/>Python"]
        VAL["Validate<br/>Data Quality Rules"]
        TR["Transform<br/>Pandas"]
    end

    subgraph DATABASE["5. SQL Server"]
        STG["Staging Schema"]
        DW["Data Warehouse<br/>Star Schema"]
        META["ETL Metadata"]
        VIEWS["Analytics Schema<br/>SQL Views"]
    end

    REPORT["Business Analysis / Reporting"]

    API --> EX
    C --> EX
    CU --> EX
    O --> EX
    I --> EX
    B --> EX

    EX --> RAW
    RAW --> VAL
    VAL -->|Rejected| Q
    VAL -->|Accepted| TR
    TR --> STG
    STG --> DW
    DW --> VIEWS
    VIEWS --> REPORT

    AF -. "Schedules and monitors pipeline tasks" .-> EX
    AF -. "Run status" .-> META
    VAL -. "Quality results" .-> META
```

## 3. Technology Stack

| Architecture Component | Selected Technology | Responsibility |
|---|---|---|
| **Orchestration** | Apache Airflow | Scheduling, task dependencies, workflow monitoring, and retries |
| **Storage** | Local File System | Preserving original raw inputs and storing intermediate or quarantined files |
| **ETL Tool** | Python | Implementing data extraction, validation, transformation, and loading logic |
| **Transformation** | Pandas | Cleaning, standardizing, enriching, and transforming tabular data |
| **Data Warehouse (DWH)** | Microsoft SQL Server | Staging, dimensional modeling, fact and dimension tables, and analytical views |
| **Database Connectivity** | SQLAlchemy + pyodbc | Connecting Python ETL modules to SQL Server |

## 4. Architecture Components

### 4.1 Data Sources

The pipeline integrates data from the following sources:

| Source | Input Type | Intended Use |
|---|---|---|
| Products REST API | REST / JSON | Extracting the product catalog |
| `customers.csv` | CSV | Initial customer records |
| `customers_update.csv` | CSV | Customer changes; the update strategy is pending instructor approval |
| `orders.json` | JSON | Full order dataset |
| `order_items.csv` | CSV | Full order-line dataset |
| Monthly orders and order-item files | Monthly batch files | Candidate input for batch-by-month or incremental processing |

Each source will be handled by an appropriate extraction component based on its format and access method.

**Source selection rule:** The supplied full `orders.json` and `order_items.csv` files contain the same records as their monthly batch counterparts. A pipeline run must use either the full-file input mode or the monthly-batch input mode. It must not ingest both modes together, because doing so would introduce duplicate records.

The supplied `products.json` file can be used as a stable local fixture while developing and testing the Products API extractor. The intended source in the pipeline remains the Products REST API.

### 4.2 Orchestration Layer — Apache Airflow

**Technology: Apache Airflow**

Apache Airflow is responsible for scheduling, orchestrating, and monitoring the ETL workflow. It defines the execution order and dependencies between tasks, including:

- Data extraction.
- Input validation and data quality checks.
- Data transformation.
- Staging and Data Warehouse loading.
- Post-load quality checks.
- Run status monitoring and task retries.

Airflow controls when tasks run and how they depend on one another. It does not replace the Python and Pandas code that performs the actual data processing.

### 4.3 Storage Layer — Local File System

**Technology: Local File System**

The raw landing zone stores the original source files and API responses as received. These raw inputs are preserved unchanged so that the pipeline can be reprocessed when needed without modifying the original data.

Separate locations will be used for:

- **Raw:** original source files and API payloads.
- **Processed:** intermediate or prepared files when file-based handoff is needed.
- **Quarantine:** records rejected by validation, together with their rejection reasons.

The Local File System is the initial storage choice for local development. It is separate from SQL Server, which stores the structured staging and warehouse tables.

### 4.4 Python ETL Layer

**Technologies: Python and Pandas**

This layer contains the main data processing logic and is divided into the following components.

#### Extractors

Python extraction modules read the configured CSV and JSON files and retrieve product data from the REST API. Each run records which source files, batches, or API input were used.

#### Validation and Data Quality

Incoming records are checked against defined data quality rules, including:

- Required and missing values.
- Duplicate records and duplicate business keys.
- Data types and invalid values.
- Inconsistent date and text formats.
- Allowed values and referential integrity.

A quality report is produced. Records that fail validation are directed to the quarantine area with a clear rejection reason rather than being silently discarded.

#### Transformation

Pandas is used to clean, standardize, enrich, and prepare validated data for loading. This may include:

- Converting fields to appropriate data types.
- Standardizing date, text, and identifier formats.
- Handling duplicates according to approved rules.
- Applying approved business rules.
- Preparing source-level data for staging and warehouse tables.

No unresolved business rule will be applied as a final rule until it has been approved.

#### Loading

Python loading modules write prepared source-level datasets into SQL Server staging tables, then load the dimensional warehouse in the required dependency order.

### 4.5 SQL Server Database Layer

**Technology: Microsoft SQL Server**

SQL Server acts as the central relational database. One project database will be logically organized into the following schemas:

| Schema | Purpose |
|---|---|
| `staging` | Holds prepared source-level data before Data Warehouse loading |
| `dw` | Holds the Star Schema: fact and dimension tables |
| `analytics` | Holds SQL views for reporting and analytical queries |
| `etl` | Holds pipeline run, file-load, watermark, and data-quality metadata |

The proposed tables and their roles are described in Section 7.

### 4.6 Analytics and Reporting

The analytics layer exposes curated SQL views that simplify access to common business metrics and queries, such as:

- Monthly sales performance.
- Sales by product.
- Sales by customer or country.
- Top customers.
- Order status distribution.

The exact metric definitions will follow the business rules approved by the instructor.

## 5. End-to-End ETL Processing Flow

The pipeline will follow these steps:

1. **Extract:** Read the configured source files and retrieve product data from the REST API. Assign a run identifier and record the input sources used.
2. **Raw landing:** Preserve source files and API responses in the raw landing zone without modifying the originals.
3. **Validate:** Check expected columns, required fields, data types, allowed values, duplicate keys, and relationships. Produce a data quality report.
4. **Quarantine:** Store records that fail validation separately, together with their rejection reasons.
5. **Transform:** Use Pandas to standardize and prepare accepted records, applying only approved business rules.
6. **Load staging:** Load prepared source-level datasets into SQL Server staging tables.
7. **Load dimensions:** Load or update dimension records while preserving the required key relationships.
8. **Load fact:** Load sales fact records after the required dimensions are available.
9. **Post-load quality checks:** Check row counts, uniqueness, nulls, referential integrity, and reconciliation. Store results against the pipeline run.
10. **Analytics:** Expose SQL views for approved business analysis.

## 6. Airflow Workflow (DAG)

The initial DAG is proposed as follows:

```mermaid
flowchart TD
    START([Start]) --> EX[extract_sources]
    EX --> RAW[preserve_raw_inputs]
    RAW --> VALIDATE[validate_inputs]
    VALIDATE -->|Rejected records| QUARANTINE[save_quarantined_records]
    VALIDATE -->|Accepted records| TRANSFORM[transform_data]
    TRANSFORM --> STAGE[load_staging]
    STAGE --> DIMS[load_dimensions]
    DIMS --> FACT[load_fact_sales]
    FACT --> CHECK[run_quality_checks]
    QUARANTINE --> END([End])
    CHECK --> END
```

The DAG defines task execution order, dependencies, retries, and run status. The actual processing logic will be implemented in reusable modules under `src/`.

Airflow tasks should exchange small run metadata, file paths, or table references rather than large in-memory Pandas DataFrames. Tasks must also be safe to retry: rerunning the same batch should not create duplicate warehouse records.

## 7. SQL Server Logical Database Organization

### 7.1 `staging` Schema

Proposed source-level staging tables:

- `stg_products`
- `stg_customers`
- `stg_customers_update` (if the update source is retained)
- `stg_orders`
- `stg_order_items`

These tables provide a controlled landing point inside SQL Server before the data is loaded into the dimensional warehouse.

### 7.2 `dw` Schema — Star Schema

The proposed dimensional model contains:

- `Dim_Customer`
- `Dim_Product`
- `Dim_Date`
- `Fact_Sales`

**Proposed fact grain:** one row per order line, identified by the source key `(order_id, order_line)`. This is a draft design decision to be confirmed during detailed database design and instructor review.

The dimension tables provide descriptive context for analyzing sales, while `Fact_Sales` stores the measurable sales events and references the relevant dimensions.

### 7.3 `analytics` Schema

Proposed views for common business queries:

- `vw_monthly_sales`
- `vw_sales_by_product`
- `vw_sales_by_country`
- `vw_top_customers`
- `vw_order_status_summary`

### 7.4 `etl` Schema

Proposed operational metadata tables:

- `etl_run_log` — pipeline run ID, start and end times, status, and error summary.
- `etl_file_log` — source file or batch identifier, load status, and processing timestamp.
- `etl_watermark` — last successfully processed point for sources that support incremental extraction.
- `etl_quality_results` — quality check name, result, affected row count, and run ID.

Exact columns, keys, indexes, and constraints will be finalized during database design.

## 8. Cross-Cutting Design Considerations

- **Configuration and credentials:** Keep connection details outside source code, using environment variables or Airflow Connections.
- **Logging:** Log each pipeline run and task, including source names, record counts, execution durations, and errors.
- **Retries:** Configure a limited number of retries for transient failures, such as API or database connection problems.
- **Idempotency:** Use stable source/business keys and batch tracking so retries do not duplicate records.
- **Data quality:** Preserve rejected records with clear reasons and produce post-load quality results.
- **Testing:** Test extractors, transformations, key constraints, and the DAG independently before end-to-end execution.
- **Traceability:** Retain raw inputs and associate processing results with a pipeline run identifier.

## 9. Runtime and Deployment Considerations

For local development on Windows, Airflow will be run through WSL2 or Linux containers rather than as a native Windows service. A local proof of concept may use Airflow's standalone development mode. A production-style deployment would require a supported Linux environment and a suitable metadata database.

The Airflow metadata database must remain separate from the project's SQL Server Data Warehouse:

- The **Airflow metadata database** stores scheduler, DAG, and workflow execution state.
- **SQL Server** stores the e-commerce staging data, dimensional warehouse, ETL metadata, and analytical views.

The exact local runtime (WSL2 standalone mode or containers) remains a deployment choice and does not change the logical ETL architecture.

## 10. Decisions Pending Instructor Approval

The following business and implementation decisions remain open. They do not prevent defining the main architecture, but they must be resolved before finalizing the corresponding quality rules and warehouse logic.

1. **Negative quantities and order statuses:** How should negative quantities be handled, and how should cancelled and returned orders affect sales metrics?
2. **Missing unit prices:** Can missing unit prices be filled from the product catalog, or should those records be quarantined?
3. **Unresolved references and dates:** Should records with missing customer/product references or missing order dates be quarantined or mapped to unknown dimension members?
4. **Customer updates:** Should `customers_update.csv` overwrite the current customer record or be implemented as SCD Type 2 to preserve history?
5. **Incremental loading:** Are the monthly batch files sufficient to demonstrate incremental loading, or must the pipeline also detect and process updates to previously loaded records?
6. **Sales calculations:** What are the approved definitions of gross sales, discount amount, and net sales?

These decisions will be reflected in the data quality rules, transformation logic, and final warehouse design after instructor approval.

## 11. Proposed Repository Layout

The following is a proposed project structure. It can be adjusted to match the current repository without changing the logical architecture.

```text
project-root/
├── dags/
│   └── ecommerce_etl_dag.py
├── src/
│   ├── extract/
│   │   ├── products_api.py
│   │   ├── customers.py
│   │   └── orders.py
│   ├── validation/
│   │   ├── schema_checks.py
│   │   ├── quality_rules.py
│   │   └── quarantine.py
│   ├── transform/
│   │   ├── customers.py
│   │   ├── orders.py
│   │   └── sales.py
│   ├── load/
│   │   ├── staging.py
│   │   └── warehouse.py
│   ├── database/
│   │   └── connection.py
│   └── utils/
│       ├── config.py
│       └── logging_config.py
├── sql/
│   ├── schemas/
│   ├── tables/
│   ├── views/
│   └── indexes/
├── data/
│   ├── raw/
│   ├── processed/
│   └── quarantine/
├── tests/
├── docs/
└── requirements.txt
```

## 12. Review Note and Next Design Steps

This document describes the proposed logical architecture and initial technology choices. It is a draft for instructor review, not the final physical database design.

The next design steps are:

1. Finalize the data quality rules after receiving instructor feedback.
2. Prepare the detailed database design and Entity Relationship Diagram (ERD), including columns, SQL data types, primary keys, foreign keys, and indexes.
3. Implement and test the Python ETL modules.
4. Implement the Airflow DAG to orchestrate the tested modules.
5. Run an end-to-end pipeline test and document the results.

The architecture components and main data flow are defined at this stage. Business rules and detailed database structures will be finalized in the subsequent design steps.
