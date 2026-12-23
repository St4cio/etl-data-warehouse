# etl-data-warehouse

**An end-to-end ETL pipeline that builds a dimensional (star-schema) data
warehouse for a music-streaming service — with data cleaning, data modeling,
loading to SQLite, automated data-quality checks, and SQL analytics.**

**Tech stack:** Python 3 · pandas · SQLite · SQL · matplotlib

---

## Business problem

A music-streaming service collects data in several disconnected operational
systems: a **CRM** (customer signups), a **content catalog** (the track
library), and a **billing/event system** (streams and purchases). These source
extracts are messy and not built for analysis — inconsistent casing, mixed date
formats, nulls, and duplicate rows.

The business wants to answer questions like *"what's our monthly revenue trend?"*,
*"which tracks and genres drive the most revenue?"*, and *"how do our free,
premium, and family segments compare?"* — quickly and reliably. Querying the raw
operational tables directly is slow, error-prone, and would give wrong answers
because of the data-quality issues.

This project solves that by building a **cleaned, integrated, query-optimized
data warehouse** using a star schema.

## What this project does (the E–T–L walkthrough)

```
raw CSVs  ──EXTRACT──►  pandas  ──TRANSFORM──►  star schema  ──LOAD──►  CSVs + SQLite
(3 source systems)      (clean + model)        (fact + dims)           (+ DQ report)
```

**EXTRACT** — reads the three raw source files from `data/raw/`
(`raw_customers.csv`, `raw_products.csv`, `raw_orders.csv`).

**TRANSFORM** — the real work:
- **Deduplicate** rows (source systems resubmitted records).
- **Standardize casing / whitespace** on names, titles, artists.
- **Normalize categoricals** — e.g. `"USA"`, `"usa"`, `"U.S.A."`,
  `"United States"` all collapse to `United States`; genre spellings like
  `"hip hop"` / `"Hip-Hop"` consolidate.
- **Parse mixed date formats** (`2024-01-15`, `01/15/2024`, `15-Jan-2024`, …)
  into real timestamps.
- **Handle nulls & junk** — default a missing stream quantity to 1, invalidate
  impossible ages, backfill missing prices with the median.
- **Model into a star schema** — build `dim_customer`, `dim_product`,
  `dim_date`, generate integer **surrogate keys**, and assemble `fact_sales`
  with foreign keys to each dimension and a computed `revenue` measure. Only
  `completed` events become facts (refunded/cancelled are filtered out).

**LOAD** — writes each modeled table to `data/warehouse/` as a CSV **and** loads
them into a SQLite database (`data/warehouse/warehouse.db`), with indexes on the
fact foreign keys.

**DATA-QUALITY CHECKS** — validates the result and prints a report (see below).

## Star schema

See **[`docs/star_schema.md`](docs/star_schema.md)** for the full diagram and
column list.

**Fact table — `fact_sales`**
- **Grain:** one row per **completed order line** (one customer × one track ×
  one day).
- **Measures:** `quantity`, `unit_price`, `revenue` (additive = `quantity ×
  unit_price`).
- **Foreign keys:** `customer_key`, `product_key`, `date_key`.

**Dimensions**
- **`dim_customer`** — one row per customer: name, email, normalized country,
  validated age, `plan_type`, signup date.
- **`dim_product`** — one row per track: title, artist, consolidated genre,
  unit price, duration.
- **`dim_date`** — one row per calendar day: year, quarter, month, month name,
  day-of-week, weekend flag. Uses a smart `YYYYMMDD` integer key.

Every dimension has an integer **surrogate key** independent of the source
system's natural key — the standard dimensional-modeling practice.

## Data quality checks

The pipeline runs an automated data-quality report and **exits non-zero if any
hard check fails** (so it can gate a CI job):

1. **Row counts** — no table is empty.
2. **Null checks** on all key columns (surrogate keys, foreign keys, revenue).
3. **Primary-key uniqueness** — no duplicate surrogate/business keys.
4. **Referential integrity** — every fact foreign key resolves to a row in its
   dimension (zero orphans).
5. **Business-rule sanity** — no negative revenue, no non-positive quantities.

Latest run: **all checks PASS.** Starting from 420 / 128 / 5,040 raw rows, the
pipeline removed 20 + 8 + 40 duplicates, filtered 2,542 non-completed events,
and produced a clean warehouse.

## Example query results (real numbers from an actual run)

Data span: **2024-01-01 → 2025-12-31** · **2,458** fact rows · **400** customers
· **120** tracks · **$3,066.22** total revenue.

**Revenue by genre** (`sql/analytics_queries.sql → revenue_by_genre`):

| genre      | num_sales | units | total_revenue | avg_rev/sale |
|------------|-----------|-------|---------------|--------------|
| Pop        | 352       | 420   | 420.42        | 1.19         |
| Rock       | 331       | 399   | 419.29        | 1.27         |
| Jazz       | 327       | 382   | 403.34        | 1.23         |
| Electronic | 302       | 359   | 392.47        | 1.30         |
| R&B        | 250       | 298   | 385.46        | 1.54         |
| Hip-Hop    | 308       | 358   | 382.32        | 1.24         |
| Afrobeats  | 181       | 210   | 263.59        | 1.46         |
| Country    | 197       | 241   | 201.30        | 1.02         |
| Classical  | 123       | 147   | 118.16        | 0.96         |
| Latin      | 87        | 99    | 79.87         | 0.92         |

**Sales by plan segment** (`sales_by_plan_segment`):

| plan_type | customers | num_sales | total_revenue | revenue_per_customer |
|-----------|-----------|-----------|---------------|----------------------|
| premium   | 152       | 953       | 1,175.66      | 7.73                 |
| free      | 149       | 904       | 1,155.97      | 7.76                 |
| family    | 98        | 601       | 734.59        | 7.50                 |

**Top tracks by revenue** (`top_products`), top 3:

| track_title     | artist      | genre | units | total_revenue |
|-----------------|-------------|-------|-------|---------------|
| Distant Summers | Amara Vale  | R&B   | 30    | 52.50         |
| Fading Echoes   | Saint Clare | Rock  | 28    | 50.12         |
| Midnight Letters| Luna Drift  | Rock  | 37    | 48.47         |

Also included: **revenue by month** (24-month trend), **revenue by country**,
and a **weekend vs. weekday** comparison.

## How to run

```bash
# 1. (optional) regenerate the simulated raw source data
python3 python/generate_raw_data.py

# 2. run the ETL pipeline: extract → transform → load → data-quality report
python3 python/etl_pipeline.py

# 3. run the SQL analytics against the warehouse
python3 python/run_queries.py

# 4. (optional) regenerate the schema diagram
python3 docs/make_schema_diagram.py
```

Requirements: Python 3.9+, `pandas`, `matplotlib` (`pip install pandas
matplotlib`). SQLite ships with Python's standard library.

## Repository structure

```
etl-data-warehouse/
├── data/
│   ├── raw/                     # simulated source extracts (messy, on purpose)
│   │   ├── raw_customers.csv
│   │   ├── raw_products.csv
│   │   └── raw_orders.csv
│   └── warehouse/               # ETL output (generated)
│       ├── dim_customer.csv
│       ├── dim_product.csv
│       ├── dim_date.csv
│       ├── fact_sales.csv
│       └── warehouse.db         # SQLite star-schema warehouse
├── python/
│   ├── generate_raw_data.py     # seeded generator for the raw source data
│   ├── etl_pipeline.py          # the E-T-L pipeline + data-quality report
│   └── run_queries.py           # runs sql/ against warehouse.db
├── sql/
│   └── analytics_queries.sql    # 6 named analytics queries on the star schema
├── docs/
│   ├── star_schema.md           # schema explanation + diagram
│   ├── star_schema.png          # rendered star diagram
│   └── make_schema_diagram.py   # regenerates the diagram
└── README.md
```

## Notes

- **All data is simulated.** The raw CSVs are generated by
  `python/generate_raw_data.py` with a fixed random seed (`42`) for
  reproducibility. No real customer, track, or financial data is used — the
  messiness (dupes, nulls, mixed formats, inconsistent casing) is injected
  deliberately so the Transform stage has genuine cleaning work to do.
- Revenue figures are modeled per-stream amounts for demonstration; they are not
  meant to reflect real-world streaming economics.
