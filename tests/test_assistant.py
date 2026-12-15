"""Sesli asistan: bağlam paketi, şablon ve doğrulayıcı (LLM ve ses modeli gerekmez)."""
from datetime import date, datetime

from gip.assistant.context import new_email_context
from gip.assistant.templates import speak_template
from gip.assistant.validate import check
from gip.engine import load_emails, run_pipeline
from tests.ui_oracle import OracleMatcher

DEMO, EMAILS = load_emails()
BY_ID = {e["id"]: e for e in EMAILS}
TODAY = date(2026, 12, 15)


def _ctx():
    g, jobs = run_pipeline(EMAILS, OracleMatcher(), 0.5, datetime(2026, 12, 15, 8, 51))
    job = next(j for j in jobs if "e28" in j.members)
    return new_email_context(BY_ID["e28"], job, g, BY_ID, TODAY)


def test_context_has_change_and_dependency():
    c = _ctx()
    assert c.deadline == "14.00" and c.previous_deadline == "16.00"
    assert c.waiting[0]["belge"] == "Revize teklif" and c.followup == "13.00"


def test_template_passes_validator_and_uses_correct_suffix():
    c = _ctx()
    t = speak_template(c)
    assert check(t, c) == []
    assert "13.00'te" in t and "16.00" in t and "14.00" in t


def test_validator_rejects_invented_facts():
    c = _ctx()
    assert any("15.00" in p for p in check("Teklifin saati 15.00'e çekildi.", c))
    assert any("Ahmet" in p for p in check("Ahmet Bey'i ara, teklif 14.00'te bitiyor.", c))
    assert any("cuma" in p for p in check("Bunu cuma gününe kadar hallet, saat 14.00.", c))
    assert check("Satın Alma'dan yeni mail var: Tedarikçi B teklifinin son saati 14.00 oldu, 13.00'te takip et.", c) == []
