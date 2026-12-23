"""
make_schema_diagram.py
----------------------
Draw a simple star-schema diagram (fact in the center, dimensions around it)
as a PNG using matplotlib. Pure documentation helper — not part of the ETL.

Run:  python3 docs/make_schema_diagram.py
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "star_schema.png")

# Brand-neutral, color-blind-safe palette
FACT_FILL = "#1F3A5F"
FACT_EDGE = "#0F2038"
DIM_FILL = "#E8EEF5"
DIM_EDGE = "#4A6FA5"
TEXT_DARK = "#14202E"
LINE = "#8CA3C0"

fig, ax = plt.subplots(figsize=(11, 8))
ax.set_xlim(0, 10)
ax.set_ylim(0, 10)
ax.axis("off")


def box(x, y, w, h, title, cols, fill, edge, title_color):
    ax.add_patch(
        FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.02,rounding_size=0.12",
            linewidth=1.6, edgecolor=edge, facecolor=fill, zorder=3,
        )
    )
    ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="top",
            fontsize=11, fontweight="bold", color=title_color, zorder=4)
    ax.text(x + 0.18, y + h - 0.62, "\n".join(cols), ha="left", va="top",
            fontsize=8.2, color=TEXT_DARK, family="monospace", zorder=4)


# center of fact
fx, fy, fw, fh = 3.8, 4.0, 2.4, 2.1
# dimension positions (top, left, right)
dims = {
    "dim_date": (3.9, 7.6, 2.2, 2.0),
    "dim_customer": (0.4, 4.1, 2.6, 1.9),
    "dim_product": (7.0, 4.1, 2.6, 1.9),
}
dim_cols = {
    "dim_date": ["PK date_key", "full_date", "year, quarter", "month, day",
                 "day_of_week", "is_weekend"],
    "dim_customer": ["PK customer_key", "customer_id", "first/last_name",
                     "email, country", "age, plan_type", "signup_date"],
    "dim_product": ["PK product_key", "product_id", "track_title", "artist",
                    "genre", "unit_price, duration"],
}

# connector lines (fact center to each dim center)
fcx, fcy = fx + fw / 2, fy + fh / 2
for name, (dx, dy, dw, dh) in dims.items():
    ax.plot([fcx, dx + dw / 2], [fcy, dy + dh / 2],
            color=LINE, linewidth=1.4, zorder=1)

# fact box
box(fx, fy, fw, fh, "fact_sales",
    ["PK sales_key", "FK customer_key", "FK product_key", "FK date_key",
     "quantity", "unit_price", "revenue"],
    FACT_FILL, FACT_EDGE, "white")

# dimension boxes
for name, (dx, dy, dw, dh) in dims.items():
    box(dx, dy, dw, dh, name, dim_cols[name], DIM_FILL, DIM_EDGE, TEXT_DARK)

ax.text(5.0, 9.6, "Music-Streaming Data Warehouse — Star Schema",
        ha="center", fontsize=13, fontweight="bold", color=TEXT_DARK)
ax.text(5.0, 0.5,
        "Grain: one row in fact_sales per completed order line "
        "(customer x track x day)",
        ha="center", fontsize=9, style="italic", color="#43546A")

fig.tight_layout()
fig.savefig(OUT, dpi=140, bbox_inches="tight")
print("Saved", OUT)
