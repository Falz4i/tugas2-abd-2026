"""Jalankan di dalam image tanpa Parquet lokal dari direktori /app."""
from pathlib import Path

from streamlit.testing.v1 import AppTest


def check():
    assert not list(Path(".").rglob("*.parquet")), "Image memuat salinan data"
    assert Path(".streamlit/config.toml").is_file(), "Tema dashboard hilang"
    assert not Path(".streamlit/secrets.toml").exists()
    app = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=180).run()
    assert not app.exception, app.exception
    assert not app.error, [e.value for e in app.error]
    counts = [m.value for m in app.metric]
    assert counts[:3] == ["848.028", "332.444", "515.584"], counts
    print("Artikel dan media", counts)
    for view in ["Kategori", "Judul serupa", "Prediksi harian"]:
        selector = next(box for box in app.selectbox if box.label == "Pilih analisis")
        selector.select(view).run()
        assert not app.exception and not app.error, app.exception
        assert any("Sumber analisis" in c.value and "Hugging Face" in c.value
                   for c in app.caption), [e.value for e in app.info]
        if view == "Prediksi harian":
            expected = {
                "MAE model": ["21,95", "20,96"],
                "MAE pembanding": ["25,87", "27,50"],
                "RMSE model": ["31,72", "27,86"],
            }
            for label, values in expected.items():
                actual = [m.value for m in app.metric if m.label == label]
                assert actual == values, (label, actual, values)
        else:
            assert len(app.dataframe[-1].value) == (26 if view == "Kategori" else 30)
        print(view, "OK")


if __name__ == "__main__":
    check()
