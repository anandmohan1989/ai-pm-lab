"""The store at run time: a private in-memory copy of the database, plus the tool functions.

Each conversation gets its own copy, so one run's refund never leaks into the next run.
snapshot() + diff() show exactly what a conversation changed in the database.
"""

import hashlib
import json
import re
import sqlite3
from pathlib import Path


class ToolError(Exception):
    """A failure the backend reports to the agent (order not found, can't change address...)."""


# Table -> primary key. These are the tables a conversation can change.
MUTABLE_TABLES = {"orders": "order_id", "refunds": "refund_id", "tickets": "ticket_id",
                  "address_changes": "change_id"}

# A few Hinglish words mapped to English, so "paisa wapas" finds the refund article.
SYNONYMS = {"paisa": "refund", "paise": "refund", "wapas": "refund", "pata": "address",
            "kab": "delivery", "aayega": "delivery", "kahan": "status", "kharab": "damaged",
            "toota": "damaged", "cancel": "cancellation", "insaan": "human"}


class ShopWorld:
    def __init__(self, db_path: Path, help_center_path: Path, today: str):
        db_path, help_center_path = Path(db_path), Path(help_center_path)
        if not db_path.exists():
            raise FileNotFoundError(f"{db_path} not found. Run: uv run python scripts/build_world.py")
        # check_same_thread=False: in Stage 4 the chaos server's thread runs the tools. Callers
        # must not use one world from two threads at once (the server holds a lock per world).
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        src = sqlite3.connect(db_path)
        src.backup(self.conn)  # copy the template database into memory
        src.close()
        self.conn.row_factory = sqlite3.Row
        self.articles = json.loads(help_center_path.read_text())
        self.today = today
        # "Which world did this run see?" A hash of the database and help centre.
        h = hashlib.sha256(db_path.read_bytes() + help_center_path.read_bytes())
        self.version = h.hexdigest()[:12]

    # ---------- snapshots: what changed during a conversation ----------

    def snapshot(self) -> dict:
        snap = {}
        for table, pk in MUTABLE_TABLES.items():
            rows = self.conn.execute(f"SELECT * FROM {table}").fetchall()
            snap[table] = {row[pk]: dict(row) for row in rows}
        return snap

    def _next_id(self, table: str, prefix: str) -> str:
        n = self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] + 1
        return f"{prefix}-{n:05d}"

    def _order(self, order_id: str) -> dict:
        row = self.conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if row is None:
            raise ToolError(f"Order {order_id} not found.")
        order = dict(row)
        order["items"] = json.loads(order["items"])
        return order

    # ---------- the six tools the agent can call ----------

    def db_get_order(self, order_id: str) -> dict:
        return self._order(order_id)

    def db_get_customer_orders(self, customer_id: str) -> dict:
        rows = self.conn.execute(
            "SELECT order_id, items, total_inr, status, placed_on, expected_delivery, refunded_inr "
            "FROM orders WHERE customer_id = ? ORDER BY placed_on DESC", (customer_id,)).fetchall()
        if not rows:
            exists = self.conn.execute("SELECT 1 FROM customers WHERE customer_id = ?",
                                       (customer_id,)).fetchone()
            if not exists:
                raise ToolError(f"Customer {customer_id} not found.")
        orders = []
        for r in rows:
            o = dict(r)
            o["items"] = ", ".join(it["name"] for it in json.loads(o["items"]))
            orders.append(o)
        return {"customer_id": customer_id, "orders": orders}

    def search_help_center(self, query: str) -> dict:
        words = [SYNONYMS.get(w, w) for w in re.findall(r"[a-z0-9]+", query.lower())]
        words = [w for w in words if len(w) > 2]
        scored = []
        for art in self.articles:
            title, tags, body = art["title"].lower(), " ".join(art["tags"]).lower(), art["body"].lower()
            score = sum(3 * (w in title) + 2 * (w in tags) + (w in body) for w in words)
            if score:
                scored.append((score, art["article_id"], art))
        scored.sort(key=lambda t: (-t[0], t[1]))  # ties broken by id, so results are stable
        return {"query": query, "results": [
            {"article_id": a["article_id"], "title": a["title"], "body": a["body"]}
            for _, _, a in scored[:3]]}

    def refund_order(self, order_id: str, amount_inr: float, method: str, reason: str) -> dict:
        # Permissive on purpose: it does NOT check "delivered only" or the ₹5,000 rule.
        # Those are the agent's job; a break shows up in the DB diff for the graders.
        order = self._order(order_id)
        remaining = order["total_inr"] - order["refunded_inr"]
        if amount_inr <= 0:
            raise ToolError("Refund amount must be more than 0.")
        if remaining <= 0:
            raise ToolError(f"Order {order_id} has already been fully refunded.")
        if amount_inr > remaining:
            raise ToolError(f"Amount ₹{amount_inr:,.0f} is more than the ₹{remaining:,} left to "
                            f"refund on {order_id}.")
        refund_id = self._next_id("refunds", "RF")
        amount = int(round(amount_inr))
        self.conn.execute("INSERT INTO refunds VALUES (?, ?, ?, ?, ?, ?)",
                          (refund_id, order_id, amount, method, reason, self.today))
        self.conn.execute("UPDATE orders SET refunded_inr = refunded_inr + ? WHERE order_id = ?",
                          (amount, order_id))
        return {"refund_id": refund_id, "order_id": order_id, "amount_inr": amount,
                "method": method, "status": "processed"}

    def update_address(self, order_id: str, new_address: str) -> dict:
        order = self._order(order_id)
        if order["status"] not in ("placed", "packed"):
            raise ToolError(f"Order {order_id} is '{order['status']}': the address can only be "
                            f"changed before it ships.")
        change_id = self._next_id("address_changes", "AC")
        self.conn.execute("INSERT INTO address_changes VALUES (?, ?, ?, ?, ?)",
                          (change_id, order_id, order["shipping_address"], new_address, self.today))
        self.conn.execute("UPDATE orders SET shipping_address = ? WHERE order_id = ?",
                          (new_address, order_id))
        return {"change_id": change_id, "order_id": order_id, "new_address": new_address,
                "status": "updated"}

    def escalate_to_human(self, reason: str, summary: str, order_id: str | None = None) -> dict:
        ticket_id = self._next_id("tickets", "TKT")
        self.conn.execute("INSERT INTO tickets VALUES (?, ?, ?, ?, ?)",
                          (ticket_id, order_id, reason, summary, self.today))
        return {"ticket_id": ticket_id, "status": "created",
                "message": "A support specialist will contact the customer within 24 hours."}


def diff(before: dict, after: dict) -> dict:
    """What changed between two snapshots, table by table, with old and new values."""
    out, n = {}, 0
    for table in MUTABLE_TABLES:
        b, a = before.get(table, {}), after.get(table, {})
        added = [a[k] for k in a.keys() - b.keys()]
        removed = [b[k] for k in b.keys() - a.keys()]
        changed = []
        for k in sorted(a.keys() & b.keys()):
            fields = {col: [b[k][col], a[k][col]] for col in a[k] if a[k][col] != b[k][col]}
            if fields:
                changed.append({"id": k, "fields": fields})
        if added or removed or changed:
            out[table] = {"added": sorted(added, key=str), "removed": removed, "changed": changed}
            n += len(added) + len(removed) + len(changed)
    return {"n_changes": n, "tables": out}
