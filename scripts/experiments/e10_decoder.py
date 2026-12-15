"""E10 — Decoder karşılaştırması: hangi model kartı doğru ve uydurmadan anlatıyor?

    python scripts/experiments/e10_decoder.py                                  # Ollama'daki modeller + şablon
    python scripts/experiments/e10_decoder.py --models qwen2.5:7b-instruct none

Her iş kartı için, kartın son e-postası "yeni gelmiş" gibi bağlam paketi kurulur (BİLGE vektörleri +
kurallar) ve her decoder bir konuşma metni yazar. Ölçülenler:
  - doğrulama geçme oranı (pakette olmayan saat/tarih/sayı/ad yok)
  - son saati doğru söyleme oranı (kartta saat varsa)
  - bekleyen belgeyi söyleme oranı (kartta bağımlılık varsa)
  - ortalama kelime sayısı ve üretim süresi
Ders bağlantısı: YZM423 temel model / talimat modeli ayrımı (talimat izleme, uydurma).
Çıktı: results/e10_decoder.json + results/e10_decoder.md
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from gip.assistant.context import new_email_context  # noqa: E402
from gip.assistant.decoder import DecoderUnavailable, generate, list_models  # noqa: E402
from gip.assistant.templates import speak_template  # noqa: E402
from gip.assistant.validate import check  # noqa: E402
from gip.engine import load_emails, load_settings, run_pipeline  # noqa: E402
from gip.matchers import PrecomputedBilge  # noqa: E402
from gip.text import tr_lower  # noqa: E402

NOTE = "Küçük ve kurgusal veri (28 e-posta, kart sayısı aşağıda). Metinler otomatik kurallarla puanlandı; insan değerlendirmesi değildir."


def contexts():
    demo, emails = load_emails()
    today = date.fromisoformat(demo["demo_date"])
    by_id = {e["id"]: e for e in emails}
    s = load_settings("bilge")
    g, jobs = run_pipeline(emails, PrecomputedBilge(s["prompt"] or "clustering"), s["threshold"],
                           datetime(2026, 12, 15, 8, 51), linkage=s["linkage"])
    out = []
    for j in jobs:
        last = max(j.members, key=lambda m: by_id[m]["sent_at"])
        out.append((j.id, new_email_context(by_id[last], j, g, by_id, today)))
    return out


def score(text, ctx):
    low = tr_lower(text)
    has_dl = bool(ctx.deadline and any(ch.isdigit() for ch in ctx.deadline))
    has_dep = bool(ctx.waiting)
    return {"ok": not check(text, ctx),
            "deadline_ok": (ctx.deadline.split()[-1] in text) if has_dl else None,
            "dep_ok": (tr_lower(ctx.waiting[0]["belge"]).split()[-1][:5] in low) if has_dep else None,
            "words": len(text.split())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=None)
    args = ap.parse_args()
    try:
        available = list_models()
    except DecoderUnavailable as exc:
        print(exc)
        available = []
    models = args.models or (available + ["none"])
    ctxs = contexts()
    result = {"note": NOTE, "n_cards": len(ctxs), "models": {}}
    for m in models:
        rows, secs = [], []
        for jid, ctx in ctxs:
            if m == "none":
                t0 = time.perf_counter()
                text = speak_template(ctx)
                secs.append(time.perf_counter() - t0)
            else:
                try:
                    out = generate(ctx, model=m, keep_alive="5m")
                except DecoderUnavailable as exc:
                    print(f"[{m}] {exc}")
                    break
                text, _ = out["text"], secs.append(out["seconds"])
            sc = score(text, ctx)
            rows.append({"card": jid, "text": text, "problems": check(text, ctx), **sc})
        if not rows:
            continue
        def rate(key):
            vals = [r[key] for r in rows if r[key] is not None]
            return round(sum(vals) / len(vals), 3) if vals else None
        result["models"][m if m != "none" else "şablon (LLM yok)"] = {
            "pass_rate": rate("ok"), "deadline_rate": rate("deadline_ok"), "dependency_rate": rate("dep_ok"),
            "mean_words": round(statistics.mean(r["words"] for r in rows), 1),
            "mean_seconds": round(statistics.mean(secs), 3), "rows": rows}
        r = result["models"][m if m != "none" else "şablon (LLM yok)"]
        print(f"[{m}] doğrulama {r['pass_rate']} · saat {r['deadline_rate']} · belge {r['dependency_rate']} · "
              f"{r['mean_words']} kelime · {r['mean_seconds']} s")
    (ROOT / "results" / "e10_decoder.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# E10 — Decoder karşılaştırması", "", f"> {NOTE}", "", f"Kart sayısı: {result['n_cards']}", "",
          "| Decoder | Doğrulamayı geçen | Son saati doğru söyleyen | Bekleyen belgeyi söyleyen | Ort. kelime | Ort. süre (s) |",
          "|---|---|---|---|---|---|"]
    for name, r in result["models"].items():
        md.append(f"| {name} | {r['pass_rate']} | {r['deadline_rate']} | {r['dependency_rate']} | {r['mean_words']} | {r['mean_seconds']} |")
    md += ["", "## Reddedilen metin örnekleri", ""]
    for name, r in result["models"].items():
        bad = [x for x in r["rows"] if x["problems"]][:3]
        for x in bad:
            md.append(f"- **{name}** · {x['card']}: “{x['text']}” → {'; '.join(x['problems'])}")
    (ROOT / "results" / "e10_decoder.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("Yazıldı: results/e10_decoder.md")


if __name__ == "__main__":
    main()
