"""Gruplama (eşleştirme + metadata kuralları) ve iş kartlarının kurulması."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .extract import Deadline, EmailFacts, Finding, extract
from .text import find_companies, find_refs

ROOT = Path(__file__).resolve().parent.parent
THRESHOLDS_FILE = ROOT / "results" / "thresholds.json"
DEFAULT_THRESHOLDS = {"bm25": 0.30, "bilge": 0.60}  # yalnızca ayar dosyası yoksa; arayüzde 'ayarlanmamış' yazar


def load_emails(path: Path | None = None) -> tuple[dict, list[dict]]:
    with open(path or ROOT / "data" / "emails.json", encoding="utf-8") as f:
        d = json.load(f)
    return d["demo"], d["emails"]


def load_threshold(method: str) -> tuple[float, bool]:
    if THRESHOLDS_FILE.exists():
        t = json.loads(THRESHOLDS_FILE.read_text(encoding="utf-8"))
        if method in t:
            return float(t[method]["threshold"]), True
    return DEFAULT_THRESHOLDS[method], False


def load_settings(method: str) -> dict:
    """evaluate.py'nin dev setinde seçtiği ayarlar (eşik, istem, bağlantı türü)."""
    if THRESHOLDS_FILE.exists():
        t = json.loads(THRESHOLDS_FILE.read_text(encoding="utf-8"))
        if method in t:
            d = t[method]
            return {"threshold": float(d["threshold"]), "prompt": d.get("prompt"),
                    "linkage": d.get("linkage", "single"), "tuned": True}
    return {"threshold": DEFAULT_THRESHOLDS[method], "prompt": "sts" if method == "bilge" else None,
            "linkage": "single", "tuned": False}


def review_floor(hi: float) -> float:
    return round(hi * 0.75, 4)


# ---------------------------------------------------------------- gruplama
@dataclass
class Link:
    email_id: str
    job_id: str
    rule: str  # new | sim | ref | override
    score: float | None
    best_other: tuple[str, float] | None = None
    blocked: list[tuple[str, str]] = field(default_factory=list)  # (job_id, neden)
    candidates: list[tuple[str, float]] = field(default_factory=list)  # eşleşme adayları, skor sırasıyla


@dataclass
class Review:
    email_id: str
    job_id: str
    score: float
    joined: bool


@dataclass
class Grouping:
    groups: dict[str, list[str]]
    links: dict[str, Link]
    reviews: list[Review]
    method: str
    threshold: float


def email_meta(e: dict) -> tuple[set[str], set[str]]:
    text = f"{e['subject']} {e['body']}"
    return find_refs(text), find_companies(text, e.get("from_email", ""))


LINKAGES = ("single", "average", "complete")


def _aggregate(scores: list[float], linkage: str) -> float:
    """Yeni e-postanın bir karta benzerliği: tek bağlantı (en yakın üye), ortalama ya da tam bağlantı."""
    if linkage == "single":
        return max(scores)
    if linkage == "average":
        return sum(scores) / len(scores)
    if linkage == "complete":
        return min(scores)
    raise ValueError(f"Bilinmeyen bağlantı türü: {linkage}")


def group_emails(emails: list[dict], matcher, threshold: float,
                 overrides: dict[tuple[str, str], str] | None = None,
                 linkage: str = "single", request_rule: bool = True) -> Grouping:
    overrides = overrides or {}
    ordered = sorted(emails, key=lambda e: e["sent_at"])
    matcher.prepare(ordered)
    lo = review_floor(threshold)
    groups: dict[str, list[str]] = {}
    gmeta: dict[str, tuple[set, set]] = {}
    links: dict[str, Link] = {}
    reviews: list[Review] = []
    own_deadline = {e["id"]: has_own_deadline(e) for e in ordered} if request_rule else {}
    gdead: dict[str, bool] = {}
    for e in ordered:
        refs, comps = email_meta(e)
        cands, blocked = [], []
        for gid, members in groups.items():
            grefs, gcomps = gmeta[gid]
            score = _aggregate([matcher.sim(e["id"], m) for m in members], linkage)
            ov = overrides.get((e["id"], gid))
            if ov == "split":
                blocked.append((gid, "elle ayrıldı"))
                continue
            if ov == "merge":
                cands.append((gid, score, "override"))
                continue
            if refs and grefs:
                if refs & grefs:
                    cands.append((gid, score, "ref"))
                else:
                    blocked.append((gid, "farklı sipariş/talep no"))
                continue
            if comps and gcomps and not (comps & gcomps):
                blocked.append((gid, "farklı firma"))
                continue
            if request_rule and own_deadline[e["id"]] and gdead.get(gid):
                # Kartta zaten son tarihli bir istek var; yeni e-posta değişiklik bildirmeden
                # kendi son tarihli isteğini getiriyor: iki ayrı iş kabul edilir.
                blocked.append((gid, "ayrı son tarihli istek"))
                continue
            cands.append((gid, score, "sim"))
        forced = [c for c in cands if c[2] in ("ref", "override")]
        best = max(cands, key=lambda c: c[1]) if cands else None
        if forced:
            gid, score, rule = max(forced, key=lambda c: c[1])
        elif best and best[1] >= threshold:
            gid, score, rule = best
        else:
            gid, score, rule = e["id"], None, "new"
        if rule == "new":
            groups[gid] = [e["id"]]
            gmeta[gid] = (set(refs), set(comps))
            gdead[gid] = bool(own_deadline.get(e["id"]))
            if best and best[1] >= lo:
                reviews.append(Review(e["id"], best[0], best[1], joined=False))
        else:
            groups[gid].append(e["id"])
            gdead[gid] = gdead.get(gid, False) or bool(own_deadline.get(e["id"]))
            gmeta[gid][0].update(refs)
            gmeta[gid][1].update(comps)
            if rule == "sim" and score < threshold + (threshold - lo):
                reviews.append(Review(e["id"], gid, score, joined=True))
        others = [c for c in cands if c[0] != gid]
        bo = max(others, key=lambda c: c[1]) if others else None
        ranked = sorted(((c[0], c[1]) for c in cands if c[0] != gid), key=lambda c: -c[1])
        links[e["id"]] = Link(e["id"], gid, rule, score, (bo[0], bo[1]) if bo else None, blocked, ranked)
    return Grouping(groups, links, reviews, matcher.key, threshold)


def has_own_deadline(e: dict) -> bool:
    """E-posta, değişiklik bildirmeyen ve son tarih taşıyan bir istek içeriyor mu?"""
    return bool(extract(e).of("deadline"))


def predicted_pairs(g: Grouping) -> set[tuple[str, str]]:
    out = set()
    for members in g.groups.values():
        for i, a in enumerate(sorted(members)):
            for b in sorted(members)[i + 1:]:
                out.add((a, b))
    return out


# ---------------------------------------------------------------- iş kartları
@dataclass
class Dependency:
    label: str
    head: str | None
    waiting_from: str
    raised_by: str
    evidence: list[Finding]
    blockers: list[Finding] = field(default_factory=list)
    resolved: Finding | None = None


@dataclass
class Job:
    id: str
    members: list[str]
    title: str
    title_evidence: Finding | None
    requester: dict | None
    is_action: bool
    companies: set[str]
    refs: set[str]
    deadline: Deadline | None = None
    history: list[Deadline] = field(default_factory=list)
    change_evidence: Finding | None = None
    conflicts: list[Deadline] = field(default_factory=list)
    deps: list[Dependency] = field(default_factory=list)
    status: str = ""
    status_kind: str = ""
    followup: tuple[time, str] | None = None
    orphan_change: bool = False  # değişiklik bildiren ama bağlı olduğu iş bulunamayan e-posta

    @property
    def open_deps(self):
        return [d for d in self.deps if d.resolved is None]


def _units_suffix(n: int) -> str:
    return {0: "da", 1: "de", 2: "de", 3: "te", 4: "te", 5: "te", 6: "da", 7: "de", 8: "de", 9: "da"}[n]


def time_suffix(t: time) -> str:
    """'13.00'te', '16.00'da' gibi bulunma eki."""
    n = t.minute if t.minute else t.hour
    if n % 10:
        return _units_suffix(n % 10)
    return {0: "da", 10: "da", 20: "de", 30: "da", 40: "ta", 50: "de"}[n]


def build_jobs(emails: list[dict], grouping: Grouping, now: datetime) -> list[Job]:
    by_id = {e["id"]: e for e in emails}
    facts: dict[str, EmailFacts] = {e["id"]: extract(e) for e in emails}
    jobs = []
    for gid, members in grouping.groups.items():
        members = sorted(members, key=lambda i: by_id[i]["sent_at"])
        comps, refs = set(), set()
        for m in members:
            r, c = email_meta(by_id[m])
            comps |= c
            refs |= r
        job = Job(gid, members, "", None, None, False, comps, refs)
        for m in members:
            f, em = facts[m], by_id[m]
            for a in f.of("action"):
                job.is_action = True
                if job.title_evidence is None and a.data.get("title"):
                    job.title, job.title_evidence, job.requester = a.data["title"], a, em
            for d in f.of("deadline"):
                dl = d.data["deadline"]
                if job.deadline is None:
                    job.deadline = dl
                elif dl.key != job.deadline.key:
                    job.conflicts.append(dl)  # kaynak değişikliği desteklemiyor: uygulanmaz
            for c in f.of("change"):
                dl = c.data["deadline"]
                if job.deadline is None and m == members[0]:
                    job.orphan_change = True
                if job.deadline is not None and dl.key != job.deadline.key:
                    job.history.append(job.deadline)
                    job.change_evidence = c
                job.deadline = dl
            last_dep = None
            for d in f.of("dependency"):
                existing = next((x for x in job.open_deps if d.data["head"] and x.head == d.data["head"]), None)
                if existing:
                    existing.evidence.append(d)
                    last_dep = existing
                else:
                    frm = d.data["from"] or (next(iter(comps)) if len(comps) == 1 else em["department"])
                    last_dep = Dependency(d.data["label"], d.data["head"], frm, em["department"], [d])
                    job.deps.append(last_dep)
            for b in f.of("blocker"):
                target = last_dep or (job.open_deps[-1] if job.open_deps else None)
                if target:
                    target.blockers.append(b)
            for r in f.of("resolved"):
                for dep in job.open_deps:
                    if dep.head in r.data["heads"]:
                        dep.resolved = r
        if not job.is_action and not job.deps:
            continue  # yalnızca bilgi amaçlı e-posta(lar): iş kartı yok
        if not job.title:
            job.title = by_id[members[0]]["subject"]
        _status(job, now)
        jobs.append(job)
    return jobs


def deadline_dt(d: Deadline) -> datetime:
    return datetime.combine(d.day, d.at or time(23, 59))


def _status(job: Job, now: datetime) -> None:
    if job.orphan_change and not job.history:
        job.status, job.status_kind = "Hangi işe ait? İnceleyin", "late"
        return
    if job.open_deps:
        dep = job.open_deps[0]
        job.status, job.status_kind = f"{dep.label} bekleniyor", "waiting"
        if job.deadline and job.deadline.at and job.deadline.day == now.date():
            t = (datetime.combine(job.deadline.day, job.deadline.at) - timedelta(hours=1)).time()
            if t > now.time():
                job.followup = (t, f"{t.strftime('%H.%M')}'{time_suffix(t)} takip et")
    elif job.is_action:
        if job.deadline and deadline_dt(job.deadline) < now.replace(tzinfo=None):
            job.status, job.status_kind = "Süresi geçti", "late"
        elif job.title.endswith(("onayla", "onay ver")):
            job.status, job.status_kind = "Onayınız bekleniyor", "todo"
        else:
            job.status, job.status_kind = "Sizden aksiyon bekleniyor", "todo"
    else:
        job.status, job.status_kind = "Tamamlandı", "done"


def run_pipeline(emails: list[dict], matcher, threshold: float, now: datetime,
                 overrides=None, linkage: str = "single", request_rule: bool = True) -> tuple[Grouping, list[Job]]:
    g = group_emails(emails, matcher, threshold, overrides, linkage, request_rule)
    return g, build_jobs(emails, g, now)
