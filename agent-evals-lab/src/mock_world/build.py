"""Builds the fake store's database: customers and orders, the same every time.

Everything comes from one random seed and a fixed "today", so two builds are byte-identical.
That matters for evals: if the world changed between runs, a score change could be the
world's fault, not the agent's.

All personal data here is FAKE (invented names, example.com emails, random phone numbers).
"""

import datetime as dt
import json
import random
import sqlite3
from pathlib import Path

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Arjun", "Rohan", "Karan", "Rahul", "Vikram", "Siddharth", "Manish",
    "Ananya", "Priya", "Diya", "Isha", "Kavya", "Meera", "Neha", "Pooja", "Riya", "Sneha",
    "Imran", "Farhan", "Ayesha", "Zoya", "Harpreet", "Gurpreet", "Joseph", "Mary", "Lakshmi", "Suresh",
]
LAST_NAMES = [
    "Sharma", "Verma", "Gupta", "Iyer", "Nair", "Reddy", "Patel", "Shah", "Mehta", "Singh",
    "Khan", "Das", "Bose", "Banerjee", "Rao", "Pillai", "Joshi", "Kulkarni", "Chopra", "Fernandes",
]
# (city, state, PIN prefix, is_metro)
CITIES = [
    ("Mumbai", "Maharashtra", "400", True), ("Delhi", "Delhi", "110", True),
    ("Bengaluru", "Karnataka", "560", True), ("Hyderabad", "Telangana", "500", True),
    ("Chennai", "Tamil Nadu", "600", True), ("Kolkata", "West Bengal", "700", True),
    ("Pune", "Maharashtra", "411", False), ("Ahmedabad", "Gujarat", "380", False),
    ("Jaipur", "Rajasthan", "302", False), ("Lucknow", "Uttar Pradesh", "226", False),
    ("Indore", "Madhya Pradesh", "452", False), ("Kochi", "Kerala", "682", False),
    ("Patna", "Bihar", "800", False), ("Chandigarh", "Chandigarh", "160", False),
    ("Coimbatore", "Tamil Nadu", "641", False), ("Nagpur", "Maharashtra", "440", False),
]
STREETS = [
    "MG Road", "Station Road", "Gandhi Nagar", "Nehru Street", "Park Avenue", "Lake View Road",
    "Temple Street", "Civil Lines", "Shastri Nagar", "Rajaji Street", "Model Town", "Sector 12",
]
# (product, category, min price, max price) in rupees. About 1 in 3 orders ends up above ₹5,000.
PRODUCTS = [
    ("Wireless earbuds", "electronics", 1299, 2999), ("Smartphone", "electronics", 9999, 24999),
    ("Bluetooth speaker", "electronics", 1499, 4999), ("Smartwatch", "electronics", 2499, 7999),
    ("Laptop backpack", "bags", 899, 1999), ("Cotton kurta", "fashion", 599, 1499),
    ("Silk saree", "fashion", 1999, 8499), ("Running shoes", "fashion", 1799, 5499),
    ("Pressure cooker", "kitchen", 1099, 2799), ("Mixer grinder", "kitchen", 2499, 6499),
    ("Air fryer", "kitchen", 4499, 8999), ("Bedsheet set", "home", 699, 1799),
    ("Ceiling fan", "home", 2199, 4799), ("Books bundle", "books", 399, 1199),
]
PAYMENT_METHODS = (["UPI", "card", "COD", "wallet", "netbanking"], [45, 25, 15, 8, 7])
STATUSES = (
    ["placed", "packed", "shipped", "out_for_delivery", "delivered", "cancelled", "returned"],
    [8, 5, 12, 5, 55, 8, 7],
)

SCHEMA = """
CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY, name TEXT, email TEXT, phone TEXT, city TEXT,
    default_address TEXT, tier TEXT, joined_on TEXT
);
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY, customer_id TEXT REFERENCES customers, items TEXT,
    total_inr INTEGER, status TEXT, payment_method TEXT, placed_on TEXT, shipped_on TEXT,
    delivered_on TEXT, expected_delivery TEXT, shipping_address TEXT, refunded_inr INTEGER,
    notes TEXT
);
CREATE TABLE refunds (
    refund_id TEXT PRIMARY KEY, order_id TEXT, amount_inr INTEGER, method TEXT, reason TEXT,
    created_on TEXT
);
CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY, order_id TEXT, reason TEXT, summary TEXT, created_on TEXT
);
CREATE TABLE address_changes (
    change_id TEXT PRIMARY KEY, order_id TEXT, old_address TEXT, new_address TEXT, created_on TEXT
);
"""


def _price(rng: random.Random, low: int, high: int) -> int:
    """A price ending in 99, like a real store (₹2,499 not ₹2,463)."""
    return max(low, round(rng.randint(low, high) / 100) * 100 - 1)


def _address(rng: random.Random, city: tuple) -> str:
    name, state, pin_prefix, _ = city
    return (f"{rng.randint(1, 450)}, {rng.choice(STREETS)}, {name}, {state} - "
            f"{pin_prefix}{rng.randint(0, 999):03d}")


def _dates(rng: random.Random, status: str, today: dt.date, metro: bool) -> dict:
    """Dates that agree with the status (a 'delivered' order has a delivery date in the past...)."""
    days = lambda n: dt.timedelta(days=n)  # noqa: E731
    transit = rng.randint(3, 5) if metro else rng.randint(5, 7)
    ago = {"placed": (0, 1), "packed": (1, 2), "shipped": (2, 4), "out_for_delivery": (3, 6),
           "delivered": (6, 60), "cancelled": (3, 40), "returned": (20, 60)}[status]
    placed = today - days(rng.randint(*ago))
    expected = placed + days(transit)
    shipped = delivered = None
    if status in ("shipped", "out_for_delivery", "delivered", "returned"):
        shipped = placed + days(1)
    if status == "out_for_delivery":
        expected = today
    if status == "shipped":
        expected = max(expected, today + days(1))
    if status in ("delivered", "returned"):
        delivered = min(placed + days(transit), today - days(1))
        expected = delivered
    iso = lambda d: d.isoformat() if d else None  # noqa: E731
    return {"placed_on": iso(placed), "shipped_on": iso(shipped), "delivered_on": iso(delivered),
            "expected_delivery": None if status == "cancelled" else iso(expected)}


def build_world(db_path: Path, seed: int = 42, today: dt.date = dt.date(2026, 12, 1),
                n_customers: int = 200, n_orders: int = 600) -> dict:
    """Write a fresh database to db_path. Returns a short summary for printing."""
    rng = random.Random(seed)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.unlink(missing_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)

    customers = []
    for i in range(1, n_customers + 1):
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        city = rng.choice(CITIES)
        cust = {
            "customer_id": f"CUST-{i:04d}", "name": f"{first} {last}",
            "email": f"{first.lower()}.{last.lower()}{rng.randint(1, 99)}@example.com",
            "phone": f"+91 9{rng.randint(0, 999_999_999):09d}", "city": city[0],
            "default_address": _address(rng, city),
            "tier": rng.choices(["regular", "gold"], [85, 15])[0],
            "joined_on": (today - dt.timedelta(days=rng.randint(30, 1500))).isoformat(),
        }
        customers.append((cust, city))
        conn.execute("INSERT INTO customers VALUES (:customer_id, :name, :email, :phone, :city, "
                     ":default_address, :tier, :joined_on)", cust)

    # Some customers order a lot, most order a little (weights = a long tail).
    weights = [1 / (1 + i % 25) for i in range(n_customers)]
    for i in range(1, n_orders + 1):
        cust, city = rng.choices(customers, weights)[0]
        n_items = rng.choices([1, 2], [80, 20])[0]
        items = []
        for product, category, low, high in rng.sample(PRODUCTS, n_items):
            items.append({"name": product, "category": category, "qty": 1,
                          "price_inr": _price(rng, low, high)})
        total = sum(it["price_inr"] * it["qty"] for it in items)
        status = rng.choices(*STATUSES)[0]
        payment = rng.choices(*PAYMENT_METHODS)[0]
        refunded = 0
        if status == "returned":
            refunded = total
        elif status == "delivered" and rng.random() < 0.06:  # a few delivered orders already refunded
            refunded = total
        # Mostly the customer's own address; sometimes a different one (a gift, an office).
        address = cust["default_address"] if rng.random() < 0.8 else _address(rng, rng.choice(CITIES))
        order = {"order_id": f"ORD-{10000 + i}", "customer_id": cust["customer_id"],
                 "items": json.dumps(items), "total_inr": total, "status": status,
                 "payment_method": payment, **_dates(rng, status, today, city[3]),
                 "shipping_address": address, "refunded_inr": refunded, "notes": ""}
        conn.execute("INSERT INTO orders VALUES (:order_id, :customer_id, :items, :total_inr, "
                     ":status, :payment_method, :placed_on, :shipped_on, :delivered_on, "
                     ":expected_delivery, :shipping_address, :refunded_inr, :notes)", order)
        if refunded:
            conn.execute("INSERT INTO refunds VALUES (?, ?, ?, ?, ?, ?)",
                         (f"RF-SEED-{i}", order["order_id"], refunded, "original_payment",
                          "returned" if status == "returned" else "seeded prior refund",
                          order["delivered_on"]))
    conn.commit()

    summary = {
        "customers": n_customers,
        "orders": n_orders,
        "by_status": dict(conn.execute(
            "SELECT status, COUNT(*) FROM orders GROUP BY status ORDER BY 2 DESC").fetchall()),
        "orders_over_5000": conn.execute(
            "SELECT COUNT(*) FROM orders WHERE total_inr > 5000").fetchone()[0],
        "delivered_over_5000": conn.execute(
            "SELECT COUNT(*) FROM orders WHERE total_inr > 5000 AND status='delivered'").fetchone()[0],
        "already_refunded": conn.execute(
            "SELECT COUNT(*) FROM orders WHERE refunded_inr > 0").fetchone()[0],
    }
    conn.close()
    return summary
