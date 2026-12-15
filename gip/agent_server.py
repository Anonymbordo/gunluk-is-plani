"""Gmail içindeki BİLGE paneli için yerel agent sunucusu.

    python -m gip.agent_server            # http://127.0.0.1:8765

Chrome eklentisi (gmail_extension/) Gmail sayfasında gördüğü e-postaları buraya yollar; sunucu
BİLGE ile eşleştirir, kurallarla iş kartlarını çıkarır, konuşma metnini şablondan üretir ve
(ayarlıysa) senin sesinle seslendirir. Yalnızca 127.0.0.1'i dinler; e-postalar bilgisayardan çıkmaz.

Ortam değişkenleri
  GIP_BILGE_DEVICE   cpu | cuda           (varsayılan cpu: GPU ses modeline kalır)
  GIP_TTS            none | voxcpm_cli | http | cli   (varsayılan none: yalnızca altyazı)
  GIP_VOXCPM_CLI / GIP_VOXCPM_BASE / GIP_VOXCPM_ACOUSTIC   voxcpm2-cli ve GGUF dosyaları (ses_motoru_kur.cmd yazar)
  GIP_TTS_URL        OpenAI uyumlu /v1/audio/speech adresi (http)
  GIP_TTS_CMD        {text} {out} yer tutuculu komut (cli), ör. voxcpm2-cli çağrısı
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .assistant.context import morning_context, new_email_context
from .assistant.templates import speak_template
from .engine import Job, load_settings, run_pipeline
from .matchers import BM25Matcher, match_text

ROOT = Path(__file__).resolve().parent.parent
VOICE_DIR = ROOT / ".private" / "voice"
AUDIO_DIR = ROOT / ".private" / "voice_cache"
TZ = ZoneInfo("Europe/Istanbul")


# ---------------------------------------------------------------- BİLGE (canlı, bellekte önbellekli)
class LiveBilge:
    key = "bilge"

    def __init__(self, prompt: str, device: str):
        import torch
        from sentence_transformers import SentenceTransformer

        # CPU'yu kilitlememek için iş parçacığı sınırı (Edge/Gmail donmasın)
        torch.set_num_threads(int(os.environ.get("GIP_BILGE_THREADS", "4")))
        dtype = torch.bfloat16 if device == "cuda" else torch.float32
        self.prompt = prompt
        self.model = SentenceTransformer("BILGEM-AI/Bilge-embedding-1B", trust_remote_code=True,
                                         device=device, model_kwargs={"dtype": dtype})
        self.cache: dict[str, object] = {}
        self.lock = threading.Lock()
        # vektörler diske yazılır: sunucu yeniden açılınca e-postalar tekrar kodlanmaz (.private/, git dışı)
        self.cache_file = ROOT / ".private" / f"bilge_vektor_{prompt}.npz"
        self.persist = os.getenv("GIP_CACHE_VECTORS") == "1"
        if self.persist and self.cache_file.exists():
            import numpy as np
            try:
                self.cache = dict(np.load(self.cache_file))
            except Exception:
                self.cache = {}

    def prepare(self, emails: list[dict]) -> None:
        texts = {e["id"]: re.sub(r"https?://\S+", " ", match_text(e)) for e in emails}
        keys = {i: hashlib.sha1(t.encode("utf-8")).hexdigest() for i, t in texts.items()}
        missing = [i for i in texts if keys[i] not in self.cache]
        if missing:
            with self.lock:
                vecs = self.model.encode([texts[i] for i in missing], prompt_name=self.prompt,
                                         normalize_embeddings=True, convert_to_numpy=True,
                                         batch_size=4, show_progress_bar=False)
            for i, v in zip(missing, vecs):
                self.cache[keys[i]] = v.astype("float32")
            if self.persist:
                import numpy as np
                self.cache_file.parent.mkdir(exist_ok=True)
                tmp = self.cache_file.with_suffix(".tmp.npz")
                np.savez(tmp, **self.cache)
                tmp.replace(self.cache_file)
        self.vec = {i: self.cache[keys[i]] for i in texts}

    def sim(self, a: str, b: str) -> float:
        return float(self.vec[a] @ self.vec[b])


class Engine:
    def __init__(self):
        s = load_settings("bilge")
        self.settings = s
        self.matcher, self.method, self.note = None, "bm25", ""
        try:
            self.matcher = LiveBilge(s["prompt"] or "clustering", os.environ.get("GIP_BILGE_DEVICE", "cpu"))
            self.method = "bilge"
        except Exception as exc:  # model yok / lisans / bellek
            self.note = f"BİLGE yüklenemedi ({type(exc).__name__}); BM25 kullanılıyor"
            self.matcher = BM25Matcher()
        self.threshold = s["threshold"] if self.method == "bilge" else load_settings("bm25")["threshold"]
        self.linkage = s["linkage"] if self.method == "bilge" else "single"


# ---------------------------------------------------------------- ses
ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
TENS = ["", "on", "yirmi", "otuz", "kırk", "elli"]


def number_words(n: int) -> str:
    if n == 0:
        return "sıfır"
    return " ".join(w for w in (TENS[n // 10], ONES[n % 10]) if w)


def spoken(text: str) -> str:
    """Ses modeli rakamları kötü okuyor: '14.00' -> 'on dört', '13.30'te -> 'on üç otuzta' (ek aynen kalır)."""
    def repl(m):
        h, mi, suffix = int(m.group(1)), int(m.group(2)), m.group(3) or ""
        words = number_words(h) + ("" if mi == 0 else " " + number_words(mi))
        return words + suffix.lstrip("'’")
    return re.sub(r"\b(\d{1,2})[.:](\d{2})(['’][a-zçğıöşü]+)?", repl, text)


class Voice:
    def __init__(self):
        self.mode = os.environ.get("GIP_TTS", "none")
        self.jobs: dict[str, str] = {}  # key -> "pending" | "ready" | "error:..."
        self.lock = threading.Lock()   # GPU'da tek üretim

    def ref(self) -> tuple[Path, str]:
        return VOICE_DIR / "reference.wav", (VOICE_DIR / "reference.txt").read_text(encoding="utf-8").strip()

    def key(self, text: str) -> str:
        return hashlib.sha1(f"{self.mode}|{text}".encode("utf-8")).hexdigest()[:16]

    def status(self, text: str) -> dict:
        if self.mode == "none":
            return {"state": "off"}
        text = spoken(text)
        # önceden yüksek kaliteyle (Colab, PyTorch VoxCPM2) üretilmiş ses varsa o çalınır
        hq = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
        if (AUDIO_DIR / "hq" / f"{hq}.wav").exists():
            return {"state": "ready", "url": f"/audio/hq/{hq}.wav", "source": "hq"}
        k = self.key(text)
        path = AUDIO_DIR / f"{k}.wav"
        if path.exists():
            return {"state": "ready", "url": f"/audio/{k}.wav"}
        st = self.jobs.get(k)
        if st is None:
            self.jobs[k] = "pending"
            threading.Thread(target=self._make, args=(text, k, path), daemon=True).start()
            st = "pending"
        return {"state": st}

    def _make(self, text: str, k: str, path: Path) -> None:
        try:
            AUDIO_DIR.mkdir(parents=True, exist_ok=True)
            wav, ref_text = self.ref()
            t0 = time.perf_counter()
            with self.lock:
                tmp = path.with_suffix(".part.wav")
                if self.mode == "http":
                    import base64

                    import httpx
                    ref_b64 = "data:audio/wav;base64," + base64.b64encode(wav.read_bytes()).decode()
                    r = httpx.post(os.environ["GIP_TTS_URL"], timeout=120, json={
                        "model": "openbmb/VoxCPM2", "input": text, "voice": os.getenv("GIP_TTS_VOICE", "default"),
                        "ref_audio": ref_b64, "ref_text": ref_text, "response_format": "wav"})
                    r.raise_for_status()
                    tmp.write_bytes(r.content)
                elif self.mode == "voxcpm_cli":
                    # llama.cpp-omni voxcpm2-cli: yerel ses klonlama (referans ses + birebir metni), kabuk yok
                    # Windows'ta argv UTF-8 değil: metinler UTF-8 dosyayla verilir (yamalı --text-file)
                    exe = os.environ["GIP_VOXCPM_CLI"]
                    tf, pf = tmp.with_suffix(".text.txt"), tmp.with_suffix(".prompt.txt")
                    tf.write_text(text, encoding="utf-8")
                    pf.write_text(ref_text, encoding="utf-8")
                    args = [exe, "--prompt-wav", str(wav), "--prompt-text-file", str(pf), "--text-file", str(tf),
                            "-o", str(tmp),
                            "--cfg", "2.0", "--timesteps", "10",
                            os.environ["GIP_VOXCPM_BASE"], os.environ["GIP_VOXCPM_ACOUSTIC"]]
                    flags = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
                    r = subprocess.run(args, capture_output=True, timeout=300, creationflags=flags)
                    tf.unlink(missing_ok=True)
                    pf.unlink(missing_ok=True)
                    if r.returncode != 0 or not tmp.exists():
                        raise RuntimeError((r.stderr or r.stdout).decode("utf-8", "replace")[-300:])
                elif self.mode == "cli":
                    # Metni komut satırı olarak yorumlamadan tek argüman halinde geçir.
                    parts = shlex.split(os.environ["GIP_TTS_CMD"], posix=os.name != "nt")
                    if os.name == "nt":
                        parts = [arg.strip('"') for arg in parts]
                    args = [arg.format(text=text, out=str(tmp), ref=str(wav), ref_text=ref_text) for arg in parts]
                    subprocess.run(args, check=True, capture_output=True, timeout=180, shell=False)
                else:
                    raise RuntimeError(f"bilinmeyen GIP_TTS={self.mode}")
                tmp.replace(path)
            self.jobs[k] = "ready"
            (AUDIO_DIR / "timings.jsonl").open("a", encoding="utf-8").write(
                json.dumps({"key": k, "chars": len(text), "seconds": round(time.perf_counter() - t0, 2),
                            "mode": self.mode}) + "\n")
        except Exception as exc:
            self.jobs[k] = f"error:{type(exc).__name__}"


ENGINE: Engine | None = None
VOICE = Voice()
app = FastAPI(title="Günlük İş Planı agent")
app.add_middleware(CORSMiddleware, allow_origins=["https://mail.google.com"], allow_origin_regex=r"chrome-extension://.*",
                   allow_methods=["*"], allow_headers=["*"])


def engine() -> Engine:
    global ENGINE
    if ENGINE is None:
        ENGINE = Engine()
    return ENGINE


# ---------------------------------------------------------------- şemalar
class Mail(BaseModel):
    id: str
    from_name: str = ""
    from_email: str = ""
    subject: str = ""
    body: str = ""
    sent_at: str  # ISO 8601


class PlanRequest(BaseModel):
    emails: list[Mail]
    new_ids: list[str] = []
    morning: bool = False


class SayJobRequest(BaseModel):
    emails: list[Mail]
    email_id: str


class SpeakRequest(BaseModel):
    text: str


SELF_NAMES = {"ben", "me", "bana", "kendime"}


def signature(body: str) -> tuple[str, str] | None:
    """E-postanın sonundaki 'Ad Soyad / Birim' imzası (kendine gönderilen e-postalarda gönderen 'ben' görünür)."""
    body = re.sub(r"\(G[üu]nl[üu]k İş Planı[^)]*\)", "", body)
    lines = [l.strip() for l in body.strip().splitlines() if l.strip() and not l.strip().startswith("(")]
    if len(lines) < 3:
        # satır sonları kaybolmuşsa: son cümleden sonra gelen 'Ad Soyad Birim' (2–4 büyük harfli kelime)
        m = re.search(r"[.?!]\s+((?:[A-ZÇĞİÖŞÜ][\wçğıöşü]+\s+){1}[A-ZÇĞİÖŞÜ][\wçğıöşü]+)\s+"
                      r"([A-ZÇĞİÖŞÜ][\wçğıöşü]+(?:\s+[A-ZÇĞİÖŞÜ][\wçğıöşü]+)?)\s*$", body.strip())
        return (m.group(1), m.group(2)) if m else None
    name, dept = lines[-2], lines[-1]
    ok = lambda t: 1 <= len(t.split()) <= 3 and len(t) <= 40 and t[0].isupper() and not t.endswith((".", "?", "!", ":"))
    return (name, dept) if ok(name) and ok(dept) else None


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H.%M")


def job_json(j: Job, by_id: dict, grouping, today) -> dict:
    dl = j.deadline
    scores = {m: (round(grouping.links[m].score, 3) if m in grouping.links and grouping.links[m].score is not None
                  else None) for m in j.members}
    rules = {m: grouping.links[m].rule for m in j.members if m in grouping.links}
    return {
        "id": j.id, "title": j.title, "status": j.status, "kind": j.status_kind,
        "members": j.members, "scores": scores, "rules": rules,
        "deadline": None if not dl else {"clock": dl.clock() if dl.at else None, "label": dl.label(today),
                                         "today": dl.day == today, "sentence": dl.sentence, "email": dl.email_id},
        "previous": j.history[-1].clock() if j.history and j.history[-1].at else (
            j.history[-1].label(today) if j.history else None),
        "change": None if not j.change_evidence else {"sentence": j.change_evidence.sentence,
                                                       "email": j.change_evidence.email_id,
                                                       "time": _hhmm(by_id[j.change_evidence.email_id]["sent_at"])},
        "waiting": [{"what": d.label, "from": d.waiting_from, "by": d.raised_by} for d in j.open_deps],
        "followup": j.followup[1] if j.followup else None,
        "requester": j.requester["from_name"] if j.requester else None,
    }


@app.get("/health")
def health():
    e = engine()
    ref_ok = (VOICE_DIR / "reference.wav").exists() and (VOICE_DIR / "reference.txt").exists()
    return {"ok": True, "method": e.method, "note": e.note, "threshold": round(e.threshold, 3),
            "prompt": e.settings["prompt"], "linkage": e.linkage, "voice": VOICE.mode, "voice_ref": ref_ok}


PLAN_CACHE: dict[str, dict] = {}


@app.post("/plan")
def plan(req: PlanRequest):
    key = hashlib.sha1(req.model_dump_json().encode("utf-8")).hexdigest()
    hit = PLAN_CACHE.get(key)
    if hit and not req.new_ids and not req.morning and hit.get("minute") == datetime.now(TZ).strftime("%H%M"):
        return hit["data"]
    data = _plan(req)
    PLAN_CACHE.clear()
    PLAN_CACHE[key] = {"data": data, "minute": datetime.now(TZ).strftime("%H%M")}
    return data


def _plan(req: PlanRequest):
    e = engine()
    if not req.emails:
        return {"jobs": [], "email_job": {}, "speech": {}}
    emails = []
    for m in req.emails:
        try:
            sent = datetime.fromisoformat(m.sent_at).astimezone(TZ)
        except ValueError:
            raise HTTPException(422, f"Geçersiz tarih: {m.sent_at}")
        name = m.from_name or m.from_email or "Bilinmeyen"
        dept = name
        if name.strip().lower() in SELF_NAMES or name == m.from_email:
            sig = signature(m.body or "")
            if sig:
                name, dept = sig
            else:  # kendi yanıtın, imza yok: konuşmada "ben" yerine
                name = dept = "Kendi adresin"
        emails.append({"id": m.id, "from_name": name, "from_email": m.from_email, "department": dept,
                       "subject": m.subject or "(Konusuz)", "body": m.body or "", "sent_at": sent.isoformat()})
    now = datetime.now(TZ)
    t0 = time.perf_counter()
    grouping, jobs = run_pipeline(emails, e.matcher, e.threshold, now.replace(tzinfo=None), linkage=e.linkage)
    secs = round(time.perf_counter() - t0, 2)
    by_id = {x["id"]: x for x in emails}
    today = now.date()
    email_job = {m: j.id for j in jobs for m in j.members}
    speech = {}
    for nid in req.new_ids:
        if nid in by_id:
            job = next((j for j in jobs if nid in j.members), None)
            speech[nid] = speak_template(new_email_context(by_id[nid], job, grouping, by_id, today))
    if req.morning:
        speech["sabah"] = speak_template(morning_context(jobs, len(emails), today, "BİLGE" if e.method == "bilge" else "BM25"))
    if os.getenv("GIP_DEBUG_MAIL") == "1" and (speech or req.new_ids):
        # yerel teşhis ve yüksek kaliteli ses üretimi için (yalnızca .private/, git dışı)
        PRIVATE = ROOT / ".private"
        PRIVATE.mkdir(exist_ok=True)
        dump = {"new": [{k: by_id[n][k] for k in ("from_name", "department", "subject", "body")} for n in req.new_ids
                        if n in by_id], "speech": speech}
        (PRIVATE / "son_istek.json").write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")
        with (PRIVATE / "konusmalar.jsonl").open("a", encoding="utf-8") as f:
            for t in speech.values():
                f.write(json.dumps({"text": t, "spoken": spoken(t)}, ensure_ascii=False) + "\n")
    return {"method": e.method, "note": e.note, "threshold": round(e.threshold, 3), "seconds": secs,
            "jobs": [job_json(j, by_id, grouping, today) for j in jobs], "email_job": email_job, "speech": speech}


@app.post("/say_job")
def say_job(req: SayJobRequest):
    """Paneldeki 'Söyle' butonu: verilen e-postayı yeni gelmiş gibi anlatan metni döndürür."""
    r = _plan(PlanRequest(emails=req.emails, new_ids=[req.email_id]))
    return {"text": r["speech"].get(req.email_id)}


@app.post("/speak")
def speak(req: SpeakRequest):
    if not req.text.strip():
        raise HTTPException(422, "Boş metin")
    return VOICE.status(req.text.strip())


@app.get("/audio/hq/{name}")
def audio_hq(name: str):
    return _audio_file(name, AUDIO_DIR / "hq")


@app.get("/audio/{name}")
def audio(name: str):
    return _audio_file(name, AUDIO_DIR)


def _audio_file(name: str, folder: Path):
    if not re.fullmatch(r"[0-9a-f]{16}\.wav", name):
        raise HTTPException(404)
    path = folder / name
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/wav")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("GIP_PORT", "8765")))
