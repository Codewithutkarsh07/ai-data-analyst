"""Made-up demo datasets. A fixed seed keeps them identical on every run."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sales() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    n = 600
    products = {"Smartphone": ("Mobiles", 15999), "Feature Phone": ("Mobiles", 1799), "Earbuds": ("Accessories", 1499),
                "Charger": ("Accessories", 499), "Power Bank": ("Accessories", 1199), "Smart Watch": ("Wearables", 2999),
                "LED TV": ("Appliances", 22999), "Mixer": ("Appliances", 3499)}
    names = rng.choice(list(products), n, p=[.24, .1, .18, .18, .1, .1, .05, .05])
    qty = rng.integers(1, 6, n)
    price = np.array([products[p][1] for p in names]) * rng.uniform(0.92, 1.08, n)
    df = pd.DataFrame({
        "Order ID": [f"ORD-{10001 + i}" for i in range(n)],
        "Order Date": np.sort(pd.Timestamp("2026-01-01") + pd.to_timedelta(rng.integers(0, 360, n), unit="D")),
        "City": rng.choice(["Delhi", "Mumbai", "Jaipur", "Lucknow", "Patna"], n, p=[.3, .25, .2, .15, .1]),
        "Category": [products[p][0] for p in names],
        "Product": names,
        "Status": rng.choice(["Delivered", "Pending", "Returned"], n, p=[.86, .09, .05]),
        "Quantity": qty,
        "Unit Price": price.round(0),
        "Sales Amount": (qty * price).round(0),
    })
    # A few gaps and repeats so that the health panel has something to show.
    df.loc[rng.choice(n, 12, replace=False), "City"] = None
    return pd.concat([df, df.iloc[[5, 80, 200]]], ignore_index=True)


def inventory() -> pd.DataFrame:
    rng = np.random.default_rng(11)
    n = 240
    stock = rng.integers(0, 400, n)
    cost = rng.integers(80, 9000, n)
    return pd.DataFrame({
        "SKU": [f"SKU-{1000 + i}" for i in range(n)],
        "Last Restock": pd.Timestamp("2026-07-01") + pd.to_timedelta(rng.integers(0, 180, n), unit="D"),
        "Warehouse": rng.choice(["North", "South", "East", "West"], n),
        "Category": rng.choice(["Mobiles", "Accessories", "Appliances", "Wearables"], n),
        "Stock Status": np.where(stock == 0, "Out of Stock", np.where(stock < 40, "Low", "OK")),
        "Stock Qty": stock,
        "Unit Cost": cost,
        "Stock Value": stock * cost,
    })


def hr() -> pd.DataFrame:
    rng = np.random.default_rng(23)
    n = 200
    return pd.DataFrame({
        "Employee ID": [f"EMP-{100 + i}" for i in range(n)],
        "Joining Date": pd.Timestamp("2019-01-01") + pd.to_timedelta(rng.integers(0, 2800, n), unit="D"),
        "Department": rng.choice(["Sales", "Operations", "Accounts", "IT", "HR"], n, p=[.4, .25, .15, .12, .08]),
        "City": rng.choice(["Delhi", "Mumbai", "Jaipur", "Lucknow"], n),
        "Status": rng.choice(["Active", "Resigned"], n, p=[.88, .12]),
        "Age": rng.integers(21, 55, n),
        "Monthly Salary": rng.integers(18, 120, n) * 1000,
        "Performance Rating": rng.integers(1, 6, n),
    })


SAMPLES = {"Sales": sales, "Inventory": inventory, "HR": hr}
