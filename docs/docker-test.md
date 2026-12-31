# Pengujian Docker Jejak Liputan Indonesia

Pada 18 Desember 2026, tim menguji perubahan Docker di atas kode aplikasi hasil merge PR #6 (`7aba0b2`). Image lokal memakai Linux, Python 3.12.16, Streamlit 1.68.0 dan DuckDB 2.0.1. Versi ini tercatat saat uji dan dapat berubah pada build berikutnya karena requirements.txt menetapkan batas minimum.

## Reproduksi

Jalankan Docker Desktop dengan Linux containers. Dari akar repo, jalankan perintah berikut dengan koneksi internet. Pilih nama container lain jika nama ini masih digunakan.

```powershell
docker build -t jejak-liputan:pr7-tested .
docker run -d --name jejak-liputan-pr7 -p 127.0.0.1:18501:8501 jejak-liputan:pr7-tested
docker exec jejak-liputan-pr7 python -m pip check
docker exec jejak-liputan-pr7 python -u -m scripts.check_dashboard
docker inspect --format '{{.State.Health.Status}}' jejak-liputan-pr7
Invoke-RestMethod http://127.0.0.1:18501/_stcore/health
```

Port 18501 di laptop mengarah ke port 8501 dalam container. Buka [dashboard lokal](http://127.0.0.1:18501). Gunakan `docker stop jejak-liputan-pr7` setelah selesai dan `docker start jejak-liputan-pr7` untuk menjalankan kembali.

## Hasil

| Pemeriksaan | Hasil |
|---|---|
| Proses dan dependensi | Pengguna non-root dashboard, pip check lulus |
| Kesehatan | Docker healthy dan endpoint HTTP menjawab ok |
| Konteks aplikasi | Tema tersedia. Tidak ada Parquet lokal atau secrets.toml di /app |
| Ringkasan artikel | 848.028 artikel, terdiri dari 332.444 CNN Indonesia dan 515.584 Tempo |
| Kategori dan judul serupa | 26 baris kategori per kombinasi media dan kategori, 30 pasangan judul |
| Prediksi | Dua ringkasan MAE dan RMSE, satu per media |

AppTest mengeksekusi app.py dari dalam image dan memilih ketiga tampilan dengan rentang bawaan. Semua analisis menunjukkan sumber Hugging Face. Tes ini memerlukan jaringan. Endpoint kesehatan hanya memeriksa proses server.

Streamlit Community Cloud memakai branch main, app.py dan requirements.txt secara langsung. Image Docker ini hanya untuk pengujian lokal.

## Verifikasi Streamlit Community Cloud

Pada 18 Desember 2026, [Jejak Liputan Indonesia](https://jejak-liputan-indonesia.streamlit.app/) berhasil dijalankan dari `Falz4i/tugas2-abd-2026`, branch `main`, berkas `app.py` dan Python 3.12 tanpa menambahkan secrets. Opsi akses publik aktif. Pemeriksaan dilakukan melalui browser pemilik aplikasi.

Dengan filter bawaan, aplikasi membaca 848.028 artikel dari Hugging Face. Tabel kategori dan pasangan judul tampil. Grafik prediksi menampilkan 151 hari uji per media. CNN Indonesia mencatat MAE 21,95 dan RMSE 31,72. Tempo mencatat MAE 20,96 dan RMSE 27,86. Nilai sesuai dengan [evaluasi lokal](forecast.md) setelah pembulatan.

## Uji regresi setelah PR #9–11

Pada 18 Desember 2026, image yang dibangun dari aplikasi di `1fd88e8` dengan skrip uji yang diperbarui mencapai status `healthy`. AppTest memeriksa ketiga pilihan analisis menggunakan data Hugging Face tanpa Parquet lokal. Pada rentang bawaan, skrip membaca kartu metrik prediksi sesuai urutan CNN Indonesia dan Tempo. Pemeriksaan mencakup MAE model (21,95 dan 20,96), MAE pembanding (25,87 dan 27,50), serta RMSE model (31,72 dan 27,86). Jika versi data atau model berubah, verifikasi kembali angka acuan terhadap hasil evaluasi sebelum memperbarui tes.
