"""Eşleştirme yöntemleri: BİLGE embedding (anlamsal) ve BM25 (kelime tabanlı karşılaştırma).

İki yöntem de aynı maskelenmiş metni görür (konu + gövde, firma adı ve referans numarası çıkarılmış).
Firma / numara kuralları gruplama aşamasında iki yönteme aynı biçimde uygulanır.
"""
from __future__ import annotations

import hashlib
import math
import os
from collections import Counter
from pathlib import Path

from .text import mask_for_matching, tokenize_for_bm25

BILGE_MODEL_ID = "BILGEM-AI/Bilge-embedding-1B"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"


def match_text(email: dict) -> str:
    return mask_for_matching(f"{email['subject']}. {email['body']}")


class BM25Matcher:
    key = "bm25"
    label = "BM25 · kelime tabanlı mod"
    k1, b = 1.5, 0.75

    def prepare(self, emails: list[dict]) -> None:
        self.docs = {e["id"]: Counter(tokenize_for_bm25(match_text(e))) for e in emails}
        n = len(self.docs)
        df = Counter()
        for tf in self.docs.values():
            df.update(tf.keys())
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.avgdl = sum(sum(tf.values()) for tf in self.docs.values()) / max(n, 1)
        self._self = {i: self._score(i, i) for i in self.docs}

    def _score(self, q: str, d: str) -> float:
        qtf, dtf = self.docs[q], self.docs[d]
        dl = sum(dtf.values())
        s = 0.0
        for t in qtf:
            f = dtf.get(t, 0)
            if f:
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        return s

    def sim(self, a: str, b: str) -> float:
        """Simetrik, 0–1 aralığına normalize edilmiş BM25 benzerliği."""
        ab = self._score(a, b) / (self._self[b] or 1)
        ba = self._score(b, a) / (self._self[a] or 1)
        return 0.5 * (ab + ba)


class BilgeUnavailable(RuntimeError):
    pass


class BilgeMatcher:
    """Model kartındaki sentence-transformers kullanımı:
    SentenceTransformer(id, trust_remote_code=True, model_kwargs={"dtype": torch.bfloat16}),
    ortalama havuzlama + L2 normalizasyon (model içinde). E-posta–e-posta eşleştirmesi simetrik
    bir görev olduğu için iki tarafa da modelin 'sts' istemi uygulanır; skor = kosinüs benzerliği.
    """

    key = "bilge"
    label = "BİLGE · Bilge-embedding-1B"
    prompt_name = os.environ.get("GIP_BILGE_PROMPT", "sts")

    def __init__(self, prompt: str | None = None):
        self._model = None
        if prompt:
            self.prompt_name = prompt

    def load(self):
        if self._model is not None:
            return self._model
        try:
            import torch
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - ortama bağlı
            raise BilgeUnavailable(f"sentence-transformers/torch kurulu değil ({exc.name})") from exc
        dtype = getattr(torch, os.environ.get("GIP_BILGE_DTYPE", "bfloat16"))
        try:
            self._model = SentenceTransformer(BILGE_MODEL_ID, trust_remote_code=True,
                                              model_kwargs={"dtype": dtype})
        except Exception as exc:  # pragma: no cover - ağ / lisans
            msg = str(exc).splitlines()[0][:200]
            raise BilgeUnavailable(
                "Model indirilemedi. Hugging Face'te lisansı kabul edip `hf auth login` ile "
                f"giriş yapmanız gerekebilir. Ayrıntı: {msg}") from exc
        return self._model

    def prepare(self, emails: list[dict]) -> None:
        import numpy as np

        texts = {e["id"]: match_text(e) for e in emails}
        CACHE_DIR.mkdir(exist_ok=True)
        cache_file = CACHE_DIR / f"bilge_{self.prompt_name}.npz"
        cache = dict(np.load(cache_file)) if cache_file.exists() else {}
        hk = {i: hashlib.sha1(t.encode()).hexdigest() for i, t in texts.items()}
        missing = [i for i in texts if hk[i] not in cache]
        if missing:
            model = self.load()
            vecs = model.encode([texts[i] for i in missing], prompt_name=self.prompt_name,
                                normalize_embeddings=True, convert_to_numpy=True)
            for i, v in zip(missing, vecs):
                cache[hk[i]] = v.astype("float32")
            np.savez(cache_file, **cache)
        self.vec = {i: cache[hk[i]] for i in texts}

    def sim(self, a: str, b: str) -> float:
        return float(self.vec[a] @ self.vec[b])


def make_matcher(key: str):
    return {"bm25": BM25Matcher, "bilge": BilgeMatcher}[key]()


# ---------------------------------------------------------------- önceden hesaplanmış BİLGE vektörleri
VECTORS_FILE = Path(__file__).resolve().parent.parent / "results" / "embeddings" / "bilge_vectors.npz"


def text_sha(email: dict, masked: bool = True) -> str:
    text = match_text(email) if masked else f"{email['subject']}. {email['body']}"
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


class PrecomputedBilge:
    """scripts/extract_bilge.py'nin GPU'da ürettiği gerçek BİLGE vektörlerini kullanır.

    Vektörler yalnızca aynı metinler için geçerlidir: her e-postanın maskeli metninin SHA-1 özeti
    dosyadakiyle eşleşmezse hata verir (yanlış ya da eski vektörle skor üretilmez).
    Böylece demo ve değerlendirme GPU'suz makinede de gerçek BİLGE skorlarıyla çalışır.
    """

    key = "bilge"
    label = "BİLGE · Bilge-embedding-1B (önceden hesaplanmış)"

    def __init__(self, prompt: str = "clustering", variant: str = "masked", path: Path | None = None):
        import numpy as np

        path = path or VECTORS_FILE
        if not path.exists():
            raise BilgeUnavailable(f"Önceden hesaplanmış vektör yok: {path.name}")
        data = np.load(path, allow_pickle=False)
        key = f"{variant}__{prompt}"
        if key not in data.files:
            raise BilgeUnavailable(f"Vektör dosyasında '{key}' yok")
        ids = [str(i) for i in data["ids"]]
        shas = [str(h) for h in data[f"{variant}__sha"]]
        self.prompt, self.variant = prompt, variant
        self._vec = dict(zip(ids, data[key].astype("float32")))
        self._sha = dict(zip(ids, shas))

    def covers(self, emails: list[dict]) -> bool:
        return all(self._sha.get(e["id"]) == text_sha(e, self.variant == "masked") for e in emails)

    def prepare(self, emails: list[dict]) -> None:
        bad = [e["id"] for e in emails
               if self._sha.get(e["id"]) != text_sha(e, self.variant == "masked")]
        if bad:
            raise BilgeUnavailable(f"Vektörler bu metinlerle eşleşmiyor: {', '.join(bad[:5])}")
        self.vec = {e["id"]: self._vec[e["id"]] for e in emails}

    def sim(self, a: str, b: str) -> float:
        return float(self.vec[a] @ self.vec[b])
