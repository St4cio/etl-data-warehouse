"""
etl_pipeline.py
---------------
End-to-end ETL pipeline for the music-streaming data warehouse.

E — EXTRACT   : read the three messy raw CSVs from data/raw/
T — TRANSFORM : clean (dedupe, standardize casing, parse mixed date formats,
                handle nulls, normalize categorical values) and model the data
                into a STAR SCHEMA:
                    fact_sales  (grain: one row per completed order line)
                    dim_customer
                    dim_product
                    dim_date
                Surrogate keys are generated for every dimension.
L — LOAD      : write each modeled table to data/warehouse/ as CSV AND load
                them into a SQLite database (data/warehouse/warehouse.db).

A data-quality report (row counts, null checks on key columns, referential
integrity of every fact foreign key) is printed at the end. If a hard check
fails the process exits non-zero so it can gate a CI job.

Run:  python3 python/etl_pipeline.py
"""

import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW_DIR = os.path.join(ROOT, "data", "raw")
WH_DIR = os.path.join(ROOT, "data", "warehouse")
DB_PATH = os.path.join(WH_DIR, "warehouse.db")

os.makedirs(WH_DIR, exist_ok=True)


def banner(title: str) -> None:
    print("\n" + "=" * 68)
    print(title)
    print("=" * 68)


# ===========================================================================
# EXTRACT
# ===========================================================================
def extract() -> dict:
    banner("EXTRACT  —  reading raw source files")
    raw = {
        "customers": pd.read_csv(os.path.join(RAW_DIR, "raw_customers.csv")),
        "products": pd.read_csv(os.path.join(RAW_DIR, "raw_products.csv")),
        "orders": pd.read_csv(os.path.join(RAW_DIR, "raw_orders.csv")),
    }
    for name, df in raw.items():
        print(f"  extracted raw_{name:<10} {len(df):>5} rows, "
              f"{df.shape[1]} cols")
    return raw


# ===========================================================================
# TRANSFORM helpers
# ===========================================================================
def norm_text(s: pd.Series) -> pd.Series:
    """Trim whitespace and title-case a text column."""
    return s.astype("string").str.strip().str.title()


def parse_mixed_dates(s: pd.Series) -> pd.Series:
    """Parse a column containing several different date/timestamp formats."""
    # pandas can infer per-element with format='mixed'; coerce anything odd.
    return pd.to_datetime(s, format="mixed", errors="coerce")


COUNTRY_MAP = {
    "Usa": "United States", "U.S.A.": "United States",
    "United States": "United States", "Us": "United States",
    "Canada": "Canada", "Ca": "Canada",
    "Uk": "United Kingdom", "United Kingdom": "United Kingdom",
    "Nigeria": "Nigeria", "Ng": "Nigeria",
    "Japan": "Japan", "Jp": "Japan",
    "Germany": "Germany",
    "Brazil": "Brazil", "Br": "Brazil",
}


def normalize_country(s: pd.Series) -> pd.Series:
    key = s.astype("string").str.strip().str.title()
    return key.map(COUNTRY_MAP).fillna(key)


# ===========================================================================
# TRANSFORM — build dimensions + fact
# ===========================================================================
def transform(raw: dict) -> dict:
    banner("TRANSFORM  —  clean + model into star schema")

    # ---- dim_customer ----------------------------------------------------
    cust = raw["customers"].copy()
    before = len(cust)
    cust = cust.drop_duplicates(subset="customer_id", keep="first")
    print(f"  dim_customer: dropped {before - len(cust)} duplicate rows")

    cust["first_name"] = norm_text(cust["first_name"])
    cust["last_name"] = norm_text(cust["last_name"])
    cust["country"] = normalize_country(cust["country"])
    cust["plan_type"] = cust["plan_type"].astype("string").str.strip().str.lower()

    # handle nulls / junk
    cust["country"] = cust["country"].fillna("Unknown")
    cust["email"] = cust["email"].fillna("unknown@unknown")
    cust["age"] = pd.to_numeric(cust["age"], errors="coerce")
    cust.loc[(cust["age"] < 13) | (cust["age"] > 100), "age"] = np.nan
    cust["signup_date"] = parse_mixed_dates(cust["signup_date"])

    cust = cust.sort_values("customer_id").reset_index(drop=True)
    cust.insert(0, "customer_key", range(1, len(cust) + 1))  # surrogate key
    dim_customer = cust[[
        "customer_key", "customer_id", "first_name", "last_name", "email",
        "country", "age", "plan_type", "signup_date",
    ]]

    # ---- dim_product -----------------------------------------------------
    prod = raw["products"].copy()
    before = len(prod)
    prod = prod.drop_duplicates(subset="product_id", keep="first")
    print(f"  dim_product : dropped {before - len(prod)} duplicate rows")

    prod["track_title"] = norm_text(prod["track_title"])
    prod["artist"] = norm_text(prod["artist"])
    prod["genre"] = prod["genre"].astype("string").str.strip().str.lower()
    # consolidate genre spellings
    prod["genre"] = prod["genre"].replace({"hip hop": "hip-hop", "r&b": "rnb"})
    prod["genre"] = prod["genre"].str.title().str.replace("Rnb", "R&B")
    prod["unit_price"] = pd.to_numeric(prod["unit_price"], errors="coerce")
    prod["unit_price"] = prod["unit_price"].fillna(
        round(prod["unit_price"].median(), 2)
    )
    prod["duration_sec"] = pd.to_numeric(prod["duration_sec"], errors="coerce")
    prod["duration_sec"] = prod["duration_sec"].fillna(
        prod["duration_sec"].median()
    ).astype(int)

    prod = prod.sort_values("product_id").reset_index(drop=True)
    prod.insert(0, "product_key", range(1, len(prod) + 1))  # surrogate key
    dim_product = prod[[
        "product_key", "product_id", "track_title", "artist", "genre",
        "unit_price", "duration_sec",
    ]]

    # ---- clean orders (staging for the fact) -----------------------------
    orders = raw["orders"].copy()
    before = len(orders)
    orders = orders.drop_duplicates(subset="order_id", keep="first")
    print(f"  fact_sales  : dropped {before - len(orders)} duplicate orders")

    orders["status"] = orders["status"].astype("string").str.strip().str.lower()
    orders["order_ts"] = parse_mixed_dates(orders["order_ts"])
    orders["quantity"] = pd.to_numeric(orders["quantity"], errors="coerce")
    # business rule: a missing quantity on a stream event defaults to 1
    orders["quantity"] = orders["quantity"].fillna(1).astype(int)

    # keep only completed, revenue-generating events in the fact
    before = len(orders)
    orders = orders[orders["status"] == "completed"].copy()
    print(f"  fact_sales  : filtered out {before - len(orders)} "
          f"non-completed events (refunded/cancelled)")

    # drop any order whose timestamp could not be parsed
    before = len(orders)
    orders = orders.dropna(subset=["order_ts"])
    if before - len(orders):
        print(f"  fact_sales  : dropped {before - len(orders)} "
              f"rows with unparseable timestamps")

    orders["order_date"] = orders["order_ts"].dt.normalize()

    # ---- dim_date --------------------------------------------------------
    unique_dates = pd.Series(orders["order_date"].unique()).dropna()
    dim_date = pd.DataFrame({"full_date": pd.to_datetime(unique_dates)})
    dim_date = dim_date.sort_values("full_date").reset_index(drop=True)
    # smart integer surrogate key: YYYYMMDD
    dim_date["date_key"] = (
        dim_date["full_date"].dt.strftime("%Y%m%d").astype(int)
    )
    dim_date["year"] = dim_date["full_date"].dt.year
    dim_date["quarter"] = dim_date["full_date"].dt.quarter
    dim_date["month"] = dim_date["full_date"].dt.month
    dim_date["month_name"] = dim_date["full_date"].dt.strftime("%B")
    dim_date["day"] = dim_date["full_date"].dt.day
    dim_date["day_of_week"] = dim_date["full_date"].dt.day_name()
    dim_date["is_weekend"] = dim_date["full_date"].dt.weekday >= 5
    dim_date = dim_date[[
        "date_key", "full_date", "year", "quarter", "month", "month_name",
        "day", "day_of_week", "is_weekend",
    ]]

    # ---- fact_sales ------------------------------------------------------
    fact = orders.merge(
        dim_customer[["customer_key", "customer_id"]],
        on="customer_id", how="left",
    ).merge(
        dim_product[["product_key", "product_id", "unit_price"]],
        on="product_id", how="left",
    )
    fact["date_key"] = fact["order_date"].dt.strftime("%Y%m%d").astype(int)
    fact["revenue"] = (fact["quantity"] * fact["unit_price"]).round(2)

    fact = fact.sort_values("order_id").reset_index(drop=True)
    fact.insert(0, "sales_key", range(1, len(fact) + 1))  # surrogate key
    fact_sales = fact[[
        "sales_key", "order_id", "customer_key", "product_key", "date_key",
        "quantity", "unit_price", "revenue",
    ]]

    print(f"\n  modeled tables:")
    print(f"    fact_sales   {len(fact_sales):>5} rows")
    print(f"    dim_customer {len(dim_customer):>5} rows")
    print(f"    dim_product  {len(dim_product):>5} rows")
    print(f"    dim_date     {len(dim_date):>5} rows")

    return {
        "fact_sales": fact_sales,
        "dim_customer": dim_customer,
        "dim_product": dim_product,
        "dim_date": dim_date,
    }


# ===========================================================================
# LOAD
# ===========================================================================
def load(tables: dict) -> None:
    banner("LOAD  —  write CSVs + SQLite warehouse")

    for name, df in tables.items():
        path = os.path.join(WH_DIR, f"{name}.csv")
        df.to_csv(path, index=False)
        print(f"  wrote {name}.csv")

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        # load dims first, then fact (logical dependency order)
        for name in ["dim_customer", "dim_product", "dim_date", "fact_sales"]:
            tables[name].to_sql(name, conn, if_exists="replace", index=False)
            print(f"  loaded table {name} into warehouse.db")
        # helpful indexes on the fact foreign keys
        cur = conn.cursor()
        cur.execute("CREATE INDEX idx_fact_cust ON fact_sales(customer_key)")
        cur.execute("CREATE INDEX idx_fact_prod ON fact_sales(product_key)")
        cur.execute("CREATE INDEX idx_fact_date ON fact_sales(date_key)")
        conn.commit()
        print("  created indexes on fact foreign keys")
    finally:
        conn.close()
    print(f"\n  warehouse.db at: {DB_PATH}")


# ===========================================================================
# DATA QUALITY
# ===========================================================================
def data_quality(tables: dict) -> bool:
    banner("DATA QUALITY REPORT")
    ok = True

    fact = tables["fact_sales"]
    dim_customer = tables["dim_customer"]
    dim_product = tables["dim_product"]
    dim_date = tables["dim_date"]

    # -- 1. row counts -----------------------------------------------------
    print("\n[1] Row counts")
    for name, df in tables.items():
        print(f"    {name:<13} {len(df):>5} rows")
        if len(df) == 0:
            print(f"      FAIL: {name} is empty")
            ok = False

    # -- 2. nulls in key columns ------------------------------------------
    print("\n[2] Null checks on key columns")
    key_cols = {
        "fact_sales": ["sales_key", "customer_key", "product_key",
                       "date_key", "revenue"],
        "dim_customer": ["customer_key", "customer_id"],
        "dim_product": ["product_key", "product_id", "unit_price"],
        "dim_date": ["date_key", "full_date"],
    }
    for tbl, cols in key_cols.items():
        for col in cols:
            n = int(tables[tbl][col].isna().sum())
            flag = "OK " if n == 0 else "FAIL"
            if n:
                ok = False
            print(f"    [{flag}] {tbl}.{col:<14} nulls = {n}")

    # -- 3. uniqueness of surrogate / business keys ------------------------
    print("\n[3] Primary-key uniqueness")
    uniq_checks = [
        ("fact_sales", "sales_key"),
        ("dim_customer", "customer_key"),
        ("dim_product", "product_key"),
        ("dim_date", "date_key"),
    ]
    for tbl, col in uniq_checks:
        dup = int(tables[tbl][col].duplicated().sum())
        flag = "OK " if dup == 0 else "FAIL"
        if dup:
            ok = False
        print(f"    [{flag}] {tbl}.{col:<14} duplicate keys = {dup}")

    # -- 4. referential integrity -----------------------------------------
    print("\n[4] Referential integrity (every fact FK exists in its dim)")
    orphan_cust = (~fact["customer_key"].isin(dim_customer["customer_key"])).sum()
    orphan_prod = (~fact["product_key"].isin(dim_product["product_key"])).sum()
    orphan_date = (~fact["date_key"].isin(dim_date["date_key"])).sum()
    for label, n in [
        ("fact_sales.customer_key -> dim_customer", orphan_cust),
        ("fact_sales.product_key  -> dim_product", orphan_prod),
        ("fact_sales.date_key     -> dim_date", orphan_date),
    ]:
        flag = "OK " if n == 0 else "FAIL"
        if n:
            ok = False
        print(f"    [{flag}] {label:<42} orphans = {int(n)}")

    # -- 5. business-rule sanity ------------------------------------------
    print("\n[5] Business-rule checks")
    neg_rev = int((fact["revenue"] < 0).sum())
    zero_qty = int((fact["quantity"] <= 0).sum())
    for label, n in [
        ("revenue < 0", neg_rev),
        ("quantity <= 0", zero_qty),
    ]:
        flag = "OK " if n == 0 else "FAIL"
        if n:
            ok = False
        print(f"    [{flag}] rows with {label:<16} = {n}")

    print("\n" + "-" * 68)
    print(f"  OVERALL: {'PASS — all data-quality checks passed' if ok else 'FAIL'}")
    print("-" * 68)
    return ok


def main():
    raw = extract()
    tables = transform(raw)
    load(tables)
    passed = data_quality(tables)
    if not passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
