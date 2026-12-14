"""GPU'lu makinede BİR KEZ çalışır; tüm deneylerin ham ölçümlerini üretir.

    python scripts/extract_bilge.py            # ~1-3 dk (RTX 4050), ilk koşuda model indirme hariç

Üretilenler (hepsi repoya girer; böylece analiz GPU'suz makinede de yeniden üretilebilir):
  results/embeddings/bilge_vectors.npz   istem başına L2-normalize e-posta vektörleri (maskeli + maskesiz)
  results/embeddings/bilge_layers.npz    katman katman ortalama havuzlama, havuzlama varyantları, temel model
  results/extract/tokenizers.json        BİLGE + karşılaştırma tokenizer'ları (E3, E7)
  results/extract/status.json            her adımın durumu (başarısız adım skor üretmez)
  results/manifest.json                  donanım, sürümler, model revizyonu, süreler

Model kartı: https://huggingface.co/BILGEM-AI/Bilge-embedding-1B
"""
from __future__ import annotations

import argparse
import json
import platform
import re
import sys
import time
import traceback
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

import numpy as np  # noqa: E402

from gip.engine import load_emails  # noqa: E402
from gip.matchers import BILGE_MODEL_ID, match_text, text_sha  # noqa: E402

OUT_EMB = ROOT / "results" / "embeddings"
OUT_EXT = ROOT / "results" / "extract"
PROMPTS = ["sts", "clustering", "document", "query"]
COMPARE_TOKENIZERS = {
    "BERTurk": "dbmdz/bert-base-turkish-cased",
    "GPT-2": "openai-community/gpt2",
    "Qwen2.5": "Qwen/Qwen2.5-0.5B",
    "XLM-R": "FacebookAI/xlm-roberta-base",
}
HARD_WORDS = ["onaylayabilir", "çektik", "Tedarikçi", "revize", "14.00'e", "TLP-2026-0931",
              "imzalamanız", "varsayımlarını", "uygunsuzluk", "değerlendirmesi"]
PHRASES = ["onaylayabilir misin", "14.00'e çektik", "Tedarikçi B'nin", "revize fiyat teklifi",
           "TLP-2026-0931", "imzalamanız gerekiyor"]

status: dict[str, str] = {}


def step(name):
    def wrap(fn):
        def run(*a, **k):
            t0 = time.perf_counter()
            try:
                out = fn(*a, **k)
                status[name] = f"ok ({time.perf_counter() - t0:.1f} s)"
                print(f"[ok] {name}")
                return out
            except Exception as exc:  # her adım bağımsız: biri düşerse diğerleri sürer
                status[name] = f"HATA: {type(exc).__name__}: {str(exc).splitlines()[0][:300]}"
                print(f"[HATA] {name}: {exc}")
                traceback.print_exc()
                return None
        return run
    return wrap


def ver(pkg):
    try:
        return version(pkg)
    except PackageNotFoundError:
        return None


def words_of(text):
    return re.findall(r"[\wçğıöşüÇĞİÖŞÜ'’.-]+", text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dtype", default="auto", help="auto | bfloat16 | float16 | float32")
    ap.add_argument("--skip-base", action="store_true", help="E1 temel model karşılaştırmasını atla")
    ap.add_argument("--skip-tokenizers", action="store_true", help="E7 karşılaştırma tokenizer'larını atla")
    args = ap.parse_args()

    import torch
    from sentence_transformers import SentenceTransformer

    OUT_EMB.mkdir(parents=True, exist_ok=True)
    OUT_EXT.mkdir(parents=True, exist_ok=True)
    _, emails = load_emails()
    extras = json.loads((ROOT / "data" / "scenario_extra.json").read_text(encoding="utf-8"))["emails"]
    allm = emails + extras
    ids = [e["id"] for e in allm]
    masked = [match_text(e) for e in allm]
    raw = [f"{e['subject']}. {e['body']}" for e in allm]

    cuda = torch.cuda.is_available()
    if args.dtype == "auto":
        dtype = torch.bfloat16 if cuda and torch.cuda.is_bf16_supported() else torch.float32
    else:
        dtype = getattr(torch, args.dtype)
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model_id": BILGE_MODEL_ID, "dtype": str(dtype).replace("torch.", ""),
        "python": platform.python_version(), "os": f"{platform.system()} {platform.release()}",
        "cpu": platform.processor(), "cuda": cuda,
        "gpu": torch.cuda.get_device_name(0) if cuda else None,
        "gpu_total_mib": round(torch.cuda.get_device_properties(0).total_memory / 2**20) if cuda else None,
        "versions": {p: ver(p) for p in ("torch", "transformers", "sentence-transformers", "huggingface-hub",
                                         "numpy", "scikit-learn")},
        "n_emails": len(emails), "n_scenario_extra": len(extras),
    }
    try:
        import psutil
        manifest["ram_total_gib"] = round(psutil.virtual_memory().total / 2**30, 1)
    except Exception:
        pass

    @step("model_bilgisi")
    def model_info():
        from huggingface_hub import HfApi
        info = HfApi().model_info(BILGE_MODEL_ID)
        manifest["model_revision"] = info.sha
        base = getattr(info.card_data, "base_model", None) if info.card_data else None
        manifest["base_model_from_card"] = base
        manifest["license_from_card"] = getattr(info.card_data, "license", None) if info.card_data else None
    model_info()

    t0 = time.perf_counter()
    # Ağırlıkları doğrudan GPU'ya yükle: Windows'ta önce RAM'e eşleme yapınca küçük disk belleği
    # dosyasıyla "os error 1455" alınabiliyor.
    mkw = {"dtype": dtype, "low_cpu_mem_usage": True}
    if cuda:
        mkw["device_map"] = "cuda"
    model = SentenceTransformer(BILGE_MODEL_ID, trust_remote_code=True, model_kwargs=mkw)
    if cuda:
        torch.cuda.synchronize()
    manifest["load_seconds"] = round(time.perf_counter() - t0, 2)
    manifest["max_seq_length"] = model.max_seq_length
    manifest["prompts"] = dict(model.prompts)
    manifest["modules"] = [type(m).__name__ for m in model]
    pool = next((m for m in model if type(m).__name__ == "Pooling"), None)
    manifest["pooling"] = ({k: v for k, v in pool.get_config_dict().items()} if pool is not None else None)
    print(f"Model yüklendi: {manifest['load_seconds']} s · {model.device} · {manifest['dtype']}")

    vectors = {"ids": np.array(ids), "masked__sha": np.array([text_sha(e, True) for e in allm]),
               "raw__sha": np.array([text_sha(e, False) for e in allm])}

    @step("istem_vektorleri")
    def prompt_vectors():
        for p in PROMPTS:
            if p not in model.prompts:
                status[f"istem_{p}"] = "modelde yok"
                continue
            v = model.encode(masked, prompt_name=p, batch_size=8, normalize_embeddings=True,
                             convert_to_numpy=True, show_progress_bar=False)
            vectors[f"masked__{p}"] = v.astype("float32")
        v = model.encode(raw, prompt_name="clustering", batch_size=8, normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False)
        vectors["raw__clustering"] = v.astype("float32")
        manifest["embedding_dim"] = int(v.shape[1])
    prompt_vectors()
    np.savez_compressed(OUT_EMB / "bilge_vectors.npz", **vectors)

    @step("hiz_olcumu")
    def speed():
        model.encode(masked[:2], prompt_name="clustering", batch_size=1, show_progress_bar=False)
        if cuda:
            torch.cuda.reset_peak_memory_stats()
        times = []
        for t in masked[:28]:
            if cuda:
                torch.cuda.synchronize()
            s = time.perf_counter()
            model.encode([t], prompt_name="clustering", batch_size=1, show_progress_bar=False)
            if cuda:
                torch.cuda.synchronize()
            times.append(time.perf_counter() - s)
        manifest["encode_ms_per_email_mean"] = round(1000 * float(np.mean(times)), 2)
        manifest["encode_ms_per_email_median"] = round(1000 * float(np.median(times)), 2)
        if cuda:
            manifest["gpu_peak_allocated_mib"] = round(torch.cuda.max_memory_allocated() / 2**20)
    speed()

    layers = {"ids": np.array(ids), "masked__sha": vectors["masked__sha"]}
    tok = model.tokenizer

    @step("katmanlar_ve_havuzlama")
    def hidden_states():
        tr = model[0].auto_model
        prompt = model.prompts.get("clustering", "")
        n_prompt = len(tok(prompt, add_special_tokens=False)["input_ids"]) if prompt else 0
        per_layer, first, last, mean_all, mean_noprompt = [], [], [], [], []
        dev = model.device
        with torch.inference_mode():
            for text in masked:
                enc = tok(prompt + text, return_tensors="pt", truncation=True,
                          max_length=model.max_seq_length).to(dev)
                out = tr(**enc, output_hidden_states=True)
                hs = out.hidden_states
                m = enc["attention_mask"][0].bool()
                per_layer.append(torch.stack([h[0][m].float().mean(0) for h in hs]).cpu().numpy())
                last_h = hs[-1][0][m].float()
                first.append(last_h[0].cpu().numpy())
                last.append(last_h[-1].cpu().numpy())
                mean_all.append(last_h.mean(0).cpu().numpy())
                # Özel başlangıç belirteci + istem belirteçleri dışarıda bırakılarak
                skip = n_prompt + (1 if tok.bos_token_id is not None and enc["input_ids"][0][0] == tok.bos_token_id else 0)
                mean_noprompt.append(last_h[skip:].mean(0).cpu().numpy() if last_h.shape[0] > skip else last_h.mean(0).cpu().numpy())
        L = np.stack(per_layer, axis=1)  # [katman+1, N, D]
        layers["layers_mean"] = L.astype("float16")
        layers["pool_first"] = np.stack(first).astype("float32")
        layers["pool_last"] = np.stack(last).astype("float32")
        layers["pool_mean"] = np.stack(mean_all).astype("float32")
        layers["pool_mean_noprompt"] = np.stack(mean_noprompt).astype("float32")
        st_vec = vectors.get("masked__clustering")
        if st_vec is not None:
            def cos(a, b):
                a = a / np.linalg.norm(a, axis=1, keepdims=True)
                return float(np.mean(np.sum(a * b, axis=1)))
            manifest["pooling_check"] = {
                "cos_mean_all_vs_sentence_transformers": round(cos(layers["pool_mean"], st_vec), 6),
                "cos_mean_noprompt_vs_sentence_transformers": round(cos(layers["pool_mean_noprompt"], st_vec), 6),
            }
        manifest["n_layers"] = int(L.shape[0] - 1)
    hidden_states()

    tokinfo = {"words": HARD_WORDS, "phrases": PHRASES, "tokenizers": {}}

    def tok_report(name, t, model_id):
        def pieces(s):
            ids_ = t.encode(s, add_special_tokens=False)
            return [t.decode([i]) for i in ids_]
        n_tok = sum(len(t.encode(x, add_special_tokens=False)) for x in raw)
        n_words = sum(len(words_of(x)) for x in raw)
        return {"model_id": model_id, "vocab_size": len(t), "total_tokens": n_tok, "total_words": n_words,
                "fertility": round(n_tok / n_words, 3),
                "per_email": [len(t.encode(x, add_special_tokens=False)) for x in raw[:len(emails)]],
                "words": {w: pieces(w) for w in HARD_WORDS}, "phrases": {p: pieces(p) for p in PHRASES}}

    @step("tokenizer_bilge")
    def tok_bilge():
        r = tok_report("BİLGE", tok, BILGE_MODEL_ID)
        r["per_email_masked"] = [len(tok.encode(x, add_special_tokens=False)) for x in masked[:len(emails)]]
        tokinfo["tokenizers"]["BİLGE"] = r
    tok_bilge()

    if not args.skip_tokenizers:
        from transformers import AutoTokenizer
        for name, mid in COMPARE_TOKENIZERS.items():
            @step(f"tokenizer_{name}")
            def one(name=name, mid=mid):
                tokinfo["tokenizers"][name] = tok_report(name, AutoTokenizer.from_pretrained(mid), mid)
            one()
    (OUT_EXT / "tokenizers.json").write_text(json.dumps(tokinfo, ensure_ascii=False, indent=1), encoding="utf-8")

    if not args.skip_base:
        @step("temel_model")
        def base_model():
            from transformers import AutoModel, AutoTokenizer
            base = manifest.get("base_model_from_card")
            if isinstance(base, list):
                base = base[0] if base else None
            if not base:
                raise RuntimeError("Model kartında base_model alanı yok; temel model kimliği doğrulanamadı.")
            btok = AutoTokenizer.from_pretrained(base, trust_remote_code=True)
            kw = {"device_map": "cuda"} if cuda else {}
            bmodel = AutoModel.from_pretrained(base, trust_remote_code=True, dtype=dtype,
                                               low_cpu_mem_usage=True, **kw).eval()
            if not cuda:
                bmodel = bmodel.to(model.device)
            out = []
            with torch.inference_mode():
                for text in masked:
                    enc = btok(text, return_tensors="pt", truncation=True, max_length=2048).to(model.device)
                    h = bmodel(**enc).last_hidden_state[0][enc["attention_mask"][0].bool()].float().mean(0)
                    out.append((h / h.norm()).cpu().numpy())
            layers["base_mean"] = np.stack(out).astype("float32")
            manifest["base_model_id"] = base
            try:
                from huggingface_hub import HfApi
                manifest["base_model_revision"] = HfApi().model_info(base).sha
            except Exception:
                pass
            del bmodel
            if cuda:
                torch.cuda.empty_cache()
        base_model()

    np.savez_compressed(OUT_EMB / "bilge_layers.npz", **layers)
    manifest["status"] = status
    (OUT_EXT / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "results" / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, default=str),
                                                    encoding="utf-8")
    print("\nDurum:")
    for k, v in status.items():
        print(f"  {k:28s} {v}")


if __name__ == "__main__":
    main()
