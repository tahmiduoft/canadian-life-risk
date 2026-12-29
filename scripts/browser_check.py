"""Optional browser QA, run with Playwright and pypdf in a separate test environment."""

from pathlib import Path
import tempfile
from playwright.sync_api import sync_playwright, expect
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
with sync_playwright() as runner, tempfile.TemporaryDirectory() as temp:
    chrome = runner.chromium.launch(channel="chrome", headless=True)
    errors = []
    expect.set_options(timeout=15000)
    for scheme in ("light", "dark"):
        page = chrome.new_page(
            viewport={"width": 1400, "height": 950}, color_scheme=scheme
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://127.0.0.1:8501")
        expect(page.get_by_text("Aggregate A/E", exact=True)).to_be_visible(
            timeout=30000
        )
        contrast = page.locator("h1").evaluate(
            """e => {
            const rgb=s=>s.match(/[.\d]+/g).slice(0,3).map(Number);
            const luminance=s=>rgb(s).map(i=>i/255).map(v=>v<=0.04045?v/12.92:((v+.055)/1.055)**2.4)
                                 .reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
            let parent=e; while(parent && getComputedStyle(parent).backgroundColor==='rgba(0, 0, 0, 0)') parent=parent.parentElement;
            const f=luminance(getComputedStyle(e).color),b=luminance(getComputedStyle(parent).backgroundColor);
            return (Math.max(f,b)+.05)/(Math.min(f,b)+.05)
        }"""
        )
        assert contrast >= 4.5, (scheme, contrast)
        page.get_by_role("button", name="Filter experience").click()
        page.get_by_role("combobox", name="Sex class").click()
        page.get_by_role("option", name="Female", exact=True).click()
        page.keyboard.press("Escape")
        expect(page.get_by_text("13,033,159", exact=True)).to_have_count(0)
        page.get_by_text("By risk class", exact=True).click()
        expect(
            page.locator(".legendtext").filter(has_text="Female · smoker")
        ).to_be_visible()
        assert set(page.locator(".legendtext").all_text_contents()) == {
            "Female · non-smoker",
            "Female · smoker",
        }
        print(
            f"{scheme}: heading contrast {contrast:.1f}:1; cohort filter updates totals and chart"
        )
        for view, marker in [
            ("Term pricing", "Annual gross premium"),
            ("In-force valuation", "Base liability"),
            ("Portfolio risk", "Gross expected shortfall"),
            ("Risk register", "Overdue actions"),
        ]:
            page.get_by_test_id("stSidebar").get_by_text(view, exact=True).click()
            expect(page.get_by_role("heading", name=view, exact=True)).to_be_visible(
                timeout=30000
            )
            expect(page.get_by_text(marker, exact=True)).to_be_visible(timeout=30000)
            if view == "Term pricing":
                expect(page.get_by_text("$304.58", exact=True)).to_be_visible()
                age = page.get_by_role(
                    "spinbutton", name="Issue age (nearest birthday)"
                )
                age.fill("45")
                age.press("Enter")
                expect(page.get_by_text("$304.58", exact=True)).to_have_count(0)
            if view == "Portfolio risk":
                page.get_by_role("tab", name="Simulation & reinsurance").click()
                expect(page.get_by_text("Mean treaty cost", exact=True)).to_be_visible()
            if view == "Risk register":
                page.get_by_text("Update a risk or action", exact=True).click()
                expect(
                    page.get_by_role("button", name="Save record", exact=True)
                ).to_be_visible()
            assert not page.get_by_test_id("stException").count()
        page.close()
    page = chrome.new_page(
        viewport={"width": 390, "height": 844}, color_scheme="dark", is_mobile=True
    )
    page.goto("http://127.0.0.1:8501/?view=experience")
    expect(
        page.get_by_role("heading", name="Experience study", exact=True)
    ).to_be_visible(timeout=30000)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth+1")
    page.get_by_test_id("stExpandSidebarButton").click()
    page.get_by_test_id("stSidebar").get_by_text("Term pricing", exact=True).click()
    expect(
        page.get_by_role("heading", name="Term pricing", exact=True)
    ).to_be_attached()
    print("Mobile: named navigation and page-width layout verified")
    page.close()
    page = chrome.new_page()
    page.goto("http://127.0.0.1:8765/docs")
    schema = page.request.get("http://127.0.0.1:8765/openapi.json").json()
    operations = sum(len(spec) for spec in schema["paths"].values())
    expect(page.locator(".opblock")).to_have_count(operations)
    health = page.locator(".opblock").filter(has=page.locator('[data-path="/health"]'))
    health.locator(".opblock-summary").click()
    health.get_by_role("button", name="Try it out").click()
    health.get_by_role("button", name="Execute").click()
    expect(health.locator(".live-responses-table")).to_contain_text('"status": "ok"')
    print(
        f"OpenAPI {schema['openapi']}: {operations} rendered operations; interactive GET /health returned ok"
    )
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
