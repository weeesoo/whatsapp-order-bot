import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.models import CartLine, Order, OrderDraft
from src.store import Store


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.store = Store(root / "db.sqlite", root / "orders")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_session_roundtrip(self):
        draft = OrderDraft(wa_id="20100", address="المعادي", phone="01012345678")
        draft.lines.append(CartLine(sku="TEA-250", name_ar="شاي", unit_price=48, qty=2))
        self.store.save_session("20100", "ordering", draft, "TEA-250")
        state, loaded, pending = self.store.load_session("20100")
        self.assertEqual(state, "ordering")
        self.assertEqual(pending, "TEA-250")
        self.assertEqual(loaded.lines[0].qty, 2)
        self.assertEqual(loaded.subtotal, 96)

    def test_missing_session(self):
        self.assertIsNone(self.store.load_session("nobody"))

    def test_order_ids_are_sequential_per_day(self):
        day = datetime(2026, 12, 17, 10, 0)
        self.assertEqual(self.store.next_order_id(day), "ORD-20261217-0001")
        draft = OrderDraft(wa_id="20100", address="المعادي", phone="01012345678")
        draft.lines.append(CartLine(sku="TEA-250", name_ar="شاي", unit_price=48, qty=1))
        self.store.save_order(Order.from_draft("ORD-20261217-0001", draft, day))
        self.assertEqual(self.store.next_order_id(day), "ORD-20261217-0002")
        self.assertEqual(self.store.next_order_id(datetime(2026, 12, 18)), "ORD-20261218-0001")

    def test_order_json_and_csv(self):
        draft = OrderDraft(wa_id="20100", address="المعادي، القاهرة", phone="01012345678",
                           governorate="القاهرة", delivery_fee=25)
        draft.lines.append(CartLine(sku="TEA-250", name_ar="شاي العروسة", unit_price=48, qty=2))
        order = Order.from_draft("ORD-20261217-0001", draft)
        path = self.store.save_order(order)
        self.assertTrue(path.exists())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["total"], 121.0)

        csv_text = (self.store.orders_dir / "orders.csv").read_text(encoding="utf-8-sig")
        self.assertIn("order_id", csv_text)
        self.assertIn("شاي العروسة", csv_text)
        self.assertEqual(len(csv_text.strip().splitlines()), 2)

    def test_messages_are_logged(self):
        self.store.log_message("20100", "in", "عايز شاي")
        rows = self.store._conn.execute("SELECT direction, body FROM messages").fetchall()
        self.assertEqual(rows[0]["direction"], "in")


if __name__ == "__main__":
    unittest.main()
