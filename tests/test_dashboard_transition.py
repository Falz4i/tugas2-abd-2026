"""Uji browser opsional dengan Playwright dan kueri sintetis yang diperlambat."""

import os
import socket
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

import pytest

ROOT = Path(__file__).resolve().parents[1]

STUB = """
from datetime import date
from time import sleep
from unittest.mock import patch
import polars as pl
import runpy
from src import queries

source = queries.MEDIA[0]
summary = pl.DataFrame({"source": [source], "month": [date(2020, 1, 1)], "total": [40]})

def categories(*args, **kwargs):
    sleep(7)
    return pl.DataFrame({"source": [source], "category": ["Ekonomi"],
                         "articles": [40], "pct": [100.0]})

def forecast(*args, **kwargs):
    sleep(2)
    return pl.DataFrame({"source": [source, source], "selected_model": ["ridge"] * 2,
                         "day": [date(2020, 1, 1), date(2020, 1, 2)],
                         "actual": [18, 22], "prediction": [19., 20.],
                         "weekly_naive": [15, 16]})

with patch.multiple(queries, monthly_summary=lambda *a, **k: summary,
                    sample_titles=lambda *a, **k: pl.DataFrame(),
                    category_summary=categories, forecast_summary=forecast):
    runpy.run_path("app.py")
"""


@pytest.fixture
def dashboard_url(tmp_path):
    script = tmp_path / "slow_dashboard.py"
    script.write_text(STUB, encoding="utf-8")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    process = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(script),
         "--server.address=127.0.0.1", f"--server.port={port}",
         "--server.headless=true", "--browser.gatherUsageStats=false"],
        cwd=ROOT,
    )
    try:
        deadline = monotonic() + 20
        while monotonic() < deadline:
            try:
                with urlopen(url + "/_stcore/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except URLError:
                sleep(0.2)
        else:
            pytest.fail("Streamlit lokal tidak siap")
        yield url
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.skipif(not os.getenv("TEST_BROWSER_CHANNEL"), reason="Uji browser opsional")
def test_analysis_transition(dashboard_url):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.environ["TEST_BROWSER_CHANNEL"])
        page = browser.new_page()
        page.set_default_timeout(15000)
        page.goto(dashboard_url)
        page.get_by_role("tab", name="Analisis").click()
        panel = page.get_by_role("tabpanel", name="Analisis")
        charts = panel.locator("svg.main-svg:visible")
        for mode, heading in [
            ("Prediksi harian", "Volume berita harian"),
            ("Kategori", "Porsi kategori per media"),
            ("Prediksi harian", "Volume berita harian"),
        ]:
            panel.get_by_role("combobox", name="Pilih analisis").click()
            page.get_by_role("option", name=mode, exact=True).click()
            loading = panel.get_by_text(f"Memuat {mode.lower()}")
            expect(loading).to_be_visible()
            notice = panel.get_by_text("Pemuatan lebih lama dari biasanya")
            expect(notice).not_to_be_visible()
            if mode == "Kategori":
                expect(notice).to_be_visible(timeout=6500)
            assert charts.count() == 0, "Grafik sebelumnya masih terlihat"
            assert panel.get_by_text("Sumber analisis").count() == 0
            expect(panel.get_by_role("heading", name=heading)).to_be_visible()
            expect(charts.first).to_be_visible()
            expect(loading).not_to_be_visible()
            expect(notice).not_to_be_visible()
        browser.close()


@pytest.mark.skipif(not os.getenv("TEST_BROWSER_CHANNEL"), reason="Uji browser opsional")
def test_mobile_layout(dashboard_url):
    """Periksa kartu, navigasi sentuh, dan ukuran grafik setelah rotasi."""
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.environ["TEST_BROWSER_CHANNEL"])
        page = browser.new_page(viewport={"width": 320, "height": 840}, has_touch=True)
        page.goto(dashboard_url)
        metrics = page.get_by_test_id("stMetricValue")
        expect(metrics).to_have_count(4, timeout=20000)
        page.evaluate("document.fonts.ready")
        tabs = page.get_by_role("tab")
        expect(tabs).to_have_count(4)
        # Di Cloud tab menggunakan peran ARIA tanpa atribut Base Web.
        # Simulasikan juga label dua baris setinggi 38 px pada layar sempit.
        page.locator('[role="tablist"], [role="tab"]').evaluate_all(
            "els => els.forEach(e => e.removeAttribute('data-baseweb'))"
        )
        page.add_style_tag(content="""
            @media (max-width: 320px) {
                [data-testid=stColumn]:last-child [data-testid=stMetricLabel] p {
                    min-height: 38px;
                }
            }
        """)
        for width in (320, 360, 390, 768, 1366):
            page.set_viewport_size({"width": width, "height": 840})
            positions = metrics.evaluate_all(
                "els => els.map(e => Math.round(e.getBoundingClientRect().top))"
            )
            assert positions[0] == positions[1] and positions[2] == positions[3], width
            assert len(set(positions)) == (2 if width <= 800 else 1), width
            for selector in (
                '[data-testid="stMetricLabel"] p',
                '[data-testid="stMetricValue"]',
                '[role="tablist"]',
            ):
                assert page.locator(selector).evaluate_all(
                    "els => els.length && els.every(e => e.scrollWidth <= e.clientWidth + 1)"
                ), (width, selector)
            if width <= 800:
                assert tabs.evaluate_all(
                    "els => els.every(e => e.offsetHeight >= 44 && e.offsetWidth >= 44)"
                ), width

        page.set_viewport_size({"width": 320, "height": 840})
        for name in ("Perbandingan", "Arsip", "Analisis", "Tren"):
            page.get_by_role("tab", name=name, exact=True).tap()
            expect(page.get_by_role("tabpanel", name=name)).to_be_visible()
        page.wait_for_function("""
            () => {
                const plots = [...document.querySelectorAll('svg.main-svg')]
                    .filter(e => e.getBoundingClientRect().width > 0);
                return plots.length && plots.every(e => {
                    const r = e.getBoundingClientRect();
                    return r.left >= 0 && r.right <= innerWidth + 1;
                });
            }
        """, timeout=5000)
        browser.close()
