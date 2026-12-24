"""Send one alert through Meta's WhatsApp Cloud API as an approved template message.

Meta delivers free-form text only within 24 hours of the recipient's last message and drops it silently after that,
so alerts go out as a template. The template named in config/surprise_alerts.json must have this body:

    Surprise stock: {{1}}
    Move: {{2}}
    Why: {{3}}
    Chart: {{4}}
    This is a research alert you asked for, not investment advice.

Secrets come from the environment only. Never print them: the repository's logs are public.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

API = "https://graph.facebook.com/v23.0"
SECRETS = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_TO")


def missing() -> list[str]:
    return [k for k in SECRETS if not os.environ.get(k)]


def _param(s: str, n=300) -> str:
    """Meta rejects template values with line breaks, tabs or runs of spaces."""
    return re.sub(r"\s+", " ", s).strip()[:n] or "-"


def payload(params: list[str], template: str, language: str) -> dict:
    return {"messaging_product": "whatsapp", "to": re.sub(r"\D", "", os.environ.get("WHATSAPP_TO", "")), "type": "template",
            "template": {"name": template, "language": {"code": language},
                         "components": [{"type": "body", "parameters": [{"type": "text", "text": _param(p)} for p in params]}]}}


def send(params: list[str], template: str, language: str) -> None:
    """Raises RuntimeError with Meta's error code when the message is refused."""
    req = urllib.request.Request(
        f"{API}/{os.environ['WHATSAPP_PHONE_ID'].strip()}/messages", data=json.dumps(payload(params, template, language)).encode(),
        headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN'].strip()}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
    except urllib.error.HTTPError as e:
        try:
            code = json.loads(e.read())["error"]["code"]
        except Exception:
            code = "unknown"
        raise RuntimeError(f"WhatsApp refused the message (HTTP {e.code}, Meta error {code})") from None  # the full reply can name the number
    except (OSError, ValueError) as e:
        raise RuntimeError(f"WhatsApp request failed ({type(e).__name__})") from None
