"""Tüm grafikler için tek tema: aynı palet, aynı yazı tipi, bulgu başlığı ve not satırı."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

# Renk körlüğüne uygun, her grafikte sabit anlam taşıyan palet
BILGE = "#0F766E"      # BİLGE (camgöbeği-yeşil)
BM25 = "#B45309"       # BM25 (kehribar)
BASE = "#6D28D9"       # temel model / karşılaştırma
POS = "#0F766E"        # aynı iş çiftleri
NEG = "#9CA3AF"        # farklı iş çiftleri
INK = "#14213D"
MUTED = "#5B6478"
GRID = "#E5E1D8"
BG = "#FBFAF7"
ACCENT = "#C2410C"
CATEGORICAL = ["#0F766E", "#B45309", "#6D28D9", "#1D4ED8", "#BE123C", "#4D7C0F", "#0E7490",
               "#A16207", "#7C3AED", "#9F1239", "#15803D", "#1E40AF", "#C2410C", "#374151",
               "#0369A1", "#854D0E", "#86198F"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*", "h", "<", ">", "p", "8", "d", "H", "o", "s"]

NOTE = "Veri: 28 kurgusal Türkçe e-posta (dev 13 / test 15) · Model: BILGEM-AI/Bilge-embedding-1B"


def _font():
    names = {f.name for f in font_manager.fontManager.ttflist}
    for cand in ("Inter", "Segoe UI", "DejaVu Sans"):
        if cand in names:
            return cand
    return "sans-serif"


def apply():
    plt.rcParams.update({
        "font.family": _font(), "font.size": 10.5, "axes.titlesize": 13, "axes.titleweight": "bold",
        "axes.labelsize": 10.5, "axes.labelcolor": INK, "axes.edgecolor": "#CFC9BD", "axes.linewidth": 0.8,
        "axes.facecolor": BG, "figure.facecolor": "white", "axes.grid": True, "grid.color": GRID,
        "grid.linewidth": 0.7, "axes.axisbelow": True, "xtick.color": MUTED, "ytick.color": MUTED,
        "text.color": INK, "legend.frameon": False, "axes.spines.top": False, "axes.spines.right": False,
        "savefig.dpi": 170, "savefig.bbox": "tight",
    })


def finish(fig, title: str, note: str = NOTE, subtitle: str | None = None):
    """Grafiğin üstüne tek cümlelik bulgu başlığı, altına veri/model notu yazar."""
    h = fig.get_size_inches()[1]
    top = 1 + (0.42 if subtitle else 0.12) / h
    fig.text(0.01, top, title, ha="left", va="bottom", fontsize=13.5, fontweight="bold", color=INK)
    if subtitle:
        fig.text(0.01, top - 0.06 / h, subtitle, ha="left", va="top", fontsize=10, color=MUTED)
    fig.text(0.01, -0.12 / h, note, ha="left", va="top", fontsize=8.5, color=MUTED)


apply()
