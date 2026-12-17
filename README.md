# Jejak Liputan Indonesia

[**Buka dashboard**](https://jejak-liputan-indonesia.streamlit.app/) · [Dataset Hugging Face](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia) · [Evaluasi model](docs/forecast.md) · [Pengujian Docker](docs/docker-test.md)

Bagaimana volume berita CNN Indonesia dan Tempo berubah dari bulan ke bulan? Dashboard ini membantu mahasiswa jurnalistik dan peneliti media membandingkan **848.028 artikel** dalam arsip 4 Agustus 2014–31 Mei 2020 (UTC), menelusuri judul yang mirip, dan menilai prediksi jumlah artikel esok hari.

Untuk mencoba, pilih kedua media dan batasi periode ke **April 2016**. Buka *Perbandingan media*, lalu bandingkan hasilnya dengan [catatan cakupan arsip](data/README.md). Gunakan **Atur ulang filter** sebelum memeriksa temuan berikut.

## Insight Utama

Angka berikut memakai kedua media dan seluruh rentang waktu bawaan. Satu artikel dapat berupa revisi berita sebelumnya. Volume mengukur dokumen yang tercatat dalam arsip. Jumlah pembaca, peristiwa unik, dan seluruh produksi redaksi tidak diketahui.

1. **Tempo mencatat lebih banyak artikel pada 65 dari 66 bulan bersama.** Pada grafik *Porsi artikel pada bulan bersama*, satu pengecualian terlihat pada April 2016. CNN Indonesia mencatat 4.856 artikel dan Tempo 4.558. Arsip Tempo tidak memiliki rekaman pada 2 dan 9 April. Selisih 298 artikel itu perlu dibaca dengan mempertimbangkan perbedaan cakupan hari.
2. **Lonjakan terbesar terjadi pada batas awal arsip Tempo.** Grafik *Perubahan dari bulan sebelumnya* menunjukkan kenaikan 5.769 artikel pada Januari 2015. Desember 2014 hanya mencakup 31 Desember dengan 37 artikel, sedangkan Januari mencakup 5.806 artikel. Perbandingan ini tidak cukup untuk menyimpulkan perubahan kebijakan redaksi.
3. **Puncak kedua media terpaut satu bulan.** Grafik *Volume liputan per bulan* menunjukkan puncak Tempo pada Maret 2020 dengan 10.748 artikel dan CNN Indonesia pada April 2020 dengan 6.403 artikel. Data 2020 berakhir pada Mei sehingga perbandingan tahunan penuh tidak tersedia.
4. **Median volume bulanan kedua media berbeda 2.857 artikel.** Pada *Kalender liputan*, median Tempo mencapai 7.935 artikel dari 66 bulan teramati. Median CNN Indonesia mencapai 5.078 artikel dari 67 bulan. Bulan tanpa rekaman tidak dimasukkan sebagai nol.
5. **Jumlah dan porsi olahraga memberi urutan berbeda.** Di *Analisis lanjutan → Kategori*, Tempo memiliki lebih banyak artikel olahraga (68.648) daripada CNN Indonesia (52.448). Namun, olahraga mengambil porsi lebih besar di CNN Indonesia (15,78% dibanding 13,31%). Penyebut mencakup semua artikel tiap media, termasuk yang belum terpetakan.
6. **Prediksi harian mengurangi galat dibanding memakai volume minggu lalu.** Di *Analisis lanjutan → Prediksi harian*, kedua model diuji pada 151 hari per media, 1 Januari–30 Mei 2020. Penurunan rata-rata galat absolut (MAE) terbesar terjadi pada Tempo.

| Media | Model pilihan validasi 2019 | MAE minggu lalu | MAE model | RMSE model | Penurunan MAE |
|---|---|---:|---:|---:|---:|
| CNN Indonesia | Random Forest | 25,87 | 21,95 | 31,72 | 15,13% |
| Tempo | Ridge | 27,50 | 20,96 | 27,86 | 23,78% |

MAE dan RMSE dinyatakan dalam artikel per hari. Perhitungan persentase memakai nilai sebelum pembulatan. Ridge sedikit lebih baik pada uji CNN Indonesia, tetapi pemilihan model tetap mengikuti validasi. Hasil satu periode belum menunjukkan keunggulan yang konsisten di periode lain. [Lihat metode dan hasil semua pembanding](docs/forecast.md).

## Data dan cara kerja

Sumber awal ialah [Indonesia News oleh azizainunnajib](https://www.kaggle.com/datasets/azizainunnajib/indonesia-news). Setelah pembersihan Tugas 1, tersisa 332.444 artikel CNN Indonesia dan 515.584 artikel Tempo dari 988.814 baris awal. Sumber dan rilis olahan mencantumkan [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Cantumkan atribusi, sumber, dan perubahan untuk penggunaan nonkomersial.

| Tahap | Proses dan bukti |
|---|---|
| Pengolahan offline | [Kamus kategori](src/build_categories.py) memeriksa tag lalu judul. Sebanyak 654.973 artikel cocok dengan 12 topik dan 193.055 belum terpetakan. Cakupan 77,23% belum mengukur akurasi label. |
| Pencarian judul | [Indeks LSA](src/build_release.py) menyimpan 192 nilai per judul untuk membandingkan media pada hari UTC yang sama. [Parquet utama](https://huggingface.co/datasets/Falzz/jejak-liputan-indonesia/blob/d34bbe91e39e307cb6929f0dac35c3fe174851c9/v2/articles.parquet) berukuran **637.890.567 byte** tanpa menghitung salinan dashboard. |
| Prediksi | [Skrip pelatihan](src/forecast.py) memakai agregat harian dan riwayat 28 hari lengkap. Pelatihan awal memakai 2015–2018. Model dilatih ulang sampai akhir 2019 sebelum pengujian. |
| Penyajian | [Streamlit](app.py) memanggil [kueri DuckDB berparameter](src/queries.py) melalui `hf://`. Aplikasi memakai proyeksi ringkas tanpa vektor, menyimpan hasil kueri dalam cache selama 30 menit, dan menandai penggunaan salinan lokal saat koneksi gagal. |

[Proposal dan arsitektur awal](docs/architecture.md) · [Audit, skema, dan reproduksi rilis v2](data/README.md#rilis-v2)

## Etika Data dan UU PDP

**Judul publik masih dapat mengidentifikasi seseorang.** Judul dapat memuat nama lengkap atau kombinasi jabatan, lokasi, dan waktu. Sebuah judul juga dapat mengaitkan seseorang dengan kondisi kesehatan atau melibatkan anak. Pasal 1 angka 1 dan Pasal 4 [UU No. 27 Tahun 2022 tentang Pelindungan Data Pribadi](https://jdih.dpr.go.id/setjen/detail-dokumen/tipe/uu/id/1814) membedakan data pribadi umum dan spesifik. Nama lengkap termasuk data umum, sedangkan informasi kesehatan dan data anak termasuk data spesifik.

| Risiko | Langkah yang diterapkan dan batasnya |
|---|---|
| Identifikasi ulang dan penyebaran informasi sensitif | Rilis publik tidak menyertakan isi lengkap artikel atau daftar tag mentah. Ringkasan, grafik, dan prediksi memakai agregat. Judul tetap tersedia di Parquet dan tampilan cuplikan sehingga data belum anonim. |
| Hilangnya konteks dan kerugian reputasi | Tampilan cuplikan dibatasi hingga 100 judul dan tampilan kemiripan hingga 30 pasangan. Batas tampilan tidak membatasi unduhan dataset publik. Skor kosinus minimal 0,80 hanya menyaring kandidat. Periksa konteks berita asli sebelum menghubungkan orang dengan suatu peristiwa. |
| Kesimpulan keliru tentang individu atau media | Model memprediksi jumlah artikel per media. Kategori otomatis dan judul serupa tidak layak dijadikan dasar penilaian individu. Celah arsip dan label yang belum terpetakan tetap dilaporkan. |

**Tindak lanjut privasi.** [Pasal 16 dan 20 UU PDP](https://apps-denpasar.bkn.go.id/kms/law%3Auu_nomor_27_tahun_2022) mencakup penyebarluasan dalam pemrosesan dan mengharuskan pengendali memiliki dasar pemrosesan. Lisensi sumber saja tidak menetapkan dasar pemrosesan data pribadi. Tim masih perlu mendokumentasikan dasar pemrosesan untuk publikasi ulang, meninjau judul berisiko, dan menetapkan masa simpan serta kanal koreksi privat. Jika ditemukan judul sensitif, prioritaskan peninjauan dan penyamaran atau penghapusan pada sumber olahan, indeks, dan salinan publik terkait. Hindari menyalin identitas ke isu GitHub terbuka.

## Menjalankan dashboard

Gunakan Python 3.12 dan koneksi internet. Data publik dapat dibaca tanpa token. Jalankan perintah berikut dari folder proyek.

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Buka [localhost:8501](http://localhost:8501). Untuk menjalankan aplikasi dengan Docker, gunakan nama container yang belum dipakai.

```bash
docker build -t jejak-liputan .
docker run -d --name jejak-liputan -p 127.0.0.1:18501:8501 jejak-liputan
docker exec jejak-liputan python -m scripts.check_dashboard
```

Buka [localhost:18501](http://127.0.0.1:18501). [Laporan Docker](docs/docker-test.md) menjelaskan pemeriksaan kesehatan server dan pengujian aplikasi tanpa data lokal.

### Pengujian dan deployment

```bash
python -m pip install pytest ruff
python -m ruff check src app.py --select=E9,F63,F7,F82
python -m pytest -q
```

Dua tes integrasi dilewati jika arsip lokal belum tersedia. Jalankan `python -m src.prepare_data` untuk mengunduh rilis resmi dan mengganti salinan standar, lalu ulangi tes. Lihat [panduan data](data/README.md) untuk membangun kategori dan indeks dari hasil pembersihan.

GitHub Actions menjalankan pemeriksaan `validate` untuk push dan pull request. Setelah pemeriksaan lulus, branch mutakhir, dan satu anggota lain menyetujui, PR dapat digabung ke `main`. Streamlit Community Cloud menjalankan `app.py` dari branch tersebut dengan dependensi di `requirements.txt`. Docker dipakai untuk pengujian lokal.

[Workflow pemantauan](https://github.com/Falz4i/tugas2-abd-2026/actions/workflows/jaga_app_aktif.yml) mengunjungi alamat pada variabel `STREAMLIT_URL` setiap enam jam, dijadwalkan pukul 01.17, 07.17, 13.17, dan 19.17 WIB. [Uji Chromium](https://github.com/Falz4i/tugas2-abd-2026/actions/runs/50130889386) memeriksa sumber, jumlah artikel, dan grafik. Jika gagal, periksa log dan artefak `gagal-bangun` yang disimpan tujuh hari bila tersedia. Perbarui angka acuan jika arsip berubah. [Panduan deployment](docs/tutorial_deploy.md)

## Anggota Kelompok dan Peran

Tugas 2 Analisis Big Data · [Identitas kelompok](identitas.md)

| Anggota | Peran dan tanggung jawab |
|---|---|
| Naufal Zainul Zaki ([@Falz4i](https://github.com/Falz4i)) | **Data Backend + Repo & Deploy Maintainer**. Pipeline, kueri, evaluasi model, pengujian, konfigurasi GitHub, Docker, dan deployment. |
| Hanisah Aufa Khalidah ([@aufa22](https://github.com/aufa22)) | **Aplikasi Frontend**. Tata letak Streamlit, tema, filter media dan bulan, visualisasi tren, perbandingan media, serta penelusuran arsip. |

## Pernyataan Penggunaan AI (AI Disclosure Statement)

**Apakah tim menggunakan AI?** Ya. Dalam pengembangan proyek ini, Naufal menggunakan ChatGPT dan Codex dari OpenAI.

| Bagian | Bantuan AI |
|---|---|
| Data dan model | Menyusun dan menjalankan kode audit, aturan kategori, indeks judul, kueri DuckDB, fitur deret waktu, pelatihan model, serta perhitungan metrik. |
| Aplikasi dan infrastruktur | Membantu integrasi data ke Streamlit, grafik prediksi, tes otomatis, konfigurasi Docker dan GitHub Actions, deployment, serta penyusunan pull request. |
| Dokumentasi | Membantu menafsirkan hasil kueri, menyusun laporan dan README, menelusuri rujukan UU PDP, dan memeriksa konsistensi angka. |

Angka dalam laporan bersumber dari agregasi Parquet dan evaluasi model yang dapat dijalankan ulang. Dashboard menggunakan kamus, LSA, Ridge, dan Random Forest. Tidak ada panggilan ke layanan AI generatif saat pengunjung membuka dashboard.

**Komitmen tim.** Setiap anggota bertanggung jawab memahami, memeriksa, dan menjelaskan kode yang diserahkan, termasuk bagian yang dibantu AI. Tim bertanggung jawab atas integritas data, ketepatan interpretasi, dan fungsi aplikasi saat demonstrasi.

## Penilaian

[Rubrik resmi Tugas 2](https://github.com/UMM-GURU/tugas2-abd-2026#penilaian) · [Riwayat PR yang digabung](https://github.com/Falz4i/tugas2-abd-2026/pulls?q=is%3Apr+is%3Amerged) · [GitHub Actions](https://github.com/Falz4i/tugas2-abd-2026/actions)

Video demo 3–5 menit dan tag rilis `v1.0` belum tersedia.
