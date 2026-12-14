"""Türkçe metin yardımcıları: küçük harfe çevirme, cümle bölme, firma ve referans numarası bulma."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Sipariş / talep / teklif numarası: SAS-2026-0418, TLP-2026-0931, TKL-2026-0112
REF_RE = re.compile(r"\b[A-ZÇĞİÖŞÜ]{2,4}-\d{4}-\d{3,5}\b")

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“(])")


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_capitalize(s: str) -> str:
    if not s:
        return s
    first = s[0]
    first = {"i": "İ", "ı": "I"}.get(first, first.upper())
    return first + s[1:]


def split_sentences(text: str) -> list[str]:
    return [p.strip() for p in _SENT_SPLIT.split(text.strip()) if p.strip()]


@lru_cache(maxsize=1)
def load_companies() -> list[dict]:
    with open(DATA_DIR / "firmalar.json", encoding="utf-8") as f:
        return json.load(f)["firmalar"]


def find_companies(text: str, sender_email: str = "") -> set[str]:
    found = set()
    for c in load_companies():
        for pat in c["kaliplar"]:
            if re.search(r"(?<!\w)" + re.escape(pat) + r"(?![\wçğıöşü])", text):
                found.add(c["ad"])
        dom = c.get("alan_adi")
        if dom and sender_email.lower().endswith("@" + dom):
            found.add(c["ad"])
    return found


def find_refs(text: str) -> set[str]:
    return set(REF_RE.findall(text))


def mask_for_matching(text: str) -> str:
    """Eşleştirme metninden firma adlarını ve referans numaralarını çıkarır.

    Böylece iki yöntem de (BM25 ve BİLGE) yalnızca işin anlatımına bakar;
    firma ve numara bilgisi ayrı metadata kurallarıyla, iki yönteme aynı şekilde uygulanır.
    """
    out = text
    for c in load_companies():
        for pat in c["kaliplar"]:
            out = re.sub(re.escape(pat) + r"(?:'[a-zçğıöşü]+)?", "firma", out)
    out = REF_RE.sub("", out)
    out = re.sub(r"\(\s*\)", "", out)
    return re.sub(r"\s+", " ", out).strip()


_STOP = set(
    """ve ile için bu şu bir da de mi mı mu mü ki ama veya çok daha en gibi kadar olarak
    olan ise her hem sonra önce merhaba günaydın elif hanım ekte firma biz siz o ne""".split()
)


def tokenize_for_bm25(text: str, prefix: int = 5) -> list[str]:
    """BM25 için basit Türkçe belirteçleme: küçük harf, kesme işaretinden sonrasını at,
    durak kelimeleri çıkar, ilk `prefix` harfe kırp (Türkçe IR'de yaygın F5 kökleme)."""
    t = tr_lower(text)
    t = re.sub(r"'[a-zçğıöşü]+", "", t)
    words = re.findall(r"[a-zçğıöşü0-9]+", t)
    return [w[:prefix] for w in words if w not in _STOP and len(w) > 1]
