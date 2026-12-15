"""Günlük İş Planı — gelen kutusu görünümü (e-posta istemcisi düzeni, kendi markası).

Çalıştırma:  streamlit run app.py
Yöntem seçimi: GIP_MATCHER=auto|bilge|bm25 (varsayılan auto: BİLGE yüklenemezse BM25)
"""
from __future__ import annotations

import html
from pathlib import Path
import json
import os
from datetime import date, datetime, timedelta

import streamlit as st

from gip.engine import Job, load_emails, load_settings, run_pipeline
from gip.extract import MONTH_NAMES, WEEKDAY_NAMES
from gip.text import tr_lower
from gip.matchers import BilgeMatcher, BilgeUnavailable, BM25Matcher, PrecomputedBilge

st.set_page_config(page_title="Günlük İş Planı", page_icon="📋", layout="wide",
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

.speech { position: fixed; left: 50%; bottom: 18px; transform: translateX(-50%); z-index: 1000; max-width: min(900px, 86vw);
          background: rgba(20,33,61,.94); color: #fff; border-radius: 14px; padding: 12px 18px; font-size: 1.08rem; line-height: 1.45;
          box-shadow: 0 8px 28px rgba(20,33,61,.25); animation: speechIn .35s ease-out; }
.speech-h { font-size: .78rem; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; opacity: .85; margin-bottom: 4px; }
.speech .ai { margin-left: 10px; background: rgba(255,255,255,.16); border-radius: 5px; padding: 1px 7px; font-weight: 600; }
@keyframes speechIn { from { opacity: 0; transform: translate(-50%, 10px); } to { opacity: 1; transform: translate(-50%, 0); } }
.st-key-voice_audio { position: fixed; left: -9999px; height: 0; overflow: hidden; }
.st-key-btn_voice button { height: 46px; font-size: 1rem; font-weight: 650; border-radius: 9px; white-space: nowrap; }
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
GM_CSS = r"""
<style>
.block-container { padding: 0.5rem 1rem 0.4rem 0.6rem !important; }
.gm-logo { display:flex; align-items:center; gap:10px; }
.gm-logo .mark { width:36px; height:36px; border-radius:10px; background: linear-gradient(135deg,#0F766E,#14213D); color:#fff;
  display:flex; align-items:center; justify-content:center; font-weight:800; font-size:.95rem; letter-spacing:.02em; }
.gm-logo .name { font-size:1.35rem; font-weight:650; color:#2B3445; }
.gm-logo .name small { display:block; font-size:.72rem; font-weight:600; color:#5B6478; letter-spacing:.02em; margin-top:-2px; }
div[data-testid="stTextInput"] input { border-radius: 24px !important; background:#EAF1FB !important; border:none !important; height:44px; padding-left:18px; font-size:1rem; }
.st-key-btn_new button, .st-key-btn_reset button, .st-key-btn_voice button { height: 42px !important; }
.navitem { display:flex; justify-content:space-between; }
div[class*="st-key-nav_"] button { width:100%; justify-content:flex-start; border:none !important; background:transparent; border-radius:0 18px 18px 0;
  height:34px; padding-left:22px; color:#202124; font-size:.93rem; }
div[class*="st-key-nav_"] button p { width:100%; display:flex; justify-content:space-between; }
div[class*="st-key-nav_"] button:hover { background:#E8EAED; }
div[class*="st-key-navon_"] button { width:100%; justify-content:flex-start; border:none !important; background:#D3E3FD !important; border-radius:0 18px 18px 0;
  height:34px; padding-left:22px; color:#041E49; font-weight:700; font-size:.93rem; }
div[class*="st-key-navon_"] button p { width:100%; display:flex; justify-content:space-between; font-weight:700; }
.navh { font-size:.8rem; font-weight:600; color:#444746; margin:14px 0 4px 22px; }
.navlabel { display:flex; align-items:center; gap:8px; padding:4px 0 4px 24px; font-size:.86rem; color:#202124; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.navlabel .dot { width:10px; height:10px; border-radius:3px; flex:none; }
.navlabel .n { margin-left:auto; padding-right:8px; color:#5B6478; font-size:.78rem; }
.st-key-maillist { background:#fff; border-radius:16px; height: calc(100vh - 92px); overflow-y:auto; display:block; padding:0 0 6px 0; }
.listhead { display:flex; align-items:center; gap:14px; padding:10px 16px; border-bottom:1px solid #EEF0F3; color:#444746; font-size:.85rem; }
.listhead .tab { font-weight:700; color:#0B57D0; border-bottom:3px solid #0B57D0; padding-bottom:7px; margin-bottom:-11px; }
.listhead .sp { margin-left:auto; }
div[class*="st-key-row_"] { position:relative; }
div[class*="st-key-row_"] div[data-testid="stElementContainer"]:has(button) { position:absolute; inset:0; z-index:5; margin:0; }
div[class*="st-key-row_"] button { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; }
.gmrow { display:grid; grid-template-columns: 26px 22px 150px 1fr 52px; align-items:center; gap:6px; padding:0 14px 0 12px; height:40px;
  border-bottom:1px solid #F1F3F4; font-size:.9rem; color:#202124; background:#fff; }
.gmrow.unread { background:#fff; } .gmrow.read { background:#F2F6FC; }
.gmrow:hover { box-shadow: inset 1px 0 0 #dadce0, inset -1px 0 0 #dadce0, 0 1px 2px 0 rgba(60,64,67,.3); z-index:2; position:relative; }
.gmrow.sel { background:#C2E7FF !important; }
.gmrow.isnew { background:#FFF4DA; } .gmrow.flash { animation: flash 3.2s ease-out; }
.gmrow .cb { width:15px; height:15px; border:2px solid #9AA0A6; border-radius:3px; }
.gmrow .star { color:#9AA0A6; font-size:1rem; }
.gmrow .snd { font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.gmrow.read .snd, .gmrow.read .sbj { font-weight:500; }
.gmrow .mid { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.gmrow .sbj { font-weight:700; } .gmrow .snip { color:#5F6368; }
.gmrow .tm { text-align:right; font-weight:700; font-size:.8rem; }
.jobchip { display:inline-block; font-size:.72rem; font-weight:700; border-radius:4px; padding:1px 6px; margin-right:6px; vertical-align:1px; }
.dlchip { display:inline-block; font-size:.72rem; font-weight:800; border-radius:4px; padding:1px 6px; margin-right:6px; background:#14213D; color:#fff; vertical-align:1px; }
.newchip { display:inline-block; font-size:.72rem; font-weight:800; border-radius:4px; padding:1px 6px; margin-right:6px; background:#9A5B00; color:#fff; vertical-align:1px; }
.st-key-sidepanel { background:#fff; border-radius:16px; padding:12px 14px; height: calc(100vh - 92px); overflow-y:auto; display:block; }
.st-key-sidepanel div[class*="st-key-card_main"] { border:none; padding:0; box-shadow:none; }
.st-key-sidepanel .card-title { font-size:1.3rem; }
.st-key-sidepanel .grid { grid-template-columns: 150px 1fr; gap:10px; }
.st-key-sidepanel .big { font-size:2.9rem; }
.panelh { font-size:.78rem; font-weight:700; color:#5B6478; text-transform:uppercase; letter-spacing:.05em; margin:2px 0 8px; }
.mailview { border-top:1px solid #EEF0F3; margin-top:10px; padding-top:10px; font-size:.9rem; color:#202124; line-height:1.5; }
.mailview .mh { font-weight:700; font-size:1rem; } .mailview .meta { color:#5F6368; font-size:.82rem; margin-bottom:6px; }
.mailview mark { background:#FFE9B0; border-radius:3px; padding:1px 2px; } .mailview mark.key { background:#FFD36B; outline:2px solid #9A5B00; font-weight:600; }
.badge-mini { font-size:.74rem; color:#1F6B45; background:#E5F3EA; border:1px solid #B9DEC8; border-radius:8px; padding:6px 10px; margin:10px 10px 0 18px; line-height:1.35; }
.badge-mini.bm25 { color:#1F4E8C; background:#E6EEF8; border-color:#C5D6EE; } .badge-mini.test { color:#A61B1B; background:#FBE9E7; border-color:#F0C4BE; }
</style>
"""

DEMO, ALL_EMAILS = load_emails()
TODAY = date.fromisoformat(DEMO["demo_date"])
NEW_ID = DEMO["new_email_id"]
BY_ID = {e["id"]: e for e in ALL_EMAILS}

# ------------------------------------------------------------------ durum
ss = st.session_state
ss.setdefault("phase", "start")
ss.setdefault("flash", False)
ss.setdefault("source_job", None)
ss.setdefault("overrides", {})
ss.setdefault("view", "bugun")
ss.setdefault("folder", "inbox")
ss.setdefault("selected", None)
ss.setdefault("voice_on", False)
ss.setdefault("pending_speech", None)
ss.setdefault("last_speech", None)


def on_new():
    ss.phase, ss.flash = "updated", True
    ss.selected = NEW_ID
    if ss.voice_on:
        ss.pending_speech = "yeni_mail"


def on_reset():
    ss.phase, ss.flash, ss.source_job, ss.overrides, ss.view = "start", False, None, {}, "bugun"
    ss.pending_speech, ss.last_speech = None, None
    ss.folder, ss.selected = "inbox", None


def on_voice():
    ss.voice_on = not ss.voice_on
    if ss.voice_on:
        ss.pending_speech = "sabah_ozeti" if ss.phase == "start" else "yeni_mail"
    else:
        ss.pending_speech, ss.last_speech = None, None


def toggle_source(job_id):
    ss.source_job = None if ss.source_job == job_id else job_id


def set_override(email_id, job_id, value):
    ss.overrides = {**ss.overrides, (email_id, job_id): value}


# ------------------------------------------------------------------ yöntem
BILGE_SETTINGS = load_settings("bilge")


@st.cache_resource(show_spinner="BİLGE modeli yükleniyor…")
def get_bilge(prompt):
    m = BilgeMatcher(prompt)
    try:
        m.load()
        return m, None
    except BilgeUnavailable as exc:
        return None, str(exc)


def resolve_method():
    """Sıra: (1) GPU'da üretilmiş gerçek BİLGE vektörleri, (2) canlı BİLGE modeli, (3) BM25.

    Önceden hesaplanmış vektörler yalnızca metinleri birebir eşleşirse kullanılır (SHA-1 kontrolü);
    böylece demo GPU'suz makinede de gerçek BİLGE skorlarıyla açılır.
    """
    if os.environ.get("GIP_UI_TEST") == "1":  # yalnızca arayüz testi: etiketten eşleştirme
        from tests.ui_oracle import OracleMatcher
        return OracleMatcher(), "test", None, "precomputed"
    pref = os.environ.get("GIP_MATCHER", "auto")
    prompt = BILGE_SETTINGS["prompt"] or "clustering"
    errors = []
    if pref in ("auto", "bilge"):
        try:
            m = PrecomputedBilge(prompt)
            if m.covers(ALL_EMAILS):
                return m, "bilge", None, "precomputed"
            errors.append("önceden hesaplanmış vektörler bu e-postalarla eşleşmiyor")
        except BilgeUnavailable as exc:
            errors.append(str(exc))
        m, err = get_bilge(prompt)
        if m is not None:
            return m, "bilge", None, "live"
        errors.append(err)
        return BM25Matcher(), "bm25", " · ".join(e for e in errors if e), None
    return BM25Matcher(), "bm25", "BM25 seçildi (GIP_MATCHER=bm25)", None


matcher, method, bilge_err, bilge_source = resolve_method()
if method == "test":
    settings = {"threshold": 0.5, "linkage": "single", "tuned": True, "prompt": None}
else:
    settings = load_settings(method)
threshold, tuned, linkage = settings["threshold"], settings["tuned"], settings["linkage"]

clock = DEMO["new_email_clock"] if ss.phase == "updated" else DEMO["start_clock"]
now = datetime.combine(TODAY, datetime.strptime(clock, "%H:%M").time())
visible = [e for e in ALL_EMAILS if ss.phase == "updated" or e["id"] != NEW_ID]
grouping, jobs = run_pipeline(visible, matcher, threshold, now, ss.overrides, linkage=linkage)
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


st.markdown(GM_CSS, unsafe_allow_html=True)
JOB_COLORS = ["#0F766E", "#B45309", "#6D28D9", "#1D4ED8", "#BE123C", "#4D7C0F", "#0E7490", "#A16207", "#7C3AED", "#9F1239",
              "#15803D", "#1E40AF", "#C2410C", "#374151"]
job_of = {m: j for j in jobs for m in j.members}
color_of = {j.id: JOB_COLORS[k % len(JOB_COLORS)] for k, j in enumerate(sorted(jobs, key=lambda j: BY_ID[j.id]["sent_at"]))}
main_job = today_jobs[0] if today_jobs else (jobs[0] if jobs else None)
if ss.selected is None or ss.selected not in BY_ID or (ss.selected == NEW_ID and ss.phase != "updated"):
    ss.selected = (max(main_job.members, key=lambda m: BY_ID[m]["sent_at"]) if main_job else None)


def set_folder(f):
    ss.folder = f


def select_mail(eid):
    ss.selected = eid
    ss.source_job = None


# ------------------------------------------------------------------ üst bant
t1, t2, t3, t4, t5 = st.columns([2.05, 3.6, 1.3, 1.5, 1.15], vertical_alignment="center")
with t1:
    st.markdown('<div class="gm-logo"><div class="mark">İP</div><div class="name">Günlük İş Planı'
                f'<small>{WEEKDAY_NAMES[TODAY.weekday()]}, {TODAY.day} {MONTH_NAMES[TODAY.month]} · {clock.replace(":", ".")}</small>'
                '</div></div>', unsafe_allow_html=True)
with t2:
    query = st.text_input("Ara", placeholder="E-postalarda ve iş kartlarında ara", label_visibility="collapsed", key="q")
with t3:
    st.button("🔊 Asistan açık" if ss.voice_on else "🔊 Asistanı başlat", key="btn_voice", on_click=on_voice,
              use_container_width=True, disabled=method != "bilge",
              help="Asistan, BİLGE'nin bulduklarını senin sesinle söyler (yapay zekâ sesi)."
              if method == "bilge" else "Sesli asistan yalnızca BİLGE yöntemiyle çalışır.")
with t4:
    st.button("✓ Yeni e-posta geldi" if ss.phase == "updated" else "Yeni e-postayı göster", key="btn_new",
              on_click=on_new, disabled=ss.phase == "updated", use_container_width=True)
with t5:
    st.button("Demoyu sıfırla", key="btn_reset", on_click=on_reset, use_container_width=True)

nav, mid, side = st.columns([0.92, 2.75, 2.0], gap="small")

# ------------------------------------------------------------------ sol menü
FOLDERS = [("inbox", "📥 Gelen Kutusu", len(visible)),
           ("today", "⏰ Bugün", len(today_jobs)),
           ("waiting", "⏳ Yanıt bekliyor", len(waiting_jobs)),
           ("changed", "↻ Tarihi değişenler", len(changed_jobs)),
           ("info", "ℹ️ Bilgi amaçlı", len([e for e in visible if e["id"] not in job_of]))]
with nav:
    for key, label, n in FOLDERS:
        st.button(f"{label}   {n}", key=("navon_" if ss.folder == key else "nav_") + key,
                  on_click=set_folder, args=(key,), use_container_width=True)
    labels = [f'<div class="navh">BİLGE iş kartları</div>']
    for j in sorted(jobs, key=order_key)[:9]:
        labels.append(f'<div class="navlabel"><span class="dot" style="background:{color_of[j.id]}"></span>'
                      f'<span>{esc(j.title[:22])}</span><span class="n">{len(j.members)}</span></div>')
    if method == "bilge":
        b = (f'<div class="badge-mini"><b>Eşleştirme: BİLGE</b><br>Bilge-embedding-1B · istem {settings["prompt"]} · '
             f'{linkage} · eşik {threshold:.2f}{" · GPU vektörleri" if bilge_source == "precomputed" else ""}</div>')
    elif method == "bm25":
        b = f'<div class="badge-mini bm25"><b>Eşleştirme: BM25</b><br>kelime tabanlı mod · BİLGE kullanılmıyor</div>'
    else:
        b = '<div class="badge-mini test"><b>UI TESTİ</b><br>etiketten eşleştirme, gerçek yöntem değil</div>'
    st.markdown("".join(labels) + b, unsafe_allow_html=True)

# ------------------------------------------------------------------ e-posta listesi
def in_folder(e):
    j = job_of.get(e["id"])
    f = ss.folder
    if f == "inbox":
        return True
    if f == "info":
        return j is None
    if j is None:
        return False
    return {"today": j in today_jobs, "waiting": j in waiting_jobs, "changed": j in changed_jobs}[f]


def matches(e):
    if not query:
        return True
    ql = tr_lower(query)
    j = job_of.get(e["id"])
    return ql in tr_lower(f'{e["subject"]} {e["body"]} {e["from_name"]} {e["department"]} {j.title if j else ""}')


shown = [e for e in sorted(visible, key=lambda e: e["sent_at"], reverse=True) if in_folder(e) and matches(e)]
with mid:
    with st.container(key="maillist"):
        folder_name = dict((k, l) for k, l, _ in FOLDERS)[ss.folder]
        st.markdown(f'<div class="listhead"><span class="tab">{esc(folder_name)}</span>'
                    f'<span class="sp">{len(shown)} e-posta · BİLGE ile {len(jobs)} iş kartı</span></div>',
                    unsafe_allow_html=True)
        for e in shown:
            j = job_of.get(e["id"])
            cls = ["gmrow", "read" if e["sent_at"] < "2026-12-15T08:00" else "unread"]
            if e["id"] == ss.selected:
                cls.append("sel")
            chips_ = ""
            if e["id"] == NEW_ID and ss.phase == "updated":
                cls.append("isnew")
                if ss.flash:
                    cls.append("flash")
                chips_ += '<span class="newchip">YENİ</span>'
            if j:
                c = color_of[j.id]
                chips_ += (f'<span class="jobchip" style="background:{c}1f;color:{c};border:1px solid {c}55">'
                           f'{esc(j.title[:26])}</span>')
                if j.deadline and j.deadline.day == TODAY and j.deadline.at:
                    chips_ += f'<span class="dlchip">{j.deadline.clock()}</span>'
            snippet = esc(e["body"][:120])
            with st.container(key=f"row_{e['id']}"):
                st.markdown(f'<div class="{" ".join(cls)}"><span class="cb"></span><span class="star">☆</span>'
                            f'<span class="snd">{esc(e["from_name"])}</span>'
                            f'<span class="mid">{chips_}<span class="sbj">{esc(e["subject"])}</span>'
                            f'<span class="snip"> - {snippet}</span></span>'
                            f'<span class="tm">{hhmm(e["sent_at"]).replace("Dün ", "")}</span></div>',
                            unsafe_allow_html=True)
                st.button("aç", key=f"open_{e['id']}", on_click=select_mail, args=(e["id"],))
        if not shown:
            st.markdown('<div class="empty" style="margin:14px">Bu klasörde e-posta yok.</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ sağ panel: kart + e-posta
with side:
    with st.container(key="sidepanel"):
        sel = BY_ID.get(ss.selected)
        sj = job_of.get(ss.selected) if sel else None
        if sj:
            st.markdown('<div class="panelh">İş kartı · BİLGE</div>', unsafe_allow_html=True)
            render_featured(sj, ss.flash and bool(sj.history))
        elif sel:
            st.markdown('<div class="panelh">Bilgi amaçlı e-posta · iş kartı yok</div>', unsafe_allow_html=True)
        if sel:
            marks = {}
            if sj:
                for f in ([sj.title_evidence] if sj.title_evidence else []) + \
                         [ev for d in sj.deps for ev in d.evidence + d.blockers]:
                    if f.email_id == sel["id"]:
                        marks[f.sentence] = "plain"
                key_ev = sj.change_evidence or sj.deadline
                if key_ev and key_ev.email_id == sel["id"]:
                    marks[key_ev.sentence] = "key"
            text = esc(sel["body"])
            for sent, kind in marks.items():
                s_ = esc(sent)
                text = text.replace(s_, f'<mark class="{kind}">{s_}</mark>')
            st.markdown(f'<div class="mailview"><div class="mh">{esc(sel["subject"])}</div>'
                        f'<div class="meta">{esc(sel["from_name"])} · {esc(sel["department"])} · {hhmm(sel["sent_at"])}</div>'
                        f'{text}</div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ sesli asistan
SPEECH_FILE = Path(__file__).resolve().parent.parent / "results" / "assistant" / "demo_speech.json"
if ss.voice_on and ss.pending_speech:
    speech = json.loads(SPEECH_FILE.read_text(encoding="utf-8")) if SPEECH_FILE.exists() else {}
    rec = speech.get(ss.pending_speech)
    if rec:
        from gip.assistant.voice import cached
        audio = cached(rec["text"])
        ss.last_speech = {"text": rec["text"], "audio": str(audio) if audio else None, "source": rec.get("source"),
                          "kind": ss.pending_speech, "fresh": True}
    else:
        ss.last_speech = {"text": "Konuşma metni henüz üretilmedi: python scripts/assistant_demo.py", "audio": None,
                          "source": None, "kind": ss.pending_speech, "fresh": True}
    ss.pending_speech = None
if ss.voice_on and ss.last_speech:
    ls_ = ss.last_speech
    who_ = "Sabah özeti" if ls_["kind"] == "sabah_ozeti" else "Yeni e-posta"
    note = "" if ls_["audio"] else " · ses dosyası yok"
    st.markdown(f'<div class="speech" lang="tr"><div class="speech-h">🎙️ Asistan · {who_}'
                f'<span class="ai">Yapay zekâ sesi{note}</span></div>{esc(ls_["text"])}</div>', unsafe_allow_html=True)
    if ls_["audio"] and ls_.get("fresh"):
        with st.container(key="voice_audio"):
            st.audio(ls_["audio"], autoplay=True)
    ls_["fresh"] = False

ss.flash = False
