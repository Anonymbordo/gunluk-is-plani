"""LinkedIn carousel'i: 1080x1350 dikey PNG'ler + docs/linkedin/carousel.pdf (en fazla 8 sayfa).

    python scripts/experiments/linkedin.py

Sayılar yalnızca results/ altındaki ölçümlerden gelir. Ölçülmemiş bir sayı yerine görünür
"[ölçülmedi]" yer tutucusu basılır.
"""
from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import style  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from style import plt  # noqa: E402

RES = ROOT / "results"
OUT = ROOT / "docs" / "linkedin"
REPO = "github.com/Anonymbordo/gunluk-is-plani"
W, H, DPI = 7.2, 9.0, 150  # 1080 x 1350 piksel
MISSING = "[ölçülmedi]"


def load(name):
    p = RES / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


EXP = load("experiments.json").get("experiments", {})
HARD = load("experiments.json").get("hard_cases", [])
REP = {m: load(f"{m}_report.json") for m in ("bilge", "bm25")}
SET = load("thresholds.json")


def num(x, n=2):
    return MISSING if x is None else f"{x:.{n}f}"


def slide(page, total, headline, sub=None):
    fig = plt.figure(figsize=(W, H), dpi=DPI)
    fig.patch.set_facecolor("#FBFAF7")
    hl = textwrap.wrap(headline, 30)
    fig.text(0.07, 0.94, "\n".join(hl), fontsize=25, fontweight="bold",
             color=style.INK, va="top", linespacing=1.15)
    if sub:
        fig.text(0.07, 0.94 - 0.052 * len(hl) - 0.025, "\n".join(textwrap.wrap(sub, 58)), fontsize=12.5, color=style.MUTED, va="top",
                 linespacing=1.35)
    fig.text(0.07, 0.035, "Günlük İş Planı · Built with Bilge", fontsize=10, color=style.MUTED)
    fig.text(0.93, 0.035, f"{page}/{total}", fontsize=10, color=style.MUTED, ha="right")
    fig.text(0.07, 0.06, "28 kurgusal Türkçe e-posta (dev 13 / test 15) · BILGEM-AI/Bilge-embedding-1B",
             fontsize=8.5, color=style.MUTED)
    return fig


def card(fig, x, y, w, h, top, title, body, color=style.INK, fc="white"):
    ax = fig.add_axes([x, y, w, h])
    ax.set_axis_off()
    ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, fc=fc, ec="#DDD7CB", lw=1.2))
    ax.text(0.04, 0.82, top, fontsize=10, color=style.MUTED, transform=ax.transAxes)
    ax.text(0.04, 0.58, title, fontsize=13, fontweight="bold", color=color, transform=ax.transAxes)
    ax.text(0.04, 0.33, "\n".join(textwrap.wrap(body, 52)), fontsize=10.5, color=style.INK, va="top",
            transform=ax.transAxes)


def s1(p, t):
    fig = slide(p, t, "Bir teklifin onay saati 16.00'dan 14.00'e çekildi.",
                "Onayı bekleten belge başka bir e-postadaydı. BİLGE bu mesajları birleştirip yöneticinin önüne "
                "doğru işi, doğru saatle koyabilir mi?")
    card(fig, 0.07, 0.52, 0.86, 0.12, "08.12 · Satın Alma · Teklif değerlendirmesi", "İstek + son saat 16.00",
         "“Tedarikçi B'nin teklifini bugün 16.00'ya kadar onaylayabilir misin?”")
    card(fig, 0.07, 0.385, 0.86, 0.12, "08.34 · Finans · Eksik revizyon", "Bağımlılık: revize teklif",
         "“Tedarikçi B'nin revize fiyat teklifi henüz gelmedi.”")
    card(fig, 0.07, 0.25, 0.86, 0.12, "08.51 · Satın Alma · Saat güncellemesi", "Son saat değişikliği",
         "“Tedarikçi B teklifinin son onay saatini bugün 14.00'e çektik.”")
    card(fig, 0.07, 0.105, 0.86, 0.12, "Tek iş kartı", "Tedarikçi B teklifini onayla · 16.00 → 14.00",
         "Durum: Revize teklif bekleniyor · Önerilen takip 13.00 · her bilginin kaynak cümlesi kartta",
         color=style.BILGE, fc="#EAF4F2")
    return fig


def s2(p, t):
    th_b, th_m = SET.get("bilge", {}).get("threshold"), SET.get("bm25", {}).get("threshold")
    fig = slide(p, t, "Kelimeler farklı, iş aynı.",
                "Üç konu başlığı da farklı. Kelime sayan BM25 bağı kuramıyor; BİLGE anlamdan kuruyor. "
                "Çizgiler, her yöntemin dev setinde seçilen eşiği.")
    rows = HARD[:5]
    for k, (meth, th, col, lab) in enumerate([("bilge", th_b, style.BILGE, "BİLGE (kosinüs)"),
                                               ("bm25", th_m, style.BM25, "BM25 (normalize)")]):
        ax = fig.add_axes([0.47, 0.46 - k * 0.29, 0.46, 0.2])
        vals = [r.get(meth) for r in rows]
        names = [("✓ " if r["same_job"] else "✗ ") + "\n".join(textwrap.wrap(r["case"].split(" (")[0], 22)) for r in rows]
        ax.barh(range(len(rows))[::-1], [v or 0 for v in vals], color=[col if r["same_job"] else style.NEG for r in rows])
        if th is not None:
            ax.axvline(th, color=style.INK, ls="--", lw=1.2)
            ax.text(th, len(rows) - 0.4, f" eşik {th:.2f}", fontsize=9)
        ax.set_yticks(range(len(rows))[::-1], names, fontsize=10)
        ax.set_title(lab, loc="left", fontsize=12.5, pad=10)
        for i, v in enumerate(vals):
            ax.text((v or 0) + 0.01, len(rows) - 1 - i, num(v), va="center", fontsize=8.5)
        ax.set_xlim(0, 1.05)
    fig.text(0.07, 0.11, "✓ aynı iş · ✗ farklı iş (aynı firma ya da farklı talep no). "
                         "Farklı iş çiftlerini numara ve firma kuralları ayırıyor.", fontsize=9.5, color=style.MUTED)
    return fig


def s3(p, t):
    e = EXP.get("E7", {})
    fig = slide(p, t, "Türkçe'yi kaç parçaya bölüyor?",
                "Aynı 28 e-postayı farklı modellerin tokenizer'larıyla böldük. Kelime başına daha az belirteç: "
                "daha kısa dizi, daha az maliyet.")
    if "tokenizers" not in e:
        fig.text(0.07, 0.5, MISSING, fontsize=20, color=style.ACCENT)
        return fig
    tk = e["tokenizers"]
    order = sorted(tk, key=lambda n: tk[n]["fertility"])
    ax = fig.add_axes([0.25, 0.4, 0.68, 0.24])
    ax.barh(order[::-1], [tk[n]["fertility"] for n in order[::-1]],
            color=[style.BILGE if n == "BİLGE" else style.NEG for n in order[::-1]])
    for i, n in enumerate(order[::-1]):
        ax.text(tk[n]["fertility"] + 0.03, i, f"{tk[n]['fertility']:.2f}", va="center", fontsize=10)
    ax.set_xlabel("kelime başına belirteç")
    word = "onaylayabilir"
    y = 0.33
    fig.text(0.07, y, f"“{word}” nasıl bölünüyor?", fontsize=13, fontweight="bold")
    for n in order:
        y -= 0.04
        pieces = e["words"][n].get(word, [])
        fig.text(0.07, y, n, fontsize=10.5, color=style.MUTED)
        fig.text(0.27, y, "  ·  ".join(x.strip() or "␣" for x in pieces), fontsize=11)
    return fig


def s4(p, t):
    e = EXP.get("E8", {})
    fig = slide(p, t, "Anlam hangi katmanda kuruluyor?",
                "Her Transformer katmanının çıktısından ayrı embedding çıkardık ve 'aynı iş / farklı iş' ayrımını ölçtük.")
    if "dev_auc" not in e:
        fig.text(0.07, 0.5, MISSING, fontsize=20, color=style.ACCENT)
        return fig
    ax = fig.add_axes([0.12, 0.2, 0.8, 0.45])
    d = e["dev_auc"]
    ax.plot(range(len(d)), d, color=style.BILGE, lw=3, marker="o", ms=5)
    b = e["best_layer_dev"]
    ax.scatter([b], [d[b]], s=180, facecolor="none", edgecolor=style.ACCENT, lw=2.5, zorder=5)
    ax.annotate(f"en iyi: katman {b} ({d[b]:.2f})", (b, d[b]), xytext=(-10, -40), textcoords="offset points",
                fontsize=11, ha="right", arrowprops=dict(arrowstyle="-", color=style.ACCENT))
    ax.set_xlabel("katman (0 = belirteç gömmeleri)")
    ax.set_ylabel("ROC-AUC (dev)")
    return fig


def s5(p, t):
    e = EXP.get("E9", {})
    fig = slide(p, t, "Her şey birbirine benziyor (ve bu normal).",
                "Embedding uzayında rastgele iki e-postanın benzerliği bile yüksek: anizotropi. "
                "Bu yüzden eşik modele özgü ve tek başına yetmiyor.")
    if "mean_cos" not in e:
        fig.text(0.07, 0.5, MISSING, fontsize=20, color=style.ACCENT)
        return fig
    img = plt.imread(ROOT / "docs" / "figures" / "e9_geometri.png")
    ax = fig.add_axes([0.05, 0.17, 0.9, 0.5])
    ax.imshow(img)
    ax.set_axis_off()
    fig.text(0.07, 0.13, f"Ortalama kosinüs {e['mean_cos']:.2f} · aynı iş en düşük {e['pos_min']:.2f} · "
                         f"farklı iş en yüksek {e['neg_max']:.2f}", fontsize=11)
    return fig


def s6(p, t):
    b, m = REP.get("bilge", {}), REP.get("bm25", {})
    fig = slide(p, t, "Sonuç: aynı kurallar, farklı eşleştirme.",
                "Numara, firma ve istek kuralları iki yönteme de aynı uygulandı. Eşik yalnızca dev setinde seçildi; "
                "sayılar ayrı test setinden.")
    ax = fig.add_axes([0.07, 0.3, 0.86, 0.38])
    ax.set_axis_off()
    rows = [["", "BİLGE", "BM25"]]
    for k, lab in (("precision", "Precision"), ("recall", "Recall"), ("f1", "F1")):
        rows.append([lab, num(b.get("test_metrics", {}).get(k)), num(m.get("test_metrics", {}).get(k))])

    def sc(r):
        return f"{sum(c['sonuc'] == 'GEÇTİ' for c in r['scenario'])}/{len(r['scenario'])}" if r.get("scenario") else MISSING
    rows.append(["Senaryo kontrolleri", sc(b), sc(m)])
    e1 = EXP.get("E1", {})
    if "embedding" in e1:
        rows.append(["Dev AUC: embedding / temel", f"{e1['embedding']['auc_dev']:.2f}", f"{e1['base']['auc_dev']:.2f} (temel)"])
    tb = ax.table(cellText=rows, cellLoc="center", loc="upper center", colWidths=[0.44, 0.28, 0.28])
    tb.auto_set_font_size(False)
    tb.set_fontsize(13)
    tb.scale(1, 2.6)
    for (r, c), cell in tb.get_celld().items():
        cell.set_edgecolor("#DDD7CB")
        if r == 0:
            cell.set_text_props(fontweight="bold", color="white")
            cell.set_facecolor(style.INK if c == 0 else (style.BILGE if c == 1 else style.BM25))
    fig.text(0.07, 0.2, "\n".join(textwrap.wrap(
        f"BİLGE ayarı: istem '{b.get('prompt', MISSING)}', {b.get('linkage', MISSING)} bağlantı, eşik "
        f"{num(b.get('threshold'), 3)}. Yanlış birleştirmeler ve tüm adaylar repoda raporlu.", 70)),
        fontsize=10, color=style.MUTED, va="top")
    return fig


def s7(p, t):
    fig = slide(p, t, "Bu sonuçlar neyi kanıtlamıyor?")
    items = ["28 e-posta, tek kurum, tek alan: küçük ve kurgusal bir veri seti.",
             "E-postaları ve etiketleri aynı kişi yazdı; gerçek bir posta kutusu değil.",
             "Son tarih ve bağımlılık çıkarımı kural tabanlı; başka ifade kalıplarını kaçırabilir.",
             "Eşitlik kuralı test ablasyonu görüldükten sonra yazıldı; bağımsız doğrulama için yeni bir kör test seti gerekir.",
             "Tek model ailesiyle denendi."]
    y = 0.72
    for it in items:
        lines = textwrap.wrap(it, 50)
        fig.text(0.07, y, "—", fontsize=14, color=style.BILGE, fontweight="bold", va="top")
        fig.text(0.12, y, "\n".join(lines), fontsize=13.5, va="top", linespacing=1.3)
        y -= 0.04 + 0.033 * len(lines)
    return fig


def s8(p, t):
    fig = slide(p, t, "Kod, veri ve tüm deneyler açık.",
                "Tek komutla yeniden üretilebilir: değerlendirme, 9 deney, grafikler ve bu sayfalar.")
    fig.text(0.07, 0.55, REPO, fontsize=17, fontweight="bold", color=style.BILGE)
    fig.text(0.07, 0.47, "\n".join([
        "• Streamlit demo: gelen kutusu → iş kartları",
        "• BİLGE Laboratuvarı: benzerlik ve tokenizer",
        "• Teknik analiz: tokenizer, havuzlama, katmanlar,",
        "  istemler, kümeleme, geometri",
        "• BİLGE'yi kendi projende kullanma rehberi"]), fontsize=13, va="top", linespacing=1.6)
    fig.text(0.07, 0.2, "Built with Bilge · BILGEM-AI/Bilge-embedding-1B (TÜBİTAK BİLGEM)\n"
                        "Bilge Community License 1.0", fontsize=11, color=style.MUTED, linespacing=1.5)
    return fig


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    slides = [s1, s2, s3, s4, s5, s6, s7, s8]
    with PdfPages(OUT / "carousel.pdf") as pdf:
        for k, fn in enumerate(slides, 1):
            fig = fn(k, len(slides))
            fig.savefig(OUT / f"{k:02d}_{fn.__name__}.png", dpi=DPI)
            pdf.savefig(fig)
            plt.close(fig)
    print(f"{len(slides)} sayfa → {OUT}")


if __name__ == "__main__":
    main()
