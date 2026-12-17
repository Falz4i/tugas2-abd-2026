"""Validasi rilis lokal tanpa mengirim data."""
import duckdb
import numpy as np
import pyarrow.parquet as pq

from src.build_release import INPUT, ROOT
from src.prepare_data import COUNTS


def verify():
    path = ROOT / "articles.parquet"
    if path.stat().st_size <= 500 * 1024**2:
        raise ValueError("Ukuran indeks belum melampaui 500 MiB.")
    zeros = 0
    for batch in pq.ParquetFile(path).iter_batches(batch_size=8192, columns=["title_lsa"]):
        values = batch.column(0).values.to_numpy().reshape(-1, 192)
        norms = np.linalg.norm(values, axis=1)
        if not np.all(np.isclose(norms, 1) | (norms == 0)):
            raise ValueError("Vektor tidak valid.")
        zeros += int((norms == 0).sum())
    with duckdb.connect(config={"memory_limit": "512MB", "threads": 2}) as db:
        db.read_parquet(str(ROOT / "dashboard.parquet")).create_view("dashboard")
        db.read_parquet(str(path)).create_view("articles")
        db.read_parquet(str(INPUT)).create_view("original")
        db.read_parquet(str(ROOT.parent / "forecast_daily.parquet")).create_view("predictions")
        if db.sql("SELECT count(*) FROM predictions WHERE split='test'").fetchall()[0][0] != 302:
            raise ValueError("Jumlah prediksi uji berubah.")
        for view in ("articles", "dashboard", "original"):
            if dict(db.sql(f"SELECT source, count(*) FROM {view} GROUP BY source").fetchall()) != COUNTS:
                raise ValueError(view)
        checks = [
            "SELECT * EXCLUDE(title_lsa) FROM articles EXCEPT ALL SELECT * FROM dashboard",
            """SELECT source,published_at,title,month,category FROM original EXCEPT ALL
               SELECT source,published_at,title,month,category FROM dashboard""",
            "SELECT article_id FROM dashboard GROUP BY article_id HAVING count(*)>1",
            """SELECT x.article_id FROM dashboard x LEFT JOIN dashboard y ON x.related_id=y.article_id
               WHERE (x.related_id IS NULL) <> (x.cosine IS NULL) OR x.cosine NOT BETWEEN 0 AND 1
               OR (x.related_id IS NOT NULL AND (y.article_id IS NULL OR x.source=y.source
               OR x.published_at::DATE<>y.published_at::DATE))""",
        ]
        for sql in checks:
            if db.sql(sql).limit(1).fetchall():
                raise ValueError(sql)
        print("Pasangan positif dan skor >= 0.80", db.sql("""
            SELECT count(related_id), count(*) FILTER (WHERE cosine>=0.8) FROM dashboard
        """).fetchall())
        print("Byte", path.stat().st_size, "vektor kosong", zeros)


if __name__ == "__main__":
    verify()
