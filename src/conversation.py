"""The order-taking conversation, as a small explicit state machine.

States
------
new            first contact
ordering       browsing and adding items
await_qty      we matched a product, waiting for "كام؟"
await_address  cart is done, waiting for the delivery address
await_phone    waiting for a valid Egyptian mobile number
await_confirm  summary shown, waiting for yes/no

Every transition returns the list of messages to send back, so the same bot
runs against a console, a test, or the real WhatsApp Cloud API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from . import nlu, regions
from .arabic import format_money, normalize
from .catalog import Catalog
from .config import Settings
from .models import CartLine, CatalogItem, Order, OrderDraft
from .store import Store

NEW = "new"
ORDERING = "ordering"
AWAIT_QTY = "await_qty"
AWAIT_ADDRESS = "await_address"
AWAIT_PHONE = "await_phone"
AWAIT_CONFIRM = "await_confirm"


@dataclass
class Reply:
    text: str


class OrderBot:
    def __init__(
        self,
        settings: Settings,
        catalog: Catalog,
        store: Store,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings
        self.catalog = catalog
        self.store = store
        self.clock = clock or datetime.now

    # ------------------------------------------------------------------ public
    def handle(self, wa_id: str, text: str, profile_name: str | None = None) -> list[str]:
        """Take one inbound message and return the replies to send."""
        text = (text or "").strip()
        session = self.store.load_session(wa_id)
        if session is None:
            draft = OrderDraft(wa_id=wa_id, profile_name=profile_name or "")
            state, pending = NEW, None
        else:
            state, draft, pending = session
            if profile_name:
                draft.profile_name = profile_name

        self.store.log_message(wa_id, "in", text)
        replies, state, pending = self._route(state, draft, pending, text)
        if state == NEW:
            # A finished or cancelled conversation leaves nothing to resume.
            draft.lines.clear()
            self.store.reset_session(wa_id)
        else:
            self.store.save_session(wa_id, state, draft, pending)
        for reply in replies:
            self.store.log_message(wa_id, "out", reply)
        return replies

    # ------------------------------------------------------------------ router
    def _route(
        self, state: str, draft: OrderDraft, pending: str | None, text: str
    ) -> tuple[list[str], str, str | None]:
        norm = normalize(text)

        # Anything can be cancelled, and a greeting always gets an answer.
        if nlu.is_cancel(norm):
            self.store.reset_session(draft.wa_id)
            return [self._cancelled()], NEW, None

        if state == NEW:
            return self._from_new(draft, text, norm)
        if state == AWAIT_QTY:
            return self._from_qty(draft, pending, text, norm)
        if state == AWAIT_ADDRESS:
            return self._from_address(draft, text, norm)
        if state == AWAIT_PHONE:
            return self._from_phone(draft, text, norm)
        if state == AWAIT_CONFIRM:
            return self._from_confirm(draft, text, norm)
        return self._from_ordering(draft, text, norm)

    # ------------------------------------------------------------------ states
    def _from_new(self, draft: OrderDraft, text: str, norm: str) -> tuple[list[str], str, str | None]:
        if nlu.is_greeting(norm) or nlu.wants_menu(norm):
            return [self._greeting()], ORDERING, None
        # The very first message is often already the order: "عايز 2 شاي".
        return self._from_ordering(draft, text, norm, first_contact=True)

    def _from_ordering(
        self, draft: OrderDraft, text: str, norm: str, first_contact: bool = False
    ) -> tuple[list[str], str, str | None]:
        name = nlu.extract_name(norm)
        if name and not draft.customer_name:
            draft.customer_name = name.title()

        if nlu.is_done_ordering(norm):
            if draft.is_empty:
                return ["لسه مفيش حاجة في الطلب 🙂\nعايز تطلب إيه؟"], ORDERING, None
            return self._ask_address(draft), AWAIT_ADDRESS, None

        match = self.catalog.search(norm)
        if match is not None:
            qty = nlu.quantity_from(norm)
            if qty is None:
                return [
                    f"{match.name_ar} بـ {format_money(match.price)} جنيه لل{match.unit}.\n"
                    "عايز كام؟"
                ], AWAIT_QTY, match.sku
            return self._add_and_ack(draft, match, qty)

        if nlu.asks_price(norm):
            suggestions = self.catalog.suggestions(norm)
            if suggestions:
                item = suggestions[0]
                return [
                    f"{item.name_ar} بـ {format_money(item.price)} جنيه لل{item.unit}.\n"
                    "تحب أضيفه للطلب؟"
                ], AWAIT_QTY, item.sku
            return ["قولي اسم الحاجة اللي عايز تعرف سعرها."], ORDERING, None

        if nlu.wants_menu(norm):
            return [self.catalog.menu_text()], ORDERING, None

        suggestions = self.catalog.suggestions(norm)
        if suggestions:
            options = "\n".join(f"• {item.name_ar} — {format_money(item.price)} جنيه" for item in suggestions)
            prefix = "" if first_contact else "مش لاقي الحاجة دي بالظبط 🙏\n"
            return [
                f"{prefix}قصدك واحدة من دول؟\n{options}\n\n"
                "اكتب اسمها زي ما هو، أو ابعت 'منيو' تشوف كل حاجة عندنا."
            ], ORDERING, None

        if first_contact:
            return [
                f"{self._greeting()}\n\n{self.catalog.menu_text()}"
            ], ORDERING, None
        return [
            "مش فاهم قصدك 🙏\nابعت اسم الحاجة اللي عايزها، أو اكتب 'منيو' تشوف المتاح."
        ], ORDERING, None

    def _from_qty(
        self, draft: OrderDraft, pending: str | None, text: str, norm: str
    ) -> tuple[list[str], str, str | None]:
        item = self.catalog.get(pending) if pending else None
        if item is None:
            return ["قولي عايز إيه تاني؟"], ORDERING, None

        if nlu.is_negative(norm):
            return ["تمام، مش هنضيفه.\nعايز حاجة تانية؟"], ORDERING, None

        qty = nlu.quantity_from(norm)
        if qty is None or qty <= 0:
            return [f"اكتب الكمية بالأرقام، مثلاً: 2"], AWAIT_QTY, item.sku
        return self._add_and_ack(draft, item, qty)

    def _from_address(
        self, draft: OrderDraft, text: str, norm: str
    ) -> tuple[list[str], str, str | None]:
        # A customer sometimes sends the phone number together with the address.
        phone = nlu.extract_phone(norm)
        if phone:
            draft.phone = phone
            # The address and the number often arrive in one message; keep the
            # address clean by dropping the digit run that formed the number.
            cleaned = re.sub(r"[\d\s\-+()]{8,}", " ", text).strip(" ,،.-")
            if not draft.address and nlu.looks_like_address(cleaned):
                draft.address = cleaned

        if not draft.address:
            if not nlu.looks_like_address(norm):
                return [
                    "محتاج العنوان بالتفصيل عشان المندوب يوصلك: "
                    "الشارع، رقم العمارة، الدور، وأقرب علامة مميزة."
                ], AWAIT_ADDRESS, None
            draft.address = text.strip()

        found = regions.detect_governorate(draft.address)
        if found:
            draft.governorate, fee = found
        else:
            draft.governorate, fee = "", self.settings.delivery_fee_default
        draft.delivery_fee = fee

        if draft.phone:
            return self._confirm(draft), AWAIT_CONFIRM, None
        return [
            f"تمام، هنوصل لـ: {draft.address}\n\n"
            "ابعتلي رقم الموبايل اللي هنكلمك عليه."
        ], AWAIT_PHONE, None

    def _from_phone(
        self, draft: OrderDraft, text: str, norm: str
    ) -> tuple[list[str], str, str | None]:
        phone = nlu.extract_phone(norm)
        if not phone:
            if nlu.looks_like_landline(norm):
                return [
                    "الرقم ده أرضي. محتاجين موبايل عشان المندوب يكلمك قبل التوصيل."
                ], AWAIT_PHONE, None
            return [
                "الرقم مش مظبوط. اكتبه 11 رقم كده: 01012345678"
            ], AWAIT_PHONE, None
        draft.phone = phone
        return self._confirm(draft), AWAIT_CONFIRM, None

    def _from_confirm(
        self, draft: OrderDraft, text: str, norm: str
    ) -> tuple[list[str], str, str | None]:
        if nlu.is_affirmative(norm):
            return self._place_order(draft), NEW, None
        if nlu.is_negative(norm):
            return [
                "تمام، مش هنأكد دلوقتي.\n"
                "لو عايز تعدل حاجة في الطلب ابعتها، أو اكتب 'العنوان' تغيّر العنوان، "
                "أو 'إلغاء' تلغي الطلب."
            ], ORDERING, None
        if nlu.wants_menu(norm):
            return [self.catalog.menu_text()], AWAIT_CONFIRM, None
        # Anything else is probably an edit: treat it as a new item or a new address.
        if nlu.looks_like_address(norm):
            return self._from_address(draft, text, norm)
        return self._from_ordering(draft, text, norm)

    # ------------------------------------------------------------------ pieces
    def _greeting(self) -> str:
        return (
            f"أهلاً بيك في {self.settings.shop_name} 👋\n"
            "عايز تطلب إيه النهاردة؟\n"
            "اكتب اسم الحاجة، أو 'منيو' تشوف كل اللي عندنا."
        )

    def _cancelled(self) -> str:
        return (
            "تمام، لغيت الطلب.\n"
            f"لو حبيت تطلب تاني من {self.settings.shop_name} ابعتلنا في أي وقت 🙏"
        )

    def _add_and_ack(self, draft: OrderDraft, item: CatalogItem, qty: float) -> tuple[list[str], str, str | None]:
        stock_note = ""
        if qty > item.stock:
            qty = float(item.stock)
            stock_note = f"متاح مننا {item.stock:g} {item.unit} بس، هنحجزهم لك.\n"

        for line in draft.lines:
            if line.sku == item.sku:
                line.qty += qty
                break
        else:
            draft.lines.append(
                CartLine(sku=item.sku, name_ar=item.name_ar, unit_price=item.price,
                         qty=qty, unit=item.unit)
            )

        line = next(l for l in draft.lines if l.sku == item.sku)
        return [
            f"{stock_note}تم ✅ {item.name_ar} × {qty:g} — {format_money(line.subtotal)} جنيه.\n"
            f"إجمالي الطلب لحد دلوقتي: {format_money(draft.subtotal)} جنيه.\n\n"
            "عايز حاجة تانية؟ (اكتب 'خلاص' لو خلصت)"
        ], ORDERING, None

    def _ask_address(self, draft: OrderDraft) -> list[str]:
        return [
            f"تمام، إجمالي الطلب {format_money(draft.subtotal)} جنيه.\n\n"
            "ابعتلي العنوان بالتفصيل: الشارع، رقم العمارة، الدور، وأقرب علامة مميزة."
        ]

    def _confirm(self, draft: OrderDraft) -> list[str]:
        lines = "\n".join(
            f"• {line.name_ar} × {line.qty:g} — {format_money(line.subtotal)} جنيه"
            for line in draft.lines
        )
        governorate = f" ({draft.governorate})" if draft.governorate else ""
        return [
            f"ملخص الطلب:\n{lines}\n\n"
            f"إجمالي المنتجات: {format_money(draft.subtotal)} جنيه\n"
            f"التوصيل: {format_money(draft.delivery_fee)} جنيه{governorate}\n"
            f"المطلوب كاش عند الاستلام: {format_money(draft.total)} جنيه\n\n"
            f"العنوان: {draft.address}\n"
            f"الموبايل: {draft.phone}\n\n"
            "نأكد الطلب؟ (أيوه / لأ)"
        ]

    def _place_order(self, draft: OrderDraft) -> list[str]:
        order_id = self.store.next_order_id(self.clock())
        order = Order.from_draft(order_id, draft, now=self.clock())
        self.store.save_order(order)
        self.store.reset_session(draft.wa_id)
        return [
            f"تم تأكيد طلبك ✅\n"
            f"رقم الطلب: {order.order_id}\n"
            f"الإجمالي: {format_money(order.total)} جنيه كاش عند الاستلام\n\n"
            f"هنكلمك على {order.phone} قبل التوصيل.\n"
            f"شكراً لطلبك من {self.settings.shop_name} 🙏"
        ]
