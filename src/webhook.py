"""WhatsApp Cloud API webhook: verify, receive, answer.

Run it with:  python -m src.webhook
Then point the Meta app's webhook at https://<your-host>/webhook with the
verify token from .env.

Standard library only, so it runs on any box without Flask or gunicorn.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .catalog import Catalog
from .config import Settings
from .conversation import OrderBot
from .store import Store
from .transport import build_transport

log = logging.getLogger("whatsapp-order-bot")


def parse_messages(payload: dict) -> list[dict]:
    """Flatten Meta's nested webhook payload into [{wa_id, name, text}]."""
    out: list[dict] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            profiles = {
                contact.get("wa_id"): contact.get("profile", {}).get("name", "")
                for contact in value.get("contacts", [])
            }
            for message in value.get("messages", []):
                if message.get("type") != "text":
                    continue
                wa_id = message.get("from", "")
                out.append({
                    "wa_id": wa_id,
                    "name": profiles.get(wa_id, ""),
                    "text": message.get("text", {}).get("body", ""),
                })
    return out


class WhatsAppHandler(BaseHTTPRequestHandler):
    settings: Settings
    bot: OrderBot
    transport: object

    def log_message(self, fmt: str, *args) -> None:  # keep the console clean
        log.debug("%s - %s", self.address_string(), fmt % args)

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        from urllib.parse import parse_qs, urlparse

        query = parse_qs(urlparse(self.path).query)
        mode = query.get("hub.mode", [""])[0]
        token = query.get("hub.verify_token", [""])[0]
        challenge = query.get("hub.challenge", [""])[0]
        if mode == "subscribe" and token == self.settings.whatsapp_verify_token:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(challenge.encode())
            return
        self.send_error(403, "verification failed")

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if not self._signature_ok(raw):
            self.send_error(401, "bad signature")
            return
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            self.send_error(400, "bad json")
            return

        # Answer Meta immediately; a slow webhook gets retried and duplicated.
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

        for message in parse_messages(payload):
            if not message["wa_id"]:
                continue
            try:
                replies = self.bot.handle(message["wa_id"], message["text"], message["name"])
                for reply in replies:
                    self.transport.send_text(message["wa_id"], reply)
            except Exception:  # keep one bad message from killing the worker
                log.exception("failed to handle message from %s", message["wa_id"])

    def _signature_ok(self, raw: bytes) -> bool:
        secret = self.settings.whatsapp_app_secret
        if not secret:
            return True  # signature checks are optional in mock mode
        header = self.headers.get("X-Hub-Signature-256", "")
        expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(header, expected)


def make_server(settings: Settings, port: int = 8080) -> ThreadingHTTPServer:
    store = Store(settings.db_path, settings.orders_dir)
    bot = OrderBot(settings, Catalog.load(), store)
    transport = build_transport(settings)
    handler = type("Handler", (WhatsAppHandler,), {"settings": settings, "bot": bot, "transport": transport})
    return ThreadingHTTPServer(("0.0.0.0", port), handler)


def main() -> None:
    settings = Settings.from_env()
    logging.basicConfig(level=settings.log_level)
    server = make_server(settings)
    log.info("listening on :%s (mock_mode=%s)", server.server_port, settings.mock_mode)
    server.serve_forever()


if __name__ == "__main__":
    main()
