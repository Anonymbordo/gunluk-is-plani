"""Asistanın konuşacağı bağlam paketi: yalnızca BİLGE'nin seçtiği e-postalar ve kural çıktıları.

Decoder (LLM) e-postaların tamamını görmez; bu paketin dışında bir bilgi söylerse doğrulayıcı onu reddeder.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

from ..engine import Grouping, Job


@dataclass
class EventContext:
    kind: str                     # "yeni_mail" | "sabah_ozeti"
    new_email: dict | None        # {saat, departman, gonderen, konu}
    card_title: str | None
    deadline: str | None          # "14.00" ya da "Cuma 18 Aralık" ya da None
    previous_deadline: str | None
    status: str | None
    waiting: list[dict] = field(default_factory=list)  # [{belge, kimden, bildiren}]
    followup: str | None = None   # kural önerisi, e-postadan gelmez
    evidence: list[str] = field(default_factory=list)
    bilge: dict | None = None     # {yontem, en_yakin_konu, en_yakin_saat, skor, esik, kural}
    summary: dict | None = None   # sabah özeti için sayılar ve iş listesi

    def to_dict(self):
        return asdict(self)

    def allowed_facts(self) -> str:
        """Doğrulayıcının 'kaynakta var' saydığı metin."""
        parts = [str(v) for v in asdict(self).values() if v]
        return " ".join(parts)


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H.%M")


def deadline_text(job: Job, today) -> str | None:
    if not job.deadline:
        return None
    return job.deadline.clock() if job.deadline.day == today and job.deadline.at else job.deadline.label(today)


def new_email_context(email: dict, job: Job | None, grouping: Grouping, by_id: dict, today) -> EventContext:
    ne = {"saat": _hhmm(email["sent_at"]), "departman": email["department"],
          "gonderen": email["from_name"], "konu": email["subject"]}
    if job is None:
        return EventContext("yeni_mail", ne, None, None, None, "Bilgi amaçlı", evidence=[email["body"][:300]])
    link = grouping.links.get(email["id"])
    bilge = None
    if link and link.rule != "new":
        others = [m for m in job.members if m != email["id"]]
        nearest = max(others, key=lambda m: grouping_score(grouping, email["id"], m), default=None)
        bilge = {"yontem": {"bilge": "BİLGE", "bm25": "BM25", "test": "UI testi"}.get(grouping.method, grouping.method),
                 "kural": {"sim": "anlamsal benzerlik", "ref": "aynı sipariş/talep numarası",
                           "override": "elle bağlandı"}[link.rule],
                 "skor": round(link.score, 3) if link.score is not None else None,
                 "esik": round(grouping.threshold, 3),
                 "en_yakin_konu": by_id[nearest]["subject"] if nearest else None,
                 "en_yakin_saat": _hhmm(by_id[nearest]["sent_at"]) if nearest else None}
    ev = []
    if job.change_evidence:
        ev.append(job.change_evidence.sentence)
    for d in job.open_deps:
        ev += [x.sentence for x in d.evidence[:1]]
    if not ev and job.title_evidence:
        ev.append(job.title_evidence.sentence)
    return EventContext(
        "yeni_mail", ne, job.title, deadline_text(job, today),
        job.history[-1].clock() if job.history else None, job.status,
        [{"belge": d.label, "kimden": d.waiting_from, "bildiren": d.raised_by} for d in job.open_deps],
        job.followup[0].strftime("%H.%M") if job.followup else None, ev, bilge)


def grouping_score(grouping: Grouping, a: str, b: str) -> float:
    """Kayıtlı aday skorlarından a ile b arasındaki skoru bulur (yoksa 0)."""
    for x, y in ((a, b), (b, a)):
        link = grouping.links.get(x)
        if link:
            for gid, sc in link.candidates:
                if gid == y:
                    return sc
            if link.job_id == y and link.score is not None:
                return link.score
    return 0.0


def morning_context(jobs: list[Job], n_emails: int, today, method: str = "BİLGE") -> EventContext:
    today_jobs = sorted([j for j in jobs if j.is_action and j.deadline and j.deadline.day == today],
                        key=lambda j: j.deadline.key)
    waiting = [j for j in jobs if j.open_deps]
    info = n_emails - sum(len(j.members) for j in jobs)
    summary = {"eposta": n_emails, "is": len(jobs), "bugun_sayisi": len(today_jobs),
               "yanit_bekleyen_sayisi": len(waiting),
               "bugun": [{"is": j.title, "saat": j.deadline.clock()} for j in today_jobs],
               "yanit_bekleyen": [{"is": j.title, "belge": j.open_deps[0].label, "kimden": j.open_deps[0].waiting_from}
                                  for j in waiting],
               "bilgi_amacli": max(info, 0), "yontem": method}
    return EventContext("sabah_ozeti", None, None, None, None, None, summary=summary)
