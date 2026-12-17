"""Buka dashboard publik dan periksa data serta grafik pada filter bawaan."""
import os
import time
from contextlib import suppress

from playwright.sync_api import Error, sync_playwright

TARGET = "https://jejak-liputan-indonesia.streamlit.app"
WAKE = "Yes, get this app back up!"


def siap(frame):
    """Periksa isi dashboard dalam frame yang sama, bukan sekadar kerangka halaman."""
    metric = frame.get_by_test_id("stMetric").filter(has_text="Artikel tercatat")
    return (
        frame.get_by_role("heading", name="Jejak Liputan Indonesia", exact=True).first.is_visible()
        and frame.get_by_text("Arsip utama · Hugging Face", exact=True).first.is_visible()
        and metric.get_by_text("848.028", exact=True).first.is_visible()
        and frame.get_by_test_id("stPlotlyChart").first.is_visible()
        and not frame.get_by_test_id("stException").first.is_visible()
    )


def tunggu(page, seconds=180):
    start = time.monotonic()
    clicked = False
    while time.monotonic() - start < seconds:
        for frame in page.frames:
            if frame.is_detached():
                continue
            try:
                button = frame.get_by_role("button", name=WAKE, exact=True).first
                if not clicked and button.is_visible():
                    button.click(timeout=5000)
                    clicked = True
                    print("Tombol bangun diklik.")
                if siap(frame):
                    print(f"Aplikasi tampil setelah {time.monotonic() - start:.0f} detik. "
                          "848.028 artikel, Hugging Face dan grafik terverifikasi.")
                    return True
            except Error:
                # Frame Streamlit dapat diganti saat aplikasi baru bangun.
                if page.is_closed():
                    raise
        page.wait_for_timeout(2000)
    return False


def main():
    url = os.environ.get("STREAMLIT_URL", "").strip().rstrip("/")
    if url != TARGET:
        print("Periksa variabel STREAMLIT_URL untuk Jejak Liputan Indonesia.")
        return 1
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            if tunggu(page):
                browser.close()
                return 0
            print("Dashboard belum siap dalam 180 detik. Periksa data, grafik dan log Streamlit.")
        except Error as exc:
            print(f"Navigasi atau pemeriksaan gagal: {exc}")
        with suppress(Error):
            page.screenshot(path="gagal_bangun.png", full_page=True, timeout=10000)
        browser.close()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
