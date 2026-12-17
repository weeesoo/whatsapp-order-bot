"""Configuration, loaded from environment variables (with a tiny .env reader)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env without overwriting real environment vars."""
    path = path or REPO_ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    mock_mode: bool = True
    shop_name: str = "بقالة النور"
    delivery_fee_default: float = 35.0
    db_path: Path = REPO_ROOT / "data" / "orders.db"
    orders_dir: Path = REPO_ROOT / "data" / "orders"
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            mock_mode=_bool("MOCK_MODE", True),
            shop_name=os.environ.get("SHOP_NAME") or "بقالة النور",
            delivery_fee_default=float(os.environ.get("DELIVERY_FEE_DEFAULT") or 35),
            db_path=Path(os.environ.get("DB_PATH") or REPO_ROOT / "data" / "orders.db"),
            orders_dir=Path(os.environ.get("ORDERS_DIR") or REPO_ROOT / "data" / "orders"),
            whatsapp_token=os.environ.get("WHATSAPP_TOKEN", ""),
            whatsapp_phone_number_id=os.environ.get("WHATSAPP_PHONE_NUMBER_ID", ""),
            whatsapp_verify_token=os.environ.get("WHATSAPP_VERIFY_TOKEN", ""),
            whatsapp_app_secret=os.environ.get("WHATSAPP_APP_SECRET", ""),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )
