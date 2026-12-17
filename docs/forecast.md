# Prediksi jumlah artikel esok hari

Pada akhir hari UTC, berapa artikel yang diperkirakan masuk arsip masing-masing media keesokan harinya? Target menghitung artikel setelah pembersihan. Perubahan cakupan pengumpulan dapat memengaruhi angka ini. Hasil hanya menggambarkan arsip historis CNN Indonesia dan Tempo.

## Hasil uji 1 Januari–30 Mei 2020

Ada 151 tanggal uji per media. Model dipilih menurut MAE validasi terendah per media sebelum penilaian pada periode uji. MAE adalah rata-rata besar kesalahan absolut dalam artikel per hari. RMSE memberi bobot lebih besar pada kesalahan ekstrem. Nilai lebih kecil lebih baik.

| Media | Metode | MAE validasi | RMSE validasi | MAE uji | RMSE uji |
|---|---|---:|---:|---:|---:|
| CNN Indonesia | Minggu lalu | 21,077 | 32,593 | 25,868 | 41,885 |
| CNN Indonesia | Rata-rata empat pekan | 18,390 | 28,910 | 22,295 | 33,581 |
| CNN Indonesia | Ridge | 16,694 | 25,037 | 21,809 | 31,572 |
| CNN Indonesia | **Random Forest (terpilih)** | **16,625** | 25,783 | 21,954 | 31,718 |
| Tempo | Minggu lalu | 29,836 | 39,857 | 27,503 | 36,759 |
| Tempo | Rata-rata empat pekan | 26,079 | 35,380 | 25,623 | 32,930 |
| Tempo | **Ridge (terpilih)** | **22,607** | 29,373 | 20,964 | 27,856 |
| Tempo | Random Forest | 24,288 | 32,187 | 22,523 | 30,791 |

- **CNN Indonesia.** MAE Random Forest turun 15,13% dibanding hari yang sama minggu lalu. Selisih terhadap rata-rata empat pekan hanya 0,34 artikel per hari. Ridge sedikit lebih baik saat uji, tetapi pemilihan tetap mengikuti validasi.
- **Tempo.** MAE Ridge turun 23,78% dibanding minggu lalu. Rata-rata besar kesalahannya sekitar 21 artikel per hari.
- **Hari dengan galat besar.** Pada 25 Maret 2020 CNN mencatat 118 artikel dan prediksi sekitar 245. Pada 25 Mei 2020 Tempo mencatat 229 artikel dan prediksi sekitar 344. Prediksi berdasarkan pola rutin dapat meleset jauh. Rata-rata galat bertanda selama pengujian adalah −8,33 untuk CNN dan −4,47 untuk Tempo. Secara rata-rata model memperkirakan terlalu sedikit artikel meskipun dua contoh tersebut menunjukkan kelebihan prediksi.

Ini evaluasi historis satu periode. Selisih antarmodel belum diuji signifikansinya. Performa di periode lain dan penyebab perubahan volume belum diketahui.

## Rancangan evaluasi

1. DuckDB membaca kolom media dan waktu dari Parquet bersih ringkas setelah pemeriksaan SHA-256. Agregasi berjalan dengan dua thread dan batas pengelola memori DuckDB 256 MB. Python hanya menerima hitungan harian. Batas ini tidak mencakup memori Python atau model.
2. Periode dimulai 1 Januari 2015 agar kedua media memiliki cakupan kalender yang sebanding. Tahun 2014 parsial. Pada 31 Mei 2020 rekaman terakhir kedua media sekitar 16.50 UTC sehingga hari itu dikeluarkan sebagai potensi hari parsial.
3. Setiap target memerlukan 28 hari kalender sebelumnya dengan rekaman. Tanggal tanpa rekaman dan jendela yang melintasinya dikeluarkan. Dua celah Tempo pada 2 dan 9 April 2016 membuat 36 tanggal target tidak memenuhi syarat setelah memperhitungkan tumpang tindih. Hari bervolume rendah tetap dipakai jika ada rekaman.
4. Latihan awal sampai 31 Desember 2018 mencakup 1.433 hari CNN dan 1.397 hari Tempo. Validasi sepanjang 2019 memakai 365 hari per media. Model dilatih ulang dengan seluruh riwayat yang memenuhi syarat hingga 31 Desember 2019 (1.798 dan 1.762 hari). Parameter model tetap selama uji. Setiap hari, fitur diperbarui memakai nilai aktual yang sudah tersedia hingga kemarin. Ini simulasi satu hari ke depan secara bergulir.
5. Pembanding memakai volume tujuh hari sebelumnya dan rata-rata volume 7, 14, 21, serta 28 hari sebelumnya. Model juga menerima volume satu dan dua hari sebelumnya, rerata 7 dan 28 hari terakhir serta tujuh indikator hari dalam pekan. Tidak ada fitur dari isi, tag, atau kategori berita pada hari target.
6. Ridge memakai standardisasi yang dipelajari dari data latih dan alpha 10. Random Forest memakai 200 pohon, minimal lima observasi per daun, satu pekerja dan seed 42. Prediksi negatif dibatasi ke nol. Metrik memakai angka sebelum pembulatan.

## Reproduksi dan penggunaan

Jalankan dari akar repo. Jika arsip resmi sudah tersedia, lewati perintah persiapan. Perintah tersebut mengunduh dan mengganti Parquet ringkas di jalur standar.

```bash
python -m pip install -r requirements.txt pytest
python -m src.prepare_data
python -m src.forecast
python -m pytest -q
```

Dua eksekusi lokal menghasilkan tabel identik dengan scikit-learn 1.8.0, NumPy 2.1.3, DuckDB 2.0.1 dan Polars 2.2.0. Versi lain dapat memberi angka berbeda. [Kode evaluasi](../src/forecast.py) menghasilkan `data/processed/forecast_daily.parquet` berisi 730 baris validasi dan 302 baris uji. Hanya prediksi dan data agregat disimpan. File ini diabaikan Git dan perlu dibuat ulang atau disediakan saat deployment.

Untuk grafik evaluasi, pilih `split = 'test'`, pisahkan media, lalu bandingkan `actual`, `prediction` dan `weekly_naive` per tanggal. Gunakan `selected_model` untuk legenda. Kolom `error` adalah prediksi dikurangi aktual. Model memprediksi seluruh artikel per media sehingga filter kategori tidak berlaku pada grafik ini.

```sql
SELECT source, selected_model, count(*) AS days_tested,
       avg(abs(error)) AS mae, sqrt(avg(error * error)) AS rmse
FROM read_parquet('data/processed/forecast_daily.parquet')
WHERE split = 'test'
GROUP BY source, selected_model
ORDER BY source;
```
