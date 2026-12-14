"""Ana Gmail tasarımının gerçek tarayıcı kontrolü; görüntüler özeldir."""
import json
import argparse
import os
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8502")
    args = parser.parse_args()
    out = ROOT / ".private/screenshots"
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe"))
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(args.url.rstrip("/") + "/")
        page.locator(".topbar h1").wait_for(timeout=300000)
        assert page.get_by_test_id("stException").count() == 0
        assert page.locator(".method.bilge").count() == 1
        expect(page.locator(".mail")).to_have_count(20, timeout=30000)
        assert page.get_by_role("button", name="Yeni e-postayı göster", exact=True).count() == 0
        page.screenshot(path=str(out / "gmail_ana_ekran.png"), full_page=True)
        page.get_by_text("Benzer e-postalar", exact=True).click()
        page.locator(".st-key-card_group_1").wait_for()
        page.screenshot(path=str(out / "gmail_ana_gruplar.png"), full_page=True)
        assert page.get_by_test_id("stException").count() == 0
        result = {"real_emails": page.locator(".mail").count(), "group_cards": page.locator('[class*="st-key-card_group_"]').count(), "exceptions": 0}
        (out / "main_check.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
        browser.close()


if __name__ == "__main__":
    main()
