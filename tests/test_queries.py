"""Uji mandiri untuk CI tanpa mengunduh arsip berita."""
from datetime import date, datetime

import polars as pl
import pytest

from src.queries import monthly_summary, sample_titles

JAN = date(2019, 1, 1)
FEB = date(2019, 2, 1)


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "news.parquet"
    pl.DataFrame({
        "source": ["Tempo", "Tempo", "CNN Indonesia"],
        "title": ["Banjir surut", "Cuaca cerah", "Banjir meluas"],
        "published_at": [datetime(2019, 1, 3), datetime(2019, 1, 4), datetime(2019, 2, 1)],
        "month": [JAN, JAN, FEB],
    }).write_parquet(path)
    return path


def test_keyword_preserves_denominator(archive):
    row = monthly_summary(JAN, JAN, ["Tempo"], " BANJIR ", archive).row(0, named=True)
    assert (row["hits"], row["total"], row["pct"]) == (1, 2, 50.0)


def test_no_hits_differs_from_missing_archive(archive):
    rows = monthly_summary(JAN, FEB, ["Tempo"], "gempa", archive)
    assert rows["pct"].to_list() == [0.0, None]


def test_titles_newest_first_and_inclusive_end(archive):
    rows = sample_titles(JAN, FEB, keyword="banjir", path=archive)
    assert rows["title"].to_list() == ["Banjir meluas", "Banjir surut"]


def test_invalid_range(archive):
    with pytest.raises(ValueError, match="Bulan awal"):
        monthly_summary(FEB, JAN, path=archive)
