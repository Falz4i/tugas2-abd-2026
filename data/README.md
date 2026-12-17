# Data Jejak Liputan Indonesia

Dashboard membandingkan porsi judul berita yang memuat kata atau frasa tertentu pada arsip CNN Indonesia dan Tempo. Satu baris mewakili satu artikel yang lolos pembersihan Tugas 1.

## Ketentuan data teks untuk rilis

Setiap dokumen perlu memiliki waktu dan kategori atau wilayah. Skema lokal memuat waktu dan media. Kesesuaian kategori perlu diperiksa sebelum rilis. Hasil NLP, termasuk label isu, harus dihitung secara offline dan disimpan dalam Parquet sebelum dibaca dashboard melalui `hf://`. Berkas ringkas 26 MB saja belum membuktikan ambang skala data pada rubrik.

## Sumber dan cakupan

Dataset **Indonesia News** dihimpun oleh azizainunnajib. Tiga berkas sumbernya adalah `cnn.csv`, `tempo.csv`, dan `tempo010619310520.csv`. [Unduh dataset di Kaggle](https://www.kaggle.com/datasets/azizainunnajib/indonesia-news).

| Tahap | Format | Jumlah artikel | Ukuran |
|---|---|---:|---:|
| Arsip awal | 3 CSV | 988.814 | 2,16 GB |
| Hasil pembersihan Tugas 1 | Parquet | 848.028 | 639,60 MB |
| Input dashboard, `data/processed/jejak_liputan.parquet` | Parquet, kompresi Zstandard | 848.028 | sekitar 26 MB |

Arsip mencakup **4 Agustus 2014 sampai 31 Mei 2020** dengan interpretasi waktu UTC. Tahun 2014 dan 2020 hanya tercakup sebagian. Jumlah artikel setelah pembersihan adalah **332.444 untuk CNN Indonesia** dan **515.584 untuk Tempo**. Saat membandingkan media, gunakan total artikel masing-masing media dalam bulan yang dipilih sebagai penyebut.

## Skema Parquet dashboard

| Kolom | Tipe | Arti |
|---|---|---|
| `source` | String | Nama media untuk pengelompokan dan perbandingan. |
| `published_at` | Timestamp, mikrodetik | Waktu terbit yang diinterpretasikan sebagai UTC. Berkas menyimpannya tanpa penanda zona waktu. |
| `title` | String | Judul artikel untuk pencarian frasa dan pemeriksaan konteks. |
| `month` | Date | Tanggal pertama bulan terbit, diturunkan dari `published_at` untuk agregasi bulanan. |

## Unduh data siap pakai

Simpan berkas sebagai `data/processed/jejak_liputan.parquet` di repositori Tugas 2. Tautan unduhan menunjuk revisi yang dipakai tim agar hasil analisis dapat direproduksi. [Halaman dataset Hugging Face](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia) · [Unduh Parquet, 26,04 MB](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia/resolve/0404d9dd52f052b23340c9afd73c7a97072be1e0/jejak_liputan.parquet?download=true).

Dari direktori utama Tugas 2, pasang dependensi proyek lalu unduh rilis dengan perintah berikut. Skrip memeriksa SHA-256 sebelum menempatkan berkas di jalur dashboard.

```powershell
python -m pip install -r requirements.txt
python -m src.prepare_data
```

## Membuat ulang dari data Tugas 1

Untuk memakai sumber lokal, gunakan Parquet bersih yang dihasilkan notebook pembersihan Tugas 1. Skrip memilih kolom, membentuk bulan UTC, dan memeriksa jumlah artikel per media sebelum mengganti berkas keluaran.

```powershell
python -m src.prepare_data --source "../../tugas1-abd-2026/data/processed/indonesia_news_clean.parquet"
```

## Menggunakan kueri dari Streamlit

```python
from datetime import date
from src.queries import monthly_summary, sample_titles

awal = akhir = date(2014, 8, 1)
tren = monthly_summary(awal, akhir, keyword="pemilu")
contoh = sample_titles(awal, akhir, sources=["CNN Indonesia"], keyword="pemilu")
```

Kedua fungsi mengembalikan DataFrame Polars. Rentang mencakup bulan awal dan akhir. Ringkasan menghasilkan kolom `month`, `source`, `total`, `hits`, dan `pct` (0–100). Kata kunci kosong menampilkan volume dengan `hits` dan `pct` kosong. Bulan tanpa arsip memiliki `total=0` dan `pct` kosong. Untuk ringkasan lintas bulan, hitung ulang persentase dari jumlah seluruh kecocokan dibagi jumlah seluruh artikel. Kueri judul mengembalikan hingga 100 baris.
Uji penerimaan backend menggunakan data lokal dapat dijalankan dari akar repositori dengan `python -m unittest discover -s tests`.

## Audit Parquet dan Hugging Face

Jalankan dari akar repo setelah menyiapkan rilis resmi. Tanpa argumen, audit memeriksa skema, jumlah per media, bulan, SHA-256 dan profil waktu lokal. Opsi sumber membutuhkan Parquet bersih Tugas 1. Opsi daring membaca metadata, mengunduh revisi tetap untuk verifikasi dan menjalankan agregasi DuckDB lewat `hf://`.

```powershell
python -m src.audit_data
python -m src.audit_data --source "../../tugas1-abd-2026/data/processed/indonesia_news_clean.parquet" --online
```

### Hasil pemeriksaan

| Media | Rentang UTC dalam arsip | Artikel | Hari terisi | Hari tanpa rekaman dalam rentang | Tag hilang sebelum pengisian |
|---|---|---:|---:|---:|---:|
| CNN Indonesia | 4 Agustus 2014 sampai 31 Mei 2020 | 332.444 | 1.999 | 129 | 19.092 |
| Tempo | 31 Desember 2014 sampai 31 Mei 2020 | 515.584 | 1.977 | 2 | 2.528 |

- Semua 848.028 baris cocok dengan sumber bersih pada kolom media, waktu, dan judul. Perbandingan dua arah memakai `EXCEPT ALL` agar jumlah kemunculan tiap baris ikut diperiksa. Bulan sesuai waktu terbit. Tidak ada nilai null di empat kolom atau judul kosong.
- Ada 13 pasangan CNN Indonesia dan 4 pasangan Tempo dengan media, waktu dan judul identik. Hash isi dalam setiap pasangan berbeda. Pertahankan kedua rekaman dan hindari menyimpulkan jumlah peristiwa unik dari jumlah artikel.
- Hari kosong dihitung di antara tanggal pertama dan terakhir tiap media. Tandai sebagai celah arsip sebelum analisis deret waktu. Tidak ada bukti bahwa volume penerbitan pada hari tersebut nol.
- Gunakan penanda `tags_missing` dari arsip bersih karena tag kosong sudah diisi. Tag belum menjadi kategori baku. Tentukan kategori atau wilayah sebelum rilis dan simpan hasil NLP secara offline.

### Verifikasi rilis publik

[Revisi yang diperiksa](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia/tree/9c71915b9a85724a4c2f29ee9e6ea6f11b52955a) dapat dibaca tanpa login. DuckDB 2.0.1 mengembalikan jumlah per media seperti tabel di atas dari `hf://datasets/Falzz/jejak-liputan-indonesia/jejak_liputan.parquet`. Metadata LFS revisi tersebut, unduhan revisi tetap pada bagian sebelumnya, dan berkas lokal memiliki SHA-256 yang sama.

```text
61bfbe612a654fc3b21250be0bda6b2b86addc59381cbdbf34efcf4bea1ce283
```

[Metadata Kaggle](https://www.kaggle.com/api/v1/datasets/view/azizainunnajib/indonesia-news) dan kartu dataset Hugging Face mencantumkan CC BY-NC 4.0. Pertahankan atribusi dan catatan perubahan. Periksa hak atas isi artikel serta risiko data pribadi sebelum membagikan teks lengkap.

**Batas bukti skala.** Sumber mentah berukuran 2.162.503.032 byte dan Parquet bersih lokal 639.603.850 byte. Rilis publik hanya 26.035.873 byte dengan 848.028 artikel. Tautan ini sendiri belum memenuhi ambang [rubrik skala data](../README.md#penilaian). Konfirmasikan penerimaan bukti sumber dan pipeline dengan dosen atau pilih data yang memenuhi ambang dan boleh dipublikasikan.
