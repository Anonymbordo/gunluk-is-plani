"""Kural tabanlı konuşma metni: LLM yoksa ya da LLM uydurursa kullanılan güvenli yedek.

Aynı zamanda E10'da 'şablon' karşılaştırma yöntemi.
"""
from __future__ import annotations

from datetime import time

from ..engine import time_suffix
from .context import EventContext


def loc(hhmm: str) -> str:
    """'08.12' -> "08.12'de", '13.00' -> "13.00'te" (bulunma eki)."""
    h, m = map(int, hhmm.split("."))
    return f"{hhmm}'{time_suffix(time(h, m))}"


def _list(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " ve " + items[-1]


def speak_template(ctx: EventContext) -> str:
    if ctx.kind == "sabah_ozeti":
        s = ctx.summary
        parts = [f"Günaydın. {s.get('yontem', 'BİLGE')} bu sabahki {s['eposta']} e-postadan {s['is']} iş kartı çıkardı."]
        if s["bugun"]:
            parts.append(f"Bugün {len(s['bugun'])} işin son saati var: "
                         + _list([f"{x['is']} saat {x['saat']}" for x in s["bugun"][:3]]) + ".")
        if s["yanit_bekleyen"]:
            parts.append(f"{len(s['yanit_bekleyen'])} iş başkasından yanıt bekliyor.")
        if s["bilgi_amacli"]:
            parts.append(f"{s['bilgi_amacli']} e-posta yalnızca bilgi amaçlı.")
        return " ".join(parts)

    ne = ctx.new_email
    # Gerçek Gmail'de birim bilgisi yok: departman alanı gönderenin adıdır.
    opening = (f"Yeni bir e-posta geldi, gönderen {ne['gonderen']}." if ne["departman"] == ne["gonderen"]
               else f"{ne['departman']} biriminden yeni bir e-posta geldi.")
    if not ctx.card_title:
        return f"{opening[:-1]}: {ne['konu']}. Bilgi amaçlı görünüyor."
    parts = [opening]
    if ctx.bilge and ctx.bilge.get("en_yakin_konu"):
        why = ("aynı numarayı taşıyor" if ctx.bilge["kural"] == "aynı sipariş/talep numarası"
               else f"en yakın e-posta {loc(ctx.bilge['en_yakin_saat'])}ki “{ctx.bilge['en_yakin_konu']}”")
        parts.append(f"{ctx.bilge['yontem']} bunu “{ctx.card_title}” kartına bağladı; {why}.")
    if ctx.previous_deadline and ctx.deadline:
        parts.append(f"Son saat {ctx.previous_deadline} yerine artık {ctx.deadline}.")
    elif ctx.deadline:
        parts.append(f"Son saat {ctx.deadline}.")
    for w in ctx.waiting[:1]:
        parts.append(f"{w['bildiren']} hâlâ {w['kimden']} tarafından gelecek {w['belge'].lower()} belgesini bekliyor.")
    if ctx.followup:
        parts.append(f"Saat {loc(ctx.followup)} takip etmeni öneririm.")
    return " ".join(parts)
