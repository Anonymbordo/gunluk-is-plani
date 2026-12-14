"""E1–E9 deneyleri: GPU gerekmez; scripts/extract_bilge.py ve scripts/evaluate.py çıktılarını okur.

    python scripts/experiments/run_experiments.py

Çıktılar:
  results/experiments.json   tüm sayılar (raporlardaki her sayı buradan gelir)
  docs/figures/*.png         repo grafikleri
  docs/teknik_analiz.md      "Ders bağlantısı → Hipotez → Yöntem → Sonuç (dev) → Sonuç (test) → Yorum → Sınırlama"

Kurallar: her seçim (eşik, istem, katman) yalnızca dev setinde yapılır; test yalnızca raporlanır.
Bir girdi yoksa ilgili deney "çalıştırılamadı" diye işaretlenir ve sayı üretilmez.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import style  # noqa: E402
from style import plt  # noqa: E402

from gip.engine import email_meta, group_emails, load_emails, predicted_pairs  # noqa: E402
from gip.matchers import BM25Matcher, match_text, text_sha  # noqa: E402
from gip.text import tokenize_for_bm25, tr_lower  # noqa: E402
from scripts.evaluate import gold_pairs, prf, select_threshold  # noqa: E402

RES = ROOT / "results"
FIG = ROOT / "docs" / "figures"
WARN = "> Küçük ve kurgusal veri seti (28 e-posta; dev 13 / test 15). Sonuçlar eğilim gösterir, genelleme iddiası taşımaz."
HARD_CASES = [("e09", "e17", "Aynı iş, az ortak kelime (Teklif değerlendirmesi ↔ Eksik revizyon)"),
              ("e09", "e28", "Aynı iş, farklı konu (Teklif değerlendirmesi ↔ Saat güncellemesi)"),
              ("e06", "e10", "Aynı iş, eş anlamlı anlatım (klima arızası ↔ B-204 soğutma)"),
              ("e09", "e23", "Aynı firma, farklı iş (Tedarikçi B teklif ↔ bakım sözleşmesi)"),
              ("e02", "e16", "Benzer konu, farklı talep no (TLP-0931 ↔ TLP-0944)")]

# ------------------------------------------------------------------ veri
_, EMAILS = load_emails()
BY_ID = {e["id"]: e for e in EMAILS}
GOLD = json.loads((ROOT / "data/labels/gold_groups.json").read_text(encoding="utf-8"))
DEV = [BY_ID[i] for g in GOLD["dev"].values() for i in g]
TEST = [BY_ID[i] for g in GOLD["test"].values() for i in g]
GDEV, GTEST = gold_pairs(GOLD["dev"]), gold_pairs(GOLD["test"])
GROUP_OF = {i: g for split in ("dev", "test") for g, ms in GOLD[split].items() for i in ms}
SETTINGS = json.loads((RES / "thresholds.json").read_text(encoding="utf-8")) if (RES / "thresholds.json").exists() else {}
OUT: dict = {"experiments": {}}


def load_npz(name):
    p = RES / "embeddings" / name
    if not p.exists():
        return None
    d = np.load(p, allow_pickle=False)
    ids = [str(i) for i in d["ids"]]
    shas = [str(s) for s in d["masked__sha"]]
    for e in EMAILS:  # vektörler bu metinlere ait mi? değilse kullanma
        if e["id"] not in ids or shas[ids.index(e["id"])] != text_sha(e, True):
            raise SystemExit(f"{name}: vektörler güncel e-posta metinleriyle eşleşmiyor ({e['id']}). "
                             "scripts/extract_bilge.py'yi yeniden çalıştırın.")
    return {k: d[k] for k in d.files}, ids


VEC = load_npz("bilge_vectors.npz")
LAY = load_npz("bilge_layers.npz")
TOK = json.loads((RES / "extract/tokenizers.json").read_text(encoding="utf-8")) if (RES / "extract/tokenizers.json").exists() else None
MANIFEST = json.loads((RES / "manifest.json").read_text(encoding="utf-8")) if (RES / "manifest.json").exists() else {}
REPORTS = {m: json.loads((RES / f"{m}_report.json").read_text(encoding="utf-8"))
           for m in ("bilge", "bm25") if (RES / f"{m}_report.json").exists()}
PROMPT = SETTINGS.get("bilge", {}).get("prompt", "clustering")
LINKAGE = SETTINGS.get("bilge", {}).get("linkage", "single")


def as_dict(arr, ids):
    a = np.asarray(arr, dtype="float32")
    a = a / np.clip(np.linalg.norm(a, axis=1, keepdims=True), 1e-12, None)
    return {i: a[k] for k, i in enumerate(ids)}


class Vec:
    key = "bilge"

    def __init__(self, d):
        self.vec = d

    def prepare(self, emails):
        pass

    def sim(self, a, b):
        return float(self.vec[a] @ self.vec[b])


def pairs(split):
    es = DEV if split == "dev" else TEST
    gold = GDEV if split == "dev" else GTEST
    out = []
    for a, b in combinations(sorted(e["id"] for e in es), 2):
        out.append((a, b, (a, b) in gold))
    return out


def auc(vec, split):
    from sklearn.metrics import roc_auc_score
    ps = pairs(split)
    y = [int(p[2]) for p in ps]
    s = [float(vec[a] @ vec[b]) for a, b, _ in ps]
    return round(float(roc_auc_score(y, s)), 4)


def group_eval(vec, linkage=None):
    """Dev'de eşik seçimi (uygulamayla aynı protokol), test'te çift F1."""
    linkage = linkage or LINKAGE
    m = Vec(vec)
    sel = select_threshold(DEV, m, GDEV, linkage)
    test = prf(predicted_pairs(group_emails(TEST, m, sel["threshold"], linkage=linkage)), GTEST)
    return {"threshold": sel["threshold"], "dev_f1": sel["dev_f1"], "test": test}


def savefig(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, bbox_inches="tight")
    plt.close(fig)
    return f"figures/{name}"


def unavailable(key, why):
    OUT["experiments"][key] = {"status": f"çalıştırılamadı: {why}"}


# ------------------------------------------------------------------ E1 temsil modeli vs temel model
def e1():
    if not (VEC and LAY and "base_mean" in LAY[0]):
        return unavailable("E1", "temel model vektörleri yok (extract_bilge.py temel_model adımı)")
    v, ids = VEC
    emb = as_dict(v[f"masked__{PROMPT}"], ids)
    base = as_dict(LAY[0]["base_mean"], LAY[1])
    r = {"embedding": {"auc_dev": auc(emb, "dev"), "auc_test": auc(emb, "test"), **group_eval(emb)},
         "base": {"auc_dev": auc(base, "dev"), "auc_test": auc(base, "test"), **group_eval(base)},
         "base_model_id": MANIFEST.get("base_model_id")}
    fig, ax = plt.subplots(figsize=(7, 3.6))
    labels = ["Dev ROC-AUC", "Test ROC-AUC", "Test F1 (gruplama)"]
    a = [r["embedding"]["auc_dev"], r["embedding"]["auc_test"], r["embedding"]["test"]["f1"]]
    b = [r["base"]["auc_dev"], r["base"]["auc_test"], r["base"]["test"]["f1"]]
    x = np.arange(3)
    ax.bar(x - 0.18, a, 0.36, color=style.BILGE, label="Bilge-embedding-1B (temsil modeli)")
    ax.bar(x + 0.18, b, 0.36, color=style.BASE, label="Temel model, ortalama havuzlama", hatch="//", edgecolor="white")
    for i in range(3):
        ax.text(x[i] - 0.18, a[i] + 0.02, f"{a[i]:.2f}", ha="center", fontsize=9)
        ax.text(x[i] + 0.18, b[i] + 0.02, f"{b[i]:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.12)
    ax.legend(loc="lower right", fontsize=8.5)
    d = r["embedding"]["auc_dev"] - r["base"]["auc_dev"]
    style.finish(fig, f"Embedding eğitimi, aynı işi ayırt etmeyi dev'de {d:+.2f} AUC değiştiriyor")
    r["figure"] = savefig(fig, "e1_temsil_vs_temel.png")
    OUT["experiments"]["E1"] = r


# ------------------------------------------------------------------ E2 havuzlama
def e2():
    if not LAY or "pool_mean" not in LAY[0]:
        return unavailable("E2", "havuzlama vektörleri yok")
    d, ids = LAY
    variants = {"Ortalama (tüm belirteçler)": "pool_mean", "Ortalama (istem hariç)": "pool_mean_noprompt",
                "İlk belirteç": "pool_first", "Son belirteç": "pool_last"}
    r = {"pooling_check": MANIFEST.get("pooling_check"), "pooling_config": MANIFEST.get("pooling"), "variants": {}}
    for name, key in variants.items():
        vec = as_dict(d[key], ids)
        r["variants"][name] = {"auc_dev": auc(vec, "dev"), "auc_test": auc(vec, "test"), **group_eval(vec)}
    fig, ax = plt.subplots(figsize=(7, 3.4))
    names = list(r["variants"])
    vals = [r["variants"][n]["auc_dev"] for n in names]
    cols = [style.BILGE if n.startswith("Ortalama") else style.NEG for n in names]
    ax.barh(names[::-1], vals[::-1], color=cols[::-1])
    for i, v in enumerate(vals[::-1]):
        ax.text(v + 0.01, i, f"{v:.3f}", va="center", fontsize=9)
    ax.set_xlim(0, 1.1)
    ax.set_xlabel("Dev ROC-AUC (aynı iş / farklı iş)")
    best = max(names, key=lambda n: r["variants"][n]["auc_dev"])
    style.finish(fig, f"Havuzlama: dev'de en iyi ayrım '{best}' ile")
    r["figure"] = savefig(fig, "e2_havuzlama.png")
    OUT["experiments"]["E2"] = r


# ------------------------------------------------------------------ E3 BİLGE tokenizasyonu
def e3():
    if not TOK or "BİLGE" not in TOK["tokenizers"]:
        return unavailable("E3", "tokenizer çıktısı yok")
    b = TOK["tokenizers"]["BİLGE"]
    bm = {p: tokenize_for_bm25(p) for p in TOK["phrases"]}
    r = {"fertility": b["fertility"], "total_tokens": b["total_tokens"], "total_words": b["total_words"],
         "vocab_size": b["vocab_size"], "per_email_mean": round(float(np.mean(b["per_email"])), 1),
         "per_email_max": int(max(b["per_email"])), "phrases": b["phrases"], "bm25_f5": bm}
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.hist(b["per_email"], bins=10, color=style.BILGE, edgecolor="white")
    ax.axvline(np.mean(b["per_email"]), color=style.INK, lw=1, ls="--")
    ax.set_xlabel("E-posta başına BİLGE belirteci (konu + gövde, özel belirteçsiz)")
    ax.set_ylabel("E-posta sayısı")
    style.finish(fig, f"Kelime başına {b['fertility']:.2f} belirteç; e-postalar kısa (ort. {r['per_email_mean']})")
    r["figure"] = savefig(fig, "e3_bilge_token_sayilari.png")
    OUT["experiments"]["E3"] = r


# ------------------------------------------------------------------ E4 istemler
def e4():
    if not VEC:
        return unavailable("E4", "istem vektörleri yok")
    v, ids = VEC
    rep = REPORTS.get("bilge")
    r = {"prompts": {}}
    for p in ("sts", "clustering", "document", "query"):
        key = f"masked__{p}"
        if key not in v:
            r["prompts"][p] = {"status": "modelde yok"}
            continue
        vec = as_dict(v[key], ids)
        best = None
        if rep:
            ts = [t for t in rep["trials"] if t["prompt"] == p]
            best = max(ts, key=lambda t: (t["dev_f1"], t["plateau"][1] - t["plateau"][0])) if ts else None
        ps = pairs("dev") + pairs("test")
        r["prompts"][p] = {"auc_dev": auc(vec, "dev"), "auc_test": auc(vec, "test"),
                           "dev_f1": best["dev_f1"] if best else None,
                           "pos": [float(vec[a] @ vec[b]) for a, b, y in ps if y],
                           "neg": [float(vec[a] @ vec[b]) for a, b, y in ps if not y]}
    avail = [p for p in r["prompts"] if "pos" in r["prompts"][p]]
    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    for k, p in enumerate(avail):
        d = r["prompts"][p]
        rng = np.random.default_rng(k)
        ax.scatter(k - 0.12 + rng.uniform(-0.06, 0.06, len(d["neg"])), d["neg"], s=9, color=style.NEG, alpha=.6,
                   label="farklı iş" if k == 0 else None)
        ax.scatter(k + 0.12 + rng.uniform(-0.04, 0.04, len(d["pos"])), d["pos"], s=26, color=style.POS, marker="D",
                   label="aynı iş" if k == 0 else None)
        ax.text(k, 1.02, f"dev AUC {d['auc_dev']:.2f}", ha="center", fontsize=8.5, color=style.MUTED,
                transform=ax.get_xaxis_transform())
    ax.set_xticks(range(len(avail)), [f"'{p}'" for p in avail])
    ax.set_ylabel("Kosinüs benzerliği")
    ax.legend(loc="lower left", fontsize=8.5)
    style.finish(fig, "Aynı model, farklı talimat: istem, benzerlik uzayının şeklini değiştiriyor")
    r["figure"] = savefig(fig, "e4_istemler.png")
    for p in avail:
        r["prompts"][p].pop("pos"), r["prompts"][p].pop("neg")
    r["selected"] = PROMPT
    OUT["experiments"]["E4"] = r


# ------------------------------------------------------------------ E5 embedding + sınıflandırıcı
def pair_features(vec, ps):
    X = []
    for a, b, _ in ps:
        ea, eb = BY_ID[a], BY_ID[b]
        from datetime import datetime
        dt = abs((datetime.fromisoformat(ea["sent_at"]) - datetime.fromisoformat(eb["sent_at"])).total_seconds()) / 3600
        X.append([float(vec[a] @ vec[b]), float(ea["department"] == eb["department"]), math.log1p(dt)])
    return np.array(X)


def e5():
    if not VEC:
        return unavailable("E5", "vektör yok")
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import confusion_matrix, roc_auc_score
    from sklearn.model_selection import StratifiedKFold, cross_val_predict
    v, ids = VEC
    vec = as_dict(v[f"masked__{PROMPT}"], ids)
    pdv, pts = pairs("dev"), pairs("test")
    Xd, yd = pair_features(vec, pdv), np.array([int(p[2]) for p in pdv])
    Xt, yt = pair_features(vec, pts), np.array([int(p[2]) for p in pts])
    clf = LogisticRegression(class_weight="balanced", C=1.0, max_iter=1000)
    n_pos = int(yd.sum())
    cv = StratifiedKFold(n_splits=min(3, n_pos), shuffle=True, random_state=0)
    pd_cv = cross_val_predict(clf, Xd, yd, cv=cv, method="predict_proba")[:, 1]
    clf.fit(Xd, yd)
    pt = clf.predict_proba(Xt)[:, 1]
    pred = (pt >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(yt, pred, labels=[0, 1]).ravel()
    P = tp / (tp + fp) if tp + fp else 0.0
    R = tp / (tp + fn) if tp + fn else 0.0
    rep = REPORTS.get("bilge", {}).get("test_metrics", {})
    r = {"features": ["kosinüs", "aynı departman", "log(1+saat farkı)"],
         "coef": [round(float(c), 3) for c in clf.coef_[0]],
         "dev_cv_auc": round(float(roc_auc_score(yd, pd_cv)), 4),
         "dev_cosine_auc": round(float(roc_auc_score(yd, Xd[:, 0])), 4),
         "test_auc": round(float(roc_auc_score(yt, pt)), 4), "test_cosine_auc": round(float(roc_auc_score(yt, Xt[:, 0])), 4),
         "test_pair_classifier": {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
                                  "precision": round(P, 3), "recall": round(R, 3),
                                  "f1": round(2 * P * R / (P + R), 3) if P + R else 0.0,
                                  "accuracy": round((tp + tn) / len(yt), 3)},
         "test_grouping_threshold": rep,
         "n_dev_pairs": len(yd), "n_dev_pos": n_pos, "n_test_pairs": len(yt), "n_test_pos": int(yt.sum()),
         "accuracy_all_separate": round(1 - yt.mean(), 3)}
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6), gridspec_kw={"width_ratios": [1, 1.25]})
    cm = np.array([[tn, fp], [fn, tp]])
    axes[0].imshow(cm, cmap="Greens")
    axes[0].grid(False)
    for (i, j), val in np.ndenumerate(cm):
        axes[0].text(j, i, str(val), ha="center", va="center", fontsize=14, fontweight="bold",
                     color="white" if val > cm.max() / 2 else style.INK)
    axes[0].set_xticks([0, 1], ["tahmin: ayrı", "tahmin: aynı"])
    axes[0].set_yticks([0, 1], ["gerçek: ayrı", "gerçek: aynı"])
    axes[0].set_title("Test çiftleri · lojistik regresyon", fontsize=10.5)
    names = ["Her şeye 'ayrı'", "Lojistik reg.", "Eşik + gruplama"]
    acc = [r["accuracy_all_separate"], r["test_pair_classifier"]["accuracy"], rep.get("accuracy", np.nan)]
    f1 = [0.0, r["test_pair_classifier"]["f1"], rep.get("f1", np.nan)]
    x = np.arange(3)
    axes[1].bar(x - 0.18, acc, 0.36, color=style.NEG, label="Accuracy")
    axes[1].bar(x + 0.18, f1, 0.36, color=style.BILGE, label="F1")
    for i in range(3):
        axes[1].text(x[i] - 0.18, acc[i] + 0.02, f"{acc[i]:.2f}", ha="center", fontsize=8.5)
        axes[1].text(x[i] + 0.18, f1[i] + 0.02, f"{f1[i]:.2f}", ha="center", fontsize=8.5)
    axes[1].set_xticks(x, names, fontsize=9)
    axes[1].set_ylim(0, 1.25)
    axes[1].legend(fontsize=8.5, loc="upper center", ncol=2)
    style.finish(fig, f"Accuracy yanıltıcı: hiçbir şeyi birleştirmeyen model bile {r['accuracy_all_separate']:.2f} alıyor")
    r["figure"] = savefig(fig, "e5_metrikler.png")
    OUT["experiments"]["E5"] = r


# ------------------------------------------------------------------ E6 kümeleme ve konu modelleme
STOP = set("""ve ile için bu şu bir da de mi mı mu mü ki ama veya çok daha en gibi kadar olarak olan ise her hem
sonra önce merhaba günaydın elif hanım ekte firma misin misiniz mısınız musunuz bugün yarın""".split())


def ctfidf(groups: dict[str, list[str]], top=5):
    docs = {g: " ".join(tr_lower(f"{BY_ID[i]['subject']} {BY_ID[i]['body']}") for i in ms) for g, ms in groups.items()}
    tf = {g: Counter(w for w in re.findall(r"[a-zçğıöşü]+", re.sub(r"'[a-zçğıöşü]+", "", d)) if w not in STOP and len(w) > 2)
          for g, d in docs.items()}
    avg = sum(sum(c.values()) for c in tf.values()) / len(tf)
    total = Counter()
    for c in tf.values():
        total.update(c)
    out = {}
    for g, c in tf.items():
        n = sum(c.values()) or 1
        sc = {w: (f / n) * math.log(1 + avg / total[w]) for w, f in c.items()}
        out[g] = [w for w, _ in sorted(sc.items(), key=lambda x: -x[1])[:top]]
    return out


def e6():
    if not VEC:
        return unavailable("E6", "vektör yok")
    from sklearn.cluster import HDBSCAN, AgglomerativeClustering
    from sklearn.decomposition import PCA
    v, ids = VEC
    vec = as_dict(v[f"masked__{PROMPT}"], ids)
    r = {"methods": {}}

    def clusters_to_pairs(es, labels):
        out = set()
        for (a, la), (b, lb) in combinations(zip([e["id"] for e in es], labels), 2):
            if la == lb and la != -1:
                out.add(tuple(sorted((a, b))))
        return out

    def dist(es):
        X = np.stack([vec[e["id"]] for e in es])
        return np.clip(1 - X @ X.T, 0, 2)

    # Uygulamanın yöntemi (evaluate.py raporu)
    rep = REPORTS.get("bilge")
    if rep:
        r["methods"]["Artımlı eşik (uygulama)"] = {"dev_f1": rep["dev_f1"], "test": rep["test_metrics"],
                                                    "note": f"{rep['linkage']} bağlantı, eşik {rep['threshold']}"}
    # Aglomeratif: mesafe eşiği yalnızca dev'de seçilir (metadata kuralı yok: saf kümeleme)
    best = None
    for t in np.linspace(0.05, 0.6, 111):
        lab = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                      distance_threshold=t).fit_predict(dist(DEV))
        f = prf(clusters_to_pairs(DEV, lab), GDEV)["f1"]
        if best is None or f > best[1]:
            best = (t, f)
    lab = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                  distance_threshold=best[0]).fit_predict(dist(TEST))
    r["methods"]["Aglomeratif (ortalama, kural yok)"] = {"dev_f1": best[1], "test": prf(clusters_to_pairs(TEST, lab), GTEST),
                                                          "note": f"mesafe eşiği {best[0]:.3f} (dev)"}
    lab = HDBSCAN(min_cluster_size=2, metric="precomputed", copy=True).fit_predict(dist(TEST))
    labd = HDBSCAN(min_cluster_size=2, metric="precomputed", copy=True).fit_predict(dist(DEV))
    r["methods"]["HDBSCAN (min_cluster_size=2)"] = {"dev_f1": prf(clusters_to_pairs(DEV, labd), GDEV)["f1"],
                                                    "test": prf(clusters_to_pairs(TEST, lab), GTEST),
                                                    "note": "parametre ayarı yok"}
    # 2B izdüşüm
    X = np.stack([vec[e["id"]] for e in EMAILS])
    try:
        import umap
        Y = umap.UMAP(n_neighbors=5, min_dist=0.3, metric="cosine", random_state=0).fit_transform(X)
        r["projection"] = "UMAP"
    except Exception:
        Y = PCA(n_components=2, random_state=0).fit_transform(X - X.mean(0))
        r["projection"] = "PCA"
    groups = sorted(set(GROUP_OF.values()))
    fig, ax = plt.subplots(figsize=(7.6, 5.4))
    for k, g in enumerate(groups):
        idx = [n for n, e in enumerate(EMAILS) if GROUP_OF[e["id"]] == g]
        ax.scatter(Y[idx, 0], Y[idx, 1], s=70, color=style.CATEGORICAL[k % len(style.CATEGORICAL)],
                   marker=style.MARKERS[k % len(style.MARKERS)], edgecolors="white", linewidths=0.8)
        for n in idx:
            ax.annotate(EMAILS[n]["id"], (Y[n, 0], Y[n, 1]), xytext=(4, 3), textcoords="offset points", fontsize=7.5,
                        color=style.MUTED)
    tb = {"tedarikci-b-teklif-onayi": "Tedarikçi B · teklif onayı",
          "tedarikci-b-siparis-sas-0418": "Tedarikçi B · SAS siparişi",
          "tedarikci-b-bakim-sozlesmesi": "Tedarikçi B · bakım sözleşmesi"}
    for g, label in tb.items():
        idx = [n for n, e in enumerate(EMAILS) if GROUP_OF[e["id"]] == g]
        c = Y[idx].mean(0)
        ax.annotate(label, c, xytext=(0, -22), textcoords="offset points", fontsize=8.5, fontweight="bold",
                    color=style.INK, ha="center", bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=style.GRID, alpha=0.9))
    ax.set_xticks([]), ax.set_yticks([])
    style.finish(fig, f"BİLGE uzayının {r['projection']} izdüşümü: renk ve şekil = gerçek iş grubu",
                 subtitle="Aynı tedarikçinin farklı işleri birbirine yakın düşüyor; ayrımı metadata kuralları tamamlıyor")
    r["figure_projection"] = savefig(fig, "e6_izdusum.png")
    # c-TF-IDF: uygulamanın kartları için anahtar kelimeler
    from gip.engine import build_jobs
    from datetime import datetime
    s = SETTINGS.get("bilge", {})
    g = group_emails(EMAILS, Vec(vec), s.get("threshold", 0.7), linkage=s.get("linkage", "single"))
    jobs = {j.id: j.title for j in build_jobs(EMAILS, g, datetime(2026, 12, 15, 8, 51))}
    kw = ctfidf(g.groups)
    r["cards"] = [{"card": gid, "title": jobs.get(gid, BY_ID[gid]["subject"] + " (bilgi)"), "members": ms,
                   "keywords": kw[gid]} for gid, ms in g.groups.items() if len(ms) > 1]
    OUT["experiments"]["E6"] = r


# ------------------------------------------------------------------ E7 tokenizer karşılaştırması
def e7():
    if not TOK or len(TOK["tokenizers"]) < 2:
        return unavailable("E7", "karşılaştırma tokenizer'ları yok")
    t = TOK["tokenizers"]
    names = list(t)
    r = {"tokenizers": {n: {k: t[n][k] for k in ("model_id", "vocab_size", "total_tokens", "fertility")} for n in names},
         "words": {n: t[n]["words"] for n in names}}
    fig, ax = plt.subplots(figsize=(7, 3.4))
    order = sorted(names, key=lambda n: t[n]["fertility"])
    vals = [t[n]["fertility"] for n in order]
    ax.barh(order[::-1], vals[::-1], color=[style.BILGE if n == "BİLGE" else style.NEG for n in order[::-1]])
    for i, val in enumerate(vals[::-1]):
        ax.text(val + 0.02, i, f"{val:.2f}", va="center", fontsize=9)
    ax.set_xlabel("Kelime başına belirteç (düşük = Türkçe kelimeyi daha az parçalıyor)")
    style.finish(fig, f"Aynı 28 e-posta: BİLGE {t['BİLGE']['total_tokens']} belirteç, "
                      f"en fazlası {max(t[n]['total_tokens'] for n in names)}")
    r["figure_fertility"] = savefig(fig, "e7_tokenizer_fertility.png")
    # Renkli belirteç görseli
    words = TOK["words"][:6]
    fig, ax = plt.subplots(figsize=(8.5, 0.3 * (len(names) + 1.4) * len(words) + 0.6))
    ax.axis("off")
    y = 0
    for w in words:
        ax.text(0, y, w, fontsize=11, fontweight="bold", va="center")
        y -= 1
        for n in names:
            ax.text(0.1, y, n, fontsize=9, va="center", color=style.MUTED)
            x = 1.2
            for k, piece in enumerate(t[n]["words"][w]):
                label = piece.replace(" ", "␣") or "∅"
                width = 0.16 * max(len(label), 1) + 0.25
                ax.add_patch(plt.Rectangle((x, y - 0.38), width, 0.76, color=style.CATEGORICAL[k % 6], alpha=0.22, lw=0))
                ax.text(x + width / 2, y, label, ha="center", va="center", fontsize=9)
                x += width + 0.08
            ax.text(x + 0.2, y, f"{len(t[n]['words'][w])}", fontsize=9, va="center", color=style.MUTED)
            y -= 1
        y -= 0.4
    ax.set_xlim(0, 8)
    ax.set_ylim(y, 1)
    style.finish(fig, "Zor Türkçe kelimelerin belirteçlere bölünüşü (sağdaki sayı = parça sayısı)")
    r["figure_pieces"] = savefig(fig, "e7_tokenizer_parcalari.png")
    OUT["experiments"]["E7"] = r


# ------------------------------------------------------------------ E8 katman analizi
def e8():
    if not LAY or "layers_mean" not in LAY[0]:
        return unavailable("E8", "katman vektörleri yok")
    L, ids = LAY[0]["layers_mean"].astype("float32"), LAY[1]
    dev_auc, test_auc = [], []
    for k in range(L.shape[0]):
        vec = as_dict(L[k], ids)
        dev_auc.append(auc(vec, "dev"))
        test_auc.append(auc(vec, "test"))
    best = int(np.argmax(dev_auc))
    r = {"n_layers": L.shape[0] - 1, "dev_auc": dev_auc, "best_layer_dev": best,
         "last_layer_dev": dev_auc[-1], "best_layer_test_auc": test_auc[best], "last_layer_test_auc": test_auc[-1]}
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    ax.plot(range(len(dev_auc)), dev_auc, color=style.BILGE, lw=2, marker="o", ms=3.5, label="Dev ROC-AUC")
    ax.scatter([best], [dev_auc[best]], s=90, facecolor="none", edgecolor=style.ACCENT, lw=2, zorder=5,
               label=f"dev'de en iyi: katman {best}")
    ax.scatter([len(dev_auc) - 1], [dev_auc[-1]], s=60, marker="s", color=style.INK, zorder=5, label="son katman")
    ax.set_xlabel("Katman (0 = belirteç gömmeleri)")
    ax.set_ylabel("Aynı iş / farklı iş ayrımı")
    ax.legend(fontsize=8.5, loc="lower right")
    style.finish(fig, f"Anlam derinlerde kuruluyor: AUC katman 0'da {dev_auc[0]:.2f}, katman {best}'de {dev_auc[best]:.2f}")
    r["figure"] = savefig(fig, "e8_katmanlar.png")
    OUT["experiments"]["E8"] = r


# ------------------------------------------------------------------ E9 geometri
def e9():
    if not VEC:
        return unavailable("E9", "vektör yok")
    v, ids = VEC
    X = np.stack([as_dict(v[f"masked__{PROMPT}"], ids)[e["id"]] for e in EMAILS])
    eid = [e["id"] for e in EMAILS]
    S = X @ X.T
    iu = np.triu_indices(len(eid), 1)
    same = np.array([GROUP_OF[eid[a]] == GROUP_OF[eid[b]] for a, b in zip(*iu)])
    sims = S[iu]
    Xc = X - X.mean(0)
    Xc /= np.linalg.norm(Xc, axis=1, keepdims=True)
    cen = {e["id"]: Xc[k] for k, e in enumerate(EMAILS)}
    raw = {e["id"]: X[k] for k, e in enumerate(EMAILS)}
    comp = {e["id"]: email_meta(e)[1] for e in EMAILS}
    same_company_diff = [(eid[a], eid[b], float(S[a, b])) for a, b in zip(*iu)
                         if comp[eid[a]] & comp[eid[b]] and GROUP_OF[eid[a]] != GROUP_OF[eid[b]]]
    pct = lambda x: round(float((sims < x).mean() * 100), 1)  # noqa: E731
    r = {"mean_cos": round(float(sims.mean()), 4), "min_cos": round(float(sims.min()), 4), "max_cos": round(float(sims.max()), 4),
         "p05_p95": [round(float(np.percentile(sims, 5)), 4), round(float(np.percentile(sims, 95)), 4)],
         "pos_min": round(float(sims[same].min()), 4), "neg_max": round(float(sims[~same].max()), 4),
         "auc_dev_raw": auc(raw, "dev"), "auc_test_raw": auc(raw, "test"),
         "auc_dev_centered": auc(cen, "dev"), "auc_test_centered": auc(cen, "test"),
         "same_company_diff_job": [{"a": a, "b": b, "cos": round(c, 4), "percentile": pct(c)} for a, b, c in same_company_diff]}
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    bins = np.linspace(sims.min() - 0.01, sims.max() + 0.01, 30)
    ax.hist(sims[~same], bins=bins, color=style.NEG, alpha=0.85, label=f"farklı iş ({(~same).sum()} çift)")
    ax.hist(sims[same], bins=bins, color=style.POS, alpha=0.9, label=f"aynı iş ({same.sum()} çift)")
    for a, b, c in same_company_diff:
        ax.axvline(c, color=style.BM25, lw=1, ls=":")
    if same_company_diff:
        ax.plot([], [], color=style.BM25, ls=":", label="aynı firma, farklı iş")
    ax.set_xlabel(f"Kosinüs benzerliği (istem '{PROMPT}', tüm 378 çift)")
    ax.set_ylabel("Çift sayısı")
    ax.legend(fontsize=8.5)
    style.finish(fig, f"Anizotropi: rastgele iki e-postanın benzerliği bile ortalama {r['mean_cos']:.2f}",
                 subtitle=f"Tüm çiftlerin %90'ı {r['p05_p95'][0]:.2f}–{r['p05_p95'][1]:.2f} aralığında; eşik bu yüzden modele özgü")
    r["figure"] = savefig(fig, "e9_geometri.png")
    OUT["experiments"]["E9"] = r


# ------------------------------------------------------------------ zor vakalar + maliyet
def extras():
    rows = []
    bm = BM25Matcher()
    bm.prepare(EMAILS)
    vec = as_dict(VEC[0][f"masked__{PROMPT}"], VEC[1]) if VEC else None
    rawv = as_dict(VEC[0]["raw__clustering"], VEC[1]) if VEC and "raw__clustering" in VEC[0] else None
    for a, b, desc in HARD_CASES:
        rows.append({"a": a, "b": b, "case": desc, "same_job": GROUP_OF[a] == GROUP_OF[b],
                     "bilge": round(float(vec[a] @ vec[b]), 4) if vec else None,
                     "bilge_unmasked": round(float(rawv[a] @ rawv[b]), 4) if rawv and PROMPT == "clustering" else None,
                     "bm25": round(bm.sim(a, b), 4)})
    OUT["hard_cases"] = rows
    OUT["thresholds"] = SETTINGS
    OUT["cost"] = {k: MANIFEST.get(k) for k in ("gpu", "dtype", "load_seconds", "encode_ms_per_email_mean",
                                                 "encode_ms_per_email_median", "gpu_peak_allocated_mib", "embedding_dim",
                                                 "n_layers", "max_seq_length", "model_revision")}


# ------------------------------------------------------------------ rapor
def fmt(x, n=3):
    return "—" if x is None else (f"{x:.{n}f}" if isinstance(x, float) else str(x))


def write_report():
    ex = OUT["experiments"]
    b, m = REPORTS.get("bilge"), REPORTS.get("bm25")
    L = ["# BİLGE teknik analizi", "",
         "[Kullanım rehberi](bilge_kullanim_rehberi.md) · Üretim: `scripts/run_all.ps1` (ya da `.sh`) · "
         "Ham sayılar: `results/experiments.json`, `results/*_report.json`, `results/manifest.json`", "", WARN, ""]
    # Bulgular
    L += ["## Bulgular", ""]
    bullets = []
    if b and m:
        bullets.append(f"**Gruplama (test):** BİLGE F1 {b['test_metrics']['f1']} (P {b['test_metrics']['precision']}, "
                       f"R {b['test_metrics']['recall']}) · BM25 F1 {m['test_metrics']['f1']} (P {m['test_metrics']['precision']}, "
                       f"R {m['test_metrics']['recall']}). Ana senaryo kontrolleri: BİLGE "
                       f"{sum(c['sonuc'] == 'GEÇTİ' for c in b['scenario'])}/{len(b['scenario'])}, BM25 "
                       f"{sum(c['sonuc'] == 'GEÇTİ' for c in m['scenario'])}/{len(m['scenario'])}.")
    if OUT.get("hard_cases"):
        h = OUT["hard_cases"][0]
        bullets.append(f"**Kelime örtüşmesi az, anlam aynı:** {h['case'].split('(')[1].rstrip(')')} çiftinde BİLGE "
                       f"{fmt(h['bilge'])}, BM25 {fmt(h['bm25'])} (BİLGE eşiği {fmt(SETTINGS.get('bilge', {}).get('threshold'))}).")
    if "fertility" in ex.get("E3", {}) and "tokenizers" in ex.get("E7", {}):
        t = ex["E7"]["tokenizers"]
        worst = max(t, key=lambda n: t[n]["fertility"])
        bullets.append(f"**Tokenizer:** BİLGE kelime başına {t['BİLGE']['fertility']} belirteç kullanıyor; "
                       f"{worst} {t[worst]['fertility']} ([E7](#e7)).")
    if "dev_auc" in ex.get("E8", {}):
        e = ex["E8"]
        bullets.append(f"**Katmanlar:** ayrım gücü katman 0'da AUC {e['dev_auc'][0]:.2f}, dev'de en iyi katman "
                       f"{e['best_layer_dev']} ({e['dev_auc'][e['best_layer_dev']]:.2f}), son katman {e['last_layer_dev']:.2f} ([E8](#e8)).")
    if "mean_cos" in ex.get("E9", {}):
        e = ex["E9"]
        bullets.append(f"**Geometri:** iki rastgele e-postanın ortalama benzerliği {e['mean_cos']:.2f}; aynı iş çiftlerinin "
                       f"en düşüğü {e['pos_min']:.2f}, farklı iş çiftlerinin en yükseği {e['neg_max']:.2f}. Tek eşik yetmiyor; "
                       "numara/firma/istek kuralları bu yüzden gerekli ([E9](#e9)).")
    if "embedding" in ex.get("E1", {}):
        e = ex["E1"]
        bullets.append(f"**Temsil vs temel model:** dev AUC {e['embedding']['auc_dev']:.2f} (embedding) vs "
                       f"{e['base']['auc_dev']:.2f} (temel model) ([E1](#e1)).")
    L += [f"{k + 1}. {x}" for k, x in enumerate(bullets[:6])] + [""]

    def section(key, title, course, hyp, method, body, comment, limit):
        e = ex.get(key, {})
        L.extend([f"<a id=\"{key.lower()}\"></a>", f"## {key} — {title}", "", f"**Ders bağlantısı:** {course}", "",
                  f"**Hipotez:** {hyp}", "", f"**Yöntem:** {method}", ""])
        if "status" in e:
            L.extend([f"**Sonuç:** {e['status']}", "", "---", ""])
            return
        L.extend(body(e))
        L.extend(["", f"**Yorum:** {comment(e)}", "", f"**Sınırlama:** {limit}", "", WARN, "", "---", ""])

    def fig(path):
        return [f"![]({path})", ""]

    section("E1", "Temsil modeli vs temel model", "Bölüm 1 (temsil ve üretken modeller) ve Bölüm 3 (dikkat maskesi).",
            "Nedensel maskesi kaldırılıp kontrastif eğitilen embedding modeli, aynı tabandan gelen temel modelin ortalama "
            "havuzlamasından daha iyi ayırır.",
            f"Temel model kimliği model kartının base_model alanından alındı ({ex.get('E1', {}).get('base_model_id', '—')}). "
            "Her iki model için maskeli metinlerin son katman ortalaması; aynı dev-eşik protokolü.",
            lambda e: [*fig(e["figure"]), "| Model | Dev AUC | Test AUC | Dev F1 | Test F1 |", "|---|---|---|---|---|",
                       f"| Bilge-embedding-1B | {e['embedding']['auc_dev']} | {e['embedding']['auc_test']} | {e['embedding']['dev_f1']} | {e['embedding']['test']['f1']} |",
                       f"| Temel model | {e['base']['auc_dev']} | {e['base']['auc_test']} | {e['base']['dev_f1']} | {e['base']['test']['f1']} |"],
            lambda e: "Fark, embedding eğitiminin (çift yönlü dikkat + kontrastif hedef) bu görevdeki katkısıdır. Temel model "
                      "bir sonraki belirteci tahmin etmek için eğitildiği için cümle düzeyinde benzerliğe göre düzenlenmiş bir uzay üretmez.",
            "Temel model istem almadan, nedensel dikkatle kodlandı; adil karşılaştırma için başka havuzlama türleri denenmedi.")
    section("E2", "Havuzlama", "Bölüm 3 (Transformer çıktısından tek vektöre).",
            "Ortalama havuzlama, tek belirteç (ilk/son) vektöründen daha iyi ayırır; model kartı da ortalamayı önerir.",
            "transformers ile son gizli durumlar alındı; dört havuzlama varyantı L2-normalize edildi. Ortalamanın "
            "sentence-transformers çıktısıyla aynı olduğu kosinüsle doğrulandı.",
            lambda e: [*fig(e["figure"]), f"Doğrulama (sentence-transformers ile kosinüs): `{e.get('pooling_check')}`", "",
                       "| Havuzlama | Dev AUC | Test AUC | Dev F1 | Test F1 |", "|---|---|---|---|---|",
                       *[f"| {n} | {d['auc_dev']} | {d['auc_test']} | {d['dev_f1']} | {d['test']['f1']} |" for n, d in e["variants"].items()]],
            lambda e: "Çift yönlü dikkatte her belirteç tüm metni görür; ortalama, bu bağlamsal bilgiyi tek bir belirtecin "
                      "konumuna bağlı kalmadan toplar.",
            "Tek istem ('" + PROMPT + "') ve tek veri seti.")
    section("E3", "Türkçe tokenizasyon (BİLGE)", "Bölüm 2 (belirteçler ve gömmeler).",
            "Türkçe odaklı bir tokenizer, eklemeli kelimeleri az parçaya böler.",
            "BİLGE tokenizer'ı ile konu+gövde metinleri özel belirteçsiz kodlandı. BM25'in F5 köklemesiyle karşılaştırıldı.",
            lambda e: [*fig(e["figure"]), f"Sözlük {e['vocab_size']:,} · toplam {e['total_tokens']} belirteç / {e['total_words']} kelime "
                       f"· kelime başına **{e['fertility']}** · e-posta başına ort. {e['per_email_mean']}, en çok {e['per_email_max']}.", "",
                       "| İfade | BİLGE belirteçleri | BM25 (F5) |", "|---|---|---|",
                       *[f"| {p} | {' · '.join(x.replace('|', '¦') for x in v)} | {' · '.join(e['bm25_f5'][p])} |" for p, v in e["phrases"].items()]],
            lambda e: "BM25 kökleme ile kelimeyi kırpar ve anlamı kaybeder; tokenizer ise kelimeyi alt parçalara böler, "
                      "anlamı bağlamsal gömmeler kurar.",
            "Belirteç sayısı tek başına kaliteyi göstermez.")
    section("E4", "Talimatlı embedding (istemler)", "Bölüm 2 (gömmeler) · model kartındaki istemler.",
            "Aynı model, farklı talimatla farklı bir benzerlik geometrisi üretir.",
            "Her istem için maskeli metinler kodlandı; seçim evaluate.py'de yalnızca dev F1 ile yapıldı.",
            lambda e: [*fig(e["figure"]), "| İstem | Dev AUC | Test AUC | Dev F1 (en iyi bağlantı) |", "|---|---|---|---|",
                       *[f"| {p}{' ✓' if p == e['selected'] else ''} | {d.get('auc_dev', '—')} | {d.get('auc_test', '—')} | {d.get('dev_f1', '—')} |"
                         for p, d in e["prompts"].items()]],
            lambda e: f"Uygulamada '{e['selected']}' kullanılıyor (dev seçimi). 'query' simetrik bir görevde ablasyondur; "
                      "gerçek aramada query/document asimetrisi kullanılır.",
            "Dev seti 13 e-posta; birkaç istem dev'de eşit kalabiliyor.")
    section("E5", "Embedding + sınıflandırıcı ve metrikler", "Bölüm 4 (sınıflandırma, karışıklık matrisi, accuracy'nin yetersizliği).",
            "Kosinüse ek öznitelikler (departman, zaman farkı) ayrımı artırır; accuracy bu dengesiz görevde yanıltıcıdır.",
            "Çift öznitelikleri: kosinüs, aynı departman, log(1+saat farkı). Lojistik regresyon (class_weight=balanced), "
            "dev'de katmanlı çapraz doğrulama, test'te rapor.",
            lambda e: [*fig(e["figure"]), f"Dev çiftleri {e['n_dev_pairs']} (pozitif {e['n_dev_pos']}) · test {e['n_test_pairs']} (pozitif {e['n_test_pos']}).", "",
                       f"- Dev AUC: kosinüs {e['dev_cosine_auc']} · lojistik regresyon (ÇD) {e['dev_cv_auc']}",
                       f"- Test AUC: kosinüs {e['test_cosine_auc']} · lojistik regresyon {e['test_auc']}",
                       f"- Test (0.5 eşiği): P {e['test_pair_classifier']['precision']}, R {e['test_pair_classifier']['recall']}, "
                       f"F1 {e['test_pair_classifier']['f1']}, accuracy {e['test_pair_classifier']['accuracy']}",
                       f"- Her çifte 'ayrı' diyen model: accuracy **{e['accuracy_all_separate']}**, F1 0",
                       f"- Katsayılar: {dict(zip(e['features'], e['coef']))}"],
            lambda e: "Pozitif çift oranı çok düşük; bu yüzden F1, precision ve recall raporlanıyor. Sınıflandırıcı küçük veride "
                      "ezberlemeye açık, bu yüzden uygulamada eşik + kurallar korunuyor.",
            f"Dev'de yalnızca {e5_pos()} pozitif çift var; katsayılar kararsızdır.")
    section("E6", "Kümeleme ve konu modelleme", "Bölüm 5 (kümeleme, c-TF-IDF / BERTopic mantığı).",
            "Saf kümeleme (kural yok), aynı firmanın farklı işlerini ayırmakta zorlanır; metadata kuralları bunu tamamlar.",
            "Aynı vektörlerle aglomeratif (ortalama bağlantı, mesafe eşiği dev'de) ve HDBSCAN; uygulamanın artımlı yöntemiyle "
            "aynı çift metrikleri. Kartlar için c-TF-IDF anahtar kelimeleri.",
            lambda e: [*fig(e["figure_projection"]), "| Yöntem | Dev F1 | Test P | Test R | Test F1 | Not |", "|---|---|---|---|---|---|",
                       *[f"| {n} | {d['dev_f1']} | {d['test']['precision']} | {d['test']['recall']} | {d['test']['f1']} | {d['note']} |"
                         for n, d in e["methods"].items()], "", "**c-TF-IDF anahtar kelimeleri (uygulamanın kartları):**", "",
                       "| Kart başlığı (kural tabanlı) | E-postalar | c-TF-IDF ilk 5 |", "|---|---|---|",
                       *[f"| {c['title']} | {', '.join(c['members'])} | {', '.join(c['keywords'])} |" for c in e["cards"]]],
            lambda e: "İzdüşüm, aynı tedarikçinin işlerinin uzayda yakın düştüğünü gösteriyor: anlamsal benzerlik iş kimliğiyle aynı şey değil.",
            "İzdüşüm 2B'ye indirgeme olduğundan mesafeleri bozar; nicel karşılaştırma tablodaki metriklerle yapılmalı.")
    section("E7", "Tokenizer karşılaştırması", "Bölüm 2 (farklı modellerin tokenizer'larının aynı metni bölüşü).",
            "Türkçe odaklı BİLGE ve BERTurk, İngilizce ağırlıklı GPT-2'den daha az parçayla böler.",
            "Aynı 28 e-posta (konu+gövde), özel belirteçsiz; her parça ayrı ayrı decode edildi.",
            lambda e: [*fig(e["figure_fertility"]), *fig(e["figure_pieces"]), "| Tokenizer | Model | Sözlük | Toplam belirteç | Kelime başına |",
                       "|---|---|---|---|---|", *[f"| {n} | `{d['model_id']}` | {d['vocab_size']:,} | {d['total_tokens']} | {d['fertility']} |"
                                                 for n, d in e["tokenizers"].items()]],
            lambda e: "Daha az parça; daha kısa diziler, daha düşük maliyet ve kelime anlamının daha az bölünmesi demektir.",
            "Sözlük boyutları farklı; parça sayısı tek başına model kalitesini belirlemez.")
    section("E8", "Katman katman analiz", "Bölüm 3 (Transformer bloklarının üst üste temsili zenginleştirmesi).",
            "Aynı işi ayırma gücü katmanlar boyunca artar; son katman en iyi olmayabilir.",
            "output_hidden_states ile her katmanın ortalama havuzlanmış vektörü; dev ROC-AUC. Uygulama son katmanı kullanmaya devam eder.",
            lambda e: [*fig(e["figure"]), f"Katman sayısı {e['n_layers']} · dev'de en iyi katman {e['best_layer_dev']} "
                       f"(dev AUC {e['dev_auc'][e['best_layer_dev']]:.3f}, test AUC {e['best_layer_test_auc']:.3f}) · "
                       f"son katman dev {e['last_layer_dev']:.3f}, test {e['last_layer_test_auc']:.3f}."],
            lambda e: "Alt katmanlar daha çok yüzeysel/sözcüksel bilgi taşır; anlamsal benzerlik orta ve üst katmanlarda belirginleşir.",
            "Katman vektörleri istem dahil tüm belirteçlerin ortalaması; tek veri seti.")
    section("E9", "Embedding uzayının geometrisi", "Bölüm 2 ve 5 (gömme uzayı, benzerlik ölçüleri).",
            "Benzerlikler dar bir aralığa sıkışır (anizotropi); ortalama vektörü çıkarmak ayrımı değiştirebilir.",
            "Tüm 378 çiftin kosinüs dağılımı; gelen kutusu ortalaması çıkarılıp (mean-centering) yeniden normalize edildi.",
            lambda e: [*fig(e["figure"]), f"- Ortalama kosinüs {e['mean_cos']} · aralık {e['min_cos']}–{e['max_cos']} · %5–%95: {e['p05_p95']}",
                       f"- Aynı iş en düşük {e['pos_min']} · farklı iş en yüksek {e['neg_max']}",
                       f"- AUC (ham → merkezlenmiş): dev {e['auc_dev_raw']} → {e['auc_dev_centered']} · test {e['auc_test_raw']} → {e['auc_test_centered']}",
                       "- Aynı firma, farklı iş çiftleri: " + ", ".join(f"{x['a']}–{x['b']} {x['cos']} (%{x['percentile']} dilim)"
                                                                     for x in e["same_company_diff_job"])],
            lambda e: "Mutlak skor değil sıralama anlamlı; eşik modele ve isteme özgüdür. Örtüşen dağılımlar, numara, firma ve "
                      "'ayrı son tarihli istek' kurallarının neden gerektiğini açıklar.",
            "Merkezleme gelen kutusuna bağlıdır; uygulamada kullanılmadı.")
    # Zor vakalar, maliyet, sınırlamalar
    if OUT.get("hard_cases"):
        L += ["## Zor vakalar", "", "| Vaka | Çift | Aynı iş? | BİLGE | BİLGE (maskesiz) | BM25 |", "|---|---|---|---|---|---|"]
        L += [f"| {h['case']} | {h['a']}–{h['b']} | {'evet' if h['same_job'] else 'hayır'} | {fmt(h['bilge'])} | "
              f"{fmt(h['bilge_unmasked'])} | {fmt(h['bm25'])} |" for h in OUT["hard_cases"]]
        L += ["", f"Eşikler (dev): BİLGE {fmt(SETTINGS.get('bilge', {}).get('threshold'))}, "
                  f"BM25 {fmt(SETTINGS.get('bm25', {}).get('threshold'))}. Skor ölçekleri yöntemler arasında karşılaştırılamaz.", ""]
    c = OUT.get("cost", {})
    if c.get("gpu") or c.get("load_seconds"):
        L += ["## Maliyet", "", f"{c.get('gpu') or 'CPU'} · {c.get('dtype')} · model yükleme {c.get('load_seconds')} s · "
              f"e-posta başına {c.get('encode_ms_per_email_mean')} ms (medyan {c.get('encode_ms_per_email_median')}) · "
              f"GPU tepe {c.get('gpu_peak_allocated_mib')} MiB · boyut {c.get('embedding_dim')} · katman {c.get('n_layers')} · "
              f"model revizyonu `{c.get('model_revision')}`", ""]
    L += ["## Sınırlamalar", "",
          "- Küçük ve kurgusal veri: 28 e-posta, tek kurum, tek alan (tedarik zinciri), tek dil.",
          "- Etiketleri ve e-postaları aynı kişi yazdı; gerçek posta kutusundaki dağılımı temsil etmez.",
          "- Alan çıkarımı (son tarih, bağımlılık) kural tabanlıdır; başka ifade kalıplarında kaçırabilir.",
          "- Eşitlik kuralları (plato genişliği) test ablasyonu görüldükten sonra yazıldı; bağımsız bir doğrulama için "
          "yeni, kör yazılmış bir test seti gerekir.",
          "- Tek model ailesi; başka Türkçe embedding modelleriyle karşılaştırma yapılmadı.", ""]
    (ROOT / "docs" / "teknik_analiz.md").write_text("\n".join(L), encoding="utf-8")


def e5_pos():
    return OUT["experiments"].get("E5", {}).get("n_dev_pos", "?")


def main():
    for fn in (e1, e2, e3, e4, e5, e6, e7, e8, e9, extras):
        try:
            fn()
            print(f"[ok] {fn.__name__}")
        except Exception as exc:  # bir deney düşerse diğerleri sürer; sayı uydurulmaz
            import traceback
            traceback.print_exc()
            unavailable(fn.__name__.upper(), f"{type(exc).__name__}: {exc}")
            print(f"[HATA] {fn.__name__}: {exc}")
    (RES / "experiments.json").write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    write_report()
    print("docs/teknik_analiz.md yazıldı.")


if __name__ == "__main__":
    main()
