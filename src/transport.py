"""Where replies go: the console in mock mode, the WhatsApp Cloud API in production."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from typing import Protocol, TextIO


class TransportError(RuntimeError):
    """Raised when WhatsApp rejects a message."""


class Transport(Protocol):
    def send_text(self, to: str, body: str) -> None: ...


class ConsoleTransport:
    """Prints what would be sent. Used by the demo and by tests."""

    def __init__(self, stream: TextIO | None = None, show_header: bool = True) -> None:
        self.stream = stream or sys.stdout
        self.show_header = show_header

    def send_text(self, to: str, body: str) -> None:
        if self.show_header:
            print(f"\n\033[92m← إلى {to}\033[0m", file=self.stream)
        for line in body.splitlines():
            print(f"   {line}", file=self.stream)
        print(file=self.stream)


class WhatsAppCloudTransport:
    """Minimal client for POST /{phone-number-id}/messages."""

    def __init__(self, phone_number_id: str, token: str, api_version: str = "v21.0") -> None:
        if not phone_number_id or not token:
            raise TransportError(
                "WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_TOKEN are required when MOCK_MODE=false"
            )
        self.phone_number_id = phone_number_id
        self.token = token
        self.api_version = api_version

    def send_text(self, to: str, body: str) -> None:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }
        request = urllib.request.Request(
            f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                response.read()
        except urllib.error.HTTPError as exc:  # pragma: no cover - needs network
            detail = exc.read().decode("utf-8", "replace")
            raise TransportError(f"WhatsApp API error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:  # pragma: no cover - needs network
            raise TransportError(f"WhatsApp API unreachable: {exc.reason}") from exc


def build_transport(settings) -> Transport:
    if settings.mock_mode:
        return ConsoleTransport()
    return WhatsAppCloudTransport(settings.whatsapp_phone_number_id, settings.whatsapp_token)
