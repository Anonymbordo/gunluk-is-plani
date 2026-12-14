from gip.mailbox import mime_text, normalize_export
from gip.mailbox_bilge import token_chunks


def test_mime_prefers_plain_and_skips_attachments():
    part = {"mime_type": "multipart/mixed", "parts": [
        {"mime_type": "multipart/alternative", "parts": [
            {"mime_type": "text/html", "body": {"content": "<b>tekrar</b>"}},
            {"mime_type": "text/plain", "body": {"content": "asıl metin"}}]},
        {"mime_type": "text/plain", "filename": "ek.txt", "body": {"content": "ek metni"}}]}
    assert mime_text(part) == "asıl metin"


def test_html_is_text_without_scripts_styles_or_remote_images():
    value = mime_text({"mime_type": "text/html", "body": {
        "content": '<style>body{color:red}</style><script>alert(1)</script><p>İş &amp; plan</p><img src="https://example.com/track">'}})
    assert value.strip() == "İş & plan"


def test_export_decodes_headers_dates_and_keeps_gmail_source():
    raw = {"source": "gmail-mcp", "account": "test@example.com", "query": "in:inbox",
           "fetched_at": "2026-12-14T10:00:00+00:00", "responses": [{
               "id": "abc123", "internal_date": "1797242400000",
               "display_url": "https://mail.google.com/mail/u/1/#inbox/abc123",
               "payload": {"mime_type": "text/plain", "headers": [
                   {"name": "Subject", "value": "=?utf-8?b?xLBzIHBsYW7EsQ==?="},
                   {"name": "From", "value": "Test <test@example.com>"}],
                   "body": {"content": "Onayınızı bekliyoruz."}}}]}
    snapshot = normalize_export(raw)
    email = snapshot["emails"][0]
    assert email["subject"] == "İs planı"
    assert email["sent_at"].endswith("+03:00")
    assert email["display_url"] == raw["responses"][0]["display_url"]
    assert email["body_available"]


def test_long_text_chunks_keep_end_without_silent_truncation():
    class Tokenizer:
        def encode(self, text, **kwargs):
            return list(text)

        def decode(self, tokens, **kwargs):
            return "".join(tokens)

    class Model:
        tokenizer = Tokenizer()
        prompts = {"sts": "PROMPT "}
        max_seq_length = 100

    text = "a" * 200 + "END"
    chunks = token_chunks(text, Model(), "sts", budget=40, overlap=5)
    assert len(chunks) > 1
    assert chunks[-1].endswith("END")
    assert all(len(c) <= 40 for c in chunks)
