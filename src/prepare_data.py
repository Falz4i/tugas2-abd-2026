"""Siapkan Parquet dashboard dari rilis publik atau Parquet bersih dari src.clean_news atau Tugas 1."""
import argparse
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

DATASET = Path(__file__).resolve().parents[1] / "data/processed/jejak_liputan.parquet"
REVISION = "0404d9dd52f052b23340c9afd73c7a97072be1e0"
URL = f"https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia/resolve/{REVISION}/jejak_liputan.parquet"
SHA256 = "61bfbe612a654fc3b21250be0bda6b2b86addc59381cbdbf34efcf4bea1ce283"
COUNTS = {"CNN Indonesia": 332444, "Tempo": 515584}


def validate(path):
    counts = {}
    with pq.ParquetFile(path) as archive:
        if archive.schema_arrow.names != ["source", "published_at", "title", "month"]:
            raise ValueError("Kolom Parquet tidak sesuai skema dashboard.")
        for batch in archive.iter_batches(batch_size=32768):
            if any(col.null_count for col in batch.columns):
                raise ValueError("Ada nilai kosong dalam data dashboard.")
            if pc.any(pc.equal(pc.utf8_trim_whitespace(batch["title"]), "")).as_py():
                raise ValueError("Judul kosong dalam data dashboard.")
            for row in pc.value_counts(batch["source"]).to_pylist():
                media = row["values"]
                counts[media] = counts.get(media, 0) + row["counts"]
            month = pc.floor_temporal(batch["published_at"], unit="month").cast(pa.date32())
            if not month.equals(batch["month"]):
                raise ValueError("Bulan tidak cocok dengan waktu terbit.")
    if counts != COUNTS:
        raise ValueError("Jumlah artikel per media tidak sesuai.")


def project(source, staging):
    columns = ["source", "published_at", "title"]
    with pq.ParquetFile(source) as archive:
        schema = pa.schema([archive.schema_arrow.field(c) for c in columns]
                           + [pa.field("month", pa.date32())])
        with pq.ParquetWriter(staging, schema, compression="zstd") as writer:
            for batch in archive.iter_batches(batch_size=32768, columns=columns):
                month = pc.floor_temporal(batch["published_at"], unit="month").cast(pa.date32())
                writer.write_batch(pa.RecordBatch.from_arrays([*batch.columns, month], schema=schema))


def prepare(source, output):
    if source is not None and source.resolve() == output.resolve():
        raise ValueError("Keluaran proyeksi harus berbeda dari sumber.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        if source is None:
            with urlopen(URL, timeout=60) as response, staging.open("wb") as target:
                digest = hashlib.sha256()
                while chunk := response.read(1024 * 1024):
                    digest.update(chunk)
                    target.write(chunk)
            if digest.hexdigest() != SHA256:
                raise ValueError("Checksum unduhan berbeda dari rilis dataset.")
        else:
            project(source, staging)
        validate(staging)
        os.replace(staging, output)
    finally:
        staging.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Parquet bersih Tugas 1. Default: unduh rilis publik.")
    parser.add_argument("--output", type=Path, default=DATASET)
    args = parser.parse_args()
    prepare(args.source, args.output)
    print(f"848.028 artikel tervalidasi: {args.output}")
