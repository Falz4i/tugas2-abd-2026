"""Periksa akses anonim, ukuran, checksum publik dan kueri setiap berkas v2."""
import json
from datetime import date
from urllib.request import urlopen

import duckdb

from src.audit_data import REPO, digest
from src.build_release import ROOT
from src.queries import (
    HF_DASHBOARD,
    HF_ROOT,
    category_summary,
    forecast_summary,
    related_titles,
)


def check():
    with urlopen(f"https://huggingface.co/api/datasets/{REPO}?blobs=true", timeout=60) as r:
        info = json.load(r)
    if info["private"] or info["gated"] or info["disabled"]:
        raise ValueError("Dataset belum publik.")
    files = {item["rfilename"]: item for item in info["siblings"]}
    for path in [ROOT / "articles.parquet", ROOT / "dashboard.parquet",
                 ROOT.parent / "forecast_daily.parquet"]:
        remote = files["v2/" + path.name]
        with path.open("rb") as stream:
            if digest(stream) != remote["lfs"]["sha256"] or path.stat().st_size != remote["size"]:
                raise ValueError(path.name)
        print(path.name, remote["size"], remote["lfs"]["sha256"])
    if files["v2/articles.parquet"]["size"] <= 500 * 1024**2:
        raise ValueError("Skala data perlu diperiksa.")
    with duckdb.connect() as db:
        n = db.execute("""
            SELECT count(*), count(category), count(published_at)
            FROM read_parquet(?)
        """, [HF_ROOT + "v2/articles.parquet"]).fetchall()[0]
    start, end = date(2014, 8, 1), date(2020, 5, 1)
    if n != (848028, 848028, 848028):
        raise ValueError(n)
    if category_summary(start, end, path=HF_DASHBOARD)["articles"].sum() != 848028:
        raise ValueError("Agregasi kategori tidak cocok.")
    if forecast_summary(start, end).height != 302 or related_titles(start, end).height != 30:
        raise ValueError("Periksa prediksi atau pasangan.")
    print("Revisi publik tervalidasi", info["sha"])


if __name__ == "__main__":
    check()
