from datetime import date

import duckdb
import pytest

from src.build_categories import UNKNOWN, build
from src.queries import category_summary


@pytest.fixture
def archive(tmp_path):
    source = tmp_path / "clean.parquet"
    output = tmp_path / "categories.parquet"
    with duckdb.connect() as db:
        db.sql("""
            SELECT * FROM (VALUES
            ('Tempo', TIMESTAMP '2019-01-31', 'Banjir', 'IHSG,KPU', false),
            ('Tempo', TIMESTAMP '2019-01-31', 'Banjir', 'IHSG', true),
            ('Tempo', TIMESTAMP '2019-02-01', 'Golongan', NULL, true),
            ('Tempo', TIMESTAMP '2019-02-03', 'Opini', 'dokter,film', false)
            ) AS a(source,published_at,title,tags,tags_missing)
        """).write_parquet(str(source))
    return source, output


def test_priority_boundaries_and_repeated_titles(archive):
    source, output = archive
    build(source, output, {"Tempo": 4})
    rows = duckdb.read_parquet(str(output)).project(
        "category, category_source, category_term"
    ).fetchall()
    assert sorted(rows) == sorted([
        ("Ekonomi dan bisnis", "tag", "ihsg"),
        ("Lingkungan dan bencana", "judul", "banjir"),
        (UNKNOWN, "tanpa kecocokan", ""),
        ("Kesehatan", "tag", "dokter"),
    ])


def test_summary_share_and_month(archive):
    source, output = archive
    build(source, output, {"Tempo": 4})
    result = category_summary(date(2019, 2, 1), date(2019, 2, 28), ["Tempo"], path=output)
    assert set(result["category"].to_list()) == {UNKNOWN, "Kesehatan"}
    assert result["articles"].sum() == 2
    assert result["pct"].to_list() == [50.0, 50.0]


def test_failed_run_keeps_previous_output(archive):
    source, output = archive
    output.write_bytes(b"previous")
    with pytest.raises(ValueError, match="Jumlah artikel"):
        build(source, output, {"Tempo": 3})
    assert output.read_bytes() == b"previous"


def test_refuses_source_overwrite(archive):
    source, _ = archive
    with pytest.raises(ValueError, match="berbeda"):
        build(source, source)
