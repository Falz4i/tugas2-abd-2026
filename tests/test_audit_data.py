"""Uji audit dengan data kecil, tanpa akses jaringan."""
import duckdb
import pytest

from src.audit_data import compare, profile


@pytest.fixture
def db():
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE news AS
            SELECT * FROM (VALUES
                ('Tempo', TIMESTAMP '2019-01-01', 'A'),
                ('Tempo', TIMESTAMP '2019-01-01', 'A'),
                ('Tempo', TIMESTAMP '2019-01-03', ' ')
            ) AS rows(source, published_at, title)
        """)
        yield con


def test_profile_counts_internal_gap_blank_and_repeated_key(db):
    assert profile(db)[0][4:] == (2, 1, 1, 1)


def test_projection_accepts_additional_source_columns(db, tmp_path):
    path = tmp_path / "source.parquet"
    db.sql("SELECT *, 1 AS extra FROM news").write_parquet(str(path))
    compare(db, path)


@pytest.mark.parametrize("query", [
    "SELECT DISTINCT * FROM news",
    "SELECT * FROM news UNION ALL SELECT * FROM news",
])
def test_projection_detects_multiplicity_changes(db, tmp_path, query):
    path = tmp_path / "source.parquet"
    db.sql(query).write_parquet(str(path))
    with pytest.raises(ValueError, match="baris tambahan"):
        compare(db, path)
