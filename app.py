"""Günlük İş Planı — Türkçe iş e-postalarından günlük iş planı (Streamlit prototipi).

Çalıştırma:  streamlit run app.py
Ana ekran: kurgusal demo günü (video akışı). Kendi Gmail e-postaların: "Gmail İş Planı" sayfası.
BİLGE deneyleri: "BİLGE Laboratuvarı" sayfası.
"""
import runpy
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if st.session_state.get("screen_context") != "demo":
    for key in ("phase", "flash", "source_job", "overrides", "view"):
        st.session_state.pop(key, None)
    st.session_state.screen_context = "demo"
runpy.run_path(str(ROOT / "gip/demo_screen.py"), run_name="__main__")
