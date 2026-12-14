"""Kaynak metinden alan çıkarımı (eşleştirmeden ayrı aşama).

Bilerek küçük ve okunabilir Python kurallarıdır: istek cümlesi, son tarih,
son tarih değişikliği, bağımlılık (beklenen belge) ve bağımlılığın kapanması.
Her bulgu, dayandığı cümleyle birlikte döner.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .text import find_companies, split_sentences, tr_capitalize, tr_lower

MONTHS = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
          "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
WEEKDAYS = {"pazartesi": 0, "salı": 1, "çarşamba": 2, "perşembe": 3, "cumartesi": 5, "cuma": 4, "pazar": 6}
WEEKDAY_NAMES = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTH_NAMES = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
               "Eylül", "Ekim", "Kasım", "Aralık"]

TIME_RE = re.compile(r"\b([01]?\d|2[0-3])[.:]([0-5]\d)(?:'[a-zçğıöşü]+)?")
DATE_RE = re.compile(r"\b(\d{1,2})(?:\s*[–-]\s*\d{1,2})?\s+(" + "|".join(MONTHS) + r")(?:'[a-zçğıöşü]+)?(?:\s+tarihli|\s+için)?")
DAYWORD_RE = re.compile(r"\b(bugün|yarın(?!ki)|pazartesi|salı|çarşamba|perşembe|cumartesi|cuma|pazar)(?:\s+gününe|[a-zçğıöşü]*)?\b")

DEADLINE_CUE = re.compile(r"\b(kadar|son saat|son tarih|son onay|en geç)")
CHANGE_CUE = re.compile(r"(çektik|çekildi|ertele|güncelle|değişti|öne al|artık|yerine)")
ACTION_CUE = re.compile(
    r"(m[iıuü]s[iıuü]n(?:[iıuü]z)?\b|\bm[iı]\?|rica eder|gerekiyor|gerekecek|onay[ıi]n[ıi]z[ıi] bekl|"
    r"onay[ıi]n[ıi]zda bekl|vermeniz yeterli)")
DEP_CUE = re.compile(r"(henüz (?:gelmedi|ulaşmadı|gönderilmedi)|paylaşacağız|göndereceğiz|ileteceğiz|kalacakmış)")
BLOCKER_CUE = re.compile(r"\bolmadan\b")
RESOLVED_CUE = re.compile(r"(?<!henüz )\b(ulaştı|geldi|iletildi|teslim alındı)\b")

# Bağımlılık etiketleri için baş isimler (sözlük biçimi -> çekimli önekler)
HEADS = {"teklif": "teklif", "rapor": "rapor", "dosya": "dosya", "varsayım": "varsayım",
         "kopya": "kopya", "form": "form", "fatura": "fatura", "liste": "liste", "belge": "belge"}

VERBS = [  # (önek, emir kipi)
    ("onaylaya", "onayla"), ("onaylar", "onayla"), ("onayla", "onayla"), ("gönder", "gönder"),
    ("ilet", "ilet"), ("paylaş", "paylaş"), ("imzala", "imzala"), ("tamamla", "tamamla"),
    ("bildir", "bildir"), ("verme", "ver"), ("güncellemeniz", "güncelle"),
]


@dataclass
class Deadline:
    day: date
    at: time | None
    email_id: str
    sentence: str

    @property
    def key(self):
        return (self.day, self.at or time(23, 59))

    def label(self, today: date) -> str:
        t = self.at.strftime("%H.%M") if self.at else None
        if self.day == today:
            d = "Bugün"
        elif self.day == today + timedelta(days=1):
            d = "Yarın"
        else:
            d = f"{WEEKDAY_NAMES[self.day.weekday()]} {self.day.day} {MONTH_NAMES[self.day.month]}"
        return f"{d} {t}" if t else f"{d} (saat belirtilmemiş)"

    def clock(self) -> str:
        return self.at.strftime("%H.%M") if self.at else "—"


@dataclass
class Finding:
    kind: str  # action | deadline | change | dependency | blocker | resolved
    email_id: str
    sentence: str
    data: dict = field(default_factory=dict)


@dataclass
class EmailFacts:
    email_id: str
    sent_at: datetime
    is_action: bool
    title: str | None
    findings: list[Finding]

    def of(self, kind):
        return [f for f in self.findings if f.kind == kind]


def _resolve_day(text_l: str, sent: date, anchor: int | None = None) -> date | None:
    """Son tarih ifadesine (saat ya da 'kadar') en yakın, ondan önce gelen gün ifadesini seçer.
    Böylece '22–26 Aralık izin talebini yarın 17.00'ye kadar' cümlesinde 'yarın' seçilir."""
    cands = [(m.start(), "date", m) for m in DATE_RE.finditer(text_l)]
    cands += [(m.start(), "day", m) for m in DAYWORD_RE.finditer(text_l)]
    if not cands:
        return None
    cands.sort(key=lambda c: c[0])
    before = [c for c in cands if anchor is None or c[0] < anchor]
    _, kind, m = (before or cands)[-1]
    if kind == "date":
        return date(sent.year, MONTHS[m.group(2)], int(m.group(1)))
    w = m.group(1)
    if w == "bugün":
        return sent
    if w == "yarın":
        return sent + timedelta(days=1)
    delta = (WEEKDAYS[w] - sent.weekday()) % 7
    return sent + timedelta(days=delta)


def parse_deadline(sentence: str, sent: datetime, email_id: str) -> Deadline | None:
    s = tr_lower(sentence)
    if not DEADLINE_CUE.search(s):
        return None
    tm = TIME_RE.search(s)
    cue = DEADLINE_CUE.search(s)
    day = _resolve_day(s, sent.date(), anchor=tm.start() if tm else cue.start())
    if not tm and not day:
        return None
    at = time(int(tm.group(1)), int(tm.group(2))) if tm else None
    return Deadline(day=day or sent.date(), at=at, email_id=email_id, sentence=sentence)


def head_of(word: str) -> str | None:
    w = tr_lower(word)
    for k, v in HEADS.items():
        if w.startswith(k):
            return v
    return None


def _strip_case(word: str) -> str:
    """'varsayımlarını' -> 'varsayımları', 'raporu' -> 'raporu' (yalnızca belirtme eki)."""
    for suf in ("nı", "ni", "nu", "nü"):
        if word.endswith(suf) and len(word) > 5:
            return word[: -len(suf)]
    return word


def dependency_label(sentence: str) -> tuple[str, str | None]:
    """Beklenen belgenin kısa etiketi: 'Revize teklif', '8D raporu', 'Kur varsayımları'."""
    s = sentence
    s = re.sub(r"Tedarikçi [A-Z]'?[a-zçğıöşü]*\s*", "", s)
    m = DEP_CUE.search(tr_lower(s))
    before = s[: m.start()] if m else s
    before = re.split(r"\s(?:bugün|yarın)\b", before)[0]
    if "gelecek " in before:
        before = before.split("gelecek ", 1)[1]
    words = [w.strip(",.;") for w in before.split()]
    # fiil (istedik/aldık...) ve ayrılma hâli (Tedarikçiden) kelimelerini at
    words = [w for w in words if w and not re.search(r"(d[ıiuü]k|t[ıiuü]k)$", w)
             and not re.search(r"(den|dan|ten|tan)$", tr_lower(w))]
    words = words[-3:]
    if not words:
        return "Belge", None
    head = head_of(words[-1])
    if len(words) >= 3 and head:
        label = f"{words[0]} {head}"
    else:
        label = " ".join([*words[:-1], _strip_case(words[-1])])
    return tr_capitalize(label), head


_REMOVE_FOR_TITLE = [
    r"\([^)]*\)", DATE_RE.pattern, r"\b(?:bugün|yarın)\b",
    r"\b(?:pazartesi|salı|çarşamba|perşembe|cumartesi|cuma|pazar)(?:\s+gününe|[a-zçğıöşü]*)?\b",
    TIME_RE.pattern, r"\bkadar\b", r"\ben geç\b", r"\blütfen\b",
]


def action_title(sentence: str) -> str | None:
    clauses = re.split(r"[;,]\s*", sentence)
    for cl in clauses:
        low = tr_lower(cl)
        words = cl.split()
        lows = low.split()
        verb_idx, imp = None, None
        for i, w in enumerate(lows):
            for pre, im in VERBS:
                if w.startswith(pre):
                    verb_idx, imp = i, im
                    break
            if verb_idx is not None:
                break
        if verb_idx is None:
            m = re.search(r"\bonay[ıi]n[ıi]z[ıi]\b|\bonay[ıi]n[ıi]zda\b", low)
            if not m:
                continue
            obj = cl[: m.start()]
            imp = "onay ver"
        else:
            obj = " ".join(words[:verb_idx])
        for pat in _REMOVE_FOR_TITLE:
            obj = re.sub(pat, " ", obj, flags=re.IGNORECASE)
        obj = re.sub(r"(Tedarikçi [A-Z])'n?[ıiuü]n\b", r"\1", obj)
        obj_words = [w for w in obj.split() if w.strip(",.")]
        if not obj_words:
            continue
        obj_words = obj_words[-5:]
        return tr_capitalize(" ".join(obj_words) + " " + imp)
    return None


def extract(email: dict) -> EmailFacts:
    sent = datetime.fromisoformat(email["sent_at"])
    eid = email["id"]
    findings: list[Finding] = []
    title = None
    is_action = False
    for sentence in split_sentences(email["body"]):
        low = tr_lower(sentence)
        clauses = [c for c in re.split(r";\s*", sentence) if c.strip()]
        dep_clause = next((c for c in clauses if DEP_CUE.search(tr_lower(c))), None)
        act_clause = next((c for c in clauses if ACTION_CUE.search(tr_lower(c))
                           and not DEP_CUE.search(tr_lower(c))), None)

        if act_clause:
            is_action = True
            t = action_title(act_clause)
            findings.append(Finding("action", eid, sentence, {"title": t}))
            if title is None and t:
                title = t
        if dep_clause:
            label, head = dependency_label(dep_clause)
            comps = find_companies(dep_clause)
            findings.append(Finding("dependency", eid, sentence,
                                    {"label": label, "head": head, "from": next(iter(comps), None)}))
        elif BLOCKER_CUE.search(low):
            findings.append(Finding("blocker", eid, sentence))
        if RESOLVED_CUE.search(low) and not dep_clause:
            words = re.findall(r"[\wçğıöşüÇĞİÖŞÜ]+", sentence)
            heads = {h for w in words if (h := head_of(w))}
            if heads:
                findings.append(Finding("resolved", eid, sentence, {"heads": sorted(heads)}))

        # Son tarih: yalnızca istek cümlesinde ya da açık değişiklik cümlesinde
        for cl in clauses:
            cl_low = tr_lower(cl)
            is_change = bool(CHANGE_CUE.search(cl_low)) and bool(DEADLINE_CUE.search(cl_low))
            if not (is_change or cl is act_clause):
                continue
            dl = parse_deadline(cl, sent, eid)
            if dl:
                dl.sentence = sentence
                findings.append(Finding("change" if is_change else "deadline", eid, sentence, {"deadline": dl}))
    return EmailFacts(eid, sent, is_action, title, findings)
