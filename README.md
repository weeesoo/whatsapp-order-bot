# whatsapp-order-bot

An Arabic WhatsApp order taker for small Egyptian shops: the customer chats, the bot takes the order, collects the address and phone number, confirms cash on delivery, and writes an order record the shop can hand to its courier.

## The problem

Small shops in Egypt sell through WhatsApp DMs, and every order is typed out by hand by whoever is holding the phone. Orders arrive at 11pm or in the middle of a delivery run, so the reply comes late or never, and the ones that do arrive live in a notebook or a chat thread where addresses get lost. A shop answering 40 DMs a day at three to four minutes each spends two to three hours a day on order taking, and the orders it misses are invisible because nobody counts them.

## What it does

- Answers in Egyptian Arabic, with the vocabulary customers actually type (`عايز`, `محتاج`, `بكام`, `خلاص`, `تمام كده`).
- Shows the catalog, matches products by name or alias, handles quantities in digits, Arabic-Indic digits (`٢`) or words (`اتنين`, `نص كيلو`).
- Caps quantities at available stock and merges a repeated product into one line.
- Collects the delivery address and validates an Egyptian mobile number (`010/011/012/015`), accepting `+20` and spaced formats.
- Detects the governorate from the address and applies that governorate's delivery fee.
- Shows an itemised summary with the cash-on-delivery total and asks for confirmation.
- Writes every confirmed order as JSON, as a row in `orders.csv` (Excel-ready, UTF-8 BOM), and in SQLite.
- Survives restarts: the conversation state is stored per customer, so a customer can come back an hour later and continue.

## How it works

```
WhatsApp Cloud API  ->  webhook.py  ->  OrderBot (state machine)  ->  replies
                                              |
                                        catalog.py  (product matching)
                                        nlu.py      (intents, phone, address)
                                        regions.py  (governorate fees)
                                        store.py    (SQLite + JSON + CSV)
```

The conversation is an explicit state machine: `new -> ordering -> await_qty -> await_address -> await_phone -> await_confirm`. Each inbound message goes through normalisation (Arabic diacritics, tatweel, alef/ya/ta-marbuta variants, Arabic-Indic digits), then intent rules, then the state handler. No LLM call is involved, so a reply costs nothing and never hallucinates a price.

## Quickstart

```bash
cp .env.example .env
python3 -m unittest discover -s tests -t .     # 48 tests, no network
python3 -m src.demo                            # full conversation on the console
```

Python 3.10+. No third-party packages.

To run the real webhook (needs a Meta app with the WhatsApp product):

```bash
MOCK_MODE=false python3 -m src.webhook   # then point Meta at https://your-host/webhook
```

## Runs without keys

`MOCK_MODE=true` (the default) is a complete run: replies print to the console instead of going to WhatsApp, orders are written to `data/demo/orders/`, and the demo replays three customers end to end. Every WhatsApp call sits behind `transport.py`, so the whole product can be demonstrated to a client in one command, before they have a Meta business account, a phone number or a token. The same code path runs in production; only the transport changes.

## Business value

Who pays: a grocery, pharmacy, home-goods or supplements shop in Egypt that already sells on WhatsApp and handles 20+ orders a day, or an agency running social ads for such shops.

What it saves: two to three hours a day of order typing, and the orders that currently die in an unanswered DM overnight. At 40 orders a day and a 10% miss rate, a shop recovers roughly four orders a day; at an average order of 250 EGP that is about 1,000 EGP a day, or 30,000 EGP a month, against a build cost in the low five figures and near-zero running cost (a WhatsApp conversation fee per customer, no per-message model cost).

## بالعربي

**بوت واتساب لاستقبال الأوردرات للمحلات الصغيرة في مصر.**

المشكلة: المحلات بتستقبل الأوردرات على الواتساب، وكل أوردر بيتكتب بإيد حد. الأوردرات بتيجي بالليل أو وسط التوصيل، فالرد بيتأخر أو مبيجيش خالص، والعنوان بيتوه.

البوت بيعمل إيه: بيرد بالمصري، بيعرض المنتجات ويفهم الكمية بالأرقام أو بالكلام (`٢`، `اتنين`، `نص كيلو`)، بياخد العنوان ورقم الموبايل ويتأكد إنه رقم مصري صحيح، بيحدد المحافظة ويحسب التوصيل بتاعها، بيعرض ملخص الطلب ويأكد الدفع كاش عند الاستلام، وبعدها بيكتب الأوردر في ملف JSON و`orders.csv` وبيانات في قاعدة بيانات.

ليه بيستاهل: بيوفر ساعتين لثلاث ساعات يومياً من الكتابة، وبيستقبل الأوردرات اللي بتضيع بالليل. محل بيعمل 40 أوردر في اليوم بيرجع له حوالي 4 أوردرات يومياً كان بيخسرها، يعني 1000 جنيه في اليوم تقريباً بمتوسط أوردر 250 جنيه.

طريقة التشغيل:

```bash
cp .env.example .env
python3 -m unittest discover -s tests -t .
python3 -m src.demo
```

من غير أي API key: الوضع الافتراضي `MOCK_MODE=true` بيشغّل كل حاجة على الكونسول، والردود بتظهر قدامك، والأوردرات بتتكتب في `data/demo/orders/`. عشان تشغّله على واتساب حقيقي محتاج Meta Business App ورقم واتساب بزنس وتوكن، وبعدها `MOCK_MODE=false`.

## License

MIT - see [LICENSE](LICENSE).
