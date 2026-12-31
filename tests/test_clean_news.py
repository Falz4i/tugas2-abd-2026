"""Kontrak pembersihan dan proyeksi tanpa jaringan atau arsip lokal."""
from datetime import date, datetime

import polars as pl
import pytest

from src import prepare_data
from src.clean_news import FILES, clean


@pytest.fixture
def raw(tmp_path):
    header = "content|datetime|tags|title\n"
    valid = "x" * 100 + "|1577836800000,0|NA|  Judul   A  \n"
    for name, separator, _ in FILES:
        rows = valid
        if name == "cnn.csv":
            rows += ("None|1577836800000|tag|judul\n"
                     + "x" * 100 + "|1577836800000|tag|   \n"
                     + "x" * 100 + "|invalid|tag|judul\n"
                     + "x" * 100 + "|1609459200000|tag|judul\n"
                     + "x" * 99 + "|1577836800000|tag|judul\n")
        elif separator == ";":
            rows = valid.replace("1577836800000,0", "1500000000000")
            rows += valid.replace("x", "y").replace("NA", "tag")
        (tmp_path / name).write_text((header + rows).replace("|", separator), encoding="utf-8")
    return tmp_path


def test_cleaning_and_duplicate_priority(raw):
    target = raw / "clean.parquet"
    audit = clean(raw, target, {"CNN Indonesia": 1, "Tempo": 2})
    assert audit == dict(raw=9, required_text=7, valid_date=5, minimum_length=4, deduplicated=3)
    rows = pl.read_parquet(target)
    assert rows["source_file"].to_list() == [item[0] for item in FILES]
    assert rows["published_at"].to_list() == [datetime(2020, 1, 1)] * 3
    assert rows["title"].to_list() == ["Judul A"] * 3
    assert rows["tags"].to_list() == ["Tidak diketahui", "Tidak diketahui", "tag"]
    assert rows["tags_missing"].to_list() == [True, True, False]
    assert rows["content_sha256"].n_unique() == 2


def test_failed_validation_preserves_output(raw):
    target = raw / "clean.parquet"
    target.write_bytes(b"original")
    with pytest.raises(ValueError, match="Jumlah artikel"):
        clean(raw, target)
    assert target.read_bytes() == b"original"


def test_bad_header(raw):
    (raw / "cnn.csv").write_text("title|content\na|b\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Skema CSV"):
        clean(raw, raw / "clean.parquet")


def test_projection_across_batch_boundary(tmp_path, monkeypatch):
    source = tmp_path / "input.parquet"
    target = tmp_path / "dashboard.parquet"
    monkeypatch.setattr(prepare_data, "COUNTS", {"Tempo": 32769})
    pl.DataFrame({
        "source": ["Tempo"] * 32769,
        "published_at": [datetime(2020, 2, 29)] * 32768 + [datetime(2020, 3, 2)],
        "title": ["Artikel"] * 32769,
    }).write_parquet(source)
    prepare_data.prepare(source, target)
    assert pl.read_parquet(target)["month"].tail(2).to_list() == [date(2020, 2, 1), date(2020, 3, 1)]


def test_projection_cannot_replace_source(tmp_path):
    archive = tmp_path / "archive.parquet"
    with pytest.raises(ValueError, match="berbeda"):
        prepare_data.prepare(archive, archive)
