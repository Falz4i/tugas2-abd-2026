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
