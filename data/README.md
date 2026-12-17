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

## Membersihkan CSV asli di Tugas 2

Unduh Indonesia News dari tautan Kaggle di atas dan ekstrak ketiga CSV ke `data/raw/archive/`. Jalankan perintah berikut dari akar repo setelah menginstal dependensi. Opsi `--raw` juga menerima lokasi folder CSV lain. Jalur ini dapat dijalankan tanpa notebook Tugas 1.

```powershell
python -m src.clean_news --raw data/raw/archive
python -m src.prepare_data --source data/processed/indonesia_news_clean.parquet --output data/processed/rebuilt.parquet
python -m src.build_categories --source data/processed/indonesia_news_clean.parquet --output data/processed/categories_check.parquet
```

Arsip bersih memuat isi artikel dan tag. Simpan secara lokal di `data/processed/` dan jangan unggah ke Git atau Hugging Face. Proyeksi dan kategori di atas memakai nama terpisah agar rilis dashboard tetap utuh. Untuk membandingkan proyeksi dengan rilis resmi, jalankan `python -m src.prepare_data` lalu `python -m src.audit_data --source data/processed/indonesia_news_clean.parquet`. Kompresi dan pembagian blok dapat mengubah checksum meskipun baris sama.

| Tahap | Baris tersisa | Dikeluarkan |
|---|---:|---:|
| Tiga CSV | 988.814 | 0 |
| Judul dan isi terisi setelah normalisasi spasi | 974.501 | 14.313 |
| Waktu Unix milidetik valid, 2014–2020 UTC | 974.497 | 4 |
| Isi minimal 100 karakter | 967.113 | 7.384 |
| Deduplikasi | 848.028 | 119.085 |

Polars membaca CSV secara bertahap dan menulis Parquet sementara. Tag kosong menjadi `Tidak diketahui` dengan penanda `tags_missing`. DuckDB menghitung kuartil panjang isi per media sebelum deduplikasi dengan batas memori 1 GB untuk koneksinya. Artikel di luar pagar 1,5 IQR tetap disimpan dengan penanda. Batas memori itu tidak mencakup Polars.

Untuk kombinasi media, judul ternormalisasi dan SHA-256 isi yang sama, skrip mengambil kemunculan pertama menurut urutan `cnn.csv`, `tempo.csv`, `tempo010619310520.csv` dan posisi baris. Judul sama dengan isi berbeda tetap dipertahankan. Validasi jumlah per media dan keunikan dilakukan sebelum mengganti keluaran. Proyeksi dashboard diproses per 32.768 baris.

Pada pengujian 18 Desember 2026, seluruh 14 kolom arsip bersih cocok dengan hasil Tugas 1 dan keempat kolom proyeksi cocok dengan unduhan resmi, termasuk urutan 848.028 baris. Jalankan `python -m pytest -q tests/test_clean_news.py` untuk menguji aturan pada data sintetis tanpa mengunduh CSV.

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

**Audit rilis awal.** Sumber mentah berukuran 2.162.503.032 byte dan Parquet bersih lokal 639.603.850 byte. Rilis awal 26.035.873 byte dipertahankan untuk kompatibilitas. Bukti skala untuk versi baru menggunakan satu berkas artikel yang memuat indeks pencarian judul.

## Kategori berita offline

Dari akar repositori, siapkan Parquet bersih hasil notebook `02_data_cleaning.ipynb` Tugas 1. Berkas publik empat kolom tidak memiliki `tags` dan `tags_missing` yang dibutuhkan untuk membangun kategori.

```powershell
python -m src.build_categories --source "../../tugas1-abd-2026/data/processed/indonesia_news_clean.parquet"
```

Perintah menghasilkan `data/processed/jejak_liputan_kategori.parquet`. Rilis lama tetap tersedia. DuckDB memakai dua thread dan batas pengelola memori 512 MB dengan ruang sementara di disk. Pipeline membaca kolom yang dibutuhkan, memeriksa metadata wajib, jumlah artikel masing-masing media serta bulan, lalu mengganti keluaran hanya setelah validasi berhasil.

### Cara membaca hasil

Setiap artikel mendapat satu label dari [kamus kategori](../src/build_categories.py). Pipeline mencari istilah utuh pertama dari kiri pada tag tanpa membedakan kapitalisasi. Untuk istilah yang mulai di posisi sama, frasa terpanjang didahulukan. Jika tag hilang atau tidak cocok, pipeline memeriksa judul. Urutan tag bisa memengaruhi hasil pada artikel lintas isu. Nama orang atau negara saja tidak cukup untuk menyimpulkan topik.

Empat kolom lama tetap tersedia. Kolom tambahan adalah `category` (12 topik atau Belum terpetakan), `category_source` (tag, judul, atau tanpa kecocokan) dan `category_term` (istilah yang cocok atau string kosong). Teks lengkap dan daftar tag tidak disalin ke keluaran.

| Media | Dari tag | Dari judul | Belum terpetakan | Cakupan |
|---|---:|---:|---:|---:|
| CNN Indonesia | 218.186 | 41.691 | 72.567 | 78,17% |
| Tempo | 346.647 | 48.449 | 120.488 | 76,63% |
| Total | 564.833 | 90.140 | 193.055 | 77,23% |

Cakupan mengukur proporsi artikel dengan kecocokan kamus. Ketepatan label belum diuji dengan sampel beranotasi manusia. Istilah ambigu dan perbedaan praktik pemberian tag antar media dapat memengaruhi perbandingan. Kategori ini merupakan metadata turunan untuk eksplorasi dan belum memenuhi komponen pelatihan serta evaluasi model.

### Kueri untuk dashboard

```python
from datetime import date
from src.queries import category_summary

hasil = category_summary(date(2014, 8, 1), date(2020, 5, 31))
print(hasil)
```

Kueri mengembalikan `source`, `category`, `articles` dan `pct`. Persentase memakai semua artikel per media pada rentang bulan inklusif, termasuk yang belum terpetakan. Kombinasi tanpa data tidak menghasilkan baris. Pada seluruh arsip, total per media cocok dengan 332.444 dan 515.584 artikel. Perbandingan dua arah pada media, waktu dan judul dengan sumber bersih juga cocok, termasuk jumlah kemunculan setiap baris.

## Rilis v2

Berkas utama `v2/articles.parquet` memuat 848.028 artikel dengan kategori, waktu, dan vektor pencarian lintas media. Ukuran publik 637.890.567 byte setelah kompresi Zstandard. Ambang 500 MB dinilai dari berkas ini sendiri. Jangan menjumlahkan salinan proyeksi maupun baris prediksi. [Kartu dataset](../docs/hf-card.md) memuat daftar kolom dan sumber.

### Bukti verifikasi publik

[Rilis v2 yang diuji](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia/tree/d34bbe91e39e307cb6929f0dac35c3fe174851c9/v2) · [Berkas utama untuk verifikasi ukuran](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia/blob/d34bbe91e39e307cb6929f0dac35c3fe174851c9/v2/articles.parquet)

Pada 18 Desember 2026, permintaan HTTP tanpa login untuk empat byte pertama setiap Parquet berhasil (206, PAR1). Ketiga checksum SHA-256 pada metadata Hugging Face cocok dengan berkas lokal. DuckDB membaca 848.028 artikel dengan waktu dan kategori terisi. Streamlit AppTest berjalan tanpa Parquet lokal dan menampilkan arsip, kategori, pasangan judul serta prediksi dari Hugging Face. Pengujian ini dilakukan sebelum deployment Streamlit Community Cloud.

### Indeks kemiripan

Dari 100.000 judul yang dipilih dengan urutan hash ID, TF-IDF menghasilkan 18.837 istilah. TruncatedSVD (seed 42) merangkum pola kemunculan kata ke 192 dimensi float32. Model ini menjelaskan sekitar 16,43% variasi pada sampel. Kegunaannya terbatas pada eksplorasi kemiripan leksikal. Proses per bulan menormalisasi vektor dan membandingkan judul antarmedia dalam hari UTC yang sama. Sebanyak 154 vektor nol tidak diberi pasangan. Artikel yang tidak punya pasangan tetap dihitung.

Setiap artikel mendapat paling banyak satu kandidat dengan skor kosinus positif tertinggi. Pasangan bersifat terarah. Ada 104.407 rekaman dengan skor minimal 0,80 untuk kedua arah secara keseluruhan. Dashboard menampilkan sampai 30 kandidat terbaru dari CNN ke Tempo. Ambang eksploratif tersebut belum dikalibrasi dengan label manusia. Topik dan peristiwa perlu diperiksa dari konteks. Indeks retrospektif ini tidak masuk fitur forecasting.

### Reproduksi dan pemeriksaan

Siapkan arsip resmi, hasil kategori dan prediksi dari langkah terdahulu. Jalankan dari akar repo.

```bash
python -m src.build_release
python -m src.verify_release
```

Hasil utama dan proyeksi berada di `data/processed/v2/`. File prediksi berasal dari `data/processed/forecast_daily.parquet`. Untuk publikasi, gunakan tiga file Parquet sesuai jalur pada kartu dataset dan pasang kartu sebagai README di repo dataset. Pertahankan arsip empat kolom di akar. Setelah publikasi, jalankan `python -m src.verify_online` dari mesin pembuat rilis untuk membandingkan checksum dan menguji akses publik. Pembuatan ulang dengan versi pustaka lain bisa menghasilkan checksum baru.

### Kueri aplikasi

Arsip utama memakai `jejak_liputan.parquet`, kategori dan pasangan judul memakai `v2/dashboard.parquet`, sedangkan evaluasi hanya membaca split uji dari `v2/forecast_daily.parquet`. Semua jalur berada di bawah `hf://datasets/Falzz/jejak-liputan-indonesia/`. Kueri DuckDB memakai parameter terikat dan cache 30 menit, maksimal 64 entri. Koneksi pertama memerlukan akses internet untuk ekstensi httpfs. Bila sumber daring bermasalah, aplikasi menandai penggunaan salinan lokal. Tanpa salinan, aplikasi menampilkan pesan ketersediaan data.

Hanya tahap pengolahan offline yang membaca vektor lengkap. Proyeksi dashboard menyimpan skor dan ID pasangan agar ringkasan dan tabel tidak perlu mengunduh indeks. Jangan masukkan berkas Parquet atau kredensial ke GitHub.
