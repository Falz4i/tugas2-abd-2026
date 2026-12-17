"""Audit Parquet lokal, sumber bersih opsional, dan rilis publik opsional."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import duckdb

from src.prepare_data import COUNTS, DATASET, SHA256, URL, validate

REPO = "Falzz/jejak-liputan-indonesia"
REMOTE = f"hf://datasets/{REPO}/jejak_liputan.parquet"


def digest(stream):
    sha = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        sha.update(block)
    return sha.hexdigest()


def profile(db):
    return db.sql("""
        SELECT source, count(*) AS articles,
               min(published_at::DATE) AS first_day, max(published_at::DATE) AS last_day,
               count(DISTINCT published_at::DATE) AS days_present,
               date_diff('day', first_day, last_day) + 1 - days_present AS missing_days,
               count(*) FILTER (WHERE title IS NULL OR trim(title) = '') AS blank_titles,
               count(*) - count(DISTINCT (published_at, title)) AS repeated_keys
        FROM news GROUP BY source ORDER BY source
    """).fetchall()


def compare(db, source):
    db.read_parquet(str(source)).create_view("clean")
    # EXCEPT ALL mempertahankan jumlah kemunculan setiap rekaman.
    fields = "source, published_at, title"
    for left, right in [("clean", "news"), ("news", "clean")]:
        n = db.sql(f"""
            SELECT count(*) FROM (
                SELECT {fields} FROM {left} EXCEPT ALL SELECT {fields} FROM {right}
            )
        """).fetchall()[0][0]
        if n:
            raise ValueError(f"{n} baris tambahan di {left} dibanding {right}")


def check_remote(db):
    with urlopen(f"https://huggingface.co/api/datasets/{REPO}?blobs=true", timeout=60) as response:
        info = json.load(response)
    item = next(x for x in info["siblings"] if x["rfilename"] == DATASET.name)
    if info["private"] or info["gated"] or info["disabled"] or item["lfs"]["sha256"] != SHA256:
        raise ValueError("Akses atau checksum rilis utama berubah.")
    with urlopen(URL, timeout=90) as stream:
        if digest(stream) != SHA256:
            raise ValueError("Unduhan revisi tetap berbeda dari checksum rilis.")
    counts = dict(db.execute("""
        SELECT source, count(*) FROM read_parquet(?) GROUP BY source
    """, [REMOTE]).fetchall())
    if counts != COUNTS:
        raise ValueError(f"Jumlah artikel jarak jauh berbeda: {counts}")
    print("HF main", info["sha"], item["size"], info["cardData"].get("license"), counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Parquet bersih Tugas 1")
    parser.add_argument("--online", action="store_true", help="Periksa API, unduhan tetap, dan hf://")
    args = parser.parse_args()
    validate(DATASET)
    with DATASET.open("rb") as stream:
        if digest(stream) != SHA256:
            raise ValueError("Gunakan rilis resmi untuk audit checksum.")
    print("Rilis lokal", DATASET.stat().st_size, SHA256)
    with duckdb.connect(config={"threads": 2}) as db:
        db.read_parquet(str(DATASET)).create_view("news")
        print("media, artikel, awal, akhir, hari terisi, hari kosong, judul kosong, kunci berulang")
        for row in profile(db):
            print(*row)
            if row[-2]:
                raise ValueError("Judul kosong ditemukan.")
        if args.source:
            compare(db, args.source)
            print("Proyeksi sumber cocok", args.source.stat().st_size)
            print("Tag hilang saat pembersihan", db.sql("""
                SELECT source, count(*) FILTER (WHERE tags_missing)
                FROM clean GROUP BY source ORDER BY source
            """).fetchall())
            print("Media, kelompok berulang, artikel, hash berbeda per kelompok", db.sql("""
                WITH repeated AS (
                    SELECT source, published_at, title, count(*) AS n,
                           count(DISTINCT content_sha256) AS hashes
                    FROM clean GROUP BY source, published_at, title HAVING count(*) > 1
                )
                SELECT source, count(*), sum(n), sum(hashes)
                FROM repeated GROUP BY source ORDER BY source
            """).fetchall())
        if args.online:
            check_remote(db)


if __name__ == "__main__":
    main()
