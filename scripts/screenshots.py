"""Ana akışı tarayıcıda dener ve ekran görüntüsü alır (Playwright).

    python scripts/screenshots.py --url http://localhost:8501 --tag bm25

Her çözünürlükte: açılış → 'Yeni e-postayı göster' → 'Kaynağı göster' → 'Demoyu sıfırla'.
Başlık, saat ve düğmelerin görünür alanda olduğunu ve metinlerin kesilmediğini denetler.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
CHECK_JS = """
(sel) => {
  const vw = innerWidth, vh = innerHeight; const out = [];
  for (const [name, css] of Object.entries(sel)) {
    const els = [...document.querySelectorAll(css)];
    if (!els.length) { out.push({name, found:false}); continue; }
    const el = els[0]; const r = el.getBoundingClientRect();
    out.push({name, found:true, text: el.innerText.slice(0,60),
      inViewport: r.top >= 0 && r.left >= 0 && r.bottom <= vh && r.right <= vw,
      clipped: el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1,
      fontPx: parseFloat(getComputedStyle(el).fontSize), box:[Math.round(r.left),Math.round(r.top),Math.round(r.right),Math.round(r.bottom)]});
  }
  out.push({name:'pageScroll', docH: document.querySelector('[data-testid="stMain"]')?.scrollHeight, vh});
  return out;
}
"""
SELECTORS = {
    "baslik": ".topbar h1", "yontem": ".method", "kart_basligi": ".st-key-card_main .card-title",
    "son_saat": ".st-key-card_main .big", "durum": ".st-key-card_main .st .val",
    "btn_yeni": ".st-key-btn_new button", "btn_sifirla": ".st-key-btn_reset button",
    "btn_kaynak": ".st-key-card_main div[class*='st-key-src_'] button",
    "degisim": ".st-key-card_main .change", "takip": ".st-key-card_main .follow",
    "yeni_eposta": ".mail.isnew",
}


def wait_ready(page):
    page.wait_for_selector(".topbar h1", timeout=60000)
    page.wait_for_timeout(1200)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8501/")
    ap.add_argument("--tag", default="bm25")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"),
                                    args=["--no-sandbox"])
        for w, h in [(1280, 720), (1920, 1080)]:
            page = browser.new_page(viewport={"width": w, "height": h})
            page.goto(args.url)
            wait_ready(page)
            res = {}
            page.screenshot(path=OUT / f"{args.tag}_{w}x{h}_1_baslangic.png")
            res["1_baslangic"] = page.evaluate(CHECK_JS, SELECTORS)
            page.click(".st-key-btn_new button")
            page.wait_for_selector(".mail.isnew", timeout=30000)
            page.wait_for_timeout(700)
            page.screenshot(path=OUT / f"{args.tag}_{w}x{h}_2_guncelleme.png")
            res["2_guncelleme"] = page.evaluate(CHECK_JS, SELECTORS)
            page.click(".st-key-card_main div[class*='st-key-src_'] button")
            page.wait_for_selector(".mail.src", timeout=30000)
            page.wait_for_timeout(800)
            page.screenshot(path=OUT / f"{args.tag}_{w}x{h}_3_kaynak.png")
            res["3_kaynak"] = page.evaluate(CHECK_JS, {**SELECTORS, "kanit": "mark.key"})
            page.click(".st-key-btn_reset button")
            page.wait_for_timeout(1500)
            res["4_sifirla"] = {"yeni_eposta_var": page.locator(".mail.isnew").count(),
                                "son_saat": page.locator(".st-key-card_main .big").first.inner_text()}
            report[f"{w}x{h}"] = res
            page.close()
        browser.close()
    (OUT / f"{args.tag}_check.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for size, res in report.items():
        print("==", size)
        for step, items in res.items():
            if isinstance(items, dict):
                print(" ", step, items)
                continue
            bad = [i for i in items if i.get("found") and (not i.get("inViewport") or i.get("clipped"))]
            missing = [i["name"] for i in items if i.get("found") is False]
            info = {i["name"]: i.get("text", "")[:30] for i in items if i.get("name") in ("son_saat", "durum", "degisim", "takip")}
            print(" ", step, "eksik:", missing, "| sorunlu:", [(b["name"], b["box"], b["clipped"]) for b in bad], "|", info,
                  "| sayfa yüksekliği:", items[-1])


if __name__ == "__main__":
    main()
