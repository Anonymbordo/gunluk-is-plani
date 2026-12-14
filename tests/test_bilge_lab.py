"""Laboratuvar gerçek model yüklenemezse skor gösteremez."""
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from gip.matchers import BilgeUnavailable


def test_lab_model_failure_has_no_scores():
    page = Path(__file__).resolve().parents[1] / "pages/1_BILGE_Laboratuvari.py"
    # AppTest tek sayfa çalıştırır; multipage bağlantısı gerçek tarayıcıda sınanır.
    with patch("streamlit.page_link"), patch(
        "gip.matchers.BilgeMatcher.load", side_effect=BilgeUnavailable("test: unavailable")
    ):
        app = AppTest.from_file(str(page)).run(timeout=30)
    assert not app.exception
    assert [e.value for e in app.error] == ["BİLGE yüklenemedi"]
    assert not app.metric
    assert not app.number_input
