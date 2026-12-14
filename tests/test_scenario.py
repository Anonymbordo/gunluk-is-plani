"""Kart mantığı testleri.

Eşleştirme yönteminden bağımsız kuralları (son tarih güncellemesi, bağımlılık, kanıt, takip
önerisi, numara kuralı) doğrulamak için etiket tabanlı test eşleştiricisi kullanılır.
Yöntemlerin kendi başarımı scripts/evaluate.py ile ölçülür.
"""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gip.engine import group_emails, load_emails, run_pipeline  # noqa: E402
from gip.extract import extract  # noqa: E402
from gip.matchers import BM25Matcher  # noqa: E402
from tests.ui_oracle import OracleMatcher  # noqa: E402

DEMO, EMAILS = load_emails()
BY_ID = {e["id"]: e for e in EMAILS}
T0, T1 = datetime(2026, 12, 15, 8, 50), datetime(2026, 12, 15, 8, 51)


def job_of(jobs, eid):
    return next(j for j in jobs if eid in j.members)


def test_extraction_main_scenario():
    f9, f17, f28 = extract(BY_ID["e09"]), extract(BY_ID["e17"]), extract(BY_ID["e28"])
    assert f9.title == "Tedarikçi B teklifini onayla"
    assert f9.of("deadline")[0].data["deadline"].clock() == "16.00"
    dep = f17.of("dependency")[0]
    assert dep.data["label"] == "Revize teklif" and dep.data["from"] == "Tedarikçi B"
    assert f28.of("change")[0].data["deadline"].clock() == "14.00"


def test_card_update_flow():
    before = [e for e in EMAILS if e["id"] != "e28"]
    _, jobs0 = run_pipeline(before, OracleMatcher(), 0.5, T0)
    j0 = job_of(jobs0, "e09")
    assert j0.deadline.clock() == "16.00" and j0.status == "Revize teklif bekleniyor"
    _, jobs1 = run_pipeline(EMAILS, OracleMatcher(), 0.5, T1)
    j1 = job_of(jobs1, "e09")
    assert j1.id == j0.id
    assert j1.deadline.clock() == "14.00" and [h.clock() for h in j1.history] == ["16.00"]
    assert j1.change_evidence.email_id == "e28"
    assert "14.00'e çektik" in j1.change_evidence.sentence
    assert j1.followup and j1.followup[1] == "13.00'te takip et"


def test_reference_rule_blocks_even_if_similar():
    class AlwaysSimilar(OracleMatcher):
        def sim(self, a, b):
            return 1.0
    g = group_emails([BY_ID[i] for i in ("e09", "e19", "e21")], AlwaysSimilar(), 0.5)
    assert g.groups["e09"] == ["e09"]           # TKL vs SAS: ayrı
    assert sorted(g.groups["e19"]) == ["e19", "e21"]  # aynı SAS numarası


def test_company_rule_blocks_different_supplier():
    class AlwaysSimilar(OracleMatcher):
        def sim(self, a, b):
            return 1.0
    g = group_emails([BY_ID[i] for i in ("e07", "e23")], AlwaysSimilar(), 0.5)  # Tedarikçi A vs B
    assert len(g.groups) == 2


def test_no_deadline_and_unrelated_late_email():
    late = EMAILS + [{"id": "x1", "sent_at": "2026-12-15T09:05:00+03:00", "from_name": "S", "from_email": "s@atlas.example",
                      "department": "Depo ve Lojistik", "subject": "Tedarikçi B sipariş saati",
                      "body": "Tedarikçi B'nin SAS-2026-0418 numaralı siparişi için son onay saatini bugün 11.00'e çektik."}]
    _, jobs = run_pipeline(late, OracleMatcher(), 0.5, T1)
    assert job_of(jobs, "e06").deadline is None
    j = job_of(jobs, "e09")
    assert j.deadline.clock() == "14.00" and "x1" not in j.members
    assert job_of(jobs, "x1").id == job_of(jobs, "e19").id   # numara kuralıyla kendi işine gider


def test_change_without_source_support_is_not_applied():
    """Kural kapalıyken aynı karta düşen, değişiklik ifadesi olmayan yeni tarih uygulanmaz."""
    e = dict(BY_ID["e09"], id="y1", sent_at="2026-12-15T08:55:00+03:00",
             body="Tedarikçi B'nin teklifini bugün 17.00'ye kadar onaylayabilir misin?")
    always = type("M", (OracleMatcher,), {"sim": lambda s, a, b: 1.0})()
    _, jobs = run_pipeline([BY_ID["e09"], e], always, 0.5, T1, request_rule=False)
    j = jobs[0]
    assert j.deadline.clock() == "16.00" and [c.clock() for c in j.conflicts] == ["17.00"]


def test_separate_dated_request_starts_new_job():
    """Kartta son tarihli istek varken, değişiklik bildirmeyen yeni son tarihli istek ayrı iştir."""
    always = type("M", (OracleMatcher,), {"sim": lambda s, a, b: 1.0})()
    g = group_emails([BY_ID["e01"], BY_ID["e09"]], always, 0.5)
    assert len(g.groups) == 2
    assert g.links["e09"].blocked == [("e01", "ayrı son tarihli istek")]
    g = group_emails([BY_ID["e09"], BY_ID["e28"]], always, 0.5)  # değişiklik bildiren e-posta katılır
    assert len(g.groups) == 1


def test_linkage_average_resists_chaining():
    sims = {frozenset(("a", "b")): 0.9, frozenset(("b", "c")): 0.9, frozenset(("a", "c")): 0.1}
    M = type("M", (OracleMatcher,), {"prepare": lambda s, e: None,
                                     "sim": lambda s, x, y: sims[frozenset((x, y))]})()
    es = [dict(BY_ID["e04"], id=i, sent_at=f"2026-12-15T08:0{k}:00+03:00") for k, i in enumerate("abc")]
    assert len(group_emails(es, M, 0.6, linkage="single").groups) == 1
    assert len(group_emails(es, M, 0.6, linkage="average").groups) == 2


def test_bm25_does_not_merge_different_order():
    _, jobs = run_pipeline(EMAILS, BM25Matcher(), 0.2222, T1)
    assert job_of(jobs, "e19").id != job_of(jobs, "e09").id
