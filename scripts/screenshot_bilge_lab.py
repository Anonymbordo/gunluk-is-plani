"""Gerçek tarayıcıda laboratuvar skorlarını/grafiklerini denetler, PNG kaydeder."""
import argparse
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8501")
    args = parser.parse_args()
    out = ROOT / "docs/screenshots"
    out.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as p:
        chrome = os.environ.get("CHROME")
        if not chrome and os.name == "nt":
            chrome = "C:/Program Files/Google/Chrome/Application/chrome.exe"
        browser = p.chromium.launch(**({"executable_path": chrome} if chrome else {}))
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page.goto(args.url.rstrip("/") + "/BILGE_Laboratuvari")
        page.get_by_text("BİLGE hazır", exact=False).wait_for(timeout=180000)
        page.get_by_role("button", name="BİLGE ile karşılaştır", exact=True).click()
        custom_metric = page.get_by_role("tabpanel", name="İki metni karşılaştır").get_by_test_id("stMetricValue")
        custom_metric.wait_for(timeout=60000)
        custom_score = custom_metric.inner_text()
        page.screenshot(path=str(out / "bilge_laboratuvari.png"), full_page=True)
        page.get_by_role("tab", name="Demo e-postaları").click()
        page.get_by_role("button", name="E-postaları karşılaştır", exact=True).click()
        demo_metric = page.get_by_role("tabpanel", name="Demo e-postaları").get_by_test_id("stMetricValue")
        demo_metric.wait_for(timeout=60000)
        demo_score = demo_metric.inner_text()
        page.screenshot(path=str(out / "bilge_laboratuvari_demo.png"), full_page=True)
        page.get_by_role("tab", name="Analiz grafikleri").click()
        page.get_by_text("Gold gruplara göre sıralı BİLGE kosinüs matrisi", exact=True).wait_for()
        assert page.get_by_test_id("stException").count() == 0
        page.screenshot(path=str(out / "bilge_laboratuvari_grafikler.png"), full_page=True)
        result = {"custom_score": custom_score, "demo_score": demo_score,
                  "graphics": "histogram ve matris görüntülendi", "exception_count": 0}
        (out / "bilge_laboratuvari_check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    main()
