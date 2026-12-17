---
language:
- id
license: cc-by-nc-4.0
pretty_name: Jejak Liputan Indonesia
size_categories:
- 100K<n<1M
configs:
- config_name: articles
  default: true
  data_files: v2/articles.parquet
- config_name: dashboard
  data_files: v2/dashboard.parquet
- config_name: forecast
  data_files: v2/forecast_daily.parquet
- config_name: archive
  data_files: jejak_liputan.parquet
---

# Jejak Liputan Indonesia

Arsip 848.028 judul berita CNN Indonesia (332.444) dan Tempo (515.584) dari 4 Agustus 2014 hingga 31 Mei 2020. Tahun pertama dan terakhir parsial. Satu baris mewakili satu artikel setelah pembersihan. Revisi berita dapat muncul lebih dari sekali.

Data diolah dari [Indonesia News oleh azizainunnajib di Kaggle](https://www.kaggle.com/datasets/azizainunnajib/indonesia-news). Lisensi sumber [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Cantumkan atribusi dan perubahan untuk penggunaan nonkomersial. Judul dapat menyebut nama individu. Hindari membuat profil individu atau menarik kesimpulan faktual dari judul saja.

## Pilihan berkas

- [Artikel dan indeks kemiripan](v2/articles.parquet) berisi 848.028 dokumen dengan waktu UTC, media, judul, bulan, kategori dan vektor LSA 192 dimensi. Ukuran terkompresi 637.890.567 byte pada rilis awal v2. Tidak memuat teks lengkap.
- [Dashboard](v2/dashboard.parquet) adalah proyeksi artikel tanpa vektor. [Arsip awal](jejak_liputan.parquet) berisi empat kolom. Jangan menjumlahkan baris ketiga konfigurasi karena dokumennya sama.
- [Prediksi volume](v2/forecast_daily.parquet) berisi 730 baris validasi 2019 dan 302 baris uji 1 Januari–30 Mei 2020 per kombinasi tanggal dan media. Gunakan split test untuk membandingkan actual, prediction dan weekly_naive. Error dihitung sebagai prediksi dikurangi aktual.

## Pengolahan dan keterbatasan

Tim menyaring teks kosong, tanggal tidak valid dan duplikasi. Kategori ditentukan secara offline dari kamus tag dan judul. Sebanyak 193.055 artikel belum terpetakan. Kategori bukan label editorial.

TF-IDF dan TruncatedSVD dilatih dari sampel 100.000 judul untuk eksplorasi retrospektif. Vektor title_lsa dipakai untuk menghitung kemiripan kosinus. related_id merujuk article_id dari media lain pada tanggal UTC yang sama dengan skor positif tertinggi. Nilai kosong berarti tidak ada pasangan yang memenuhi syarat. Identitas hanya berlaku dalam satu rilis. Skor tinggi tidak membuktikan peristiwa yang sama. Vektor dan kategori tidak dipakai dalam pelatihan prediksi volume.

Celah arsip tidak berarti nol publikasi. Evaluasi volume memakai riwayat 28 hari lengkap dan pemilihan model berdasarkan MAE validasi. [Kode proyek dan dokumentasi](https://github.com/Falz4i/tugas2-abd-2026).
