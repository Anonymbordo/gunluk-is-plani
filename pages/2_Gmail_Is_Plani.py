"""Kendi Gmail e-postalarınla Günlük İş Planı (son Gmail MCP aktarımı, .private/gmail.json).

Ana demo ekranı app.py; bu sayfa gerçek posta kutusu içindir. Ayarlar results/thresholds.json'dan (dev seçimi) gelir.
"""
from __future__ import annotations

import html
import os
import json
import hashlib
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gip.engine import Job, run_pipeline
from gip.extract import MONTH_NAMES, WEEKDAY_NAMES
from gip.mailbox import MAILBOX_PATH
from gip.mailbox_bilge import MailboxMatcher
from gip.bilge_runtime import load_model
from gip.engine import load_settings  # noqa: E402

st.set_page_config(page_title="Gmail İş Planı", page_icon="📬", layout="wide",
                   initial_sidebar_state="collapsed")

CSS = """
<style>
:root { --bg:#F6F4EF; --ink:#14213D; --muted:#5B6478; --line:#E2DDD2; --card:#FFFFFF;
        --amber:#9A5B00; --amber-bg:#FDF1DC; --red:#A61B1B; --red-bg:#FBE9E7;
        --green:#1F6B45; --green-bg:#E5F3EA; --blue:#1F4E8C; --blue-bg:#E6EEF8; }
.stApp { background: var(--bg); color: var(--ink); }
[data-testid="stHeader"], [data-testid="stToolbar"], #MainMenu, footer,
[data-testid="stDecoration"], [data-testid="stStatusWidget"] { display:none !important; }
.block-container { padding: 0.9rem 1.6rem 0.6rem 1.6rem !important; max-width: none !important; }
html, body, .stApp, .stMarkdown, button { font-family: "Inter","Segoe UI",system-ui,-apple-system,sans-serif; }
div[data-testid="stVerticalBlock"] { gap: 0.55rem; }

.topbar h1 { font-size: 1.75rem; font-weight: 750; margin: 0; padding: 0; color: var(--ink); letter-spacing:-0.01em; line-height:1.15; }
.topbar .meta { color: var(--muted); font-size: 0.95rem; margin-top: 2px; }
.method { display:inline-block; border-radius: 8px; padding: 6px 11px; font-size: 0.86rem; font-weight: 600; line-height:1.3; }
.method small { display:block; font-weight: 500; opacity: 0.85; font-size: 0.78rem; }
.method.bilge { background: var(--green-bg); color: var(--green); border:1px solid #B9DEC8; }
.method.bm25 { background: var(--blue-bg); color: var(--blue); border:1px solid #C5D6EE; }
.method.test { background: var(--red-bg); color: var(--red); border:1px solid #F0C4BE; }

.st-key-btn_new button, .st-key-btn_reset button { height: 46px; font-size: 1rem; font-weight: 650; border-radius: 9px; white-space: nowrap; }
.st-key-btn_new button { background: var(--ink); color: #fff; border: 1px solid var(--ink); }
.st-key-btn_new button:hover { background: #22345C; color:#fff; border-color:#22345C; }
.st-key-btn_new button:disabled { background: #C9CCD3; border-color:#C9CCD3; color:#fff; }

.section-h { font-size: 0.8rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); margin: 2px 0 6px 2px; }
.st-key-inbox { background: var(--card); border:1px solid var(--line); border-radius: 12px; padding: 4px 0; height: calc(100vh - 168px); overflow-y: auto; display:block; }
.mail { padding: 9px 14px; border-bottom: 1px solid #EEEAE2; border-left: 4px solid transparent; }
.mail:last-child { border-bottom: none; }
.mail .m-top { display:flex; justify-content: space-between; gap: 8px; font-size: 0.86rem; color: var(--muted); }
.mail .from { font-weight: 600; color: #2D3A58; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mail .time { font-variant-numeric: tabular-nums; font-weight: 600; color: var(--ink); }
.mail .subj { font-size: 0.97rem; font-weight: 600; color: var(--ink); margin-top: 1px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mail.info .subj { font-weight: 500; color: #3E4860; }
.mail .tag { font-size: 0.7rem; font-weight: 700; border-radius: 5px; padding: 1px 6px; margin-left: 6px; vertical-align: 1px; }
.tag.new { background: var(--amber); color: #fff; }
.tag.info { background: #EFECE5; color: var(--muted); }
.mail.isnew { border-left-color: var(--amber); background: #FFF9EE; }
.mail.flash { animation: flash 3.2s ease-out; }
@keyframes flash { 0% { background: #FFD98A; } 100% { background: #FFF9EE; } }
.mail.src { border-left-color: var(--blue); background: #F3F7FD; }
.mail .body { font-size: 0.9rem; color: #2D3A58; margin-top: 6px; line-height: 1.45; white-space: normal; }
.mail mark { background: #FFE9B0; color: var(--ink); padding: 1px 2px; border-radius: 3px; }
.mail mark.key { background: #FFD36B; outline: 2px solid var(--amber); font-weight: 600; }
.srclabel { display:block; font-size: 0.74rem; font-weight: 700; color: var(--amber); margin-top: 6px; text-transform: uppercase; letter-spacing: .04em; }
.pinhead { padding: 8px 14px 4px; font-size: 0.78rem; font-weight: 700; color: var(--blue); text-transform: uppercase; letter-spacing:.05em; }
.divider { padding: 8px 14px 4px; font-size: 0.78rem; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing:.05em; border-top: 1px solid var(--line); }

div[class*="st-key-card_"] { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 14px 18px 12px 18px; }
div[class*="st-key-card_main"] { border: 2px solid #C9D3E3; padding: 16px 22px 14px 22px; box-shadow: 0 1px 0 rgba(20,33,61,.04); }
.chips { display:flex; flex-wrap: wrap; gap: 6px; }
.chip { font-size: 0.8rem; font-weight: 600; color: #3A4664; background: #F0EDE6; border-radius: 6px; padding: 2px 8px; }
.chip.ref { font-family: ui-monospace, Menlo, monospace; font-weight: 500; }
.card-title { font-size: 1.6rem; font-weight: 750; color: var(--ink); margin: 6px 0 10px; line-height: 1.2; }
.card-title.small { font-size: 1.12rem; margin: 4px 0 6px; }
.grid { display:grid; grid-template-columns: 200px 1fr; gap: 14px; align-items: stretch; }
.dl { border-radius: 10px; background: #F4F6FA; border: 1px solid #DDE3EE; padding: 8px 14px; }
.lbl { font-size: 0.75rem; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .05em; }
.big { font-size: 3.4rem; font-weight: 800; line-height: 1.0; color: var(--ink); font-variant-numeric: tabular-nums; margin-top: 2px; }
.big.none { font-size: 1.15rem; font-weight: 700; line-height: 1.3; margin-top: 8px; color: #3A4664; }
.big.flash { animation: pulse 2.2s ease-out; border-radius: 6px; }
@keyframes pulse { 0% { background: #FFD98A; } 100% { background: transparent; } }
.dl .sub { font-size: 0.88rem; color: var(--muted); margin-top: 3px; }
.st { border-radius: 10px; padding: 8px 14px; }
.st.waiting { background: var(--amber-bg); border:1px solid #F1D7A8; }
.st.todo { background: var(--blue-bg); border:1px solid #C5D6EE; }
.st.late { background: var(--red-bg); border:1px solid #F0C4BE; }
.st.done { background: var(--green-bg); border:1px solid #B9DEC8; }
.st .val { font-size: 1.3rem; font-weight: 750; margin-top: 2px; }
.st.waiting .val { color: var(--amber); } .st.todo .val { color: var(--blue); }
.st.late .val { color: var(--red); } .st.done .val { color: var(--green); }
.st .sub { font-size: 0.9rem; color: #3A4664; margin-top: 4px; line-height:1.35; }
.change { margin-top: 10px; font-size: 1.05rem; font-weight: 700; color: var(--ink); background: #FFF4DA; border: 1px solid #F1D7A8; border-radius: 8px; padding: 6px 12px; }
.change .from { font-weight: 500; color: var(--muted); font-size: 0.9rem; }
.prev { font-size: 0.9rem; color: var(--muted); margin-top: 3px; }
.follow { margin-top: 8px; font-size: 0.95rem; color: #2D3A58; }
.follow .ft { font-size: 0.72rem; font-weight: 800; color: #5A3E8C; background: #EFE9F8; border: 1px dashed #B9A5DB; border-radius: 5px; padding: 2px 7px; margin-right: 6px; text-transform: uppercase; letter-spacing:.04em; }
.matchline { margin-top: 8px; font-size: 0.84rem; color: var(--muted); }
.matchline b { color: #2D3A58; }
.ev { margin-top: 8px; border-top: 1px solid var(--line); padding-top: 8px; font-size: 0.9rem; }
.ev .row { margin: 3px 0; line-height: 1.4; }
.ev .k { font-weight: 700; color: var(--muted); font-size: 0.76rem; text-transform: uppercase; letter-spacing: .04em; margin-right: 6px; }
.ev q { color: var(--ink); }
.ev .row.key { background: #FFF4DA; border-radius: 6px; padding: 3px 6px; }
.compact .line { display:flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.compact .when { font-weight: 750; font-size: 1.15rem; font-variant-numeric: tabular-nums; white-space: nowrap; }
.compact .when.none { font-size: 0.85rem; font-weight: 600; color: var(--muted); }
.pill { display:inline-block; border-radius: 999px; padding: 2px 10px; font-size: 0.82rem; font-weight: 650; }
.pill.waiting { background: var(--amber-bg); color: var(--amber); } .pill.todo { background: var(--blue-bg); color: var(--blue); }
.pill.late { background: var(--red-bg); color: var(--red); } .pill.done { background: var(--green-bg); color: var(--green); }
.counts { font-size: 0.86rem; color: var(--muted); margin: -2px 0 2px 2px; }
.empty { color: var(--muted); padding: 18px; background: var(--card); border:1px dashed var(--line); border-radius: 12px; }
div[data-testid="stSegmentedControl"] button p { font-size: 0.98rem; font-weight: 650; }
div[class*="st-key-src_"] button { font-weight: 650; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

if not MAILBOX_PATH.exists():
    st.title("Günlük İş Planı")
    st.info("Gmail aktarımı bulunamadı. Codex'e ‘maillerimi MCP ile aktar’ yaz.")
    st.link_button("Video demosunu aç", "/")
    st.stop()
snapshot_text = MAILBOX_PATH.read_text(encoding="utf-8")
snapshot = json.loads(snapshot_text)
ALL_EMAILS = snapshot["emails"]
now = datetime.now(ZoneInfo("Europe/Istanbul"))
TODAY = now.date()
clock = now.strftime("%H:%M")
DEMO = {"recipient": snapshot["account"]}
NEW_ID = None
BY_ID = {e["id"]: e for e in ALL_EMAILS}

# ------------------------------------------------------------------ durum
ss = st.session_state
if ss.get("screen_context") != "gmail":
    for key in ("phase", "flash", "source_job", "overrides", "view"):
        ss.pop(key, None)
    ss.screen_context = "gmail"
ss.setdefault("phase", "start")
ss.setdefault("flash", False)
ss.setdefault("source_job", None)
ss.setdefault("overrides", {})
ss.setdefault("view", "bugun")


def on_new():
    ss.pop("gmail_vectors", None)
    ss.source_job, ss.overrides = None, {}


def on_reset():
    ss.source_job, ss.overrides, ss.view = None, {}, "bugun"


def toggle_source(job_id):
    ss.source_job = None if ss.source_job == job_id else job_id


def set_override(email_id, job_id, value):
    ss.overrides = {**ss.overrides, (email_id, job_id): value}


# ------------------------------------------------------------------ Gmail analizi
settings = load_settings("bilge")
method, bilge_err, tuned = "bilge", None, settings["tuned"]
threshold, prompt, linkage = settings["threshold"], settings["prompt"] or "clustering", settings["linkage"]
visible = ALL_EMAILS
grouping, jobs = None, []
if tuned and visible:
    vector_key = hashlib.sha256((snapshot_text + prompt).encode()).hexdigest()
    try:
        cached = ss.get("gmail_vectors")
        if not cached or cached[0] != vector_key:
            with st.spinner("Gmail e-postaların BİLGE ile hazırlanıyor…"):
                model, lock = load_model()
                available = [e for e in visible if e["body_available"]]
                with lock:
                    matcher = MailboxMatcher(available, model, prompt)
                ss.gmail_vectors = (vector_key, matcher)
        else:
            matcher = cached[1]
        grouping, jobs = run_pipeline([e for e in visible if e["body_available"]], matcher, threshold, now,
                                      ss.overrides, linkage=linkage)
    except Exception:
        bilge_err = "BİLGE yüklenemedi veya kodlama tamamlanamadı. Skor üretilmedi."
elif not tuned:
    bilge_err = "BİLGE ayarı bulunamadı. Önce scripts/run_all.ps1 (ya da evaluate.py) çalıştırın."
jobs_by_id = {j.id: j for j in jobs}
if ss.source_job and ss.source_job not in jobs_by_id:
    # kart, eşleşme değişince farklı kimlik almış olabilir: aynı e-postayı içeren kartı bul
    ss.source_job = None

# ------------------------------------------------------------------ yardımcılar
esc = html.escape


def hhmm(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    t = d.strftime("%H.%M")
    return t if d.date() == TODAY else f"Dün {t}" if d.date() == TODAY - timedelta(days=1) else f"{d.day} {MONTH_NAMES[d.month]} {t}"


def who(e: dict) -> str:
    return f"{e['department']} · {e['from_name']}"


def method_name(rule_method: str) -> str:
    return {"bilge": "BİLGE", "bm25": "BM25", "test": "UI testi"}[rule_method]


def match_line(job: Job) -> str:
    links = [grouping.links[m] for m in job.members[1:]]
    if not links:
        return "Tek e-posta · eşleştirme gerekmedi"
    parts = []
    sim_links = [l for l in links if l.rule == "sim"]
    if sim_links:
        if method == "bilge":
            parts.append(f"<b>BİLGE ile eşleştirildi</b> · {len(sim_links)} e-posta")
        elif method == "bm25":
            parts.append(f"<b>BM25 (kelime tabanlı) ile eşleştirildi</b> · {len(sim_links)} e-posta")
        else:
            parts.append(f"<b>UI testi eşleştiricisi</b> · {len(sim_links)} e-posta")
    if any(l.rule == "ref" for l in links):
        parts.append("aynı sipariş/talep numarası")
    if any(l.rule == "override" for l in links):
        parts.append("elle birleştirildi")
    return " · ".join(parts) + f" · toplam {len(job.members)} e-posta"


def deadline_block(job: Job, flash: bool) -> str:
    if job.deadline is None:
        return ('<div class="dl"><div class="lbl">Son saat</div>'
                '<div class="big none">Son tarih belirtilmemiş</div></div>')
    d = job.deadline
    big = d.clock() if d.at else f"{d.day.day} {MONTH_NAMES[d.day.month]}"
    sub = d.label(TODAY).replace(f" {d.clock()}", "") if d.at else "Saat belirtilmemiş"
    if d.day != TODAY and d.at:
        sub = f"{WEEKDAY_NAMES[d.day.weekday()]} {d.day.day} {MONTH_NAMES[d.day.month]}"
    cls = "big flash" if flash else "big"
    return f'<div class="dl"><div class="lbl">Güncel son saat</div><div class="{cls}">{esc(big)}</div><div class="sub">{esc(sub)}</div></div>'


def status_block(job: Job) -> str:
    icon = {"waiting": "⏳", "todo": "●", "late": "!", "done": "✓"}[job.status_kind]
    sub = ""
    if job.open_deps:
        dep = job.open_deps[0]
        sub = (f"Beklenen belge: <b>{esc(dep.label)}</b> · {esc(dep.waiting_from)} tarafından"
               f"<br>Bildiren: {esc(dep.raised_by)} ({hhmm(BY_ID[dep.evidence[0].email_id]['sent_at'])})")
    elif job.requester:
        sub = f"Talep eden: {esc(who(job.requester))}"
    return (f'<div class="st {job.status_kind}"><div class="lbl">Durum</div>'
            f'<div class="val">{icon} {esc(job.status)}</div><div class="sub">{sub}</div></div>')


def chips(job: Job) -> str:
    out = []
    if job.requester:
        out.append(f'<span class="chip">{esc(who(job.requester))}</span>')
    out += [f'<span class="chip">{esc(c)}</span>' for c in sorted(job.companies)]
    out += [f'<span class="chip ref">{esc(r)}</span>' for r in sorted(job.refs)]
    return f'<div class="chips">{"".join(out)}</div>'


def evidence_html(job: Job) -> str:
    rows = []

    def row(k, eid, sentence, key=False):
        e = BY_ID[eid]
        rows.append(f'<div class="row{" key" if key else ""}"><span class="k">{esc(k)}</span>'
                    f'{hhmm(e["sent_at"])} · {esc(e["department"])} — <q>{esc(sentence)}</q></div>')

    if job.change_evidence:
        row("Son saat değişikliği", job.change_evidence.email_id, job.change_evidence.sentence, key=True)
    for h in job.history:
        row("Önceki son saat", h.email_id, h.sentence)
    if job.deadline and not job.change_evidence:
        row("Son saat", job.deadline.email_id, job.deadline.sentence, key=True)
    if job.title_evidence:
        row("İstek", job.title_evidence.email_id, job.title_evidence.sentence)
    for dep in job.deps:
        for ev in dep.evidence:
            row("Bağımlılık", ev.email_id, ev.sentence)
        for b in dep.blockers:
            row("Engel", b.email_id, b.sentence)
        if dep.resolved:
            row("Bağımlılık kapandı", dep.resolved.email_id, dep.resolved.sentence)
    for c in job.conflicts:
        row("Uygulanmadı (değişiklik ifadesi yok)", c.email_id, c.sentence)
    for m in job.members[1:]:
        l = grouping.links[m]
        e = BY_ID[m]
        how = {"sim": ("etiketten (UI testi, skor yok)" if grouping.method == "test" else
                       f"{method_name(grouping.method)} skoru {l.score:.2f} (eşik {grouping.threshold:.2f})"),
               "ref": "aynı sipariş/talep numarası", "override": "elle birleştirildi"}[l.rule]
        rows.append(f'<div class="row"><span class="k">Eşleşme</span>{hhmm(e["sent_at"])} · {esc(e["subject"])} — {esc(how)}</div>')
    return f'<div class="ev">{"".join(rows)}</div>'


def render_featured(job: Job, flash_time: bool):
    with st.container(key="card_main"):
        parts = [chips(job), f'<div class="card-title">{esc(job.title)}</div>',
                 f'<div class="grid">{deadline_block(job, flash_time)}{status_block(job)}</div>']
        if job.history:
            prev = job.history[-1]
            src = BY_ID[job.change_evidence.email_id] if job.change_evidence else None
            parts.append(f'<div class="change">↻ Son saat güncellendi · {prev.clock()} → {job.deadline.clock()}'
                         + (f' <span class="from">({hhmm(src["sent_at"])} · {esc(src["department"])})</span>' if src else "")
                         + "</div>")
            pe = BY_ID[prev.email_id]
            parts.append(f'<div class="prev">Önceki son saat: <s>{prev.clock()}</s> · kaynağı {hhmm(pe["sent_at"])} '
                         f'{esc(pe["department"])} e-postası</div>')
        if job.followup:
            parts.append(f'<div class="follow"><span class="ft">Önerilen takip</span>{esc(job.followup[1])}'
                         f' · e-postada geçmiyor; son saatten 1 saat önce</div>')
        parts.append(f'<div class="matchline">{match_line(job)}</div>')
        if ss.source_job == job.id:
            parts.append(evidence_html(job))
        st.markdown("".join(parts), unsafe_allow_html=True)
        label = "Kaynağı gizle" if ss.source_job == job.id else "Kaynağı göster"
        with st.container(key=f"src_{job.id}"):
            st.button(label, key=f"b_src_{job.id}", on_click=toggle_source, args=(job.id,))


def render_compact(job: Job):
    with st.container(key=f"card_{job.id}"):
        if job.deadline is None:
            when = '<span class="when none">Son tarih belirtilmemiş</span>'
        elif job.deadline.day == TODAY:
            when = f'<span class="when">{job.deadline.clock()}</span>'
        else:
            when = f'<span class="when none">{esc(job.deadline.label(TODAY))}</span>'
        extra = ""
        if job.history:
            extra = f' · ↻ {job.history[-1].clock() if job.history[-1].at else job.history[-1].label(TODAY)} → {job.deadline.clock() if job.deadline.at else job.deadline.label(TODAY)}'
        html_ = (f'<div class="compact"><div class="line"><div class="card-title small">{esc(job.title)}</div>{when}</div>'
                 f'<span class="pill {job.status_kind}">{esc(job.status)}</span>'
                 f'<span class="matchline"> &nbsp;{esc(who(job.requester) if job.requester else "")}{esc(extra)}</span></div>')
        if ss.source_job == job.id:
            html_ += evidence_html(job)
        st.markdown(html_, unsafe_allow_html=True)
        label = "Kaynağı gizle" if ss.source_job == job.id else "Kaynağı göster"
        with st.container(key=f"src_{job.id}"):
            st.button(label, key=f"b_src_{job.id}", on_click=toggle_source, args=(job.id,), type="tertiary")


def order_key(j: Job):
    return (j.deadline.key if j.deadline else (date.max, datetime.max.time()), BY_ID[j.id]["sent_at"])


today_jobs = sorted([j for j in jobs if j.is_action and j.status_kind != "done"
                     and j.deadline is not None and j.deadline.day <= TODAY], key=order_key)
undated_jobs = sorted([j for j in jobs if j.is_action and j.status_kind != "done" and j.deadline is None],
                      key=lambda j: BY_ID[j.id]["sent_at"])
later_jobs = sorted([j for j in jobs if j.is_action and j.deadline is not None and j.deadline.day > TODAY], key=order_key)
waiting_jobs = sorted([j for j in jobs if j.open_deps], key=order_key)
changed_jobs = sorted([j for j in jobs if j.history],
                      key=lambda j: BY_ID[j.change_evidence.email_id]["sent_at"], reverse=True)

# ------------------------------------------------------------------ üst bant
c1, c2, c3, c4 = st.columns([3.1, 3.0, 1.55, 1.25], vertical_alignment="center")
with c1:
    st.markdown(
        f'<div class="topbar"><h1>Günlük İş Planı</h1><div class="meta">'
        f'{WEEKDAY_NAMES[TODAY.weekday()]}, {TODAY.day} {MONTH_NAMES[TODAY.month]} {TODAY.year} · '
        f'saat {clock.replace(":", ".")} (TSİ) · {esc(DEMO["recipient"].split(" — ")[0])}</div></div>',
        unsafe_allow_html=True)
with c2:
    if bilge_err:
        badge = '<span class="method test">BİLGE yüklenemedi<small>Skor ve iş önerisi üretilmedi</small></span>'
    elif grouping is None:
        badge = '<span class="method bm25">Gmail aktarımı boş<small>Analiz edilecek e-posta bulunamadı</small></span>'
    elif method == "bilge":
        badge = (f'<span class="method bilge">Eşleştirme: BİLGE · Bilge-embedding-1B'
                 f'<small>Gmail · {len(visible)} e-posta · {len(grouping.groups)} önerilen grup</small></span>')
    elif method == "bm25":
        badge = (f'<span class="method bm25">Eşleştirme: BM25 · kelime tabanlı mod'
                 f'<small>BİLGE kullanılmıyor · eşik {threshold:.2f}{"" if tuned else " (ayarlanmamış)"}</small></span>')
    else:
        badge = ('<span class="method test">UI TESTİ · etiketten eşleştirme'
                 '<small>gerçek yöntem değil, yalnızca arayüz doğrulaması</small></span>')
    st.markdown(badge, unsafe_allow_html=True, help=bilge_err if bilge_err else None)
with c3:
    st.button("Aktarımı yükle", key="btn_new", on_click=on_new,
              use_container_width=True)
with c4:
    st.link_button("Video demosu", "/", use_container_width=True)

fetched = datetime.fromisoformat(snapshot["fetched_at"].replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Istanbul"))
st.caption(f"Gmail MCP · Son aktarım {fetched:%d.%m.%Y %H:%M} · Yeni mesajlar için Codex'e ‘mailleri yenile’ yaz. Önerileri kaynaklarıyla kontrol et.")
if bilge_err:
    st.error(bilge_err)

# ------------------------------------------------------------------ gövde
left, right = st.columns([0.92, 1.45], gap="medium")


def mail_html(e: dict, cls: list[str], marks: dict[str, str] | None = None, show_body=False) -> str:
    facts_tag = ""
    is_new = e["id"] == NEW_ID and ss.phase == "updated"
    if is_new:
        cls.append("isnew")
        if ss.flash:
            cls.append("flash")
        facts_tag += '<span class="tag new">YENİ</span>'
    job = next((j for j in jobs if e["id"] in j.members), None)
    if job is None:
        cls.append("info")
        facts_tag += '<span class="tag info">E-posta</span>'
    body = ""
    if show_body:
        text = esc(e["body"])
        label = ""
        for sent, kind in (marks or {}).items():
            s = esc(sent)
            if s in text:
                text = text.replace(s, f'<mark class="{kind}">{s}</mark>')
                if kind == "key":
                    label = '<span class="srclabel">↑ Son saat değişikliğinin dayanağı</span>' if any(
                        j.change_evidence and j.change_evidence.sentence == sent for j in jobs) else \
                        '<span class="srclabel">↑ Son saatin dayanağı</span>'
        body = f'<div class="body">{text.replace(chr(10), "<br>")}{label}</div>'
    gmail_link = f'<a href="{esc(e["display_url"], quote=True)}" target="_blank" rel="noopener noreferrer">Gmail’de aç ↗</a>'
    return (f'<div class="mail {" ".join(cls)}"><div class="m-top"><span class="from">{esc(who(e))}</span>'
            f'<span class="time">{hhmm(e["sent_at"])}</span></div>'
            f'<div class="subj">{esc(e["subject"])}{facts_tag}</div>{body}<div class="matchline">{gmail_link}</div></div>')


with left:
    st.markdown(f'<div class="section-h">Gelen kutusu · {len(visible)} e-posta</div>', unsafe_allow_html=True)
    selected_mail = st.selectbox("E-posta oku", [None] + [e["id"] for e in visible],
                               format_func=lambda mid: "Bir e-posta seç…" if mid is None else BY_ID[mid]["subject"],
                               key="gmail_selected_mail", label_visibility="collapsed")
    rows = []
    src_job = jobs_by_id.get(ss.source_job) if ss.source_job else None
    ordered = sorted(visible, key=lambda e: e["sent_at"], reverse=True)
    if selected_mail in BY_ID and not src_job:
        rows.append('<div class="pinhead">Seçili e-posta</div>')
        rows.append(mail_html(BY_ID[selected_mail], ["src"], show_body=True))
        ordered = [e for e in ordered if e["id"] != selected_mail]
        rows.append('<div class="divider">Diğer e-postalar</div>')
    if src_job:
        key_sentence = (src_job.change_evidence or src_job.deadline)
        key_sentence = key_sentence.sentence if key_sentence else None
        rows.append(f'<div class="pinhead">Kaynak e-postalar · {esc(src_job.title)}</div>')
        for eid in sorted(src_job.members, key=lambda i: BY_ID[i]["sent_at"], reverse=True):
            marks = {}
            for f in ([src_job.title_evidence] if src_job.title_evidence else []) + \
                     [ev for d in src_job.deps for ev in d.evidence + d.blockers]:
                if f.email_id == eid:
                    marks[f.sentence] = "plain"
            for h in src_job.history:
                if h.email_id == eid:
                    marks[h.sentence] = "plain"
            if key_sentence and BY_ID[eid]["body"].find(key_sentence) >= 0:
                marks[key_sentence] = "key"
            rows.append(mail_html(BY_ID[eid], ["src"], marks, show_body=True))
        rows.append('<div class="divider">Tüm e-postalar</div>')
        ordered = [e for e in ordered if e["id"] not in src_job.members]
    rows += [mail_html(e, []) for e in ordered]
    with st.container(key="inbox"):
        st.markdown("".join(rows), unsafe_allow_html=True)

with right:
    labels = {"bugun": "Bugün", "yanit": "Yanıt bekliyor", "tarih": "Tarihi değişenler", "gruplar": "Benzer e-postalar"}
    view = st.segmented_control("Görünüm", options=list(labels), format_func=labels.get, key="view",
                                label_visibility="collapsed") or "bugun"
    counts = (f'Bugün son tarihli {len(today_jobs)} · tarihsiz {len(undated_jobs)} · '
              f'yanıt bekleyen {len(waiting_jobs)} · tarihi değişen {len(changed_jobs)}')
    st.markdown(f'<div class="counts">{counts}</div>', unsafe_allow_html=True)

    flash_time = ss.flash
    if view == "bugun":
        main = today_jobs[0] if today_jobs else (undated_jobs[0] if undated_jobs else None)
        rest = [j for j in today_jobs + undated_jobs if j is not main]
    elif view == "yanit":
        main, rest = (waiting_jobs[0], waiting_jobs[1:]) if waiting_jobs else (None, [])
    elif view == "tarih":
        main, rest = (changed_jobs[0], changed_jobs[1:]) if changed_jobs else (None, [])
    else:
        main, rest = None, []
    if view == "gruplar" and grouping:
        st.caption("Anlamsal benzerlik gruplarıdır; doğrulanmış iş veya görev değildir. Eşik demo verisinden gelir ve bu posta kutusunda doğrulanmamıştır.")
        for number, members in enumerate(grouping.groups.values(), 1):
            with st.container(key=f"card_group_{number}"):
                heading = BY_ID[members[0]]["subject"]
                st.markdown(f'<div class="card-title small">{esc(heading)}</div><div class="matchline">{len(members)} e-posta · BİLGE benzerlik grubu</div>', unsafe_allow_html=True)
                for mid in members:
                    score = max((matcher.sim(mid, other) for other in members if other != mid), default=None)
                    score_text = f" · benzerlik {score:.3f}" if score is not None else ""
                    st.markdown(f'<div class="ev"><b>{esc(BY_ID[mid]["subject"])}</b><br>{esc(who(BY_ID[mid]))}{score_text}<br><a href="{esc(BY_ID[mid]["display_url"], quote=True)}" target="_blank" rel="noopener noreferrer">Gmail’de aç ↗</a></div>', unsafe_allow_html=True)
    elif main is None:
        st.markdown('<div class="empty"><b>Mevcut Türkçe kurallar bu görünümde açık bir iş isteği bulamadı.</b><br>Özellikle İngilizce mesajlarda istekler kaçabilir. Mesajları soldan okuyabilir, “Benzer e-postalar” bölümünde ilişkili mesajları inceleyebilirsin.</div>', unsafe_allow_html=True)
    else:
        render_featured(main, flash_time and bool(main.history))
        for j in rest:
            render_compact(j)
    if view == "bugun" and later_jobs:
        with st.expander(f"Sonraki günler ({len(later_jobs)})"):
            for j in later_jobs:
                render_compact(j)

    orphans = [j for j in jobs if j.orphan_change and not j.history]
    for oj in orphans:
        e = BY_ID[oj.id]
        cands = [(gid, sc) for gid, sc in grouping.links[oj.id].candidates if gid in jobs_by_id][:3]
        with st.expander(f"Bağlanamayan son saat değişikliği: {hhmm(e['sent_at'])} · {e['subject']}",
                         expanded=False):
            st.caption("Bu e-posta bir son saati değiştiriyor, ancak ait olduğu iş otomatik bulunamadı. "
                       "Doğru kartı seçerseniz değişiklik o karta uygulanır.")
            if cands:
                pick = st.selectbox("Aday kartlar", options=[c[0] for c in cands], key=f"pick_{oj.id}",
                                    format_func=lambda gid: f"{jobs_by_id[gid].title} — "
                                    f"{method_name(grouping.method)} skoru "
                                    f"{dict(cands)[gid]:.2f}")
                st.button("Bu karta bağla", key=f"link_{oj.id}", on_click=set_override,
                          args=(oj.id, pick, "merge"))

    if grouping and grouping.reviews and view != "gruplar":
        with st.expander(f"İncelenecek eşleşmeler ({len(grouping.reviews)})"):
            st.caption("Skoru eşiğe yakın eşleşmeler. Karar verirseniz kartlar yeniden kurulur.")
            for r in grouping.reviews:
                e = BY_ID[r.email_id]
                target = BY_ID[r.job_id]
                state = "birleştirildi" if r.joined else "ayrı tutuldu"
                st.text(f"{hhmm(e['sent_at'])} · {e['subject']} ↔ {target['subject']} — "
                        f"{method_name(grouping.method)} skoru {r.score:.2f} (eşik {grouping.threshold:.2f}), şu an {state}")
                b1, b2, _ = st.columns([1, 1, 3])
                b1.button("Birleştir", key=f"m_{r.email_id}_{r.job_id}", on_click=set_override,
                          args=(r.email_id, r.job_id, "merge"))
                b2.button("Ayrı tut", key=f"s_{r.email_id}_{r.job_id}", on_click=set_override,
                          args=(r.email_id, r.job_id, "split"))

ss.flash = False
