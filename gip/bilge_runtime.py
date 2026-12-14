"""Deney sayfalarının paylaştığı tek model ve GPU erişim kilidi."""
import threading

import streamlit as st

from .matchers import BilgeMatcher


@st.cache_resource
def load_model():
    return BilgeMatcher().load(), threading.Lock()
