"""Kueri lokal dan Hugging Face untuk arsip judul CNN Indonesia dan Tempo."""
from datetime import date
from pathlib import Path

import duckdb
import polars as pl
import streamlit as st

DATASET = Path(__file__).resolve().parents[1] / "data/processed/jejak_liputan.parquet"
MEDIA = ("CNN Indonesia", "Tempo")
CATEGORY_DATASET = DATASET.with_name("jejak_liputan_kategori.parquet")


HF_ROOT = "hf://datasets/Falzz/jejak-liputan-indonesia/"
HF_ARCHIVE = HF_ROOT + "jejak_liputan.parquet"
HF_DASHBOARD = HF_ROOT + "v2/dashboard.parquet"
HF_FORECAST = HF_ROOT + "v2/forecast_daily.parquet"
LOCAL_DASHBOARD = DATASET.parent / "v2/dashboard.parquet"
LOCAL_FORECAST = DATASET.with_name("forecast_daily.parquet")


def _location(path):
    if str(path).startswith("hf://"):
        if path not in (HF_ARCHIVE, HF_DASHBOARD, HF_FORECAST):
            raise ValueError("Alamat dataset tidak dikenal.")
        return path
    return str(Path(path).resolve())


def _parameters(start, end, sources, keyword, path):
    start, end = start.replace(day=1), end.replace(day=1)
    if start > end:
        raise ValueError("Bulan awal harus mendahului atau sama dengan bulan akhir.")
    sources = sorted(set(sources))
    if not set(sources).issubset(MEDIA):
        raise ValueError("Media tidak dikenal.")
    return {
        "file": _location(path),
        "start": start,
        "end": end,
        "sources": sources,
        "term": keyword.strip().lower(),
    }


def _read(sql, params):
    if params["file"].startswith("hf://"):
        return _cached_read(sql, params, "hf")
    dataset = Path(params["file"]).stat()
    return _cached_read(sql, params, (dataset.st_size, dataset.st_mtime_ns))


@st.cache_data(ttl=1800, max_entries=64, show_spinner=False)
def _cached_read(sql, params, file_version):
    """Versi berkas menjadi bagian dari kunci cache saat Parquet diganti."""
    with duckdb.connect(config={"threads": 2, "memory_limit": "384MB"}) as con:
        result = con.sql(sql, params=params)
        if hasattr(result, "to_arrow_table"):
            return pl.from_arrow(result.to_arrow_table())
        return pl.from_arrow(result.fetch_arrow_table())


def monthly_summary(start: date, end: date, sources=MEDIA, keyword="", path=DATASET):
    """Satu baris per bulan dan media. Bulan akhir termasuk dalam hasil."""
    params = _parameters(start, end, sources, keyword, path)
    return _read("""
        WITH months AS (
            SELECT period::DATE AS month
            FROM generate_series(CAST($start AS DATE), CAST($end AS DATE),
                                 INTERVAL '1 month') AS calendar(period)
        ), media AS (
            SELECT unnest(CAST($sources AS VARCHAR[])) AS source
        ), counts AS (
            SELECT month, source, count(*) AS total,
                   count(*) FILTER (WHERE contains(lower(title), $term)) AS hits
            FROM read_parquet($file)
            WHERE month BETWEEN $start AND $end AND source IN (SELECT source FROM media)
            GROUP BY month, source
        )
        SELECT months.month, media.source, coalesce(total, 0) AS total,
               CASE WHEN $term <> '' THEN coalesce(hits, 0) END AS hits,
               CASE WHEN $term <> '' THEN 100.0 * hits / nullif(total, 0) END AS pct
        FROM months CROSS JOIN media
        LEFT JOIN counts USING (month, source)
        ORDER BY months.month, media.source
    """, params)


def sample_titles(start: date, end: date, sources=MEDIA, keyword="", path=DATASET):
    """Hingga 100 judul terbaru dalam cakupan filter yang sama."""
    params = _parameters(start, end, sources, keyword, path)
    return _read("""
        SELECT source, published_at, title
        FROM read_parquet($file)
        WHERE month BETWEEN $start AND $end
          AND source IN (SELECT unnest(CAST($sources AS VARCHAR[])))
          AND contains(lower(title), $term)
        ORDER BY published_at DESC, source, title
        LIMIT 100
    """, params)


def category_summary(start: date, end: date, sources=MEDIA, path=CATEGORY_DATASET):
    """Jumlah dan porsi per media dalam periode, termasuk kategori belum terpetakan."""
    params = _parameters(start, end, sources, "", path)
    del params["term"]
    return _read("""
        WITH counts AS (
            SELECT source, category, count(*) AS articles
            FROM read_parquet($file)
            WHERE month BETWEEN $start AND $end
              AND source IN (SELECT unnest(CAST($sources AS VARCHAR[])))
            GROUP BY source, category
        )
        SELECT source, category, articles,
               100.0 * articles / sum(articles) OVER (PARTITION BY source) AS pct
        FROM counts ORDER BY source, articles DESC, category
    """, params)


def forecast_summary(start, end, sources=MEDIA, path=HF_FORECAST):
    """Prediksi uji untuk bulan pilihan. Model berlaku untuk seluruh kategori."""
    params = _parameters(start, end, sources, "", path)
    del params["term"]
    return _read("""
        SELECT source, day, actual, prediction, selected_model, weekly_naive, error
        FROM read_parquet($file)
        WHERE split='test' AND day >= $start AND day < $end + INTERVAL '1 month'
          AND source IN (SELECT unnest(CAST($sources AS VARCHAR[])))
        ORDER BY source, day
    """, params)


def related_titles(start, end, path=HF_DASHBOARD):
    """Pasangan teratas dari CNN ke Tempo, berdasarkan indeks offline."""
    params = _parameters(start, end, MEDIA, "", path)
    del params["term"], params["sources"]
    return _read("""
        WITH candidates AS (
            SELECT published_at, title, article_id, related_id, cosine
            FROM read_parquet($file)
            WHERE month BETWEEN $start AND $end AND source='CNN Indonesia'
              AND cosine >= 0.8
            ORDER BY published_at DESC, cosine DESC, article_id LIMIT 30
        )
        SELECT a.published_at::DATE AS day, a.title AS cnn, b.title AS tempo,
               round(a.cosine, 3) AS similarity
        FROM candidates a JOIN read_parquet($file) b ON b.article_id=a.related_id
        WHERE b.month BETWEEN $start AND $end AND b.source='Tempo'
        ORDER BY a.published_at DESC, a.cosine DESC, a.article_id
    """, params)
