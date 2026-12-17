"""SQLite persistence for conversation sessions and confirmed orders.

Orders are written twice on purpose: a row in SQLite (fast lookups, reports)
and a JSON + CSV file on disk (what the shop owner opens in Excel or hands to
the delivery guy).
"""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from .models import Order, OrderDraft

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    wa_id        TEXT PRIMARY KEY,
    state        TEXT NOT NULL,
    draft_json   TEXT NOT NULL DEFAULT '{}',
    pending_sku  TEXT,
    updated_at   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    order_id     TEXT PRIMARY KEY,
    created_at   TEXT NOT NULL,
    wa_id        TEXT NOT NULL,
    phone        TEXT NOT NULL,
    governorate  TEXT,
    total        REAL NOT NULL,
    status       TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    wa_id      TEXT NOT NULL,
    direction  TEXT NOT NULL,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

CSV_COLUMNS = [
    "order_id", "created_at", "customer_name", "phone", "governorate",
    "address", "items", "subtotal", "delivery_fee", "total",
    "payment_method", "status", "notes",
]


class Store:
    def __init__(self, db_path: Path | str, orders_dir: Path | str | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.orders_dir = Path(orders_dir) if orders_dir else self.db_path.parent / "orders"
        self.orders_dir.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._conn  # open the first connection and create the schema

    @property
    def _conn(self) -> sqlite3.Connection:
        """One connection per thread: the webhook answers messages in parallel."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
            conn.commit()
            self._local.conn = conn
            self._connections.append(conn)
        return conn

    def close(self) -> None:
        for conn in self._connections:
            conn.close()
        self._connections.clear()

    # ---------------------------------------------------------------- sessions
    def load_session(self, wa_id: str) -> tuple[str, OrderDraft, str | None] | None:
        row = self._conn.execute(
            "SELECT state, draft_json, pending_sku FROM sessions WHERE wa_id = ?", (wa_id,)
        ).fetchone()
        if row is None:
            return None
        draft = OrderDraft.from_dict(json.loads(row["draft_json"]))
        return row["state"], draft, row["pending_sku"]

    def save_session(self, wa_id: str, state: str, draft: OrderDraft, pending_sku: str | None) -> None:
        self._conn.execute(
            """INSERT INTO sessions (wa_id, state, draft_json, pending_sku, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(wa_id) DO UPDATE SET
                 state = excluded.state,
                 draft_json = excluded.draft_json,
                 pending_sku = excluded.pending_sku,
                 updated_at = excluded.updated_at""",
            (wa_id, state, json.dumps(draft.to_dict(), ensure_ascii=False), pending_sku,
             datetime.now().isoformat(timespec="seconds")),
        )
        self._conn.commit()

    def reset_session(self, wa_id: str) -> None:
        self._conn.execute("DELETE FROM sessions WHERE wa_id = ?", (wa_id,))
        self._conn.commit()

    # ------------------------------------------------------------------ orders
    def next_order_id(self, now: datetime | None = None) -> str:
        now = now or datetime.now()
        prefix = f"ORD-{now:%Y%m%d}-"
        row = self._conn.execute(
            "SELECT COUNT(*) AS n FROM orders WHERE order_id LIKE ?", (prefix + "%",)
        ).fetchone()
        return f"{prefix}{row['n'] + 1:04d}"

    def save_order(self, order: Order) -> Path:
        self._conn.execute(
            """INSERT INTO orders (order_id, created_at, wa_id, phone, governorate, total, status, payload_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (order.order_id, order.created_at, order.wa_id, order.phone, order.governorate,
             order.total, order.status, order.to_json()),
        )
        self._conn.commit()
        path = self.orders_dir / f"{order.order_id}.json"
        path.write_text(order.to_json(), encoding="utf-8")
        self._append_csv(order)
        return path

    def _append_csv(self, order: Order) -> None:
        csv_path = self.orders_dir / "orders.csv"
        new_file = not csv_path.exists()
        items = " | ".join(
            f"{line.qty:g} x {line.name_ar}" for line in order.lines
        )
        with csv_path.open("a", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            if new_file:
                writer.writeheader()
            writer.writerow({
                "order_id": order.order_id,
                "created_at": order.created_at,
                "customer_name": order.customer_name,
                "phone": order.phone,
                "governorate": order.governorate,
                "address": order.address,
                "items": items,
                "subtotal": f"{order.subtotal:.2f}",
                "delivery_fee": f"{order.delivery_fee:.2f}",
                "total": f"{order.total:.2f}",
                "payment_method": order.payment_method,
                "status": order.status,
                "notes": order.notes,
            })

    def get_order(self, order_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT payload_json FROM orders WHERE order_id = ?", (order_id,)
        ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def count_orders(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"])

    # ---------------------------------------------------------------- messages
    def log_message(self, wa_id: str, direction: str, body: str) -> None:
        self._conn.execute(
            "INSERT INTO messages (wa_id, direction, body, created_at) VALUES (?, ?, ?, ?)",
            (wa_id, direction, body, datetime.now().isoformat(timespec="seconds")),
        )
        self._conn.commit()
