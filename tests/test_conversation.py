import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.catalog import Catalog
from src.config import Settings
from src.conversation import AWAIT_ADDRESS, AWAIT_CONFIRM, AWAIT_PHONE, AWAIT_QTY, ORDERING, OrderBot
from src.store import Store


class BotTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.settings = Settings(
            mock_mode=True,
            shop_name="بقالة النور",
            delivery_fee_default=35.0,
            db_path=root / "test.db",
            orders_dir=root / "orders",
        )
        self.store = Store(self.settings.db_path, self.settings.orders_dir)
        self.bot = OrderBot(
            self.settings,
            Catalog.load(),
            self.store,
            clock=lambda: datetime(2026, 12, 17, 14, 30, 0),
        )

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def say(self, text, wa_id="201001234567"):
        return "\n".join(self.bot.handle(wa_id, text, profile_name="محمود"))

    def state(self, wa_id="201001234567"):
        session = self.store.load_session(wa_id)
        return session[0] if session else None

    def order_paths(self):
        return sorted(self.settings.orders_dir.glob("*.json"))


class TestHappyPath(BotTestCase):
    def test_full_order_is_saved(self):
        self.assertIn("أهلاً بيك", self.say("السلام عليكم"))
        self.assertIn("عايز كام", self.say("عايز شاي"))
        self.say("2")
        self.say("خلاص")
        self.say("شارع 9، عمارة 12، الدور التالت، المعادي، القاهرة، جنب صيدلية العزبي")
        self.say("01012345678")
        reply = self.say("أيوه")

        self.assertIn("ORD-20261217-0001", reply)
        order = self.store.get_order("ORD-20261217-0001")
        self.assertIsNotNone(order)
        self.assertEqual(order["phone"], "01012345678")
        self.assertEqual(order["governorate"], "القاهرة")
        self.assertEqual(order["delivery_fee"], 25.0)
        self.assertEqual(order["subtotal"], 96.0)
        self.assertEqual(order["total"], 121.0)
        self.assertEqual(order["payment_method"], "cash_on_delivery")
        self.assertEqual(order["lines"][0]["qty"], 2)

    def test_order_files_written(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("١٢ شارع الجيش، المنصورة، الدقهلية")
        self.say("01112223344")
        self.say("تمام")

        paths = self.order_paths()
        self.assertEqual(len(paths), 1)
        self.assertTrue(paths[0].name.startswith("ORD-20261217-"))
        csv_path = self.settings.orders_dir / "orders.csv"
        self.assertTrue(csv_path.exists())
        self.assertIn("ORD-20261217-0001", csv_path.read_text(encoding="utf-8-sig"))

    def test_session_is_reset_after_confirm(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.say("01012345678")
        self.say("أيوه")
        self.assertIsNone(self.state())

    def test_order_ids_increment(self):
        for _ in range(2):
            self.say("شاي")
            self.say("1")
            self.say("خلاص")
            self.say("المعادي، القاهرة، شارع 9")
            self.say("01012345678")
            self.say("أيوه")
        self.assertEqual(self.store.count_orders(), 2)
        self.assertIsNotNone(self.store.get_order("ORD-20261217-0002"))


class TestUnderstanding(BotTestCase):
    def test_arabic_indic_quantity(self):
        self.say("شاي")
        self.assertIn("تم", self.say("٣"))
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.lines[0].qty, 3)

    def test_quantity_word(self):
        self.say("عايز زيت")
        self.say("اتنين")
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.lines[0].qty, 2)

    def test_same_item_twice_merges_lines(self):
        self.say("شاي")
        self.say("1")
        self.say("شاي تاني")
        self.say("2")
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(len(draft.lines), 1)
        self.assertEqual(draft.lines[0].qty, 3)

    def test_stock_cap(self):
        self.say("عندكم بيض")
        reply = self.say("20")
        self.assertIn("متاح مننا 12", reply)
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.lines[0].qty, 12)

    def test_price_question_then_add(self):
        reply = self.say("بكام المسحوق؟")
        self.assertIn("145", reply)
        self.assertEqual(self.state(), AWAIT_QTY)
        self.say("1")
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.lines[0].sku, "DET-2KG")

    def test_unknown_item_suggests(self):
        self.say("شاي")
        self.say("1")
        reply = self.say("عايز حاجة تليفزيون")
        self.assertIn("مش لاقي", reply)
        self.assertEqual(self.state(), ORDERING)

    def test_first_message_can_be_the_order(self):
        reply = self.say("عايز 2 شاي")
        self.assertIn("تم", reply)
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.lines[0].qty, 2)


class TestValidation(BotTestCase):
    def test_bad_phone_is_asked_again(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.assertIn("مش مظبوط", self.say("12345"))
        self.assertEqual(self.state(), AWAIT_PHONE)
        self.assertIn("نأكد الطلب", self.say("01012345678"))

    def test_landline_gets_explained(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.assertIn("أرضي", self.say("0223456789"))

    def test_phone_with_country_code(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.say("+20 100 123 4567")
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.phone, "01001234567")

    def test_short_address_is_asked_again(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.assertIn("محتاج العنوان", self.say("بيتي"))
        self.assertEqual(self.state(), AWAIT_ADDRESS)

    def test_unknown_governorate_uses_default_fee(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("شارع 15، عمارة 3، مدينة بدر الجديدة")
        self.say("01012345678")
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.delivery_fee, 35.0)

    def test_address_with_phone_in_one_message(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        reply = self.say("شارع 9 المعادي القاهرة عمارة 12 الدور 3 - 01012345678")
        self.assertIn("نأكد الطلب", reply)
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(draft.phone, "01012345678")
        self.assertEqual(draft.governorate, "القاهرة")


class TestCancelAndEdit(BotTestCase):
    def test_cancel_clears_the_cart(self):
        self.say("شاي")
        self.say("1")
        reply = self.say("إلغاء")
        self.assertIn("لغيت الطلب", reply)
        self.assertIsNone(self.state())
        self.assertEqual(self.store.count_orders(), 0)

    def test_no_at_confirmation_keeps_cart(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.say("01012345678")
        reply = self.say("لأ")
        self.assertIn("مش هنأكد", reply)
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(len(draft.lines), 1)

    def test_add_item_at_confirmation_step(self):
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.say("01012345678")
        self.say("وكمان سكر")
        self.say("1")
        draft = self.store.load_session("201001234567")[1]
        self.assertEqual(len(draft.lines), 2)

    def test_customer_name_is_captured(self):
        self.say("اسمي محمود عبد الله")
        self.say("شاي")
        self.say("1")
        self.say("خلاص")
        self.say("المعادي، القاهرة، شارع 9")
        self.say("01012345678")
        self.say("أيوه")
        order = self.store.get_order("ORD-20261217-0001")
        self.assertEqual(order["customer_name"], "محمود عبد الله")


if __name__ == "__main__":
    unittest.main()
