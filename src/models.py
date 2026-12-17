"""Domain models: catalog items, cart lines, order drafts and saved orders."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class CatalogItem:
    sku: str
    name_ar: str
    price: float
    unit: str = "قطعة"
    stock: int = 100
    aliases: tuple[str, ...] = ()
    name_en: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["aliases"] = list(self.aliases)
        return data


@dataclass
class CartLine:
    sku: str
    name_ar: str
    unit_price: float
    qty: float
    unit: str = "قطعة"

    @property
    def subtotal(self) -> float:
        return round(self.unit_price * self.qty, 2)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["subtotal"] = self.subtotal
        return data


@dataclass
class OrderDraft:
    """What we are collecting from the customer before the order is final."""

    wa_id: str
    profile_name: str = ""
    customer_name: str = ""
    address: str = ""
    phone: str = ""
    governorate: str = ""
    notes: str = ""
    lines: list[CartLine] = field(default_factory=list)
    delivery_fee: float = 0.0

    @property
    def subtotal(self) -> float:
        return round(sum(line.subtotal for line in self.lines), 2)

    @property
    def total(self) -> float:
        return round(self.subtotal + self.delivery_fee, 2)

    @property
    def is_empty(self) -> bool:
        return not self.lines

    def to_dict(self) -> dict[str, Any]:
        return {
            "wa_id": self.wa_id,
            "profile_name": self.profile_name,
            "customer_name": self.customer_name,
            "address": self.address,
            "phone": self.phone,
            "governorate": self.governorate,
            "notes": self.notes,
            "delivery_fee": self.delivery_fee,
            "subtotal": self.subtotal,
            "total": self.total,
            "lines": [line.to_dict() for line in self.lines],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OrderDraft":
        draft = cls(
            wa_id=data.get("wa_id", ""),
            profile_name=data.get("profile_name", ""),
            customer_name=data.get("customer_name", ""),
            address=data.get("address", ""),
            phone=data.get("phone", ""),
            governorate=data.get("governorate", ""),
            notes=data.get("notes", ""),
            delivery_fee=float(data.get("delivery_fee") or 0),
        )
        draft.lines = [
            CartLine(
                sku=line["sku"],
                name_ar=line["name_ar"],
                unit_price=float(line["unit_price"]),
                qty=float(line["qty"]),
                unit=line.get("unit", "قطعة"),
            )
            for line in data.get("lines", [])
        ]
        return draft


@dataclass
class Order:
    order_id: str
    created_at: str
    wa_id: str
    customer_name: str
    phone: str
    address: str
    governorate: str
    lines: list[CartLine]
    subtotal: float
    delivery_fee: float
    total: float
    payment_method: str = "cash_on_delivery"
    status: str = "confirmed"
    notes: str = ""

    @classmethod
    def from_draft(cls, order_id: str, draft: OrderDraft, now: datetime | None = None) -> "Order":
        now = now or datetime.now()
        return cls(
            order_id=order_id,
            created_at=now.isoformat(timespec="seconds"),
            wa_id=draft.wa_id,
            customer_name=draft.customer_name or draft.profile_name or "عميل واتساب",
            phone=draft.phone,
            address=draft.address,
            governorate=draft.governorate,
            lines=list(draft.lines),
            subtotal=draft.subtotal,
            delivery_fee=draft.delivery_fee,
            total=draft.total,
            notes=draft.notes,
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["lines"] = [line.to_dict() for line in self.lines]
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
