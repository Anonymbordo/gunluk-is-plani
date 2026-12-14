"""Ana demo ekranından bağımsız, gerçek BİLGE deney sayfası."""
import html
import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gip.engine import load_emails, load_settings
from gip.matchers import BilgeMatcher, match_text
from gip.text import mask_for_matching
from gip.bilge_runtime import load_model

st.set_page_config(page_title="BİLGE Laboratuvarı", page_icon="🔬", layout="wide",
                   initial_sidebar_state="collapsed")
st.title("BİLGE Laboratuvarı")
st.caption("Türkçe metinlerde anlamsal benzerlik · Bilge-embedding-1B")
st.page_link("app.py", label="← Günlük İş Planı'na dön")


try:
    with st.spinner("BİLGE yükleniyor…"):
        model, model_lock = load_model()
except Exception:
    st.error("BİLGE yüklenemedi")
    st.info("Model erişimini, hf auth login oturumunu ve requirements-bilge.txt kurulumunu kontrol edin. Skor üretilmedi.")
    st.stop()

settings = load_settings("bilge")
analysis = settings["tuned"]
prompt = settings["prompt"] or "clustering"
st.success(f"BİLGE hazır · {model.device} · istem: {prompt}")
if not analysis:
    st.warning("Dev ölçümü bulunamadı. Önce scripts/run_all.ps1 (ya da evaluate.py) çalıştırın. Eşik yorumu gösterilmeyecek.")
threshold = st.number_input("Benzerlik eşiği (yalnız bu sayfa)", min_value=-1.0, max_value=1.0,
                            value=float(settings["threshold"]) if analysis else 0.0,
                            step=0.01, format="%.4f", disabled=not bool(analysis))
if analysis:
    st.caption(f"Başlangıç eşiği yalnız dev setinde seçildi: {settings['threshold']:.4f}. Skor bir olasılık değildir; "
               "BİLGE'de rastgele iki iş e-postası bile yüksek benzerlik alır (anizotropi, teknik analiz E9).")


@st.cache_resource(show_spinner="Karşılaştırma tokenizer'ı yükleniyor…")
def other_tokenizer(model_id):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(model_id)


COLORS = ["#CDE8E4", "#F6DEC6", "#E3DAF5", "#D6E4F7", "#F5D3DA", "#DDEBC9"]


def token_html(tok, text):
    ids = tok.encode(text, add_special_tokens=False)
    parts = [html.escape(tok.decode([i])).replace(" ", "␣") or "∅" for i in ids]
    spans = "".join(f'<span style="background:{COLORS[k % len(COLORS)]};padding:2px 3px;margin:1px;'
                    f'border-radius:4px;display:inline-block;font-family:ui-monospace,monospace">{p}</span>'
                    for k, p in enumerate(parts))
    return len(ids), spans


def score(text_a, text_b):
    if not text_a.strip() or not text_b.strip():
        st.warning("İki metni de doldurun.")
        return
    texts = [mask_for_matching(text_a), mask_for_matching(text_b)]
    limit = min(8192, model.max_seq_length)
    if any(len(model.tokenizer((model.prompts[prompt] + t).strip(), truncation=False)["input_ids"]) > limit for t in texts):
        st.warning(f"Metin, istemle birlikte {limit} token sınırını aşıyor. Daha kısa parçalara ayırın.")
        return
    try:
        with model_lock, st.spinner("Metinler kodlanıyor…"):
            v = model.encode(texts, prompt_name=prompt, normalize_embeddings=True,
                             convert_to_numpy=True, show_progress_bar=False)
        value = float(v[0] @ v[1])
    except Exception:
        st.error("BİLGE kodlama başarısız; skor üretilmedi.")
        return
    st.metric("BİLGE kosinüs benzerliği", f"{value:.4f}")
    if analysis:
        st.info("Eşiğin üstünde: aynı iş olabilir" if value >= threshold else "Eşiğin altında: farklı iş")
    st.caption("Firma adı ve referans maskelemesi uygulanır. Ana uygulamanın firma/numara ayırma kuralları bu yoruma dahil değildir.")


custom, demo, tokens, charts = st.tabs(["İki metni karşılaştır", "Demo e-postaları", "Tokenizer", "Analiz grafikleri"])
with custom:
    with st.form("custom_compare"):
        left, right = st.columns(2)
        a = left.text_area("Birinci metin", "Toplantı salonunun kliması çalışmıyor.", height=140)
        b = right.text_area("İkinci metin", "Görüşme odasında soğutma arızası var.", height=140)
        submitted = st.form_submit_button("BİLGE ile karşılaştır", type="primary")
    if submitted:
        score(a, b)
with demo:
    emails = load_emails()[1]
    by_id = {e["id"]: e for e in emails}
    ids = list(by_id)
    with st.form("demo_compare"):
        left, right = st.columns(2)
        label = lambda i: f"{i} · {by_id[i]['subject']}"
        a_id = left.selectbox("Birinci e-posta", ids, index=ids.index("e09"), format_func=label)
        b_id = right.selectbox("İkinci e-posta", ids, index=ids.index("e17"), format_func=label)
        submitted = st.form_submit_button("E-postaları karşılaştır", type="primary")
    if submitted:
        left, right = st.columns(2)
        left.write(by_id[a_id]["body"])
        right.write(by_id[b_id]["body"])
        score(match_text(by_id[a_id]), match_text(by_id[b_id]))
with tokens:
    text = st.text_area("Metin", "Tedarikçi B teklifinin son onay saatini bugün 14.00'e çektik; onaylayabilir misin?",
                        height=100)
    other = st.selectbox("Karşılaştırma tokenizer'ı", ["dbmdz/bert-base-turkish-cased", "openai-community/gpt2",
                                                       "Qwen/Qwen2.5-0.5B", "FacebookAI/xlm-roberta-base"])
    left, right = st.columns(2)
    n, spans = token_html(model.tokenizer, text)
    left.markdown(f"**BİLGE** · {n} belirteç · {len(text.split())} kelime")
    left.markdown(spans, unsafe_allow_html=True)
    try:
        n2, spans2 = token_html(other_tokenizer(other), text)
        right.markdown(f"**{other}** · {n2} belirteç")
        right.markdown(spans2, unsafe_allow_html=True)
    except Exception as exc:
        right.warning(f"Tokenizer yüklenemedi: {type(exc).__name__}")
    st.caption("Her renkli kutu bir belirteç; ␣ boşluk karakteridir. Ayrıntılı karşılaştırma: teknik analiz E3 ve E7.")
with charts:
    st.caption("Küçük ve kurgusal veri seti (28 e-posta). Kaynak: scripts/run_all.ps1 → docs/teknik_analiz.md")
    for filename, caption in [("e9_geometri.png", "E9 · Skor dağılımı ve anizotropi"),
                              ("e4_istemler.png", "E4 · İstemlere göre benzerlik"),
                              ("e8_katmanlar.png", "E8 · Katman katman ayrım gücü"),
                              ("e7_tokenizer_fertility.png", "E7 · Tokenizer karşılaştırması"),
                              ("e6_izdusum.png", "E6 · Embedding uzayının izdüşümü")]:
        figure = ROOT / "docs/figures" / filename
        if figure.exists():
            st.image(str(figure), caption=caption, width="stretch")
        else:
            st.info(f"Grafik henüz üretilmedi ({filename}): scripts/run_all.ps1")
st.markdown("[Built with Bilge](https://bilge.gov.tr/license)")
