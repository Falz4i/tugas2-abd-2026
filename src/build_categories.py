"""Bentuk kategori berita secara offline dari Parquet bersih Tugas 1."""
import argparse
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from src.prepare_data import COUNTS, DATASET

OUTPUT = DATASET.with_name("jejak_liputan_kategori.parquet")
UNKNOWN = "Belum terpetakan"
RULES = {
    "Politik dan pemerintahan": (
        "pemilu|pemilihan umum|pilpres|pilkada|pilgub|pilwalkot|pileg|pilbup|kampanye|"
        "partai|parpol|koalisi|dpr|dprd|mpr|bawaslu|kpu|capres|cawapres|cagub|"
        "presiden|wapres|gubernur|kabinet|pemprov|pemkot|pemkab|politik|perppu|ruu|pdip|gerindra|golkar|pemerintah provinsi|menteri|walikota|bupati"
    ),
    "Hukum dan keamanan": (
        "kpk|korupsi|suap|ott|pengadilan|hakim|pengacara|kejaksaan|jaksa|hukum|"
        "vonis|terdakwa|tersangka|pidana|gugatan|kasasi|polisi|polri|polda|polres|"
        "kriminal|pembunuhan|narkoba|sabu|teroris|terorisme|teror|militer|tni|perang|"
        "penembakan|bom|penjara|pencurian|penipuan|ditangkap|ditahan"
    ),
    "Ekonomi dan bisnis": (
        "ekonomi|bisnis|keuangan|ihsg|saham|bursa|reksadana|reksa dana|investasi|"
        "inflasi|dolar|rupiah|bank|ojk|pajak|apbn|anggaran|perdagangan|ekspor|"
        "impor|industri|perbankan|utang|kredit|umkm|pasar modal|harga|subsidi|pln|investor|bea cukai|perusahaan|"
        "asuransi|bumn|pertamina|bbm|minyak bumi|energi|ketenagakerjaan|upah"
    ),
    "Olahraga": (
        "olahraga|sepak bola|sepakbola|liga|timnas|piala|fifa|pssi|klasemen|"
        "motogp|balapan|formula 1|f1|nba|basket|tenis|bulu tangkis|bulutangkis|"
        "badminton|olimpiade|asian games|sea games|atlet|persib|persija|arema|"
        "manchester united|real madrid|premier league|liverpool|juventus|gol|pelatih|tinju|ufc|serie a|manchester city|lionel messi|cristiano ronaldo"
    ),
    "Kesehatan": (
        "kesehatan|sehat|medis|penyakit|dokter|rumah sakit|pasien|obat|vaksin|"
        "virus corona|coronavirus|covid-19|covid 19|covid|pandemi|wabah|kanker|corona|covid19|"
        "diabetes|gizi|diet|jantung|stroke|hipertensi|bpjs kesehatan|hamil|kehamilan"
    ),
    "Teknologi dan sains": (
        "teknologi|sains|ilmiah|ilmuwan|penelitian|antariksa|nasa|satelit|internet|"
        "digital|aplikasi|smartphone|ponsel|android|iphone|gadget|game|siber|"
        "google|samsung|apple|whatsapp|facebook|twitter|instagram|startup|5g|4g"
    ),
    "Lingkungan dan bencana": (
        "lingkungan|bencana|banjir|longsor|gempa|gempa bumi|tsunami|erupsi|"
        "gunung meletus|bmkg|bnpb|cuaca|hujan|kekeringan|iklim|polusi|sampah|"
        "karhutla|hutan|kebakaran|kabut asap|konservasi|satwa"
    ),
    "Hiburan dan budaya": (
        "hiburan|film|bioskop|sinema|musik|lagu|konser|penyanyi|artis|aktor|aktris|"
        "selebritas|selebriti|hollywood|drama korea|k-pop|kpop|sinetron|budaya|"
        "seni|festival|novel|sastra|oscar|album|sutradara|teater"
    ),
    "Gaya hidup dan wisata": (
        "gaya hidup|fashion|mode busana|busana|kecantikan|parenting|relationship|"
        "kuliner|makanan|resep|masakan|wisata|wisatawan|pariwisata|travel|"
        "liburan|destinasi|hotel|pesonaindonesia|kemenpar|wisata kuliner"
    ),
    "Hubungan internasional": (
        "diplomasi|diplomatik|internasional|duta besar|kedutaan|pbb|asean|nato|"
        "kemenlu|menlu|bilateral|konflik suriah|pengungsi|dewan keamanan pbb"
    ),
    "Pendidikan": (
        "pendidikan|sekolah|siswa|guru|universitas|kampus|mahasiswa|dosen|"
        "beasiswa|ujian nasional|perguruan tinggi|kurikulum|sbmptn|kemendikbud"
    ),
    "Transportasi dan otomotif": (
        "transportasi|otomotif|mobil|motor|kendaraan|sepeda motor|angkutan|"
        "kereta api|pesawat|bandara|penerbangan|maskapai|jalan tol|mudik|"
        "lalu lintas|kecelakaan|transjakarta|mrt|krl|gojek|ojek online"
    ),
}


def categorize(db):
    pairs = [(term, label) for label, terms in RULES.items() for term in terms.split("|")]
    db.execute("CREATE TEMP TABLE terms(term VARCHAR PRIMARY KEY, category VARCHAR)")
    db.executemany("INSERT INTO terms VALUES (?, ?)", pairs)
    words = sorted((term for term, _ in pairs), key=lambda t: (-len(t), t))
    pattern = r"\b(" + "|".join(re.escape(w).replace(r"\ ", " ") for w in words) + r")\b"
    # Ambil satu kecocokan paling kiri agar satu artikel tetap satu baris.
    db.execute("""
        CREATE TEMP TABLE classified AS
        WITH matches AS (
            SELECT source, published_at, title,
                   date_trunc('month', published_at)::DATE AS month,
                   CASE WHEN NOT tags_missing THEN
                       nullif(regexp_extract(lower(tags), $pattern, 1), '') END AS tag_term,
                   nullif(regexp_extract(lower(title), $pattern, 1), '') AS title_term
            FROM clean
        )
        SELECT source, published_at, title, month,
               coalesce(category, $unknown) AS category,
               CASE WHEN tag_term IS NOT NULL THEN 'tag'
                    WHEN title_term IS NOT NULL THEN 'judul' ELSE 'tanpa kecocokan' END
                    AS category_source,
               coalesce(term, '') AS category_term
        FROM matches LEFT JOIN terms ON term = coalesce(tag_term, title_term)
    """, {"pattern": pattern, "unknown": UNKNOWN})


def build(source, output, expected=COUNTS):
    if output.resolve() in {source.resolve(), DATASET.resolve()}:
        raise ValueError("Keluaran harus berbeda dari sumber dan rilis lama.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staging = Path(tmp) / "categories.parquet"
        with duckdb.connect(config={"threads": 2, "memory_limit": "512MB"}) as db:
            db.execute("SET temp_directory = ?", [str(Path(tmp) / "spill")])
            db.read_parquet(str(source)).create_view("clean")
            if db.sql("""
                SELECT count(*) FROM clean WHERE source IS NULL OR published_at IS NULL
                    OR title IS NULL OR trim(title) = '' OR tags_missing IS NULL
            """).fetchall()[0][0]:
                raise ValueError("Ada metadata wajib yang kosong.")
            categorize(db)
            db.table("classified").write_parquet(str(staging), compression="zstd")
            db.read_parquet(str(staging)).create_view("result")
            counts = dict(db.sql("SELECT source, count(*) FROM result GROUP BY source").fetchall())
            if counts != expected:
                raise ValueError(f"Jumlah artikel per media berbeda: {counts}")
            if db.sql("""
                SELECT count(*) FROM result WHERE category IS NULL OR month IS NULL
                   OR month <> date_trunc('month', published_at)::DATE
                   OR (category_term = '') <> (category_source = 'tanpa kecocokan')
            """).fetchall()[0][0]:
                raise ValueError("Kategori atau bulan tidak valid.")
            report = db.sql("""
                SELECT source, category_source, count(*) FROM result GROUP BY 1, 2 ORDER BY 1, 2
            """).fetchall()
        os.replace(staging, output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    for row in build(args.source, args.output):
        print(*row)
