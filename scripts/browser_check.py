"""Optional browser QA, run with Playwright and pypdf in a separate test environment."""

from pathlib import Path
import tempfile
from playwright.sync_api import sync_playwright, expect
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
with sync_playwright() as runner, tempfile.TemporaryDirectory() as temp:
    chrome = runner.chromium.launch(channel="chrome", headless=True)
    page = chrome.new_page(viewport={"width": 1400, "height": 950})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:8501", wait_until="domcontentloaded")
    expect(page.get_by_text("Aggregate A/E", exact=True)).to_be_visible(timeout=30000)
    for view, marker in [
        ("Experience study", "Aggregate A/E"),
        ("Term pricing", "Annual gross premium"),
        ("In-force valuation", "Base liability"),
        ("Portfolio risk", "Gross expected shortfall"),
        ("Risk register", "Overdue actions"),
    ]:
        page.get_by_text(view, exact=True).first.click()
        expect(page.get_by_text(marker, exact=True)).to_be_visible(timeout=30000)
        print("Browser view", view, "visible:", marker)
        if view == "Term pricing":
            expect(page.get_by_text("$304.58", exact=True)).to_be_visible()
            age = page.get_by_role("spinbutton", name="Issue age (nearest birthday)")
            age.fill("45")
            age.press("Enter")
            expect(page.get_by_text("$304.58", exact=True)).to_have_count(
                0, timeout=15000
            )
        if view == "Risk register":
            page.get_by_text("Update a risk or action", exact=True).click()
            expect(
                page.get_by_role("button", name="Save record", exact=True)
            ).to_be_visible()
    assert not errors, errors
    for name in ["actuarial-report", "risk-briefing"]:
        page.goto((root / "report" / (name + ".html")).as_uri())
        page.emulate_media(media="print")
        target = Path(temp) / (name + ".pdf")
        page.pdf(path=str(target), prefer_css_page_size=True, print_background=True)
        pages = PdfReader(target).pages
        print(name, "print pages", len(pages))
        assert (
            (5 <= len(pages) <= 8)
            if name == "actuarial-report"
            else (1 <= len(pages) <= 2)
        )
        assert all(p.extract_text().strip() for p in pages)
    chrome.close()
print("PASS · headless Chrome with isolated profile")
