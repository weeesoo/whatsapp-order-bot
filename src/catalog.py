"""Product catalog with fuzzy Arabic matching.

A shop owner writes catalog.json; the bot matches what a customer typed
("عايز شاي" / "عندك عروسه؟" / "tea") against names and aliases.
"""

from __future__ import annotations

import json
from pathlib import Path

from .arabic import normalize
from .models import CatalogItem

DEFAULT_PATH = Path(__file__).resolve().parent / "catalog.json"


class Catalog:
    def __init__(self, items: list[CatalogItem]) -> None:
        self.items = items
        self._by_sku = {item.sku: item for item in items}

    @classmethod
    def load(cls, path: Path | str | None = None) -> "Catalog":
        path = Path(path) if path else DEFAULT_PATH
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        items = [
            CatalogItem(
                sku=row["sku"],
                name_ar=row["name_ar"],
                price=float(row["price"]),
                unit=row.get("unit", "قطعة"),
                stock=int(row.get("stock", 100)),
                aliases=tuple(row.get("aliases", [])),
                name_en=row.get("name_en", ""),
            )
            for row in raw["items"]
        ]
        return cls(items)

    def get(self, sku: str) -> CatalogItem | None:
        return self._by_sku.get(sku)

    def search(self, text: str) -> CatalogItem | None:
        """Return the single best item, or None when nothing scores well."""
        ranked = self.rank(text)
        if not ranked:
            return None
        top_item, top_score = ranked[0]
        # A tie between two different products means "which one?" - not a match.
        if len(ranked) > 1 and ranked[1][1] == top_score:
            return None
        return top_item

    def rank(self, text: str) -> list[tuple[CatalogItem, int]]:
        norm = f" {normalize(text)} "
        scored: list[tuple[CatalogItem, int]] = []
        for item in self.items:
            score = 0
            for alias in (item.name_ar, *item.aliases):
                needle = normalize(alias)
                if not needle:
                    continue
                if f" {needle} " in norm or f" ال{needle} " in norm:
                    score = max(score, len(needle))
            if score:
                scored.append((item, score))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored

    def suggestions(self, text: str, limit: int = 3) -> list[CatalogItem]:
        """Close matches for 'did you mean', based on shared characters."""
        target = set(normalize(text))
        scored: list[tuple[CatalogItem, int]] = []
        for item in self.items:
            for alias in (item.name_ar, *item.aliases):
                overlap = len(target & set(normalize(alias)))
                if overlap >= 2:
                    scored.append((item, overlap))
                    break
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return [item for item, _ in scored[:limit]]

    def menu_text(self) -> str:
        lines = ["منيو اليوم:"]
        for item in self.items:
            lines.append(f"• {item.name_ar} — {item.price:g} جنيه")
        return "\n".join(lines)
