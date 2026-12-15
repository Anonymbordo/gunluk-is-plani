"""Decoder rolü: Ollama'daki talimat modeli bağlam paketinden konuşma metni yazar.

Ek paket gerektirmez (Ollama'nın yerel HTTP API'si, urllib). Model, iş bitince VRAM'i bırakır
(keep_alive=0), böylece ardından VoxCPM2 aynı 6 GB GPU'da çalışabilir.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from .context import EventContext

OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("GIP_DECODER_MODEL", "qwen2.5:7b-instruct")

SYSTEM = """Sen bir yöneticinin Türkçe sesli e-posta asistanısın. Sana verilen JSON bağlam paketinden, \
yöneticiye yüksek sesle okunacak kısa bir konuşma metni yazarsın. Yalnızca Türkçe yaz.
Kurallar:
- En fazla 3 kısa cümle. Doğal, akıcı, günlük Türkçe. Yöneticiye "sen" diye konuş ama cümleye "Sen," diye başlama.
- YALNIZCA paketteki bilgileri kullan. Pakette olmayan hiçbir saat, tarih, kişi, firma, sayı ya da olay ekleme.
- Saatleri paketteki biçimde yaz (ör. 14.00). Skor ve eşik sayılarını söyleme.
- 'bilge' alanı varsa e-postanın hangi işe bağlandığını söyle.
- 'followup' alanı varsa onu "... öneririm" diye söyle. 'followup' yoksa hiçbir öneri yazma.
- Sadece konuşma metnini yaz; başlık, madde işareti, tırnak, açıklama yazma.

Örnek paket: {"kind": "yeni_mail", "new_email": {"saat": "10.05", "departman": "Muhasebe", "konu": "Fatura düzeltmesi"},
"card_title": "Kargo faturasını onayla", "deadline": "15.30", "previous_deadline": null, "status": "Düzeltilmiş fatura bekleniyor",
"waiting": [{"belge": "Düzeltilmiş fatura", "kimden": "Kargo firması", "bildiren": "Muhasebe"}], "followup": "14.30",
"bilge": {"yontem": "BİLGE", "en_yakin_konu": "Kargo faturası onayı", "en_yakin_saat": "09.10"}}
Örnek metin: Muhasebe'den yeni bir e-posta geldi; BİLGE bunu kargo faturası onayı işine bağladı. Son saat 15.30 ve \
muhasebe hâlâ kargo firmasından düzeltilmiş faturayı bekliyor. 14.30'da takip etmeni öneririm."""

class DecoderUnavailable(RuntimeError):
    pass


def _post(path: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(OLLAMA_URL + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise DecoderUnavailable(f"Ollama'ya ulaşılamadı ({OLLAMA_URL}): {exc}") from exc


def list_models(timeout: float = 5) -> list[str]:
    req = urllib.request.Request(OLLAMA_URL + "/api/tags")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return [m["name"] for m in json.loads(r.read().decode("utf-8")).get("models", [])]
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise DecoderUnavailable(f"Ollama'ya ulaşılamadı ({OLLAMA_URL}): {exc}") from exc


def build_prompt(ctx: EventContext) -> str:
    return "Bağlam paketi:\n" + json.dumps(ctx.to_dict(), ensure_ascii=False, indent=1) + "\n\nKonuşma metni:"


def generate(ctx: EventContext, model: str = DEFAULT_MODEL, keep_alive: int | str = 0,
             timeout: float = 180) -> dict:
    t0 = time.perf_counter()
    out = _post("/api/generate", {
        "model": model, "system": SYSTEM, "prompt": build_prompt(ctx), "stream": False,
        "keep_alive": keep_alive,
        "options": {"temperature": 0.2, "top_p": 0.9, "num_predict": 220, "num_ctx": 4096},
    }, timeout)
    text = (out.get("response") or "").strip().strip('"').strip()
    return {"text": text, "model": model, "seconds": round(time.perf_counter() - t0, 2),
            "eval_count": out.get("eval_count"), "eval_duration_s": (out.get("eval_duration") or 0) / 1e9}
