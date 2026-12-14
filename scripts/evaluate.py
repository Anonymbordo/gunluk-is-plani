"""Tek değerlendirme kaynağı: BİLGE ve BM25'i aynı etiketli örneklerde, aynı kurallarla karşılaştırır.

Kullanım:
    python scripts/extract_bilge.py        # (GPU'lu makinede, bir kez) gerçek BİLGE vektörlerini üretir
    python scripts/evaluate.py --method all

Seçim protokolü (iki yönteme aynı):
- Aday ayarlar: BİLGE için istem x bağlantı türü, BM25 için bağlantı türü. Her aday için eşik yalnızca
  dev setinde seçilir: en yüksek çift F1'i veren en geniş eşik platosunun ortası.
- Adaylar arasında da yalnızca dev'e bakılır: önce dev F1, eşitlikte daha geniş eşik platosu
  (eşiğe daha az duyarlı = daha sağlam ayar), sonra sabit sıra (istem: sts, clustering, document, query ·
  bağlantı: single, average, complete). Bu eşitlik kuralı, test ablasyonu görüldükten sonra yazıldı;
  raporda açıkça belirtilir.
- Test seti yalnızca kilitlenen ayarla raporlanır. Diğer adayların test sonuçları "ablasyon" olarak
  ayrı tabloda gösterilir; seçimde kullanılmaz.
- Etiketler data/labels/gold_groups.json dosyasındadır; uygulama bu dosyayı okumaz.
- Erişilemeyen model için skor üretilmez.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gip.engine import (LINKAGES, THRESHOLDS_FILE, group_emails, load_emails,  # noqa: E402
                        predicted_pairs, run_pipeline)
from gip.matchers import BilgeUnavailable, BM25Matcher, PrecomputedBilge  # noqa: E402

RESULTS = ROOT / "results"
PROMPT_ORDER = ["sts", "clustering", "document", "query"]
LINKAGE_ORDER = ["single", "average", "complete"]
NOTE = ("Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). "
        "Sonuçlar eğilim gösterir, genelleme iddiası taşımaz.")


def gold_pairs(groups: dict[str, list[str]]) -> set[tuple[str, str]]:
    out = set()
    for members in groups.values():
        out |= {tuple(sorted(p)) for p in combinations(members, 2)}
    return out


def prf(pred: set, gold: set, n_pairs: int | None = None) -> dict:
    tp = len(pred & gold)
    fp, fn = len(pred - gold), len(gold - pred)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    out = {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}
    if n_pairs is not None:
        tn = n_pairs - tp - fp - fn
        out["tn"] = tn
        out["accuracy"] = round((tp + tn) / n_pairs, 3)
        out["accuracy_all_separate"] = round((n_pairs - len(gold)) / n_pairs, 3)
    return out


def make_matcher(method: str, prompt: str | None):
    if method == "bm25":
        return BM25Matcher()
    return PrecomputedBilge(prompt)


def select_threshold(emails, matcher, gold, linkage) -> dict:
    """Dev'de eşik: tüm skor geçişleri + orta noktalar; en yüksek F1'in en geniş platosunun ortası."""
    matcher.prepare(emails)
    scores = sorted({matcher.sim(a["id"], b["id"]) for a, b in combinations(emails, 2)})
    edges = [-1.0001, *scores, 1.0001]
    cands = sorted(set(edges + [(a + b) / 2 for a, b in zip(edges, edges[1:])]))
    curve = [(t, prf(predicted_pairs(group_emails(emails, matcher, t, linkage=linkage)), gold)["f1"])
             for t in cands]
    best = max(f for _, f in curve)
    runs, run = [], []
    for t, f in curve:
        if f == best:
            run.append(t)
        elif run:
            runs.append(run)
            run = []
    if run:
        runs.append(run)
    plateau = max(runs, key=lambda r: r[-1] - r[0])
    return {"threshold": round((plateau[0] + plateau[-1]) / 2, 6), "dev_f1": best,
            "plateau": [round(plateau[0], 6), round(plateau[-1], 6)],
            "curve": [[round(t, 6), f] for t, f in curve]}


def pair_rows(pairs, matcher, by_id):
    return [{"a": a, "b": b, "score": round(matcher.sim(a, b), 4),
             "a_subject": by_id[a]["subject"], "b_subject": by_id[b]["subject"]} for a, b in sorted(pairs)]


def scenario_checks(emails, extras, method, prompt, linkage, threshold) -> list[dict]:
    now0, now1 = datetime(2026, 12, 15, 8, 50), datetime(2026, 12, 15, 8, 51)
    before = [e for e in emails if e["id"] != "e28"]
    checks = []

    def job_of(jobs, eid):
        return next((j for j in jobs if eid in j.members), None)

    def add(name, ok, detail):
        checks.append({"kontrol": name, "sonuc": "GEÇTİ" if ok else "KALDI", "ayrinti": str(detail)})

    def run(es, now):
        return run_pipeline(es, make_matcher(method, prompt), threshold, now, linkage=linkage)[1]

    jobs0 = run(before, now0)
    j0 = job_of(jobs0, "e09")
    add("İlk iki e-posta aynı kartta", bool(j0 and "e17" in j0.members), j0.members if j0 else "-")
    add("Kart başlığı 'Tedarikçi B teklifini onayla'", bool(j0 and j0.title == "Tedarikçi B teklifini onayla"),
        j0.title if j0 else "-")
    add("Başlangıç son saati 16.00", bool(j0 and j0.deadline and j0.deadline.clock() == "16.00"),
        j0.deadline.clock() if j0 and j0.deadline else "yok")
    add("Durum 'Revize teklif bekleniyor'", bool(j0 and j0.status == "Revize teklif bekleniyor"),
        j0.status if j0 else "-")
    jobs1 = run(emails, now1)
    j1 = job_of(jobs1, "e09")
    add("08.51 e-postası aynı karta eklendi (kart kimliği değişmedi)",
        bool(j0 and j1 and j1.id == j0.id and "e28" in j1.members), f"{j0.id if j0 else '-'} → {j1.id if j1 else '-'}")
    add("Son saat 14.00, önceki 16.00",
        bool(j1 and j1.deadline and j1.deadline.clock() == "14.00" and [h.clock() for h in j1.history] == ["16.00"]),
        f"{j1.deadline.clock() if j1 and j1.deadline else '-'} / {[h.clock() for h in j1.history] if j1 else '-'}")
    add("Değişikliğin kanıtı 08.51 e-postası",
        bool(j1 and j1.change_evidence and j1.change_evidence.email_id == "e28"),
        j1.change_evidence.sentence if j1 and j1.change_evidence else "-")
    add("Önerilen takip 13.00", bool(j1 and j1.followup and j1.followup[0].strftime("%H.%M") == "13.00"),
        j1.followup[1] if j1 and j1.followup else "-")
    js = job_of(jobs1, "e19")
    add("Farklı sipariş (SAS-2026-0418) ayrı kartta", bool(js and j1 and js.id != j1.id),
        f"{js.id if js else '-'} / {j1.id if j1 else '-'}")
    jk = job_of(jobs1, "e06")
    add("Son tarihsiz iş: 'Son tarih belirtilmemiş'", bool(jk and jk.deadline is None),
        jk.deadline.clock() if jk and jk.deadline else "yok")
    try:
        jobs2 = run(emails + extras, datetime(2026, 12, 15, 9, 11))
        j2 = job_of(jobs2, "e09")
        add("Sonradan gelen alakasız tarihli e-postalar teklif kartını değiştirmedi",
            bool(j2 and j2.deadline and j2.deadline.clock() == "14.00" and not ({"x1", "x2"} & set(j2.members))),
            f"{j2.deadline.clock() if j2 and j2.deadline else '-'}, {j2.members if j2 else '-'}")
    except BilgeUnavailable as exc:
        add("Sonradan gelen alakasız tarihli e-postalar teklif kartını değiştirmedi", False, f"çalıştırılamadı: {exc}")
    return checks


def evaluate(method: str, emails, extras, gold) -> dict:
    by_id = {e["id"]: e for e in emails}
    dev = [by_id[i] for g in gold["dev"].values() for i in g]
    test = [by_id[i] for g in gold["test"].values() for i in g]
    gdev, gtest = gold_pairs(gold["dev"]), gold_pairs(gold["test"])
    n_test_pairs = len(test) * (len(test) - 1) // 2
    prompts = PROMPT_ORDER if method == "bilge" else [None]
    trials = []
    for prompt in prompts:
        for linkage in LINKAGE_ORDER:
            sel = select_threshold(dev, make_matcher(method, prompt), gdev, linkage)
            m = make_matcher(method, prompt)
            m.prepare(test)
            ablation = prf(predicted_pairs(group_emails(test, m, sel["threshold"], linkage=linkage)), gtest)
            trials.append({"prompt": prompt, "linkage": linkage, **{k: sel[k] for k in ("threshold", "dev_f1", "plateau")},
                           "curve": sel["curve"], "test_ablation": ablation})
    def rank(t):
        width = t["plateau"][1] - t["plateau"][0]
        return (-t["dev_f1"], -round(width, 6), prompts.index(t["prompt"]), LINKAGE_ORDER.index(t["linkage"]))
    chosen = sorted(trials, key=rank)[0]
    prompt, linkage, threshold = chosen["prompt"], chosen["linkage"], chosen["threshold"]
    m = make_matcher(method, prompt)
    m.prepare(test)
    pred = predicted_pairs(group_emails(test, m, threshold, linkage=linkage))
    return {
        "method": method, "prompt": prompt, "linkage": linkage, "threshold": threshold,
        "dev_f1": chosen["dev_f1"], "plateau": chosen["plateau"],
        "test_metrics": prf(pred, gtest, n_test_pairs),
        "correct_pairs": pair_rows(pred & gtest, m, by_id),
        "wrong_pairs": pair_rows(pred - gtest, m, by_id),
        "missed_pairs": pair_rows(gtest - pred, m, by_id),
        "trials": trials,
        "scenario": scenario_checks(emails, extras, method, prompt, linkage, threshold),
        "note": NOTE,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def to_md(r: dict) -> str:
    m = r["test_metrics"]
    name = {"bilge": "BİLGE (Bilge-embedding-1B)", "bm25": "BM25"}[r["method"]]
    lines = [f"# {name} değerlendirmesi", "", f"> {NOTE}", "",
             f"- Seçilen ayar (yalnızca dev): istem **{r['prompt'] or '—'}**, bağlantı **{r['linkage']}**, "
             f"eşik **{r['threshold']}** (plato {r['plateau'][0]}–{r['plateau'][1]}, dev F1 {r['dev_f1']})",
             f"- Test: precision **{m['precision']}**, recall **{m['recall']}**, F1 **{m['f1']}** "
             f"(TP {m['tp']}, FP {m['fp']}, FN {m['fn']}, TN {m['tn']})",
             f"- Accuracy {m['accuracy']} · her çifte 'ayrı' diyen model de accuracy {m['accuracy_all_separate']} alır "
             "(sınıf dengesizliği: accuracy bu görevde yanıltıcıdır).", ""]
    for title, key in [("Doğru birleştirilen çiftler", "correct_pairs"),
                       ("Yanlış birleştirilen çiftler", "wrong_pairs"), ("Kaçırılan çiftler", "missed_pairs")]:
        lines += [f"## {title}", ""]
        if not r[key]:
            lines += ["_yok_", ""]
            continue
        lines += ["| A | B | skor | A konu | B konu |", "|---|---|---|---|---|"]
        lines += [f"| {x['a']} | {x['b']} | {x['score']} | {x['a_subject']} | {x['b_subject']} |" for x in r[key]]
        lines.append("")
    lines += ["## Aday ayarlar", "",
              "Seçim yalnızca dev F1'ine göre yapılır. Test sütunu **ablasyondur**; seçimde kullanılmadı. "
              "Eşitlikte daha geniş eşik platosu seçilir; bu kural test ablasyonu görüldükten sonra yazıldı.", "",
              "| İstem | Bağlantı | Eşik | Plato genişliği | Dev F1 | Test P | Test R | Test F1 |",
              "|---|---|---|---|---|---|---|---|"]
    for t in r["trials"]:
        a = t["test_ablation"]
        mark = " ✓" if (t["prompt"], t["linkage"]) == (r["prompt"], r["linkage"]) else ""
        lines.append(f"| {t['prompt'] or '—'}{mark} | {t['linkage']} | {t['threshold']} | "
                     f"{t['plateau'][1] - t['plateau'][0]:.3f} | {t['dev_f1']} | "
                     f"{a['precision']} | {a['recall']} | {a['f1']} |")
    lines += ["", "## Senaryo doğrulamaları (28 e-posta birlikte, uygulama ayarı)", "",
              "| Kontrol | Sonuç | Ayrıntı |", "|---|---|---|"]
    lines += [f"| {c['kontrol']} | {c['sonuc']} | {c['ayrinti']} |" for c in r["scenario"]]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["bm25", "bilge", "all"], default="all")
    args = ap.parse_args()
    _, emails = load_emails()
    extras = json.loads((ROOT / "data" / "scenario_extra.json").read_text(encoding="utf-8"))["emails"]
    gold = json.loads((ROOT / "data" / "labels" / "gold_groups.json").read_text(encoding="utf-8"))
    RESULTS.mkdir(exist_ok=True)
    thresholds = json.loads(THRESHOLDS_FILE.read_text(encoding="utf-8")) if THRESHOLDS_FILE.exists() else {}
    for method in (["bm25", "bilge"] if args.method == "all" else [args.method]):
        try:
            r = evaluate(method, emails, extras, gold)
        except BilgeUnavailable as exc:
            msg = f"ÇALIŞTIRILAMADI: {exc}. Önce GPU'lu makinede `python scripts/extract_bilge.py` çalıştırın."
            (RESULTS / f"{method}_status.txt").write_text(msg + "\n", encoding="utf-8")
            print(f"[{method}] {msg}")
            continue
        (RESULTS / f"{method}_report.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        (RESULTS / f"{method}_report.md").write_text(to_md(r), encoding="utf-8")
        (RESULTS / f"{method}_status.txt").unlink(missing_ok=True)
        thresholds[method] = {"threshold": r["threshold"], "prompt": r["prompt"], "linkage": r["linkage"],
                              "dev_f1": r["dev_f1"], "tuned_on": "dev"}
        m = r["test_metrics"]
        ok = sum(c["sonuc"] == "GEÇTİ" for c in r["scenario"])
        print(f"[{method}] istem={r['prompt']} bağlantı={r['linkage']} eşik={r['threshold']} · "
              f"test P={m['precision']} R={m['recall']} F1={m['f1']} · senaryo {ok}/{len(r['scenario'])}")
    THRESHOLDS_FILE.write_text(json.dumps(thresholds, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
