"""Bangun indeks LSA dan pasangan judul lintas media secara offline."""
import os
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from src.prepare_data import COUNTS, DATASET

INPUT = DATASET.with_name("jejak_liputan_kategori.parquet")
ROOT = DATASET.parent / "v2"
DIM = 192


def match_day(vectors, sources):
    """Cari tetangga terdekat dari media lain pada hari UTC yang sama."""
    ids = np.full(len(sources), -1, dtype=np.int64)
    scores = np.zeros(len(sources), dtype=np.float32)
    left, right = (np.flatnonzero(sources == name) for name in COUNTS)
    if len(left) and len(right):
        similarity = vectors[left] @ vectors[right].T
        for a, b, matrix in [(left, right, similarity), (right, left, similarity.T)]:
            best = matrix.argmax(axis=1)
            sims = matrix.max(axis=1).clip(-1, 1)
            valid = sims > 0
            ids[a[valid]] = b[best[valid]]
            scores[a[valid]] = sims[valid]
    return ids, scores


def build():
    ROOT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as tmp, duckdb.connect() as db, threadpool_limits(limits=2):
        tmp = Path(tmp)
        db.execute("SET memory_limit='512MB'")
        db.execute("SET threads=2")
        db.read_parquet(str(INPUT)).create_view("base")
        if dict(db.sql("SELECT source,count(*) FROM base GROUP BY source").fetchall()) != COUNTS:
            raise ValueError("Jumlah sumber berbeda")
        db.execute("""
            CREATE TEMP TABLE docs AS
            SELECT row_number() OVER (ORDER BY published_at, source, title,
                category, category_source, category_term) AS article_id,
                source, published_at, title, month, category
            FROM base
        """)
        sample = db.sql("""
            SELECT title FROM docs ORDER BY hash(article_id), article_id LIMIT 100000
        """).fetchall()
        tf = TfidfVectorizer(dtype=np.float32, min_df=3, max_df=0.10,
                             max_features=30000, sublinear_tf=True)
        svd = TruncatedSVD(n_components=DIM, n_iter=5, random_state=42)
        svd.fit(tf.fit_transform(t[0] for t in sample))
        print("Vocabulary", len(tf.vocabulary_), "variance", svd.explained_variance_ratio_.sum(), flush=True)
        months = db.sql("SELECT DISTINCT month FROM docs ORDER BY month").fetchall()
        if months:
            writer = None
            compact = None
            try:
                for (month,) in months:
                    table = db.sql("""
                        SELECT * FROM docs WHERE month=? ORDER BY article_id
                    """, params=[month])
                    table = table.to_arrow_table() if hasattr(table, "to_arrow_table") else table.fetch_arrow_table()
                    titles = table["title"].to_pylist()
                    vectors = normalize(svd.transform(tf.transform(titles)))
                    vectors[np.linalg.norm(vectors, axis=1) < 1e-5] = 0
                    sources = np.array(table["source"].to_pylist())
                    days = table["published_at"].to_numpy().astype("datetime64[D]")
                    ids = table["article_id"].to_numpy()
                    links, scores = [], []
                    boundaries = np.r_[0, np.flatnonzero(days[1:] != days[:-1]) + 1, len(days)]
                    for a, b in pairwise(boundaries):
                        nearest, sims = match_day(vectors[a:b], sources[a:b])
                        links.extend(np.where(nearest >= 0, ids[a:b][nearest], 0))
                        scores.extend(sims)
                    links = np.asarray(links)
                    table = table.append_column("related_id", pa.array(links, mask=links == 0))
                    table = table.append_column("cosine", pa.array(scores, type=pa.float32(), mask=links == 0))
                    array = pa.FixedSizeListArray.from_arrays(pa.array(vectors.ravel()), DIM)
                    full = table.append_column("title_lsa", array)
                    if writer is None:
                        writer = pq.ParquetWriter(tmp / "articles.parquet", full.schema,
                                                  compression="zstd", use_dictionary=["source", "category"])
                        compact = pq.ParquetWriter(tmp / "dashboard.parquet", table.schema, compression="zstd")
                    writer.write_table(full)
                    compact.write_table(table)
            finally:
                if writer:
                    writer.close()
                if compact:
                    compact.close()
        for name in ("articles", "dashboard"):
            path = tmp / f"{name}.parquet"
            if pq.ParquetFile(path).metadata.num_rows != sum(COUNTS.values()):
                raise ValueError("Jumlah hasil berbeda")
            print(name, path.stat().st_size)
        for file in tmp.glob("*.parquet"):
            os.replace(file, ROOT / file.name)


if __name__ == "__main__":
    build()
