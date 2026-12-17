"""Jejak Liputan Indonesia — eksplorasi arsip bulanan dalam UTC."""

import csv
import io
import itertools
from datetime import date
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
COLORS = {"CNN Indonesia": "#00756D", "Tempo": "#B74824"}
INK = "#162F39"


def label(d):
    return f"{NAMES[d.month - 1]} {d.year}"


def num(n):
    return f"{n:,.0f}".replace(",", ".")


def pct(n):
    return f"{n:.1f}%".replace(".", ",")


def reset():
    st.session_state.update(media=list(MEDIA), start=MONTHS[0], end=MONTHS[-1])


def draw(fig, title, x, y, height=320):
    fig.update_layout(
        title={"text": title, "font": {"size": 16, "color": INK}, "x": 0},
        height=height,
        margin={"l": 12, "r": 14, "t": 88, "b": 15},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": INK, "size": 12},
        separators=",.",
        legend={"orientation": "h", "y": 1.01, "yanchor": "bottom", "x": 0},
        hoverlabel={"bgcolor": "white", "font_color": INK},
    )
    fig.update_xaxes(title=x, showgrid=False, automargin=True)
    fig.update_yaxes(
        title=y, gridcolor="#DFE8E6", automargin=True, zerolinecolor="#98ADA9"
    )
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})


st.markdown(
    """
<style>
.block-container{max-width:1380px;padding-top:3.6rem}
[data-testid="stMetric"]{background:white;border:1px solid #DCE6E4;
border-radius:12px;padding:14px 18px}
[data-testid="stMetricValue"]{font-weight:650;font-variant-numeric:tabular-nums}
.kicker{color:#006B65;font-size:.76rem;font-weight:700;letter-spacing:.15em}
h1{font-family:Georgia,serif;letter-spacing:-.035em}
[data-testid="stSidebar"] h2{font-size:1.3rem}
</style>""",
    unsafe_allow_html=True,
)

if "media" not in st.session_state:
    reset()

with st.sidebar:
    st.markdown('<div class="kicker">JEJAK / ARSIP</div>', unsafe_allow_html=True)
    st.header("Filter liputan")
    media = st.multiselect("Media", MEDIA, key="media")
    start = st.selectbox(
        "Bulan awal", MONTHS, index=None, format_func=label, key="start"
    )
    end = st.selectbox("Bulan akhir", MONTHS, index=None, format_func=label, key="end")
    st.button("Atur ulang filter", on_click=reset, width="stretch")
    st.divider()
    st.caption("SUMBER DATA")
    st.markdown(
        "[Indonesia News · Kaggle](https://www.kaggle.com/datasets/azizainunnajib/indonesia-news)"
    )
    st.caption(
        "Agustus 2014 hingga Mei 2020 · UTC. Cakupan 2014 dan 2020 hanya sebagian."
    )

st.markdown(
    '<div class="kicker">ANALISIS MEDIA &nbsp; / &nbsp; INDONESIA</div>',
    unsafe_allow_html=True,
)
st.title("Jejak Liputan Indonesia")
st.write("Bandingkan jumlah artikel yang tercatat dalam arsip CNN Indonesia dan Tempo.")
if not media or start > end:
    st.warning(
        "Pilih setidaknya satu media."
        if not media
        else "Bulan awal harus sama atau lebih awal dari bulan akhir."
    )
    st.stop()
months = [m for m in MONTHS if start <= m <= end]
try:
    summary = monthly_summary(start, end, media, path=HF_ARCHIVE)
    archive_path = HF_ARCHIVE
    st.sidebar.caption("Arsip utama · Hugging Face")
except (duckdb.Error, OSError):
    if not DATASET.is_file():
        st.error("Arsip tidak dapat diakses. Periksa koneksi atau siapkan salinan lokal.")
        st.code("python -m src.prepare_data", language="bash")
        st.stop()
    archive_path = DATASET
    summary = monthly_summary(start, end, media, path=archive_path)
    st.sidebar.warning("Hugging Face tidak terjangkau. Menggunakan arsip lokal.")
values = {(r["source"], r["month"]): r["total"] or None for r in summary.to_dicts()}
series = {s: [values[s, m] for m in months] for s in media}
totals = {s: sum(v for v in seq if v) for s, seq in series.items()}
total = sum(totals.values())
if not total:
    st.info("Tidak ada arsip pada pilihan ini. Coba media lain atau perluas periode.")
    st.stop()

active = [s for s in media if totals[s]]
missing = sum(v is None for seq in series.values() for v in seq)
full = [m for m in months if all(values[s, m] for s in media)]
peak, who, when = max((v, s, m) for (s, m), v in values.items() if v)
st.caption(
    f"{label(start)} – {label(end)}  ·  {len(months)} bulan kalender  ·  Waktu UTC"
)
cols = st.columns(4)
cols[0].metric("Artikel tercatat", num(total))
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
st.caption(
    "*Dihitung bila setiap media pilihan memiliki rekaman pada bulan itu. Sebagian hari mungkin tidak tercakup."
)
if missing:
    st.info(
        f"Ada {missing} kombinasi media dan bulan tanpa arsip. Celah grafik tidak berarti nol publikasi."
    )

trend, comparison, archive = st.tabs(
    ["Tren bulanan", "Perbandingan media", "Telusuri arsip"]
)
ticks = [label(m) for m in months]
with trend:
    with st.container(border=True):
        fig = go.Figure()
        for s in active:
            fig.add_scatter(
                x=ticks,
                y=series[s],
                name=s,
                mode="lines+markers",
                marker_size=5,
                line={"color": COLORS[s], "width": 2.5},
                connectgaps=False,
                hovertemplate="%{x} · %{y:,.0f} artikel<extra>%{fullData.name}</extra>",
            )
        fig.update_layout(hovermode="x unified")
        fig.update_xaxes(
            type="category",
            tickmode="array",
            tickvals=ticks[:: max(1, (len(ticks) + 7) // 8)],
        )
        fig.update_yaxes(rangemode="tozero")
        draw(fig, "Volume liputan per bulan", "Bulan terbit", "Artikel", 370)
        st.write(
            f"**Puncak bulanan.** {who} mencatat {num(peak)} artikel pada {label(when)}, "
            "jumlah tertinggi untuk satu media dalam pilihan ini."
        )
    with st.container(border=True):
        focus = st.radio("Media pada peta kalender", active, horizontal=True)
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
        fig.update_yaxes(type="category", autorange="reversed")
        draw(
            fig,
            f"Kalender liputan · {focus}",
            "Bulan",
            "Tahun",
            max(235, 160 + len(years) * 30),
        )
        observed = [v for v in series[focus] if v]
        st.write(
            f"**Cakupan {focus}.** Ada arsip pada {len(observed)} dari {len(months)} bulan pilihan. "
            f"Median volumenya {num(median(observed))} artikel per bulan teramati. "
            "Kotak kosong berada di luar pilihan atau tanpa rekaman."
        )
    with st.container(border=True):
        fig = go.Figure()
        changes = []
        for s in active:
            seq = series[s]
            diff = [b - a if a and b else None for a, b in itertools.pairwise(seq)]
            changes.extend(
                (abs(d), d, s, m) for d, m in zip(diff, months[1:]) if d is not None
            )
            fig.add_bar(x=ticks[1:], y=diff, name=s, marker_color=COLORS[s])
        if changes:
            fig.update_xaxes(
                tickmode="array", tickvals=ticks[1 :: max(1, (len(ticks) + 7) // 8)]
            )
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
                "dibanding bulan sebelumnya."
                if size
                else "Volume pada seluruh pasangan bulan teramati tetap."
            )
            st.caption(
                "Hanya dua bulan berurutan dengan arsip yang dibandingkan. Panjang bulan dan cakupan hari dapat berbeda."
            )
        else:
            st.info(
                "Perubahan memerlukan dua bulan berurutan dengan arsip pada media yang sama."
            )


with comparison:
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
        leader = max(active, key=totals.get)
        st.write(
            f"**Komposisi arsip.** {leader} menyumbang {num(totals[leader])} dari {num(total)} artikel "
            f"({pct(100 * totals[leader] / total)}) pada pilihan ini. Panjang cakupan tiap media dapat berbeda."
        )
    with st.container(border=True):
        fig = go.Figure()
        for s in active:
            fig.add_box(
                y=[v for v in series[s] if v],
                name=s,
                marker_color=COLORS[s],
                showlegend=False,
                boxpoints="all",
                jitter=0.25,
            )
        draw(fig, "Sebaran volume bulanan", "Media", "Artikel per bulan")
        detail = " · ".join(
            f"{s} {num(min(seq))}–{num(max(seq))}"
            for s in active
            for seq in [[v for v in series[s] if v]]
        )
        st.write(
            f"**Rentang bulanan.** {detail} artikel. Setiap titik mewakili satu bulan yang memiliki rekaman."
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
            fig.update_xaxes(
                tickmode="array", tickvals=ticks[:: max(1, (len(ticks) + 7) // 8)]
            )
            draw(fig, "Porsi artikel pada bulan bersama", "Bulan terbit", "Porsi (%)")
            a, b = MEDIA
            wins = sum(values[a, m] > values[b, m] for m in full)
            ties = sum(values[a, m] == values[b, m] for m in full)
            st.write(
                f"**Perbandingan setara waktu.** Dari {len(full)} bulan dengan rekaman kedua media, "
                f"CNN Indonesia memiliki lebih banyak artikel pada {wins} bulan dan Tempo pada "
                f"{len(full) - wins - ties} bulan. Jumlahnya sama pada {ties} bulan."
            )
            st.caption(
                "Porsi dihitung dari gabungan artikel kedua media per bulan. Cakupan hari dalam bulan dapat berbeda."
            )
        else:
            st.info(
                "Pilih kedua media dan periode dengan arsip yang beririsan untuk membandingkan porsi."
            )
with archive:
    st.subheader("Cuplikan judul")
    chosen = st.selectbox(
        "Bulan cuplikan",
        [m for m in reversed(months) if any(values[s, m] for s in active)],
        format_func=label,
    )
    try:
        titles = sample_titles(chosen, chosen, active, path=archive_path)
    except (duckdb.Error, OSError):
        st.warning("Cuplikan judul tidak tersedia. Coba lagi setelah koneksi pulih.")
        titles = None
    st.caption("Maksimal 100 judul terbaru dalam bulan pilihan. Waktu dalam UTC.")
    if titles is not None:
        st.dataframe(
            titles.rename(
                {"published_at": "Terbit (UTC)", "source": "Media", "title": "Judul"}
            ),
            hide_index=True,
            width="stretch",
        )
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
    st.download_button(
        "Unduh ringkasan CSV",
        output.getvalue().encode("utf-8-sig"),
        file_name=f"liputan_{start:%Y-%m}_{end:%Y-%m}.csv",
        mime="text/csv",
    )
    st.caption(
        "Sel kosong pada CSV menandai bulan tanpa rekaman. Filter bulan cuplikan hanya berlaku untuk tabel judul."
    )
st.subheader("Analisis lanjutan")
view = st.selectbox("Pilih analisis", ["Pilih tampilan", "Kategori", "Judul serupa", "Prediksi harian"])
if view != "Pilih tampilan":
    is_model = view == "Prediksi harian"
    local = LOCAL_FORECAST if is_model else LOCAL_DASHBOARD
    remote = HF_FORECAST if is_model else HF_DASHBOARD
    if view == "Judul serupa" and len(active) < 2:
        st.info("Pilih kedua media untuk membandingkan judul.")
    else:
        def load_analysis(path):
            if view == "Judul serupa":
                return related_titles(start, end, path=path)
            query = forecast_summary if is_model else category_summary
            return query(start, end, active, path=path)

        try:
            result = load_analysis(remote)
            st.caption("Sumber analisis · Hugging Face")
        except (duckdb.Error, OSError):
            result = load_analysis(local) if local.is_file() else None
            if result is not None:
                st.caption("Sumber analisis · salinan lokal")
        if result is None:
            st.info("Berkas analisis belum tersedia. Ringkasan utama tetap dapat digunakan.")
        elif result.is_empty():
            st.info("Tidak ada hasil. Periode uji mencakup Januari sampai Mei 2020."
                    if is_model else "Tidak ada hasil untuk pilihan ini.")
        elif is_model:
            st.caption("Uji 1 Januari–30 Mei 2020 · seluruh kategori · artikel per hari")
            for source in active:
                rows = result.filter(result["source"] == source)
                if rows.is_empty():
                    continue
                st.markdown(f"**{source}** · {rows['selected_model'][0].replace('_', ' ').title()}")
                fig = go.Figure()
                for column, name in [("actual", "Aktual"), ("prediction", "Prediksi"),
                                     ("weekly_naive", "Minggu lalu")]:
                    fig.add_scatter(x=rows["day"].to_list(), y=rows[column].to_list(),
                                    name=name, mode="lines")
                fig.update_layout(title=f"Volume berita harian · {source}",
                                  xaxis_title="Tanggal UTC", yaxis_title="Artikel")
                st.plotly_chart(fig, width="stretch")
                mae = rows["error"].abs().mean()
                rmse = (rows["error"] ** 2).mean() ** 0.5
                st.caption(f"{rows.height} hari terpilih · MAE {mae:.2f} · RMSE {rmse:.2f}")
        elif view == "Judul serupa":
            st.caption("Hingga 30 pasangan terbaru pada hari UTC yang sama dengan kemiripan "
                       "kosinus minimal 0,80. Periksa konteks sebelum menyimpulkan isu yang sama.")
            st.dataframe(result.rename({"day": "Tanggal", "cnn": "CNN Indonesia",
                                        "tempo": "Tempo", "similarity": "Kemiripan"}),
                         hide_index=True, width="stretch")
        else:
            st.caption("Persentase per media mencakup artikel yang belum terpetakan. "
                       "Kategori diturunkan dari tag atau judul dengan kamus.")
            st.dataframe(result.rename({"source": "Media", "category": "Kategori",
                                        "articles": "Artikel", "pct": "Porsi (%)"}),
                         hide_index=True, width="stretch")
st.divider()
st.caption(
    "Jejak Liputan Indonesia  ·  Arsip Indonesia News oleh azizainunnajib  ·  CC BY-NC 4.0  ·  Satu artikel dapat memuat revisi dari berita sebelumnya."
)
