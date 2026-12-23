"""
generate_raw_data.py
--------------------
Generate realistic SIMULATED raw source data for a music-streaming-service
scenario, as if extracted from several different operational systems.

The data is intentionally MESSY so the Transform stage of the ETL has real
work to do:
  - inconsistent casing / whitespace in text fields
  - mixed date formats
  - a scattering of NULLs
  - duplicate rows
  - a few out-of-range / junk values

Outputs (written to data/raw/):
  - raw_customers.csv   (from a "CRM / signup" system)
  - raw_products.csv    (song/track catalog from a "content" system)
  - raw_orders.csv      (stream/purchase events from a "billing" system)

Everything is seeded so the numbers are reproducible.
"""

import os
import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW_DIR = os.path.join(ROOT, "data", "raw")
os.makedirs(RAW_DIR, exist_ok=True)

N_CUSTOMERS = 400
N_PRODUCTS = 120
N_ORDERS = 5000

# ---------------------------------------------------------------------------
# Reference pools
# ---------------------------------------------------------------------------
FIRST_NAMES = [
    "james", "mary", "John", "patricia", "Robert", "jennifer", "michael",
    "linda", "william", "Elizabeth", "david", "barbara", "richard", "susan",
    "joseph", "jessica", "Thomas", "sarah", "charles", "karen", "amara",
    "chidi", "ngozi", "kwame", "fatima", "omar", "mei", "hiroshi", "sofia",
    "mateo",
]
LAST_NAMES = [
    "smith", "Johnson", "williams", "brown", "jones", "garcia", "miller",
    "davis", "rodriguez", "martinez", "okafor", "adeyemi", "kone", "nguyen",
    "tanaka", "khan", "silva", "rossi", "mueller", "andersen",
]
# Deliberately inconsistent country spellings/casings across source rows
COUNTRIES = [
    "USA", "usa", "United States", "U.S.A.",
    "Canada", "canada", "CA",
    "UK", "United Kingdom", "uk",
    "Nigeria", "nigeria", "NG",
    "Japan", "japan", "JP",
    "Germany", "germany",
    "Brazil", "brazil", "BR",
]
PLANS = ["free", "Free", "FREE", "premium", "Premium", "PREMIUM", "family", "Family"]

GENRES = [
    "Pop", "pop", "Hip-Hop", "hip hop", "Rock", "rock", "Electronic",
    "electronic", "Jazz", "jazz", "Classical", "R&B", "r&b", "Afrobeats",
    "afrobeats", "Country", "Latin",
]
ARTISTS = [
    "The Midnight Owls", "DJ Solace", "Amara Vale", "Neon Cathedral",
    "Kwame & the Kings", "Luna Drift", "Static Bloom", "Velvet Circuit",
    "The Paper Tigers", "Echo Harbor", "Nova Sahel", "Glass Antelope",
    "Marrow", "Saint Clare", "Low Orbit", "The Cedar Sessions",
]
WORD_A = ["Golden", "Midnight", "Electric", "Silent", "Broken", "Velvet",
          "Neon", "Paper", "Crimson", "Hollow", "Distant", "Fading"]
WORD_B = ["Hearts", "Rivers", "Machines", "Dreams", "Ghosts", "Summers",
          "Letters", "Horizons", "Echoes", "Shadows", "Highways", "Lanterns"]


def messy_case(s: str) -> str:
    """Randomly perturb casing/whitespace to simulate dirty source data."""
    roll = random.random()
    if roll < 0.15:
        return s.upper()
    if roll < 0.30:
        return s.lower()
    if roll < 0.40:
        return f"  {s} "  # stray whitespace
    return s


# ---------------------------------------------------------------------------
# 1) raw_customers.csv  —  CRM / signup system
# ---------------------------------------------------------------------------
def gen_customers() -> pd.DataFrame:
    rows = []
    start = datetime(2023, 1, 1)
    for i in range(1, N_CUSTOMERS + 1):
        fn = random.choice(FIRST_NAMES)
        ln = random.choice(LAST_NAMES)

        # signup date in a mix of formats
        d = start + timedelta(days=random.randint(0, 900))
        fmt = random.choice(["%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y", "%Y/%m/%d"])
        signup = d.strftime(fmt)

        # ~5% missing email, ~3% missing country
        email = f"{fn.strip()}.{ln.strip()}{i}@example.com"
        if random.random() < 0.05:
            email = np.nan

        country = random.choice(COUNTRIES)
        if random.random() < 0.03:
            country = np.nan

        age = random.randint(16, 70)
        if random.random() < 0.02:
            age = -1  # junk value to be cleaned

        rows.append(
            {
                "customer_id": i,
                "first_name": messy_case(fn.strip()),
                "last_name": messy_case(ln.strip()),
                "email": email,
                "country": country,
                "age": age,
                "plan_type": random.choice(PLANS),
                "signup_date": signup,
            }
        )

    df = pd.DataFrame(rows)
    # inject ~20 exact duplicate rows
    dups = df.sample(20, random_state=SEED)
    df = pd.concat([df, dups], ignore_index=True)
    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)  # shuffle
    return df


# ---------------------------------------------------------------------------
# 2) raw_products.csv  —  content / catalog system (tracks)
# ---------------------------------------------------------------------------
def gen_products() -> pd.DataFrame:
    rows = []
    for i in range(1, N_PRODUCTS + 1):
        title = f"{random.choice(WORD_A)} {random.choice(WORD_B)}"
        genre = random.choice(GENRES)
        artist = random.choice(ARTISTS)

        # price: premium streams cost a small per-stream royalty-style amount
        price = round(random.uniform(0.30, 1.80), 2)
        if random.random() < 0.02:
            price = np.nan

        duration = random.randint(95, 380)  # seconds
        if random.random() < 0.02:
            duration = np.nan

        rows.append(
            {
                "product_id": i,
                "track_title": messy_case(title),
                "artist": artist,
                "genre": genre,
                "unit_price": price,
                "duration_sec": duration,
            }
        )

    df = pd.DataFrame(rows)
    dups = df.sample(8, random_state=SEED)
    df = pd.concat([df, dups], ignore_index=True)
    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# 3) raw_orders.csv  —  billing / event system (streams & purchases)
# ---------------------------------------------------------------------------
def gen_orders() -> pd.DataFrame:
    rows = []
    start = datetime(2024, 1, 1)
    end = datetime(2025, 12, 31)
    span_days = (end - start).days

    for i in range(1, N_ORDERS + 1):
        cust = random.randint(1, N_CUSTOMERS)
        prod = random.randint(1, N_PRODUCTS)

        d = start + timedelta(days=random.randint(0, span_days))
        # mixed timestamp/date formats
        fmt = random.choice(
            ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y %H:%M", "%d-%b-%Y"]
        )
        ts = (d + timedelta(minutes=random.randint(0, 1439))).strftime(fmt)

        qty = random.choices([1, 1, 1, 2, 3], weights=[60, 15, 10, 10, 5])[0]

        # ~4% missing quantity
        if random.random() < 0.04:
            qty = np.nan

        status = random.choice(
            ["completed", "Completed", "COMPLETED", "refunded", "Refunded",
             "cancelled"]
        )

        rows.append(
            {
                "order_id": i,
                "customer_id": cust,
                "product_id": prod,
                "order_ts": ts,
                "quantity": qty,
                "status": status,
            }
        )

    df = pd.DataFrame(rows)
    # inject ~40 exact duplicate rows (same order_id resubmitted)
    dups = df.sample(40, random_state=SEED)
    df = pd.concat([df, dups], ignore_index=True)
    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)
    return df


def main():
    customers = gen_customers()
    products = gen_products()
    orders = gen_orders()

    customers.to_csv(os.path.join(RAW_DIR, "raw_customers.csv"), index=False)
    products.to_csv(os.path.join(RAW_DIR, "raw_products.csv"), index=False)
    orders.to_csv(os.path.join(RAW_DIR, "raw_orders.csv"), index=False)

    print("Raw data generated in:", RAW_DIR)
    print(f"  raw_customers.csv : {len(customers):>5} rows "
          f"(incl. injected duplicates)")
    print(f"  raw_products.csv  : {len(products):>5} rows "
          f"(incl. injected duplicates)")
    print(f"  raw_orders.csv    : {len(orders):>5} rows "
          f"(incl. injected duplicates)")


if __name__ == "__main__":
    main()
