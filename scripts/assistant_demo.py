"""Demo günü için asistanın konuşmalarını üretir ve senin sesinle seslendirir.

    python scripts/assistant_demo.py                       # metin + ses (Ollama + VoxCPM2)
    python scripts/assistant_demo.py --no-voice            # sadece metin
    python scripts/assistant_demo.py --model qwen2.5:3b    # farklı decoder
    python scripts/assistant_demo.py --model none          # LLM yok, şablon

Çıktı: results/assistant/demo_speech.json (metinler, doğrulama, süreler; ses dosyası yolu yok)
       .private/voice_cache/*.wav (senin sesin; repoya girmez)
GPU sırası: BİLGE vektörleri önceden hesaplı → Ollama (keep_alive=0) → VoxCPM2.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from gip.assistant.agent import compose  # noqa: E402
from gip.assistant.context import morning_context, new_email_context  # noqa: E402
from gip.engine import load_emails, load_settings, run_pipeline  # noqa: E402
from gip.matchers import PrecomputedBilge  # noqa: E402

OUT = ROOT / "results" / "assistant"


def demo_events():
    demo, emails = load_emails()
    today = date.fromisoformat(demo["demo_date"])
    by_id = {e["id"]: e for e in emails}
    s = load_settings("bilge")
    new_id = demo["new_email_id"]
    before = [e for e in emails if e["id"] != new_id]
    g0, jobs0 = run_pipeline(before, PrecomputedBilge(s["prompt"] or "clustering"), s["threshold"],
                             datetime(2026, 12, 15, 8, 50), linkage=s["linkage"])
    g1, jobs1 = run_pipeline(emails, PrecomputedBilge(s["prompt"] or "clustering"), s["threshold"],
                             datetime(2026, 12, 15, 8, 51), linkage=s["linkage"])
    job = next((j for j in jobs1 if new_id in j.members), None)
    return {"sabah_ozeti": morning_context(jobs0, len(before), today),
            "yeni_mail": new_email_context(by_id[new_id], job, g1, by_id, today)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="none",
                    help="Ollama model adı (ör. qwen2.5:7b-instruct) ya da 'none' (şablon). Varsayılan şablon: "
                         "E10'da hiçbir decoder doğrulamayı tam geçmedi.")
    ap.add_argument("--no-voice", action="store_true")
    args = ap.parse_args()
    model = None if args.model.lower() == "none" else args.model
    OUT.mkdir(parents=True, exist_ok=True)
    records = {}
    for name, ctx in demo_events().items():
        rec = compose(ctx, model)
        records[name] = rec
        print(f"\n[{name}] kaynak={rec['source']}" + (f" · LLM {rec.get('llm_seconds')} s" if rec.get("llm_seconds") else ""))
        if rec.get("problems"):
            print("  LLM metni reddedildi:", "; ".join(rec["problems"]))
            print("  LLM:", rec.get("llm_text"))
        if rec.get("llm_error"):
            print("  ", rec["llm_error"])
        print("  Metin:", rec["text"])
    if not args.no_voice:
        from gip.assistant.voice import Speaker, VoiceUnavailable
        sp = Speaker()
        try:
            for name, rec in records.items():
                r = sp.say(rec["text"])
                rec["voice"] = {k: v for k, v in r.items() if k != "path"}
                print(f"[ses] {name}: {r}")
        except VoiceUnavailable as exc:
            print("[ses] üretilemedi:", exc)
        finally:
            if sp.load_seconds is not None:
                print(f"[ses] model yükleme: {sp.load_seconds} s")
                for rec in records.values():
                    rec.setdefault("voice", {})["model_load_seconds"] = sp.load_seconds
            sp.unload()
    (OUT / "demo_speech.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nYazıldı:", OUT / "demo_speech.json")


if __name__ == "__main__":
    main()
