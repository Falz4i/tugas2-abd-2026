"""Uji Chromium tanpa internet untuk skenario tidur, kosong, dan gagal."""
from bangunkan_app import WAKE, siap, tunggu
from playwright.sync_api import sync_playwright

HTML = """
<h1>Jejak Liputan Indonesia</h1>
<p>Arsip utama · Hugging Face</p>
<div data-testid="stMetric">Artikel tercatat <span>848.028</span></div>
<div data-testid="stPlotlyChart">Grafik</div>
"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content('<div data-testid="stAppViewContainer"></div>')
        assert not siap(page.main_frame)
        page.set_content(HTML.replace("848.028", "0"))
        assert not siap(page.main_frame)
        page.set_content(HTML + '<div data-testid="stException">Error</div>')
        assert not siap(page.main_frame)
        page.set_content(f"""<button onclick="this.hidden=true;document.querySelector('iframe').hidden=false">
            {WAKE}</button><iframe hidden></iframe>""")
        page.frames[1].set_content(HTML)
        assert tunggu(page, seconds=10)
        assert page.get_by_role("button", name=WAKE).count() == 0
        browser.close()


if __name__ == "__main__":
    main()
