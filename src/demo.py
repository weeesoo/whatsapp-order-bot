"""End-to-end demo with no keys and no network.

Three customers talk to the bot on the console: a normal order, an order where
the first phone number is wrong, and a customer who changes their mind.
Then it prints the order records that were written to disk.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from .catalog import Catalog
from .config import REPO_ROOT, Settings
from .conversation import OrderBot
from .store import Store
from .transport import ConsoleTransport

DATA_DIR = REPO_ROOT / "data"
DEMO_DIR = DATA_DIR / "demo"


def run_dialog(bot: OrderBot, transport: ConsoleTransport, wa_id: str, name: str, script: list[str]) -> None:
    print(f"\n\033[1m=== محادثة: {name} ({wa_id}) ===\033[0m")
    for text in script:
        print(f"\n\033[94m→ {name}:\033[0m {text}")
        replies = bot.handle(wa_id, text, profile_name=name)
        for reply in replies:
            transport.send_text(wa_id, reply)


def main() -> None:
    if DEMO_DIR.exists():
        shutil.rmtree(DEMO_DIR)
    DEMO_DIR.mkdir(parents=True)

    settings = Settings(
        mock_mode=True,
        shop_name="بقالة النور",
        delivery_fee_default=35.0,
        db_path=DEMO_DIR / "orders.db",
        orders_dir=DEMO_DIR / "orders",
    )
    store = Store(settings.db_path, settings.orders_dir)
    bot = OrderBot(settings, Catalog.load(), store)
    transport = ConsoleTransport()

    print("\033[1mWhatsApp order bot - mock mode demo\033[0m")
    print("لا محتاج أي API key: الردود بتظهر هنا، والطلبات بتتكتب في data/demo/orders\n")

    run_dialog(bot, transport, "201001234567", "محمود", [
        "السلام عليكم",
        "عايز شاي",
        "2",
        "وكمان زيت عافية",
        "1",
        "خلاص",
        "شارع 9، عمارة 12، الدور التالت، المعادي، القاهرة، جنب صيدلية العزبي",
        "01012345678",
        "أيوه",
    ])

    run_dialog(bot, transport, "201112223334", "سارة", [
        "بكام المسحوق؟",
        "1",
        "تمام كده",
        "6 أكتوبر، الحي الأول، عمارة 4، الدور الأول",
        "12345",
        "01122334455",
        "ايوه",
    ])

    run_dialog(bot, transport, "201555666778", "أحمد", [
        "عندكم بيض؟",
        "1",
        "لا خلاص، إلغاء",
    ])

    print("\n\033[1m=== الطلبات المحفوظة ===\033[0m")
    orders = sorted(settings.orders_dir.glob("*.json"))
    for path in orders:
        print(f"\n\033[93m{path.name}\033[0m")
        print(path.read_text(encoding="utf-8"))

    csv_path = settings.orders_dir / "orders.csv"
    if csv_path.exists():
        print("\n\033[1m=== orders.csv (اللي بيتفتح في إكسل) ===\033[0m")
        print(csv_path.read_text(encoding="utf-8-sig"))

    print(f"\nعدد الطلبات: {store.count_orders()} - محفوظة في {settings.orders_dir}")
    store.close()


if __name__ == "__main__":
    main()
