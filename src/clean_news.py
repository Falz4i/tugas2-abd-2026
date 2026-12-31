"""Bangun arsip lokal Indonesia News dari tiga CSV asli, mengikuti aturan Tugas 1."""
import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import polars as pl

from src.prepare_data import COUNTS, DATASET

FILES = (
    ("cnn.csv", "|", "CNN Indonesia"),
    ("tempo.csv", "|", "Tempo"),
    ("tempo010619310520.csv", ";", "Tempo"),
)
FIELDS = {"content", "datetime", "tags", "title"}
OUTPUT = DATASET.with_name("indonesia_news_clean.parquet")
KEY = ["source", "title", "content_sha256"]


def scan(path, separator, media):
    rows = pl.scan_csv(
        path, separator=separator, infer_schema=False, row_index_name="source_row",
        null_values=["", "null", "None", "NA", "N/A"], low_memory=True,
    )
    if set(rows.collect_schema().names()) != FIELDS | {"source_row"}:
        raise ValueError(f"Skema CSV tidak sesuai: {path.name}")
    ms = (pl.col("datetime").str.strip_chars().str.replace_all(",", ".")
          .cast(pl.Float64, strict=False).round(0).cast(pl.Int64, strict=False))
    return rows.select(
        pl.lit(media).alias("source"), pl.lit(path.name).alias("source_file"),
        "source_row",
        pl.from_epoch(pl.when(ms.is_between(1388534400000, 1609459199999))
                      .then(ms), time_unit="ms").cast(pl.Datetime("us")).alias("published_at"),
        pl.col("title", "tags", "content").str.replace_all(r"\s+", " ").str.strip_chars(),
    ).with_columns(
        pl.col("tags").fill_null("").eq("").alias("tags_missing"),
        pl.col("title").str.len_chars().alias("title_length"),
        pl.col("content").str.len_chars().alias("content_length"),
    ).with_columns(
        pl.when(pl.col("tags_missing")).then(pl.lit("Tidak diketahui"))
        .otherwise(pl.col("tags")).alias("tags")
    )


def clean(raw, output, expected=COUNTS):
    """Tulis atomik setelah validasi. expected dapat diganti untuk sampel uji."""
    if output.suffix.lower() != ".parquet":
        raise ValueError("Tujuan harus berformat .parquet")
    if output.resolve() == DATASET.resolve():
        raise ValueError("Jangan menimpa arsip publik dengan isi artikel lokal.")
    inputs = [scan(raw / name, sep, media) for name, sep, media in FILES]
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / "normalized.parquet"
        candidate = Path(folder) / "clean.parquet"
        pl.concat(inputs).sink_parquet(stage, compression="zstd", maintain_order=True)
        with duckdb.connect(config={"memory_limit": "1GB", "threads": 2}) as db:
            db.from_parquet(str(stage)).create_view("news")
            counts = db.execute("""
                SELECT count(*), count(*) FILTER (WHERE required_text),
                       count(*) FILTER (WHERE valid_date),
                       count(*) FILTER (WHERE valid_date AND content_length >= 100)
                FROM (SELECT title_length > 0 AND content_length > 0 AS required_text,
                             required_text AND published_at IS NOT NULL AS valid_date,
                             content_length FROM news)
            """).fetchall()[0]
            bounds = db.sql("""
                WITH quartiles AS (
                    SELECT source, quantile_cont(content_length, 0.25) AS q1,
                           quantile_cont(content_length, 0.75) AS q3
                    FROM news WHERE title_length > 0 AND published_at IS NOT NULL
                        AND content_length >= 100 GROUP BY source
                )
                SELECT source, q1 - 1.5 * (q3-q1) AS iqr_lower,
                       q3 + 1.5 * (q3-q1) AS iqr_upper FROM quartiles
            """).pl()
        # Batas IQR dihitung sebelum deduplikasi sesuai Tugas 1.
        eligible = pl.scan_parquet(stage).filter(
            (pl.col("title_length") > 0) & pl.col("published_at").is_not_null()
            & (pl.col("content_length") >= 100)
        )
        # Simpan hanya kunci dan posisi baris pertama agar isi artikel tidak ikut tabel hash.
        winners = Path(folder) / "winners.parquet"
        positions = ["source_file", "source_row"]
        (eligible.select(*positions, "source", "title", pl.col("content").map_elements(
            lambda s: hashlib.sha256(s.encode()).hexdigest(), return_dtype=pl.String
        ).alias("content_sha256"))
         .unique(subset=KEY, keep="first", maintain_order=True)
         .select(*positions, "content_sha256").sink_parquet(winners))
        (eligible.join(pl.scan_parquet(winners), on=positions, how="inner", maintain_order="left")
         .join(bounds.lazy(), on="source", how="left", maintain_order="left")
         .with_columns(
             (~pl.col("content_length").is_between("iqr_lower", "iqr_upper"))
             .alias("content_length_outlier"),
         )
         .select("source", "source_file", "source_row", "published_at", "title", "tags",
                 "content", "title_length", "content_length", "tags_missing",
                 "content_sha256", "content_length_outlier", "iqr_lower", "iqr_upper")
         .sink_parquet(candidate, compression="zstd", maintain_order=True))
        with duckdb.connect(config={"memory_limit": "1GB", "threads": 2}) as db:
            db.from_parquet(str(candidate)).create_view("clean")
            by_media = dict(db.execute("SELECT source, count(*) FROM clean GROUP BY source").fetchall())
            if by_media != expected:
                raise ValueError(f"Jumlah artikel tidak sesuai: {by_media}")
            if db.execute("""
                SELECT count(*) <> count(DISTINCT (source, title, content_sha256))
                    OR count(*) FILTER (WHERE content_length_outlier IS NULL
                        OR published_at IS NULL OR tags IS NULL OR title_length = 0
                        OR content_length < 100) > 0 FROM clean
            """).fetchall()[0][0]:
                raise ValueError("Validasi artikel bersih gagal")
        candidate.replace(output)
    return dict(zip(("raw", "required_text", "valid_date", "minimum_length", "deduplicated"),
                    (*counts, sum(by_media.values()))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True, help="Folder berisi tiga CSV Indonesia News")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    for stage, count in clean(args.raw, args.output).items():
        print(stage, count)
