import json
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_gmail_main_keeps_inbox_when_model_unavailable(tmp_path):
    mailbox = tmp_path / "gmail.json"
    mailbox.write_text(json.dumps({"account": "test@example.com", "fetched_at": "2026-12-14T10:00:00Z",
        "emails": [{"id": "abc", "subject": "Test e-postası", "body": "Test gövdesi",
                    "body_available": True, "sent_at": "2026-12-14T13:00:00+03:00",
                    "from_name": "Test", "from_email": "test@example.com", "department": "Gmail",
                    "display_url": "https://mail.google.com/mail/u/0/#all/abc"}]}), encoding="utf-8")
    tuned = {"threshold": 0.7, "prompt": "clustering", "linkage": "single", "tuned": True}
    with patch("gip.mailbox.MAILBOX_PATH", mailbox), patch("gip.engine.load_settings", return_value=tuned), \
            patch("gip.bilge_runtime.load_model", side_effect=RuntimeError("offline")):
        app = AppTest.from_file(str(ROOT / "pages" / "2_Gmail_Is_Plani.py")).run(timeout=30)
    assert not app.exception
    assert "BİLGE yüklenemedi" in app.error[0].value
    assert "Test e-postası" in "\n".join(m.value for m in app.markdown)
    assert not app.metric


def test_preserved_video_demo_update_and_reset(monkeypatch):
    monkeypatch.setenv("GIP_UI_TEST", "1")
    app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=30)
    assert not app.exception
    assert "16.00" in "\n".join(m.value for m in app.markdown)
    app.button(key="btn_new").click().run(timeout=30)
    assert not app.exception
    assert "16.00 → 14.00" in "\n".join(m.value for m in app.markdown)
    app.button(key="btn_reset").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["phase"] == "start"
