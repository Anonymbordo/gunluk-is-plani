"""BİLGE ve BM25 eşleştirmesini aynı etiketli örneklerde karşılaştırır.

Kullanım:
    python scripts/evaluate.py --method bm25
    python scripts/evaluate.py --method bilge     # Hugging Face erişimi gerekir
    python scripts/evaluate.py --method all

- Eşik yalnızca 'dev' setinde seçilir (en yüksek çift F1), sonuç 'test' setinde raporlanır.
- Etiketler data/labels/gold_groups.json dosyasındadır; uygulama bu dosyayı okumaz.
- Erişilemeyen model için skor üretilmez.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gip.engine import (THRESHOLDS_FILE, group_emails, load_emails,  # noqa: E402
                        predicted_pairs, run_pipeline)
from gip.matchers import BilgeUnavailable, make_matcher  # noqa: E402

RESULTS = ROOT / "results"
NOTE = ("Not: Bu sonuçlar 28 e-postalık küçük ve kurgusal bir veri setine dayanır "
        "(dev: 13, test: 15 e-posta). Genelleme iddiası taşımaz.")


def gold_pairs(groups: dict[str, list[str]]) -> set[tuple[str, str]]:
    out = set()
    for members in groups.values():
        out |= {tuple(sorted(p)) for p in combinations(members, 2)}
    return out


def prf(pred: set, gold: set) -> dict:
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3),
            "tp": tp, "fp": len(pred - gold), "fn": len(gold - pred)}


def tune(emails, gold, matcher):
    matcher.prepare(emails)
    ids = [e["id"] for e in emails]
    scores = sorted({round(matcher.sim(a, b), 4) for a, b in combinations(ids, 2)})
    cands = [s + 1e-4 for s in scores] + [(a + b) / 2 for a, b in zip(scores, scores[1:])]
    results = []
    for t in sorted(set(round(c, 4) for c in cands)):
        g = group_emails(emails, matcher, t)
        results.append((t, prf(predicted_pairs(g), gold)["f1"]))
    best = max(f for _, f in results)
    tied = [t for t, f in results if f == best]
    # Eşit F1 veren aralığın ortası: sınıra yapışık eşikten daha sağlam
    return round((min(tied) + max(tied)) / 2, 4), best


def pair_rows(pairs, matcher, by_id):
    rows = []
    for a, b in sorted(pairs):
        rows.append({"a": a, "b": b, "score": round(matcher.sim(a, b), 3),
                     "a_subject": by_id[a]["subject"], "b_subject": by_id[b]["subject"]})
    return rows


def scenario_checks(emails, method, threshold) -> list[dict]:
    """Ana demo senaryosu için doğrulamalar (uygulamadaki ayarla, tüm e-postalarla)."""
    now0 = datetime(2026, 12, 15, 8, 50)
    now1 = datetime(2026, 12, 15, 8, 51)
    before = [e for e in emails if e["id"] != "e28"]
    checks = []

    def job_of(jobs, eid):
        return next((j for j in jobs if eid in j.members), None)

    def add(name, ok, detail):
        checks.append({"kontrol": name, "sonuc": "GEÇTİ" if ok else "KALDI", "ayrinti": detail})

    _, jobs0 = run_pipeline(before, make_matcher(method), threshold, now0)
    j0 = job_of(jobs0, "e09")
    add("İlk iki e-posta aynı kartta", j0 is not None and "e17" in j0.members,
        f"kart üyeleri: {j0.members if j0 else '-'}")
    add("Başlangıç son saati 16.00", bool(j0 and j0.deadline and j0.deadline.clock() == "16.00"),
        j0.deadline.clock() if j0 and j0.deadline else "yok")
    add("Durum 'Revize teklif bekleniyor'", bool(j0 and j0.status == "Revize teklif bekleniyor"),
        j0.status if j0 else "-")

    _, jobs1 = run_pipeline(emails, make_matcher(method), threshold, now1)
    j1 = job_of(jobs1, "e09")
    add("08.51 e-postası aynı karta eklendi (kart kimliği değişmedi)",
        bool(j0 and j1 and j1.id == j0.id and "e28" in j1.members), f"{j0.id if j0 else '-'} → {j1.id if j1 else '-'}")
    add("Son saat 14.00'e güncellendi, 16.00 geçmişte",
        bool(j1 and j1.deadline and j1.deadline.clock() == "14.00"
             and [h.clock() for h in j1.history] == ["16.00"]),
        f"güncel {j1.deadline.clock() if j1 and j1.deadline else '-'}, geçmiş {[h.clock() for h in j1.history] if j1 else '-'}")
    add("Değişikliğin kanıtı 08.51 e-postasındaki cümle",
        bool(j1 and j1.change_evidence and j1.change_evidence.email_id == "e28"),
        j1.change_evidence.sentence if j1 and j1.change_evidence else "-")
    add("Önerilen takip 13.00", bool(j1 and j1.followup and j1.followup[0].strftime("%H.%M") == "13.00"),
        j1.followup[1] if j1 and j1.followup else "-")
    js = job_of(jobs1, "e19")
    add("Farklı sipariş (SAS-2026-0418) ayrı kartta", bool(js and j1 and js.id != j1.id),
        f"sipariş kartı: {js.id if js else '-'} / teklif kartı: {j1.id if j1 else '-'}")
    jk = job_of(jobs1, "e06")
    add("Son tarihi olmayan iş: 'Son tarih belirtilmemiş'", bool(jk and jk.deadline is None),
        f"klima kartı son tarihi: {jk.deadline.label(now1.date()) if jk and jk.deadline else 'yok'}")

    late = emails + [
        {"id": "x1", "sent_at": "2026-12-15T09:05:00+03:00", "from_name": "Serkan Aktaş",
         "from_email": "serkan.aktas@atlas.example", "department": "Depo ve Lojistik",
         "subject": "Tedarikçi B sipariş saati",
         "body": "Tedarikçi B'nin SAS-2026-0418 numaralı siparişi için son onay saatini bugün 11.00'e çektik."},
        {"id": "x2", "sent_at": "2026-12-15T09:10:00+03:00", "from_name": "Gizem Şahin",
         "from_email": "gizem.sahin@atlas.example", "department": "İnsan Kaynakları",
         "subject": "Servis saati güncellemesi",
         "body": "Personel servisleri için son saat artık 18.15. Lütfen kartlarınızı yanınızda bulundurun."},
    ]
    _, jobs2 = run_pipeline(late, make_matcher(method), threshold, datetime(2026, 12, 15, 9, 11))
    j2 = job_of(jobs2, "e09")
    add("Sonradan gelen alakasız tarihli e-postalar teklif kartını değiştirmedi",
        bool(j2 and j2.deadline and j2.deadline.clock() == "14.00" and "x1" not in j2.members
             and "x2" not in j2.members),
        f"teklif kartı son saati {j2.deadline.clock() if j2 and j2.deadline else '-'}, üyeler {j2.members if j2 else '-'}")
    return checks


def evaluate(method: str, demo, emails, gold) -> dict:
    by_id = {e["id"]: e for e in emails}
    dev = [by_id[i] for g in gold["dev"].values() for i in g]
    test = [by_id[i] for g in gold["test"].values() for i in g]
    gdev, gtest = gold_pairs(gold["dev"]), gold_pairs(gold["test"])

    matcher = make_matcher(method)
    threshold, dev_f1 = tune(dev, gdev, matcher)
    g = group_emails(test, matcher, threshold)
    pred = predicted_pairs(g)
    metrics = prf(pred, gtest)
    gdev_run = group_emails(dev, make_matcher(method), threshold)
    return {
        "method": method,
        "threshold": threshold,
        "dev_f1": dev_f1,
        "dev_metrics": prf(predicted_pairs(gdev_run), gdev),
        "test_metrics": metrics,
        "correct_pairs": pair_rows(pred & gtest, matcher, by_id),
        "wrong_pairs": pair_rows(pred - gtest, matcher, by_id),
        "missed_pairs": pair_rows(gtest - pred, matcher, by_id),
        "scenario": scenario_checks(emails, method, threshold),
        "note": NOTE,
    }


def to_md(r: dict) -> str:
    m = r["test_metrics"]
    lines = [f"# {r['method'].upper()} değerlendirmesi", "", NOTE, "",
             f"- Eşik (dev setinde seçildi): **{r['threshold']}** (dev F1 {r['dev_f1']})",
             f"- Test: precision **{m['precision']}**, recall **{m['recall']}**, F1 **{m['f1']}** "
             f"(TP {m['tp']}, FP {m['fp']}, FN {m['fn']})", ""]
    for title, key in [("Doğru birleştirilen çiftler", "correct_pairs"),
                       ("Yanlış birleştirilen çiftler", "wrong_pairs"),
                       ("Kaçırılan çiftler", "missed_pairs")]:
        lines += [f"## {title}", ""]
        if not r[key]:
            lines += ["_yok_", ""]
            continue
        lines += ["| A | B | skor | A konu | B konu |", "|---|---|---|---|---|"]
        lines += [f"| {x['a']} | {x['b']} | {x['score']} | {x['a_subject']} | {x['b_subject']} |" for x in r[key]]
        lines.append("")
    lines += ["## Senaryo doğrulamaları (tüm e-postalar, uygulama ayarı)", "",
              "| Kontrol | Sonuç | Ayrıntı |", "|---|---|---|"]
    lines += [f"| {c['kontrol']} | {c['sonuc']} | {c['ayrinti']} |" for c in r["scenario"]]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["bm25", "bilge", "all"], default="all")
    args = ap.parse_args()
    demo, emails = load_emails()
    gold = json.loads((ROOT / "data" / "labels" / "gold_groups.json").read_text(encoding="utf-8"))
    RESULTS.mkdir(exist_ok=True)
    thresholds = json.loads(THRESHOLDS_FILE.read_text(encoding="utf-8")) if THRESHOLDS_FILE.exists() else {}
    methods = ["bm25", "bilge"] if args.method == "all" else [args.method]
    status = {}
    for method in methods:
        try:
            r = evaluate(method, demo, emails, gold)
        except BilgeUnavailable as exc:
            status[method] = f"ÇALIŞTIRILAMADI: {exc}"
            (RESULTS / f"{method}_status.txt").write_text(status[method] + "\n", encoding="utf-8")
            print(f"[{method}] {status[method]}")
            continue
        (RESULTS / f"{method}_report.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
        (RESULTS / f"{method}_report.md").write_text(to_md(r), encoding="utf-8")
        (RESULTS / f"{method}_status.txt").unlink(missing_ok=True)
        thresholds[method] = {"threshold": r["threshold"], "dev_f1": r["dev_f1"], "tuned_on": "dev"}
        m = r["test_metrics"]
        ok = sum(c["sonuc"] == "GEÇTİ" for c in r["scenario"])
        status[method] = (f"test P={m['precision']} R={m['recall']} F1={m['f1']} · eşik {r['threshold']} · "
                          f"senaryo {ok}/{len(r['scenario'])}")
        print(f"[{method}] {status[method]}")
    THRESHOLDS_FILE.write_text(json.dumps(thresholds, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
