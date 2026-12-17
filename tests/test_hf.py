from datetime import date

import duckdb
import numpy as np
import pytest

from src import queries as q
from src.build_release import match_day


def test_remote_paths_and_unknown_repo():
    assert q._location(q.HF_DASHBOARD) == q.HF_DASHBOARD
    with pytest.raises(ValueError):
        q._location("hf://datasets/other/data/file.parquet")


def test_cross_media_and_zero_vectors():
    vectors = np.array([[1., 0.], [1., 0.], [0., 0.]])
    ids, scores = match_day(vectors, np.array(["Tempo", "CNN Indonesia", "Tempo"]))
    assert ids.tolist() == [1, 0, -1]
    assert scores.tolist() == [1, 1, 0]
    ids, _ = match_day(vectors, np.array(["Tempo"] * 3))
    assert ids.tolist() == [-1] * 3


def test_forecast_excludes_validation_and_outside_month(tmp_path):
    path = tmp_path / "pred.parquet"
    duckdb.sql("""
        SELECT 'Tempo' AS source, d AS day, s AS split, 10 AS actual, 11 AS prediction,
               'ridge' AS selected_model, 9 AS weekly_naive, 1 AS error
        FROM (VALUES (DATE '2020-01-03','validation'), (DATE '2020-01-31','test'),
                     (DATE '2020-02-01','test')) t(d,s)
    """).write_parquet(str(path))
    jan = date(2020, 1, 1)
    result = q.forecast_summary(jan, jan, ["Tempo"], path)
    assert result["day"].to_list() == [date(2020, 1, 31)]
    assert q.forecast_summary(jan, jan, ["CNN Indonesia"], path).is_empty()


def test_related_filters_by_score(tmp_path):
    path = tmp_path / "pairs.parquet"
    duckdb.sql("""
        SELECT DATE '2020-01-01' AS month, TIMESTAMP '2020-01-01' AS published_at,
               * FROM (VALUES (1, 'CNN Indonesia','A',3,0.95),
                              (2, 'CNN Indonesia','B',3,0.79),
                              (3, 'Tempo','C',1,0.95))
               t(article_id,source,title,related_id,cosine)
    """).write_parquet(str(path))
    jan = date(2020, 1, 1)
    result = q.related_titles(jan, jan, path)
    assert result["cnn"].to_list() == ["A"]
    assert result["tempo"].to_list() == ["C"]
