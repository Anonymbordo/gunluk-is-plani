"""Senin sesin: VoxCPM2 ile klonlanmış konuşma.

Referans kaydın ve metni yalnızca .private/voice/ altında durur (git yok sayar):
  .private/voice/reference.wav   10–30 sn, temiz, tek kişi
  .private/voice/reference.txt   kayıtta söylenen metin (birebir)

Üretilen sesler .private/voice_cache/ altında metnin SHA-1'i ile önbelleğe alınır.
VoxCPM2 2B parametreli; iş bitince GPU belleği boşaltılır (Ollama ve BİLGE ile sırayla çalışır).
"""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VOICE_DIR = ROOT / ".private" / "voice"
CACHE_DIR = ROOT / ".private" / "voice_cache"
MODEL_ID = os.environ.get("GIP_VOXCPM_MODEL", "openbmb/VoxCPM2")


class VoiceUnavailable(RuntimeError):
    pass


def reference() -> tuple[Path, str]:
    wav, txt = VOICE_DIR / "reference.wav", VOICE_DIR / "reference.txt"
    if not wav.exists() or not txt.exists():
        raise VoiceUnavailable(f"Referans ses yok: {wav.name} ve {txt.name} dosyalarını {VOICE_DIR} içine koy.")
    return wav, txt.read_text(encoding="utf-8").strip()


def cache_path(text: str) -> Path:
    wav, ref_text = reference()
    key = hashlib.sha1(f"{MODEL_ID}|{wav.stat().st_size}|{ref_text}|{text}".encode("utf-8")).hexdigest()[:16]
    return CACHE_DIR / f"{key}.wav"


def cached(text: str) -> Path | None:
    try:
        p = cache_path(text)
    except VoiceUnavailable:
        return None
    return p if p.exists() else None


class Speaker:
    def __init__(self):
        self.model = None
        self.load_seconds = None

    def load(self):
        if self.model is not None:
            return self.model
        try:
            from voxcpm import VoxCPM
        except ImportError as exc:
            raise VoiceUnavailable("voxcpm paketi kurulu değil: pip install voxcpm") from exc
        # torch.compile Windows'ta triton olmadan ilk üretimde çöker; varsayılan kapalı.
        optimize = os.environ.get("GIP_VOXCPM_OPTIMIZE", "0") == "1"
        t0 = time.perf_counter()
        try:
            self.model = VoxCPM.from_pretrained(MODEL_ID, load_denoiser=False, optimize=optimize)
        except Exception as exc:  # indirme, CUDA bellek vb.
            raise VoiceUnavailable(f"VoxCPM2 yüklenemedi: {type(exc).__name__}: {exc}") from exc
        self.load_seconds = round(time.perf_counter() - t0, 2)
        return self.model

    def unload(self):
        self.model = None
        try:
            import gc

            import torch
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except ImportError:
            pass

    def say(self, text: str) -> dict:
        """Metni senin sesinle WAV'a çevirir (önbellekte varsa yeniden üretmez)."""
        out = cache_path(text)
        if out.exists():
            return {"path": str(out), "cached": True, "seconds": 0.0}
        wav_path, ref_text = reference()
        import soundfile as sf
        model = self.load()
        t0 = time.perf_counter()
        # "Ultimate cloning": referans kaydı ve metni (voxcpm_ult: prompt_wav + prompt_text)
        wav = model.generate(text=text, prompt_wav_path=str(wav_path), prompt_text=ref_text,
                             cfg_value=2.0, inference_timesteps=10)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), wav, model.tts_model.sample_rate)
        secs = time.perf_counter() - t0
        dur = len(wav) / model.tts_model.sample_rate
        info = {"path": str(out), "cached": False, "seconds": round(secs, 2),
                "audio_seconds": round(dur, 2), "rtf": round(secs / dur, 2) if dur else None}
        try:
            import torch
            if torch.cuda.is_available():
                info["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1024**3, 2)
        except ImportError:
            pass
        return info
