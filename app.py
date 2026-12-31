"""Jejak Liputan Indonesia — eksplorasi arsip bulanan dalam UTC."""

import csv
import io
import itertools
from contextlib import contextmanager
from datetime import date
from html import escape
from statistics import median

import duckdb
import plotly.graph_objects as go
import streamlit as st

from src.queries import (
    DATASET,
    HF_ARCHIVE,
    HF_DASHBOARD,
    HF_FORECAST,
    LOCAL_DASHBOARD,
    LOCAL_FORECAST,
    MEDIA,
    category_summary,
    forecast_summary,
    monthly_summary,
    related_titles,
    sample_titles,
)

st.set_page_config(page_title="Jejak Liputan Indonesia", page_icon="🗞️", layout="wide")

NAMES = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
]
MONTHS = [
    date(y, m, 1)
    for y in range(2014, 2021)
    for m in range(1, 13)
    if date(2014, 8, 1) <= date(y, m, 1) <= date(2020, 5, 1)
]
COLORS = {"CNN Indonesia": "#006B66", "Tempo": "#A8441F"}
INK = "#122F43"


@contextmanager
def loading(message):
    """Tampilkan petunjuk setelah lima detik tanpa menunda atau mengulang kueri."""
    notice = st.empty()
    notice.html("""
    <style>
    @keyframes show-wait-note { to { visibility: visible; max-height: none; } }
    .wait-note { visibility: hidden; max-height: 0; overflow: hidden;
                 animation: show-wait-note 0s 5s forwards; }
    </style>
    <div class="wait-note" role="status" aria-live="polite">
        Pemuatan lebih lama dari biasanya. Permintaan masih berjalan.
        Tidak perlu memuat ulang halaman.
    </div>
    """)
    try:
        with st.spinner(message, show_time=True):
            yield
    finally:
        notice.empty()


def retry(label, key):
    # Klik widget sudah menjalankan ulang skrip atau fragmen yang memuat kueri.
    st.button(label, key=key, help="Ulangi permintaan tanpa mengatur ulang filter.")


def label(d):
    return f"{NAMES[d.month - 1]} {d.year}"


def num(n):
    return f"{n:,.0f}".replace(",", ".")


def pct(n):
    return f"{n:.1f}%".replace(".", ",")


def show_test_period():
    st.session_state.update(start=date(2020, 1, 1), end=date(2020, 5, 1))


def reset():
    for key in (
        "analysis_mode",
        "category_selection",
        "archive_month",
        "calendar_media",
    ):
        st.session_state.pop(key, None)
    st.session_state.update(media=list(MEDIA), start=MONTHS[0], end=MONTHS[-1])


def date_ticks(fig, labels):
    """Tampilkan bulan awal dan akhir dengan jarak label yang cukup di HP."""
    if not labels:
        return
    last = len(labels) - 1
    shown = labels if last < 4 else [labels[round(i * last / 3)] for i in range(4)]
    fig.update_xaxes(
        type="category",
        tickmode="array",
        tickvals=shown,
        ticktext=[item.replace(" ", "<br>") for item in shown],
        tickangle=0,
    )


def accessible_table(caption, headers, rows):
    """Sediakan angka grafik dalam tabel HTML dengan header baris dan kolom."""
    heading = "".join(f'<th scope="col">{escape(name)}</th>' for name in headers)
    body = []
    for first, *values in rows:
        cells = "".join(f"<td>{escape(str(value))}</td>" for value in values)
        body.append(f'<tr><th scope="row">{escape(str(first))}</th>{cells}</tr>')
    with st.expander(f"Lihat tabel · {caption}"):
        st.html(f"""
        <div class="data-scroll" tabindex="0" role="region" aria-label="{escape(caption)}">
          <table><caption>{escape(caption)}</caption>
          <thead><tr>{heading}</tr></thead><tbody>{"".join(body)}</tbody></table>
        </div>""")


def draw(fig, title, x, y, height=320):
    st.markdown(f"### {title}")
    for trace in fig.data:
        if trace.name == "Tempo" and trace.type == "bar":
            trace.marker.pattern.shape = "/"
        if trace.name == "Tempo" and trace.type == "box":
            trace.marker.symbol = "diamond"
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=14, t=12, b=6),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#29465C", size=13),
        separators=",.",
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, font=dict(size=13)),
        hoverlabel=dict(bgcolor="#122F43", font_color="white", font_size=13),
    )
    fig.update_xaxes(title=x, showgrid=False, automargin=True, tickfont_size=12)
    fig.update_yaxes(
        title=y, gridcolor="#DFE8EE", automargin=True, zerolinecolor="#697F90"
    )
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})


def decimal(value):
    return f"{value:.2f}".replace(".", ",")


def evaluate(source, rows):
    """Bandingkan prediksi dan volume tujuh hari lalu pada hari uji yang sama."""
    errors = rows["prediction"] - rows["actual"]
    mae = errors.abs().mean()
    rmse = (errors**2).mean() ** 0.5
    baseline = (rows["actual"] - rows["weekly_naive"]).abs().mean()
    model = rows["selected_model"][0].replace("_", " ").title()
    st.subheader(f"{source} · {model}")
    st.caption(
        f"{rows['day'].min():%d/%m/%Y} – {rows['day'].max():%d/%m/%Y} · {rows.height} hari uji · UTC"
    )
    left, middle, right = st.columns(3)
    left.metric(
        "MAE model",
        decimal(mae),
        help="Rata-rata selisih absolut dalam artikel per hari.",
    )
    middle.metric(
        "MAE pembanding",
        decimal(baseline),
        help="Prediksi memakai jumlah artikel tujuh hari sebelumnya.",
    )
    right.metric(
        "RMSE model",
        decimal(rmse),
        help="Akar rata-rata kuadrat kesalahan. Kesalahan besar mendapat bobot lebih tinggi.",
    )
    if baseline and abs(mae - baseline) >= 0.005:
        direction = "lebih rendah" if mae < baseline else "lebih tinggi"
        change = abs(baseline - mae) / baseline * 100
        st.write(
            f"MAE {model} **{decimal(change)}% {direction}** dibanding prediksi berdasarkan volume tujuh hari sebelumnya. "
            f"Selisih kedua MAE sebesar {decimal(abs(baseline - mae))} artikel per hari."
        )
    elif baseline:
        st.write("Selisih MAE kedua metode kurang dari 0,005 artikel per hari.")
    else:
        st.write("MAE pembanding nol. Persentase perubahan tidak terdefinisi.")
    bars = go.Figure(
        go.Bar(
            x=[model, "Tujuh hari lalu"],
            y=[mae, baseline],
            marker_color=[COLORS[source], "#566C80"],
            width=0.48,
            text=[decimal(mae), decimal(baseline)],
            textposition="auto",
            hovertemplate="%{x} · %{y:.2f} artikel<extra></extra>",
        )
    )
    bars.update_yaxes(rangemode="tozero")
    draw(bars, f"Kesalahan rata-rata · {source}", "Metode", "MAE (artikel)", 245)
    hist = go.Figure(
        go.Histogram(
            x=errors.to_list(),
            nbinsx=18,
            marker_color=COLORS[source],
            hovertemplate="%{x} artikel · %{y} hari<extra></extra>",
        )
    )
    hist.add_vline(x=0, line_dash="dot", line_color=INK)
    hist.update_layout(bargap=0.08)
    draw(
        hist,
        f"Sebaran kesalahan · {source}",
        "Prediksi dikurangi aktual (artikel)",
        "Hari",
        265,
    )
    pos = int((errors > 0).sum())
    neg = int((errors < 0).sum())
    worst = errors.abs().arg_max()
    st.write(
        f"Prediksi melebihi aktual pada **{pos} hari**, lebih rendah pada **{neg} hari**, "
        f"dan tepat pada {rows.height - pos - neg} hari. Selisih absolut terbesar mencapai "
        f"**{decimal(abs(errors[worst]))} artikel** pada {rows['day'][worst]:%d/%m/%Y}."
    )


st.html("""
<style>
.block-container{max-width:1440px;padding:4rem clamp(1.1rem,4vw,4rem) 3rem}
[data-testid=stMainBlockContainer] [data-testid=stVerticalBlock]{gap:.85rem}
[data-testid=stSidebar]{background:#ecf2f5;border-right:1px solid #dce5ea}
[data-testid=stSidebar] [data-testid=stSidebarUserContent]{padding-top:2rem}
[data-testid=stSidebar] h2{font-size:1.16rem;letter-spacing:-.02em}
[data-testid=stSidebar] button[kind=secondary]{border:1px solid #aec5cb;color:#15565a}
.brand{display:flex;align-items:center;gap:10px;font:700 20px Georgia;color:#12324a}
.mark{border-radius:9px;padding:9px;background:#10384a;display:flex;gap:3px;align-items:end;height:38px}
.mark i{background:#85e2cf;width:4px;height:11px;border-radius:1px}
.mark i+i{height:20px}.mark i+i+i{height:15px}
.mast{background:linear-gradient(112deg,#102d43,#114e58);border-radius:18px;
padding:23px 30px;position:relative;overflow:hidden;color:#fff}
.mast h1{font:normal clamp(1.85rem,3.2vw,3rem)/1.1 Georgia,serif;letter-spacing:-.04em;
margin:0!important;padding:9px 0 7px!important;color:white;position:relative}
.mast small,.tag{font-size:11px;letter-spacing:.16em;font-weight:700;color:#87e5d0}
.mast p{margin:0;font-size:14px;color:#d4e7ec;position:relative}
.mast:before{content:"";position:absolute;right:-50px;top:-180px;width:410px;height:500px;
background:repeating-radial-gradient(ellipse at center,transparent 0 10px,#8fe4d02b 11px 12px);
transform:rotate(32deg) skew(14deg);mask-image:linear-gradient(to left,black,transparent)}
.tag{color:#356075}
[data-testid=stMetric],[data-testid=stVerticalBlockBorderWrapper][data-border=true],
[data-testid=stLayoutWrapper]:has(>div>div[data-testid=stVerticalBlock]){font-variant-numeric:tabular-nums}
[data-testid=stMetric]{container-type:inline-size;background:white;border:1px solid #dfe7ec;
border-radius:14px;padding:14px 18px;box-shadow:0 3px 9px #16314505}
[data-testid=stMetricLabel] p{color:#496174;font-size:.86rem;font-weight:550}
[data-testid=stMetricValue]{font-weight:650;letter-spacing:-.035em;font-size:clamp(1.45rem,2.3vw,2.25rem)}
[data-testid=stMetricLabel] p:before{content:"";display:inline-block;width:8px;height:8px;
background:#254961;border-radius:50%;margin-right:8px}
[data-testid=stColumn]:nth-child(2) [data-testid=stMetricLabel] p:before{background:#006B66}
[data-testid=stColumn]:nth-child(3) [data-testid=stMetricLabel] p:before{background:#A8441F}
[data-testid=stMain] [role=tablist]{gap:1.5rem}
[data-testid=stMain] [role=tab] p{font-size:.94rem;font-weight:600}
[data-testid=stMain] h3{font-size:1.15rem;letter-spacing:-.025em;padding:.2rem 0}
[data-testid=stMain] [data-testid=stVerticalBlock][style*="border: 1px"]{background:white}
[data-testid=stMain] :focus-visible,[data-testid=stSidebar] :focus-visible,.data-scroll:focus-visible{
outline:3px solid #185DAB!important;outline-offset:2px}
[data-testid=stMain] [role=tab]:focus-visible{outline-offset:-3px!important}
[data-testid=stCaptionContainer]{opacity:1!important}
[data-testid=stCaptionContainer] p{color:#40576B!important;font-size:.9rem;line-height:1.55}
.data-scroll{max-height:22rem;overflow:auto;border-radius:6px}
.data-scroll table{border-collapse:separate;border-spacing:0;width:100%;font-variant-numeric:tabular-nums}
.data-scroll caption{text-align:left;color:#15364D;font-weight:600;padding:.5rem}
.data-scroll th,.data-scroll td{padding:.6rem;text-align:right;white-space:nowrap;border:0;border-bottom:1px solid #D5E0E6}
.data-scroll th:first-child{text-align:left}
.data-scroll thead th{position:sticky;top:0;background:#153B50;color:white}
.data-scroll tbody tr:nth-child(even){background:#EAF1F4}
.data-scroll tbody tr:hover{background:#D8EFED}
.note{font-size:14px;color:#465f72;line-height:1.5}
/* Sisakan dua baris saat kartu menyempit, termasuk saat sidebar dibuka. */
[data-testid=stMetricLabel] p{white-space:normal;line-height:1.25}
@container (max-width: 140px){
[data-testid=stMain] [data-testid=stMetricLabel]{min-height:2.5rem}
}
@media(max-width:800px){
.mast{padding:18px}.mast p{font-size:13px}.mast:before{opacity:.4}
[data-testid=stMain] [data-testid=stHorizontalBlock]{flex-wrap:wrap;gap:8px}
[data-testid=stMain] [data-testid=stColumn]{min-width:calc(50% - 5px)!important;flex:1 1 45%!important}
[data-testid=stMetric]{padding:11px 9px}
[data-testid=stMetricLabel] p{font-size:.82rem}
[data-testid=stMain] [role=tablist]{gap:clamp(.25rem,2vw,1rem)}
[data-testid=stMain] [role=tab] p{font-size:clamp(.85rem,3.6vw,.95rem)}
[data-testid=stMain] [role=tab]{min-height:44px;min-width:44px;justify-content:center}
[data-testid=stMain] h3{font-size:1rem}
[data-testid=stMain] [data-testid=stColumn]:only-child{flex-basis:100%!important}}
</style>
""")

if "media" not in st.session_state:
    reset()

with st.sidebar:
    st.markdown(
        '<div class="brand"><span class="mark"><i></i><i></i><i></i></span>Jejak Liputan</div>',
        unsafe_allow_html=True,
    )
    st.header("Filter arsip")
    media = st.multiselect("Media", MEDIA, key="media")
    start = st.selectbox(
        "Bulan awal", MONTHS, index=None, format_func=label, key="start"
    )
    end = st.selectbox("Bulan akhir", MONTHS, index=None, format_func=label, key="end")
    st.button("Atur ulang filter", on_click=reset, width="stretch")
    st.button(
        "Periode uji · Jan–Mei 2020",
        on_click=show_test_period,
        width="stretch",
        help="Sesuaikan rentang bulan untuk melihat prediksi di tab Analisis.",
    )
    with st.expander("Panduan dashboard"):
        st.markdown("""
**Tren** memperlihatkan volume per bulan. Ketuk legenda untuk menampilkan atau menyembunyikan media.

**Perbandingan** memakai bulan saat kedua media memiliki rekaman untuk grafik porsi bersama.

**Arsip** menyediakan contoh judul dan CSV bulanan. Sel kosong berarti cakupan arsip tidak tersedia.

**Analisis** memuat kategori, judul serupa, dan prediksi. Gunakan tombol periode uji untuk meninjau model.
""")
    st.divider()
    with st.expander("Akses dengan keyboard"):
        st.write(
            "Gunakan Tab dan Shift+Tab untuk berpindah kontrol. Pilih tab dengan panah kiri atau kanan. Buka tabel dengan Enter, lalu fokuskan area tabel untuk menggulir dengan tombol panah."
        )
    st.html('<div class="tag">Sumber data</div>')
    st.markdown(
        "[Indonesia News · Kaggle](https://www.kaggle.com/datasets/azizainunnajib/indonesia-news)"
    )
    st.caption(
        "Agustus 2014 hingga Mei 2020 · UTC. Cakupan 2014 dan 2020 hanya sebagian."
    )

st.html("""
<header class="mast">
<small>ARSIP MEDIA &nbsp; / &nbsp; 2014 — 2020</small>
<h1>Jejak Liputan Indonesia</h1>
<p>Telusuri volume berita, topik, dan pola penerbitan CNN Indonesia dan Tempo.</p>
</header>""")
if start is None or end is None:
    st.warning("Lengkapi bulan awal dan bulan akhir atau pilih Atur ulang filter.")
    st.stop()
if not media or start > end:
    st.warning(
        "Pilih setidaknya satu media."
        if not media
        else "Bulan awal harus sama atau lebih awal dari bulan akhir."
    )
    st.stop()
months = [m for m in MONTHS if start <= m <= end]
try:
    with loading("Memuat ringkasan arsip dari Hugging Face…"):
        summary = monthly_summary(start, end, media, path=HF_ARCHIVE)
    archive_path = HF_ARCHIVE
    st.sidebar.caption("Arsip utama · Hugging Face")
except (duckdb.Error, OSError):
    try:
        with loading("Memeriksa arsip lokal…"):
            summary = monthly_summary(start, end, media, path=DATASET) if DATASET.is_file() else None
    except (duckdb.Error, OSError):
        summary = None
    if summary is None:
        st.error(
            "Arsip tidak dapat dimuat dari Hugging Face maupun salinan lokal. "
            "Periksa koneksi atau coba lagi beberapa saat lagi."
        )
        retry("Coba lagi memuat arsip", "retry_archive")
        st.stop()
    archive_path = DATASET
    st.sidebar.warning("Hugging Face tidak dapat diakses. Menggunakan arsip lokal.")
    with st.sidebar:
        retry("Hubungkan kembali ke Hugging Face", "retry_remote")


# Pasangan yang tidak dikembalikan kueri tetap menjadi celah di grafik dan CSV.
values = {(source, month): None for source in media for month in months}
for row in summary.to_dicts():
    pair = (row["source"], row["month"])
    if pair in values:
        values[pair] = row["total"] or None
series = {s: [values[s, m] for m in months] for s in media}
totals = {s: sum(v for v in seq if v) for s, seq in series.items()}
total = sum(totals.values())
if not total:
    st.info(
        "Tidak ada rekaman untuk pilihan ini. Gunakan Atur ulang filter atau pilih media dan bulan lain."
    )
    st.stop()

active = [s for s in media if totals[s]]
unavailable = [s for s in media if not totals[s]]
if unavailable:
    st.info(
        f"Tidak ada rekaman untuk {', '.join(unavailable)} pada periode ini. "
        "Grafik hanya menampilkan media yang memiliki rekaman."
    )
missing = sum(v is None for seq in series.values() for v in seq)
full = [m for m in months if all(values[s, m] for s in media)]
peak, who, when = max((v, s, m) for (s, m), v in values.items() if v)
cols = st.columns(4)
cols[0].metric(
    "Artikel tercatat",
    num(total),
    help="Jumlah rekaman artikel dari seluruh media dan bulan pilihan. Satu isu bisa diliput berkali-kali.",
)
for col, s in zip(cols[1:3], MEDIA):
    col.metric(
        s,
        num(totals[s]) if totals.get(s) else "—",
        help="Tidak dipilih atau tidak ada arsip."
        if not totals.get(s)
        else "Jumlah artikel dalam periode pilihan.",
    )
cols[3].metric(
    "Bulan teramati*",
    f"{len(full)} / {len(months)}",
    help="Ada rekaman untuk setiap media pilihan. Cakupan harian bisa berbeda.",
)
coverage = (
    f" · {missing} kombinasi media dan bulan tanpa arsip ditampilkan sebagai celah."
    if missing
    else ""
)
st.html(
    f'<div class="note"><b>{label(start)} – {label(end)} · UTC</b> &nbsp; *Bulan teramati memiliki rekaman untuk semua media pilihan{coverage}</div>'
)
trend, comparison, archive, analysis = st.tabs(
    ["Tren", "Perbandingan", "Arsip", "Analisis"]
)
ticks = [label(m) for m in months]


# Cache terbatas pada tampilan tanpa widget. Nilai agregat masuk ke kunci
# agar perubahan data pada periode yang sama menghasilkan grafik baru.
@st.cache_data(max_entries=16, ttl=1800, show_spinner=False)
def render_volume(ticks, active, series, totals, peak, who, when):
    with st.container(border=True):
        fig = go.Figure()
        for s in active:
            fig.add_scatter(
                x=ticks,
                y=series[s],
                name=s,
                mode="lines+markers",
                marker_size=5 if len(ticks) > 20 else 8,
                marker_symbol="diamond" if s == "Tempo" else "circle",
                fill="tozeroy" if all(series[s]) else None,
                fillcolor="rgba(0,123,118,.055)"
                if s == MEDIA[0]
                else "rgba(197,87,45,.045)",
                line={
                    "color": COLORS[s],
                    "width": 2.5,
                    "dash": "dash" if s == "Tempo" else "solid",
                },
                connectgaps=False,
                hovertemplate="%{y:,.0f} artikel<extra>%{fullData.name}</extra>",
            )
        fig.update_layout(hovermode="x unified")
        date_ticks(fig, ticks)
        fig.update_yaxes(rangemode="tozero")
        draw(fig, "Volume liputan per bulan", "Bulan terbit", "Artikel", 325)
        st.write(
            f"**Puncak bulanan.** {who} mencatat {num(peak)} artikel pada {label(when)}, "
            f"setara {pct(100 * peak / totals[who])} dari seluruh artikel {who} dalam periode pilihan."
        )
        st.caption(
            "CNN Indonesia memakai garis utuh dan titik bulat. Tempo memakai garis putus-putus dan titik wajik. Celah menandai bulan tanpa rekaman."
        )

        accessible_table(
            "Jumlah artikel bulanan",
            ["Bulan", *active],
            (
                [
                    month,
                    *[
                        num(series[source][index])
                        if series[source][index] is not None
                        else "Tanpa rekaman"
                        for source in active
                    ],
                ]
                for index, month in enumerate(ticks)
            ),
        )


@st.fragment
def render_calendar(months, active, series, values):
    with st.container(border=True):
        focus = st.radio(
            "Media pada peta kalender", active, horizontal=True, key="calendar_media"
        )
        years = sorted({m.year for m in months})
        matrix = [
            [values.get((focus, date(y, i, 1))) for i in range(1, 13)] for y in years
        ]
        fig = go.Figure(
            go.Heatmap(
                z=matrix,
                x=NAMES,
                y=list(map(str, years)),
                zmin=0,
                colorscale=["#E3F2ED", COLORS[focus]],
                xgap=3,
                ygap=3,
                hoverongaps=False,
                colorbar={"thickness": 10, "len": 0.8},
                hovertemplate="%{x} %{y} · %{z:,.0f} artikel<extra></extra>",
            )
        )
        fig.update_xaxes(tickangle=-60, tickmode="array", tickvals=NAMES)
        fig.update_yaxes(type="category", autorange="reversed")
        draw(
            fig,
            f"Kalender liputan · {focus}",
            "Bulan",
            "Tahun",
            max(295, 205 + len(years) * 30),
        )
        observed = [v for v in series[focus] if v]
        st.write(
            f"**Cakupan {focus}.** Ada arsip pada {len(observed)} dari {len(months)} bulan pilihan. "
            f"Median volumenya {num(median(observed))} artikel per bulan teramati. "
            "Warna lebih gelap berarti lebih banyak artikel. Kotak kosong berada di luar rentang atau tanpa rekaman. Median hanya memakai bulan teramati."
        )


@st.cache_data(max_entries=16, ttl=1800, show_spinner=False)
def render_changes(months, ticks, active, series, values):
    with st.container(border=True):
        fig = go.Figure()
        changes = []
        for s in active:
            seq = series[s]
            diff = [b - a if a and b else None for a, b in itertools.pairwise(seq)]
            changes.extend(
                (abs(d), d, s, m) for d, m in zip(diff, months[1:]) if d is not None
            )
            fig.add_bar(
                x=ticks[1:],
                y=diff,
                name=s,
                marker_color=COLORS[s],
                hovertemplate="%{x} · %{y:+,.0f} artikel<extra>%{fullData.name}</extra>",
            )
        if changes:
            date_ticks(fig, ticks[1:])
            draw(
                fig,
                "Perubahan dari bulan sebelumnya",
                "Bulan terbit",
                "Selisih artikel",
            )
            size, delta, s, m = max(changes)
            direction = "bertambah" if delta > 0 else "berkurang"
            st.write(
                f"**Perubahan terbesar.** Pada {label(m)}, volume {s} {direction} {num(size)} artikel "
                f"dibanding bulan sebelumnya ({pct(100 * size / (values[s, m] - delta))} dari volume bulan sebelumnya)."
                if size
                else "Volume pada seluruh pasangan bulan teramati tetap."
            )
            st.caption(
                "Batang di atas nol menunjukkan kenaikan, di bawah nol penurunan. Perbandingan memakai dua bulan berurutan yang teramati. Panjang bulan dan cakupan hari dapat berbeda."
            )
        else:
            st.info(
                "Perubahan memerlukan dua bulan berurutan dengan arsip pada media yang sama."
            )


def comparison_hint(media, active, subject):
    if len(media) < 2:
        return f"Pilih kedua media untuk membandingkan {subject}."
    missing = next((s for s in media if s not in active), None)
    reason = (
        f"{missing} tidak memiliki rekaman pada periode ini"
        if missing
        else "kedua media tidak memiliki bulan dengan rekaman bersama"
    )
    return f"Perbandingan {subject} belum tersedia karena {reason}. Perluas rentang bulan."


@st.cache_data(max_entries=16, ttl=1800, show_spinner=False)
def render_comparison(
    media, active, totals, total, series, full, values, months, ticks
):
    observed = {s: [v for v in series[s] if v] for s in active}
    with st.container(border=True):
        fig = go.Figure(
            go.Bar(
                x=active,
                y=[totals[s] for s in active],
                marker_color=[COLORS[s] for s in active],
                text=[num(totals[s]) for s in active],
                textposition="auto",
                width=0.5,
            )
        )
        draw(fig, "Jumlah artikel dalam arsip", "Media", "Artikel")
        if len(active) == 1:
            source = active[0]
            count = len(observed[source])
            st.write(
                f"**{source}.** Rata-rata {decimal(totals[source] / count)} artikel "
                f"per bulan teramati ({count} bulan). Bulan tanpa rekaman tidak dihitung."
            )
        else:
            leader = max(active, key=totals.get)
            st.write(
                f"**Komposisi arsip.** {leader} menyumbang {num(totals[leader])} dari {num(total)} artikel "
                f"({pct(100 * totals[leader] / total)}) pada pilihan ini. Panjang cakupan tiap media dapat berbeda."
            )
    with st.container(border=True):
        fig = go.Figure()
        detail = []
        for source, seq in observed.items():
            if len(seq) == 1:
                month = months[series[source].index(seq[0])]
                st.info(
                    f"{source} hanya memiliki satu bulan teramati "
                    f"({label(month)}, {num(seq[0])} artikel). "
                    "Grafik sebaran memerlukan setidaknya dua bulan teramati."
                )
                continue
            fig.add_box(
                y=seq,
                name=source,
                marker_color=COLORS[source],
                showlegend=False,
                boxpoints="all",
                jitter=0.25,
            )
            detail.append(
                f"{source} {num(min(seq))}–{num(max(seq))} (median {decimal(median(seq))})"
            )
        if detail:
            draw(fig, "Sebaran volume bulanan", "Media", "Artikel per bulan")
            st.write(
                f"**Rentang bulanan.** {' · '.join(detail)} artikel. "
                "Tiap titik mewakili satu bulan teramati. Garis di dalam kotak "
                "menunjukkan median dan kotak mencakup 50% tengah data."
            )
    with st.container(border=True):
        if len(media) == 2 and full:
            fig = go.Figure()
            for s in media:
                shares = [
                    100 * values[s, m] / sum(values[t, m] for t in media)
                    if m in full
                    else None
                    for m in months
                ]
                fig.add_bar(
                    x=ticks,
                    y=shares,
                    name=s,
                    marker_color=COLORS[s],
                    hovertemplate="%{x} · %{y:.1f}%<extra>%{fullData.name}</extra>",
                )
            fig.update_layout(barmode="stack")
            fig.update_yaxes(range=[0, 100])
            date_ticks(fig, ticks)
            draw(fig, "Porsi artikel pada bulan bersama", "Bulan terbit", "Porsi (%)")
            a, b = MEDIA
            wins = sum(values[a, m] > values[b, m] for m in full)
            ties = sum(values[a, m] == values[b, m] for m in full)
            st.write(
                f"**Bulan dengan arsip kedua media.** Dari {len(full)} bulan dengan rekaman kedua media, "
                f"CNN Indonesia memiliki lebih banyak artikel pada {wins} bulan dan Tempo pada "
                f"{len(full) - wins - ties} bulan. Jumlahnya sama pada {ties} bulan."
            )
            gap = sum(values[b, m] - values[a, m] for m in full) / len(full)
            st.write(
                f"Rata-rata selisih bulanan Tempo dikurangi CNN Indonesia pada periode bersama adalah **{decimal(gap)} artikel**."
            )
            st.caption(
                "Batang bergaris miring mewakili Tempo. Porsi dihitung dari gabungan artikel kedua media per bulan. Cakupan hari dalam bulan dapat berbeda."
            )
        else:
            st.info(comparison_hint(media, active, "porsi"))


@st.fragment
def render_titles(months, active, values, archive_path):
    st.subheader("Cuplikan judul")
    chosen = st.selectbox(
        "Bulan cuplikan",
        [m for m in reversed(months) if any(values[s, m] for s in active)],
        format_func=label,
        key="archive_month",
    )
    try:
        with loading("Memuat cuplikan judul…"):
            titles = sample_titles(chosen, chosen, active, path=archive_path)
    except (duckdb.Error, OSError):
        st.warning("Cuplikan judul gagal dimuat. Ringkasan dan CSV tetap tersedia.")
        retry("Coba lagi memuat judul", "retry_titles")
        return
    st.caption("Maksimal 100 judul terbaru dalam bulan pilihan. Waktu dalam UTC.")
    if titles.is_empty():
        st.info("Tidak ada cuplikan judul untuk bulan ini. Pilih bulan cuplikan lain.")
    else:
        st.dataframe(
            titles.rename(
                {"published_at": "Terbit (UTC)", "source": "Media", "title": "Judul"}
            ),
            hide_index=True,
            width="stretch",
        )


@st.cache_data(max_entries=16, ttl=1800, show_spinner=False)
def render_model(source, rows):
    evaluate(source, rows)
    fig = go.Figure()
    for column, name in [
        ("actual", "Aktual"),
        ("prediction", "Prediksi"),
        ("weekly_naive", "Minggu lalu"),
    ]:
        fig.add_scatter(
            x=rows["day"].to_list(),
            y=rows[column].to_list(),
            name=name,
            mode="lines",
        )
    for trace, color, dash in zip(
        fig.data,
        [INK, COLORS[source], "#566C80"],
        ["solid", "dash", "dot"],
    ):
        trace.update(
            line=dict(color=color, dash=dash, width=2),
            hovertemplate="%{y:,.1f}<extra>%{fullData.name}</extra>",
        )
    fig.update_layout(hovermode="x unified")
    fig.update_xaxes(tickformat="%d/%m", nticks=4, hoverformat="%d/%m/%Y")
    draw(
        fig,
        f"Volume berita harian · {source}",
        "Tanggal UTC",
        "Artikel",
    )

    st.caption(
        "Garis utuh menunjukkan data aktual, garis putus-putus menunjukkan prediksi, dan garis titik menunjukkan volume tujuh hari sebelumnya."
    )
    accessible_table(
        f"Prediksi harian {source}",
        ["Tanggal UTC", "Aktual", "Prediksi", "Tujuh hari lalu"],
        (
            [day.strftime("%d/%m/%Y"), num(actual), decimal(prediction), num(weekly)]
            for day, actual, prediction, weekly in rows.select(
                "day", "actual", "prediction", "weekly_naive"
            ).iter_rows()
        ),
    )


@st.fragment
def render_analysis(start, end, media, active, full):
    st.subheader("Analisis lanjutan")
    view = st.selectbox(
        "Pilih analisis",
        ["Pilih tampilan", "Kategori", "Judul serupa", "Prediksi harian"],
        key="analysis_mode",
    )
    if view == "Pilih tampilan":
        return
    is_model = view == "Prediksi harian"
    local = LOCAL_FORECAST if is_model else LOCAL_DASHBOARD
    remote = HF_FORECAST if is_model else HF_DASHBOARD
    if is_model and end < date(2020, 1, 1):
        st.info(
            "Prediksi tersedia untuk 1 Januari–30 Mei 2020. Pilih Periode uji di panel filter untuk membuka rentang tersebut."
        )
    elif view == "Judul serupa" and (len(media) < 2 or not full):
        st.info(comparison_hint(media, active, "judul"))
    else:

        def load_analysis(path):
            if view == "Judul serupa":
                return related_titles(start, end, path=path)
            query = forecast_summary if is_model else category_summary
            return query(start, end, active, path=path)

        # Pertahankan slot hasil tetap kosong selama kueri dan fallback.
        # Membuka container lebih awal dapat mempertahankan grafik lama.
        panel = st.empty()
        try:
            with loading(
                f"Memuat {view.lower()} dari Hugging Face untuk {label(start)} "
                f"hingga {label(end)}.",
            ):
                result = load_analysis(remote)
            source_label = "Hugging Face"
        except (duckdb.Error, OSError):
            try:
                with loading("Memeriksa salinan lokal…"):
                    result = load_analysis(local) if local.is_file() else None
            except (duckdb.Error, OSError):
                result = None
            source_label = "salinan lokal"
        with panel.container():
            if result is not None:
                st.caption(f"Sumber analisis · {source_label}")
                if source_label == "salinan lokal":
                    retry("Coba lagi analisis dari Hugging Face", "retry_analysis_remote")
            if result is None:
                st.warning(
                    f"{view} gagal dimuat. Periksa koneksi atau coba lagi nanti. "
                    "Ringkasan utama tetap dapat digunakan."
                )
                retry("Coba lagi memuat analisis", "retry_analysis")
            elif result.is_empty():
                st.info(
                    "Tidak ada hasil. Periode uji mencakup Januari sampai Mei 2020."
                    if is_model
                    else "Tidak ada hasil untuk pilihan ini."
                )
            elif is_model:
                st.caption(
                    "Uji 1 Januari–30 Mei 2020 · seluruh kategori · artikel per hari"
                )
                for source in active:
                    rows = result.filter(result["source"] == source)
                    if rows.is_empty():
                        continue
                    render_model(source, rows)
                st.caption(
                    "Evaluasi mencakup hari uji yang tersedia untuk semua kategori. "
                    "Perubahan cakupan arsip dapat memengaruhi volume. Performa periode ini tidak menjamin hasil pada periode berikutnya."
                )
            elif view == "Judul serupa":
                st.caption(
                    "Hingga 30 pasangan terbaru pada hari UTC yang sama dengan kemiripan "
                    "kosinus minimal 0,80. Periksa konteks sebelum menyimpulkan isu yang sama."
                )
                st.dataframe(
                    result.rename(
                        {
                            "day": "Tanggal",
                            "cnn": "CNN Indonesia",
                            "tempo": "Tempo",
                            "similarity": "Kemiripan",
                        }
                    ),
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.caption(
                    "Persentase per media mencakup artikel yang belum terpetakan. "
                    "Kategori diturunkan dari tag atau judul dengan kamus."
                )
                categories = sorted(set(result["category"].to_list()))
                selected = st.multiselect(
                    "Kategori yang ditampilkan",
                    categories,
                    default=categories,
                    key="category_selection",
                )
                result = result.filter(result["category"].is_in(selected))
                if result.is_empty():
                    st.info("Pilih satu atau beberapa kategori.")
                else:
                    fig = go.Figure()
                    for source in active:
                        rows = result.filter(result["source"] == source)
                        fig.add_bar(
                            y=rows["category"].to_list(),
                            x=rows["pct"].to_list(),
                            name=source,
                            marker_color=COLORS[source],
                            orientation="h",
                            hovertemplate="%{y} · %{x:.1f}%<extra>%{fullData.name}</extra>",
                        )
                    fig.update_layout(barmode="group")
                    draw(
                        fig,
                        "Porsi kategori per media",
                        "Porsi seluruh artikel (%)",
                        "Kategori",
                        max(300, 130 + len(selected) * 48),
                    )
                    accessible_table(
                        "Porsi kategori",
                        ["Media", "Kategori", "Artikel", "Porsi"],
                        (
                            [source, category, num(count), pct(share)]
                            for source, category, count, share in result.select(
                                "source", "category", "articles", "pct"
                            ).iter_rows()
                        ),
                    )
                    st.caption(
                        "Filter hanya mengubah kategori yang ditampilkan. Penyebut tetap seluruh artikel per media dalam periode pilihan."
                    )


with trend:
    render_volume(ticks, active, series, totals, peak, who, when)
    render_calendar(months, active, series, values)
    render_changes(months, ticks, active, series, values)

with comparison:
    render_comparison(media, active, totals, total, series, full, values, months, ticks)

with archive:
    render_titles(months, active, values, archive_path)
    st.subheader("Ringkasan seluruh periode")
    export = [
        {"Bulan": m.isoformat()[:7], "Media": s, "Artikel": values[s, m]}
        for m in months
        for s in media
    ]
    st.dataframe(export, hide_index=True, width="stretch", height=230)

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(export[0]))
    writer.writeheader()
    writer.writerows(export)
    st.caption(
        f"{len(export)} baris · {len(media)} media · {len(months)} bulan · {num(total)} artikel"
    )
    st.download_button(
        "Unduh ringkasan CSV",
        output.getvalue().encode("utf-8-sig"),
        file_name=f"liputan_{start:%Y-%m}_{end:%Y-%m}.csv",
        mime="text/csv",
        on_click="ignore",
    )
    st.caption(
        "Sel kosong pada CSV menandai bulan tanpa rekaman. Filter bulan cuplikan hanya berlaku untuk tabel judul."
    )
with analysis:
    render_analysis(start, end, media, active, full)

st.divider()
st.caption(
    "Jejak Liputan Indonesia  ·  Arsip Indonesia News oleh azizainunnajib  ·  CC BY-NC 4.0  ·  Satu artikel dapat memuat revisi dari berita sebelumnya."
)
