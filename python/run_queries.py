"""
run_queries.py
--------------
Run the analytics queries in sql/analytics_queries.sql against the SQLite
warehouse and print the results. Proves the star schema is queryable with
standard SQL.

The .sql file uses "-- @name <query_name>" markers to label each statement;
this script splits on those markers so queries can be run and printed with a
heading each.

Run:  python3 python/run_queries.py        (after etl_pipeline.py)
"""

import os
import re
import sqlite3

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB_PATH = os.path.join(ROOT, "data", "warehouse", "warehouse.db")
SQL_PATH = os.path.join(ROOT, "sql", "analytics_queries.sql")


def load_named_queries(path: str) -> list:
    """Return [(name, sql), ...] split on '-- @name xxx' markers."""
    with open(path, "r") as fh:
        text = fh.read()
    parts = re.split(r"--\s*@name\s+(\w+)", text)
    # parts = [preamble, name1, body1, name2, body2, ...]
    queries = []
    for i in range(1, len(parts), 2):
        name = parts[i].strip()
        body = parts[i + 1]
        # strip comment lines, keep the SQL
        sql = "\n".join(
            ln for ln in body.splitlines() if not ln.strip().startswith("--")
        ).strip()
        if sql:
            queries.append((name, sql))
    return queries


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit("warehouse.db not found — run etl_pipeline.py first.")

    conn = sqlite3.connect(DB_PATH)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 100)
    try:
        for name, sql in load_named_queries(SQL_PATH):
            print("\n" + "=" * 68)
            print(f"QUERY: {name}")
            print("=" * 68)
            df = pd.read_sql_query(sql, conn)
            print(df.to_string(index=False))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
