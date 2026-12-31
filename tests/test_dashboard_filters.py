"""Regresi filter Streamlit dengan data sintetis, tanpa akses Hugging Face."""

from datetime import date
from pathlib import Path
from unittest.mock import patch

import polars as pl
import pytest
from streamlit.testing.v1 import AppTest

from src import queries

APP = Path(__file__).resolve().parents[1] / "app.py"
FIRST = date(2014, 8, 1)
LAST = date(2020, 5, 1)


@pytest.fixture
def dashboard():
    with (
        patch.object(queries, "monthly_summary") as summary,
        patch.object(queries, "sample_titles", return_value=pl.DataFrame()),
        patch.object(queries, "category_summary", return_value=pl.DataFrame()),
    ):
        summary.return_value = pl.DataFrame(
            {"source": [queries.MEDIA[0]], "month": [FIRST], "total": [17]}
        )
        yield AppTest.from_file(str(APP), default_timeout=20), summary


def has_message(elements, text):
    return any(text in element.value for element in elements)


def test_invalid_filters_and_reset(dashboard):
    app, query = dashboard
    app.run()
    assert not app.exception
    assert app.metric[0].value == "17"
    assert has_message(app.info, queries.MEDIA[1])
    assert has_message(app.info, "Tidak ada cuplikan")
    query.reset_mock()
    app.multiselect(key="media").set_value([]).run()
    assert has_message(app.warning, "Pilih setidaknya satu media")
    assert not app.metric and not app.exception
    app.multiselect(key="media").set_value([queries.MEDIA[0]])
    app.selectbox(key="start").set_value(LAST)
    app.selectbox(key="end").set_value(FIRST).run()
    assert has_message(app.warning, "Bulan awal harus")
    assert not app.exception
    query.assert_not_called()
    next(b for b in app.button if b.label == "Atur ulang filter").click().run()
    assert not app.exception
    assert query.call_args.args == (FIRST, LAST, list(queries.MEDIA))
    assert app.metric[0].value == "17"


@pytest.mark.parametrize("total", [None, 0])
def test_empty_then_recover(dashboard, total):
    app, query = dashboard
    valid = query.return_value
    query.return_value = valid.clear() if total is None else valid.with_columns(
        pl.lit(0).alias("total")
    )
    app.run()
    assert not app.exception and not app.metric
    assert has_message(app.info, "Tidak ada rekaman")
    assert not app.get("download_button")
    query.return_value = valid
    app.multiselect(key="media").set_value([queries.MEDIA[0]])
    app.selectbox(key="end").set_value(FIRST).run()
    assert not app.exception
    assert query.call_args.args == (FIRST, FIRST, [queries.MEDIA[0]])
    assert app.metric[0].value == "17"
    assert app.get("download_button")
    app.selectbox(key="analysis_mode").set_value("Kategori").run()
    assert not app.exception
    assert has_message(app.info, "Tidak ada hasil untuk pilihan ini")
    assert app.metric[0].value == "17"


def test_missing_media_and_single_observation(dashboard):
    app, query = dashboard
    query.return_value = pl.DataFrame(
        {"source": [queries.MEDIA[0]], "month": [FIRST], "total": [694]}
    )
    app.run()
    app.selectbox(key="end").set_value(FIRST).run()
    app.selectbox(key="analysis_mode").set_value("Judul serupa").run()
    assert not app.exception
    for subject in ("judul", "porsi"):
        assert has_message(
            app.info, f"Perbandingan {subject} belum tersedia karena Tempo"
        )
    assert has_message(app.info, "Agu 2014, 694 artikel")
    assert not has_message(app.markdown, "Sebaran volume bulanan")
    assert not has_message(app.markdown, "menyumbang")
    app.multiselect(key="media").set_value([queries.MEDIA[0]]).run()
    assert not app.exception
    assert has_message(app.info, "Pilih kedua media untuk membandingkan judul")
    assert has_message(app.markdown, "Rata-rata 694,00 artikel")


def test_partial_coverage_and_disjoint_months(dashboard):
    app, query = dashboard
    cnn, tempo = queries.MEDIA
    query.return_value = pl.DataFrame(
        {
            "source": [cnn, cnn, tempo],
            "month": [FIRST, date(2014, 9, 1), LAST],
            "total": [10, 21, 55],
        }
    )
    app.run()
    app.selectbox(key="analysis_mode").set_value("Judul serupa").run()
    assert not app.exception
    assert has_message(app.info, "kedua media tidak memiliki bulan")
    assert has_message(app.info, "Tempo hanya memiliki satu bulan")
    assert has_message(app.markdown, "Sebaran volume bulanan")
    assert has_message(app.markdown, "median 15,50")
    assert has_message(app.markdown, "menyumbang")
    app.multiselect(key="media").set_value([cnn]).run()
    assert not app.exception
    assert has_message(app.markdown, "Rata-rata 15,50 artikel")
    assert not has_message(app.markdown, "menyumbang")


def test_switch_analysis_clears_old_result(dashboard):
    app, _ = dashboard
    app.run()
    app.selectbox(key="analysis_mode").set_value("Kategori").run()
    assert has_message(app.info, "Tidak ada hasil untuk pilihan ini")
    app.selectbox(key="analysis_mode").set_value("Pilih tampilan").run()
    assert not app.exception
    assert not has_message(app.info, "Tidak ada hasil untuk pilihan ini")
    assert not has_message(app.caption, "Sumber analisis")


def test_archive_retry_after_both_sources_fail(dashboard, tmp_path):
    app, query = dashboard
    local = tmp_path / "archive.parquet"
    local.touch()
    with patch.object(queries, "DATASET", local):
        app.run()
        query.side_effect = OSError("offline")
        app.multiselect(key="media").set_value([queries.MEDIA[0]]).run()
        assert not app.exception and not app.metric
        assert has_message(app.error, "Arsip tidak dapat dimuat")
        assert query.call_args.kwargs["path"] == local
        query.side_effect = None
        app.button(key="retry_archive").click().run()
        assert not app.exception and not app.error
        assert app.metric[0].value == "17"
        assert query.call_args.args == (FIRST, LAST, [queries.MEDIA[0]])


def test_reconnect_from_local_copy(dashboard, tmp_path):
    app, query = dashboard
    local = tmp_path / "archive.parquet"
    local.touch()
    query.side_effect = [OSError("offline"), query.return_value, query.return_value]
    with patch.object(queries, "DATASET", local):
        app.run()
        assert has_message(app.warning, "Menggunakan arsip lokal")
        assert app.metric[0].value == "17"
        app.button(key="retry_remote").click().run()
        assert not app.exception
        assert has_message(app.caption, "Arsip utama · Hugging Face")
        assert not has_message(app.warning, "Menggunakan arsip lokal")


def test_fragment_retry_distinguishes_empty_data(dashboard, tmp_path):
    app, _ = dashboard
    with (
        patch.object(queries, "LOCAL_DASHBOARD", tmp_path / "missing.parquet"),
        patch.object(queries, "sample_titles", side_effect=OSError()) as titles,
        patch.object(queries, "category_summary", side_effect=OSError()) as categories,
    ):
        app.run()
        assert has_message(app.warning, "Cuplikan judul gagal dimuat")
        assert app.get("download_button")
        titles.side_effect = None
        titles.return_value = pl.DataFrame()
        app.button(key="retry_titles").click().run()
        assert has_message(app.info, "Tidak ada cuplikan")
        app.selectbox(key="analysis_mode").set_value("Kategori").run()
        assert has_message(app.warning, "Kategori gagal dimuat")
        categories.side_effect = None
        categories.return_value = pl.DataFrame()
        app.button(key="retry_analysis").click().run()
        assert not app.exception
        assert app.selectbox(key="analysis_mode").value == "Kategori"
        assert app.metric[0].value == "17"
        assert has_message(app.info, "Tidak ada hasil untuk pilihan ini")
        assert not any(b.key.startswith("retry_") for b in app.button if b.key)
