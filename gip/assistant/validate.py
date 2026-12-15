"""Doğruluk kontrolü: konuşma metnindeki her saat, tarih, sayı ve özel ad bağlam paketinde geçmeli.

Geçmezse metin seslendirilmez; kural tabanlı şablon kullanılır. Basit ve okunabilir kurallardır;
anlamsal yanlışlıkları değil, uydurulmuş somut bilgileri (en tehlikeli hata türünü) yakalar.
"""
from __future__ import annotations

import re

from ..text import tr_lower
from .context import EventContext

TIME_RE = re.compile(r"\b([01]?\d|2[0-3])[.:]([0-5]\d)\b")
NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")
REF_RE = re.compile(r"\b[A-ZÇĞİÖŞÜ]{2,4}-\d{4}-\d{3,5}\b")
MONTHS = "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık".split()
DAYS = "pazartesi salı çarşamba perşembe cuma cumartesi pazar".split()
# Cümle başı olmayan büyük harfli kelimeler özel ad sayılır; bunlar sık geçen genel kelimeler
COMMON = set("""BİLGE Bu Bunu Buna Bunun Şu Şunu O Onu Saat Son Sen Sana Senin Günaydın Merhaba Yeni Bugün Yarın Bilgi
E-posta Mail İş Ayrıca Ama Ancak Fakat Şimdi Lütfen Bir Bence Önerim Öneririm Hâlâ Henüz Kart Kartı Toplam Diğer
Geri Kalan Kalanı Yani Evet Tamam Dikkat Unutma Hemen Önce Sonra İlk İkinci Üçüncü Teklif Onay""".split())


def _times(s: str) -> set[str]:
    return {f"{int(h):02d}.{m}" for h, m in TIME_RE.findall(s)}


def _proper_nouns(s: str) -> set[str]:
    """Büyük harfle başlayan tüm kelimeler (cümle başı dahil: isim cümle başında da uydurulabilir)."""
    return set(re.findall(r"[A-ZÇĞİÖŞÜ][\wçğıöşüÇĞİÖŞÜ]+", s))


def check(text: str, ctx: EventContext) -> list[str]:
    """Uydurulmuş olabilecek bilgilerin listesi; boş liste = geçti."""
    facts = ctx.allowed_facts()
    facts_l = tr_lower(facts)
    problems = []
    if not text or len(text) < 15:
        return ["boş ya da çok kısa metin"]
    if len(re.split(r"(?<=[.!?])\s+", text.strip())) > 5:
        problems.append("5 cümleden uzun")
    for t in _times(text) - _times(facts):
        problems.append(f"pakette olmayan saat: {t}")
    for r in set(REF_RE.findall(text)) - set(REF_RE.findall(facts)):
        problems.append(f"pakette olmayan numara: {r}")
    text_no_times = TIME_RE.sub(" ", REF_RE.sub(" ", text))
    facts_nums = set(NUM_RE.findall(TIME_RE.sub(" ", facts)))
    for n in set(NUM_RE.findall(text_no_times)) - facts_nums:
        problems.append(f"pakette olmayan sayı: {n}")
    low = tr_lower(text)
    for w in MONTHS + DAYS:
        if re.search(rf"\b{w}", low) and w not in facts_l:
            problems.append(f"pakette olmayan tarih ifadesi: {w}")
    for w in _proper_nouns(text):
        stem = tr_lower(w)[:5]
        if w not in COMMON and stem not in facts_l:
            problems.append(f"pakette olmayan ad: {w}")
    if re.search(r"[^\x00-\u024F\u2010-\u206F\u20AC]", text):
        problems.append("Türkçe dışı karakter (başka alfabe)")
    if "öneri" in low and not ctx.followup:
        problems.append("pakette olmayan öneri")
    # Saatin rolü: öneri/takip cümlesindeki saat takip saati, "son saat" cümlesindeki saat son saat olmalı
    for sent in re.split(r"(?<=[.!?;])\s+", text):
        sl = tr_lower(sent)
        ts = _times(sent)
        if ts and ("öner" in sl or "takip" in sl) and ctx.followup and ctx.followup not in ts:
            problems.append(f"öneri cümlesinde yanlış saat: {', '.join(sorted(ts))} (takip {ctx.followup})")
        dl_times = _times(ctx.deadline or "")
        if ts and "son saat" in sl and dl_times and not (dl_times & ts):
            problems.append(f"son saat cümlesinde yanlış saat: {', '.join(sorted(ts))} (son saat {ctx.deadline})")
    if re.search(r"(?m)^\s*[-*•#]|\*\*", text):
        problems.append("biçimlendirme (madde/başlık) içeriyor")
    return problems
