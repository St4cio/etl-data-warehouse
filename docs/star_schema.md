# Star Schema — Music-Streaming Data Warehouse

![Star schema diagram](star_schema.png)

## Design

A **star schema** keeps one central **fact** table surrounded by **dimension**
tables. The fact holds the numeric measures you aggregate; the dimensions hold
the descriptive attributes you filter and group by. This shape is denormalized
on purpose — it trades some storage for fast, simple analytical joins.

## Fact table

### `fact_sales`
**Grain:** one row per **completed order line** — a single customer streaming /
purchasing a single track on a single day.

| Column         | Type    | Role          | Notes                                    |
|----------------|---------|---------------|------------------------------------------|
| `sales_key`    | INTEGER | PK (surrogate)| Generated sequential surrogate key       |
| `order_id`     | INTEGER | degenerate dim| Natural key from the source billing system |
| `customer_key` | INTEGER | FK            | → `dim_customer.customer_key`            |
| `product_key`  | INTEGER | FK            | → `dim_product.product_key`              |
| `date_key`     | INTEGER | FK            | → `dim_date.date_key` (smart key YYYYMMDD) |
| `quantity`     | INTEGER | measure       | Units in the event                       |
| `unit_price`   | REAL    | measure       | Price carried from the product dimension |
| `revenue`      | REAL    | measure       | `quantity * unit_price` (additive)       |

`revenue` is a fully **additive** measure — it can be summed across every
dimension, which is what makes roll-ups like "revenue by month" trivial.

## Dimension tables

### `dim_customer`
One row per customer. `customer_key` is the surrogate PK; `customer_id` is the
natural key from the source CRM. Attributes: name, email, country (normalized),
age (validated), `plan_type` (free / premium / family), signup date.

### `dim_product`
One row per track. `product_key` is the surrogate PK; `product_id` is the
natural key. Attributes: track title, artist, genre (consolidated spellings),
unit price, duration in seconds.

### `dim_date`
One row per calendar day that appears in the fact. Uses a **smart integer key**
(`YYYYMMDD`) so joins are compact and human-readable. Attributes: year, quarter,
month, month name, day, day-of-week, weekend flag — enabling time-based slicing
without any date math in the analytics SQL.

## Why surrogate keys?

Each dimension has an integer **surrogate key** independent of the source
system's natural key. This decouples the warehouse from source-system key
changes, keeps joins on small integers, and is the standard foundation for
slowly-changing-dimension (SCD) handling if the model grows.
