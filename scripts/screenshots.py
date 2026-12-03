"""Take README screenshots of the locally running dashboard (dev helper, not part of the pipeline).

    streamlit run app/streamlit_app.py      # in one terminal
    pip install playwright && python scripts/screenshots.py
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "docs" / "img"
SECTIONS = ["Overview", "Market trend", "Top movers", "New listings", "Price history", "Concentration"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1400, "height": 1000}, device_scale_factor=1)
        page.goto("http://localhost:8501", wait_until="networkidle")
        page.wait_for_selector("text=Concentration", timeout=60_000)
        page.wait_for_timeout(4000)
        page.add_style_tag(content="header[data-testid='stHeader']{display:none}")
        # Full page: Streamlit scrolls inside its main container, so stretch it first.
        height = page.evaluate("document.querySelector('[data-testid=\"stMain\"]').scrollHeight")
        page.set_viewport_size({"width": 1400, "height": height + 50})
        page.wait_for_timeout(3000)
        page.screenshot(path=OUT / "dashboard_full.png", full_page=True)
        heads = page.locator("h2")
        tops = [heads.nth(i).bounding_box()["y"] for i in range(heads.count())] + [height]
        names = [heads.nth(i).inner_text().strip() for i in range(heads.count())]
        for i, name in enumerate(names):
            if name not in SECTIONS:
                continue
            y0, y1 = tops[i] - 10, tops[i + 1] - 10
            file = OUT / f"{name.lower().replace(' ', '_')}.png"
            page.screenshot(path=file, clip={"x": 0, "y": y0, "width": 1400, "height": y1 - y0})
            print("saved", file.name, int(y1 - y0), "px")
        browser.close()


if __name__ == "__main__":
    main()
