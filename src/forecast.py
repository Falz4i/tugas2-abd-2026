"""Evaluasi prediksi volume arsip esok hari per media, tanpa membaca teks artikel."""
import os
from datetime import date, timedelta
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import polars as pl
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.audit_data import digest
from src.prepare_data import COUNTS, DATASET, SHA256

START = date(2015, 1, 1)
VALID = date(2019, 1, 1)
TEST = date(2020, 1, 1)
END = date(2020, 5, 30)
OUTPUT = DATASET.with_name("forecast_daily.parquet")
BASE = "weekly_naive"
MODELS = (BASE, "weekly_mean", "ridge", "random_forest")


def daily_counts(path):
    with duckdb.connect(config={"threads": 2, "memory_limit": "256MB"}) as db:
        rows = db.execute("""
            SELECT source, published_at::DATE AS day, count(*) AS n
            FROM read_parquet(?) GROUP BY 1, 2 ORDER BY 1, 2
        """, [str(path)]).fetchall()
    result = {name: {} for name in COUNTS}
    for name, day, n in rows:
        result[name][day] = n
    if {name: sum(series.values()) for name, series in result.items()} != COUNTS:
        raise ValueError("Jumlah artikel per media berubah.")
    return result


def features(series, day):
    """Semua posisi lag dihitung menurut kalender, termasuk jika ada celah."""
    history = [series.get(day - timedelta(days=i)) for i in range(1, 29)]
    if None in history:
        return None
    week = history[6::7]
    return [
        history[6], np.mean(week), history[0], history[1], history[13],
        history[20], history[27], np.mean(history[:7]), np.mean(history),
        *[int(day.weekday() == i) for i in range(7)],
    ]


def samples(series):
    data = {day: n for day, n in series.items() if START <= day <= END}
    rows = []
    for day in sorted(data):
        x = features(data, day)
        if x is not None:
            rows.append((day, x, data[day]))
    if not rows:
        raise ValueError("Riwayat 28 hari tidak tersedia.")
    dates, x, y = zip(*rows, strict=True)
    return np.asarray(dates), np.asarray(x, dtype=float), np.asarray(y)


def predict(x, y, future):
    models = {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10.0)),
        "random_forest": RandomForestRegressor(
            n_estimators=200, min_samples_leaf=5, random_state=42, n_jobs=1
        ),
    }
    predictions = {BASE: future[:, 0], "weekly_mean": future[:, 1]}
    for name, model in models.items():
        model.fit(x, y)
        predictions[name] = np.maximum(0, model.predict(future))
    return predictions


def scores(actual, prediction):
    error = np.asarray(prediction, dtype=float) - np.asarray(actual, dtype=float)
    return float(np.mean(np.abs(error))), float(np.sqrt(np.mean(error ** 2)))


def evaluate(source, series):
    dates, x, y = samples(series)
    results = []
    selected = None
    for split, cutoff, stop in [
        ("validation", VALID, TEST), ("test", TEST, END + timedelta(days=1))
    ]:
        train = dates < cutoff
        target = (dates >= cutoff) & (dates < stop)
        if not train.any() or not target.any():
            raise ValueError(f"Data tidak cukup untuk {source} pada {split}.")
        forecasts = predict(x[train], y[train], x[target])
        if split == "validation":
            selected = min(MODELS, key=lambda m: scores(y[target], forecasts[m])[0])
        results.append(pl.DataFrame({
            "source": source, "day": dates[target].tolist(), "split": split,
            "train_days": int(train.sum()), "actual": y[target], **forecasts,
            "selected_model": selected, "prediction": forecasts[selected],
            "error": forecasts[selected] - y[target],
        }))
    return pl.concat(results)


def run():
    with DATASET.open("rb") as stream:
        if digest(stream) != SHA256:
            raise ValueError("Gunakan Parquet rilis yang ditetapkan oleh src.prepare_data.")
    series = daily_counts(DATASET)
    frame = pl.concat([evaluate(name, data) for name, data in series.items()])
    for group in frame.partition_by(["source", "split"], maintain_order=True):
        print(group["source"][0], group["split"][0], group["train_days"][0],
              group.height, group["selected_model"][0])
        for model in MODELS:
            mae, rmse = scores(group["actual"], group[model])
            print(f"  {model:16} MAE {mae:.3f}  RMSE {rmse:.3f}")
    with TemporaryDirectory(dir=OUTPUT.parent) as tmp:
        staged = os.path.join(tmp, OUTPUT.name)
        frame.write_parquet(staged, compression="zstd")
        if not pl.read_parquet(staged).equals(frame):
            raise ValueError("Hasil pembacaan ulang prediksi berbeda.")
        os.replace(staged, OUTPUT)
    return frame


if __name__ == "__main__":
    run()
