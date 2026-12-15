"""Gmail paneli sunucusu: BİLGE yoksa BM25'e düşer ve bunu açıkça söyler."""
import json
from pathlib import Path

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from gip import agent_server  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _mails():
    d = json.loads((ROOT / "data" / "emails.json").read_text(encoding="utf-8"))["emails"]
    return [{"id": e["id"], "from_name": e["from_name"], "subject": e["subject"], "body": e["body"],
             "sent_at": e["sent_at"] if e["sent_at"][-6] in "+-" else e["sent_at"] + "+03:00"} for e in d]


def test_plan_and_speech(monkeypatch):
    monkeypatch.setattr(agent_server, "ENGINE", None)
    c = TestClient(agent_server.app)
    h = c.get("/health").json()
    r = c.post("/plan", json={"emails": _mails(), "new_ids": ["e28"], "morning": True}).json()
    assert r["method"] == h["method"]
    if r["method"] != "bilge":
        assert "BİLGE" not in r["speech"]["sabah"] and "BM25" in r["speech"]["sabah"]
    assert r["jobs"] and "e28" in r["speech"]
    assert all(j["members"] for j in r["jobs"])


def test_speak_off_and_audio_guard(monkeypatch):
    monkeypatch.setattr(agent_server.VOICE, "mode", "none")
    c = TestClient(agent_server.app)
    assert c.post("/speak", json={"text": "deneme"}).json()["state"] == "off"
    assert c.get("/audio/../../secret.wav").status_code == 404


def test_private_defaults(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_server, "ROOT", tmp_path)
    monkeypatch.delenv("GIP_DEBUG_MAIL", raising=False)
    monkeypatch.setattr(agent_server, "AUDIO_DIR", tmp_path / "cache")
    monkeypatch.setattr(agent_server.VOICE, "mode", "none")
    c = TestClient(agent_server.app)
    response = c.post("/plan", json={"emails": _mails(), "new_ids": ["e28"]})
    assert response.status_code == 200
    assert not (tmp_path / ".private").exists()
    assert c.post("/speak", json={"text": "deneme"}).json() == {"state": "off"}


def test_audio_directory_is_fixed(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_server, "AUDIO_DIR", tmp_path / "cache")
    name = "a" * 16 + ".wav"
    (tmp_path / name).write_bytes(b"test")
    c = TestClient(agent_server.app)
    assert c.get("/audio/" + name, params={"folder": str(tmp_path)}).status_code == 404
