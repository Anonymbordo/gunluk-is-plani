"""Gmail MCP MIME yanıtlarını yerel, düz metin e-posta girdisine dönüştürür."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import parseaddr
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MAILBOX_PATH = ROOT / ".private/gmail.json"


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head", "iframe"}:
            self.hidden += 1
        if not self.hidden and tag in {"p", "div", "br", "li", "tr", "h1", "h2", "h3"}:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "head", "iframe"}:
            self.hidden = max(0, self.hidden - 1)
        if not self.hidden and tag in {"p", "div", "li", "tr"}:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def mime_text(part):
    """Ekleri atla; alternative içinde düz metni HTML'e tercih et."""
    if not part or part.get("filename"):
        return ""
    mime = part.get("mime_type", "")
    if mime == "message/rfc822":
        return ""
    if mime == "multipart/alternative":
        children = part.get("parts") or []
        plain = [mime_text(p) for p in children if p.get("mime_type") == "text/plain"]
        if any(t.strip() for t in plain):
            return "\n".join(plain)
        return next((t for p in children if (t := mime_text(p)).strip()), "")
    if mime.startswith("multipart/"):
        return "\n".join(filter(None, (mime_text(p) for p in part.get("parts") or [])))
    content = (part.get("body") or {}).get("content") or ""
    if mime == "text/plain":
        return content
    if mime == "text/html":
        parser = PlainHTML()
        parser.feed(content)
        return "".join(parser.text)
    return ""


def normalize_export(raw):
    if raw.get("source") != "gmail-mcp":
        raise ValueError("Gmail MCP aktarımı bekleniyor.")
    emails, seen = [], set()
    for message in raw["responses"]:
        mid = message["id"]
        if not re.fullmatch(r"[0-9a-f]+", mid) or mid in seen:
            raise ValueError("Geçersiz veya tekrarlanan Gmail mesaj kimliği.")
        seen.add(mid)
        part = message.get("payload") or {}
        headers = {h["name"].lower(): str(make_header(decode_header(h["value"])))
                   for h in part.get("headers") or []}
        name, address = parseaddr(headers.get("from", ""))
        sent = datetime.fromtimestamp(int(message["internal_date"]) / 1000, timezone.utc)
        body = mime_text(part)
        body = re.sub(r"[ \t]+", " ", body)
        body = re.sub(r"\n\s*\n+", "\n\n", body).strip()
        url = message.get("display_url") or ""
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "mail.google.com":
            url = f"https://mail.google.com/mail/u/0/#all/{mid}"
        emails.append({"id": mid, "thread_id": message.get("thread_id"),
                       "sent_at": sent.astimezone(ZoneInfo("Europe/Istanbul")).isoformat(),
                       "from_name": name or address, "from_email": address,
                       "department": "Gmail", "subject": headers.get("subject", "(Konusuz)"),
                       "body": body, "body_available": bool(body),
                       "display_url": url})
    return {"source": "gmail-mcp", "account": raw["account"], "query": raw["query"],
            "fetched_at": raw["fetched_at"], "has_more": raw.get("has_more", False),
            "emails": sorted(emails, key=lambda e: e["sent_at"], reverse=True)}


def write_snapshot(raw, target=MAILBOX_PATH):
    snapshot = normalize_export(raw)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(target)
    return snapshot
