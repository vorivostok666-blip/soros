import streamlit as st
import pandas as pd
import requests
import time
import altair as alt
import numpy as np
import math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from streamlit_autorefresh import st_autorefresh

# Konfigurasi Tampilan Halaman Web (Responsif untuk HP)
st.set_page_config(page_title="OSRS Global Flipping Radar", layout="wide")

# ==========================================
# FUNGSI BERSAMA (dulu di common.py, sekarang digabung di sini
# supaya cuma ada 1 file .py yang perlu diurus di GitHub)
# ==========================================
HEADERS = {'User-Agent': 'Belajar_Data_Analisis_Bot_Lokal'}
BASE_URL = 'https://prices.runescape.wiki/api/v1/osrs'


@st.cache_data(ttl=3600)
def fetch_mapping():
    """Mapping SEMUA item OSRS: id, nama, limit beli per 4 jam, status member, nilai high alch."""
    req = requests.get(f'{BASE_URL}/mapping', headers=HEADERS)
    df = pd.DataFrame(req.json())
    for col in ['id', 'name', 'limit', 'members', 'highalch']:
        if col not in df.columns:
            df[col] = None
    df = df[['id', 'name', 'limit', 'members', 'highalch']]
    df.rename(columns={'name': 'mappingname', 'limit': 'mappinglimit'}, inplace=True)
    df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
    df['mappinglimit'] = pd.to_numeric(df['mappinglimit'], errors='coerce').fillna(0)
    df['highalch'] = pd.to_numeric(df['highalch'], errors='coerce').fillna(0)
    df['Tipe'] = df['members'].apply(lambda m: '👑 Member' if m else '🆓 F2P')
    return df


@st.cache_data(ttl=60)
def fetch_latest():
    """Harga transaksi terakhir: Live_Low (insta-sell/beli) & Live_High (insta-buy/jual)."""
    req = requests.get(f'{BASE_URL}/latest', headers=HEADERS)
    df = pd.DataFrame.from_dict(req.json()['data'], orient='index').reset_index()
    df.rename(columns={'index': 'id', 'low': 'Live_Low', 'high': 'Live_High'}, inplace=True)
    df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
    for c in ['Live_Low', 'Live_High']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    return df


@st.cache_data(ttl=60)
def fetch_1h():
    """Rata-rata harga & volume transaksi 1 jam terakhir untuk semua item."""
    req = requests.get(f'{BASE_URL}/1h', headers=HEADERS)
    df = pd.DataFrame.from_dict(req.json()['data'], orient='index').reset_index()
    df.rename(columns={
        'index': 'id', 'avgLowPrice': 'Hourly_Low', 'avgHighPrice': 'Hourly_High',
        'lowPriceVolume': 'H_VolLow', 'highPriceVolume': 'H_VolHigh'
    }, inplace=True)
    df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
    for c in ['Hourly_Low', 'Hourly_High', 'H_VolLow', 'H_VolHigh']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    return df


@st.cache_data(ttl=60)
def fetch_24h():
    """Rata-rata harga & volume transaksi 24 jam terakhir untuk semua item."""
    req = requests.get(f'{BASE_URL}/24h', headers=HEADERS)
    df = pd.DataFrame.from_dict(req.json()['data'], orient='index').reset_index()
    df.rename(columns={
        'index': 'id', 'avgLowPrice': 'Daily_Low', 'avgHighPrice': 'Daily_High',
        'lowPriceVolume': 'D_VolLow', 'highPriceVolume': 'D_VolHigh'
    }, inplace=True)
    df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
    for c in ['Daily_Low', 'Daily_High', 'D_VolLow', 'D_VolHigh']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    return df


# ==========================================
# FETCHER "CEPAT" untuk tabel Dip Live (Mode GE)
# Cache cuma 15 detik (bukan 60) supaya tiap refresh dapat harga terbaru.
# /latest juga bawa waktu transaksi terakhir (lowTime) -- dipakai buat tau
# SEBERAPA BARU harga dip itu, biar gak ngejar dip yang sudah basi.
# Cuma 2 panggilan API ringan (bukan per item), jadi tetap sopan ke wiki.
# ==========================================
@st.cache_data(ttl=15)
def fetch_latest_fast():
    req = requests.get(f'{BASE_URL}/latest', headers=HEADERS, timeout=15)
    req.raise_for_status()
    df = pd.DataFrame.from_dict(req.json()['data'], orient='index').reset_index()
    df.rename(columns={'index': 'id', 'low': 'Fast_Low', 'high': 'Fast_High',
                       'lowTime': 'Fast_LowTime', 'highTime': 'Fast_HighTime'}, inplace=True)
    df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
    for c in ['Fast_Low', 'Fast_High', 'Fast_LowTime', 'Fast_HighTime']:
        if c not in df.columns:
            df[c] = 0
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    return df[['id', 'Fast_Low', 'Fast_High', 'Fast_LowTime', 'Fast_HighTime']]


@st.cache_data(ttl=15)
def fetch_5m_fast():
    req = requests.get(f'{BASE_URL}/5m', headers=HEADERS, timeout=15)
    req.raise_for_status()
    df = pd.DataFrame.from_dict(req.json()['data'], orient='index').reset_index()
    df.rename(columns={'index': 'id', 'avgLowPrice': 'Avg5m_Low', 'avgHighPrice': 'Avg5m_High',
                       'lowPriceVolume': 'Vol5m_Low', 'highPriceVolume': 'Vol5m_High'}, inplace=True)
    df['id'] = pd.to_numeric(df['id'], errors='coerce').fillna(0).astype(int)
    for c in ['Avg5m_Low', 'Avg5m_High', 'Vol5m_Low', 'Vol5m_High']:
        if c not in df.columns:
            df[c] = 0
        df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
    return df[['id', 'Avg5m_Low', 'Avg5m_High', 'Vol5m_Low', 'Vol5m_High']]


def calc_ge_tax(sell_price):
    """
    Pajak resmi Grand Exchange OSRS (per Mei 2025): 2% dari harga jual,
    dibulatkan ke bawah, dibatasi maksimal 5.000.000 GP per item.
    Item yang dijual di bawah 50 GP tidak kena pajak sama sekali.
    """
    if sell_price is None or sell_price < 50:
        return 0
    return min(math.floor(sell_price * 0.02), 5_000_000)


# ==========================================
# NAVIGASI HALAMAN (pengganti sistem folder pages/ Streamlit)
# ==========================================
st.sidebar.header("📍 Navigasi")
halaman = st.sidebar.radio(
    "Pilih Halaman:",
    ["🎯 Shock Dip Radar", "🏭 Low Effort Processing", "🛡️ Barrows Repair"]
)
st.sidebar.divider()

if halaman == "🎯 Shock Dip Radar":
    st.title("⭐ OSRS Global Flipping Radar")
    st.write("Sinyal *trading* otomatis untuk **SEMUA ITEM OSRS (F2P & Member)** dengan Radar Dipped Items Report & Dual Chart.")
    st.caption(
        "ℹ️ Kolom **Maks Beli (BEP)** = batas harga beli tertinggi sebelum kamu balik modal (breakeven), "
        "dihitung dari Harga Jual dikurangi Pajak GE. Kalau kamu naikkan harga beli untuk mempercepat fill, "
        "jangan sampai melewati angka ini. Kolom **Status Harga** menandai seberapa lega ruang kenaikannya: "
        "🟢 Aman Dinaikkan (≥2% dari Harga Beli) · 🟡 Pas-pasan (0.5%–2%) · 🔴 Jangan Naikkan (<0.5%, nyaris tidak ada ruang)."
    )
    st.caption("🏭 Mau lihat strategi lain? Buka halaman **Low-Effort Processing** di sidebar kiri untuk margin bahan mentah → barang jadi (Decanting, Voidwaker, Godsword, Torva, dll).")

    # ==========================================
    # FUNGSI MENGAMBIL SEMUA ITEM DARI API WIKI (F2P + MEMBER)
    # Catatan: fungsi fetch_mapping/fetch_1h/fetch_24h/fetch_latest sekarang
    # ada di common.py supaya bisa dipakai bareng dengan halaman lain
    # (Low-Effort Processing) tanpa duplikasi kode.
    # ==========================================
    @st.cache_data(ttl=60)
    def fetch_market_data():
        try:
            df_map = fetch_mapping()
            df_1h = fetch_1h()
            df_24h = fetch_24h()
            df_latest = fetch_latest()

            # Gabungkan semua data berdasarkan ID
            master = df_1h.merge(df_24h, on='id').merge(df_latest, on='id').merge(df_map, on='id', how='inner')

            for col in ['Hourly_Low', 'Live_Low', 'Daily_Low', 'Daily_High', 'D_VolLow', 'H_VolLow', 'mappinglimit']:
                if col in master.columns:
                    master[col] = pd.to_numeric(master[col], errors='coerce').fillna(0)

            # Hitung Pajak GE (2%, dibatasi maks 5 juta GP per item)
            master['Tax'] = master['Daily_Low'].apply(calc_ge_tax)

            return master
        except Exception as e:
            st.error(f"Gagal mengambil data API: {e}")
            return pd.DataFrame()

    # ==========================================
    # AUTO-REFRESH (5 MENIT) & TOMBOL REFRESH MANUAL
    # ==========================================
    st.session_state['last_update'] = time.time()

    st.markdown(f"""
    <style>
    div[data-testid="stSidebar"] .stButton > button {{
        background-color: #28a745 !important;
        color: white !important;
        border: 1px solid #28a745 !important;
        font-weight: bold;
    }}
    div[data-testid="stSidebar"] .stButton > button:hover {{
        background-color: #218838 !important;
        border: 1px solid #218838 !important;
        color: white !important;
    }}
    </style>
    """, unsafe_allow_html=True)

    st.sidebar.header("⚡ Mode GE (Dip Cepat)")
    st.sidebar.caption("Buat kamu yang lagi berdiri di Grand Exchange: harga di-fetch ulang tiap ~15 detik dan dikasih umur dip-nya.")
    mode_ge = st.sidebar.checkbox(
        "Mode GE: tampilkan HANYA Dip Cepat", value=False,
        help="Menyembunyikan tabel lain yang berat (verifikasi 14/30 hari) supaya tiap refresh ringan & cepat. Matikan kalau mau analisis lengkap.",
        key="mode_ge_toggle"
    )
    max_umur_dip = st.sidebar.number_input(
        "Maks. Umur Dip (menit)", min_value=1, max_value=60, value=10, step=1,
        help="Cuma tampilkan dip yang transaksi harga Low-nya terjadi dalam X menit terakhir. Makin kecil makin 'segar', tapi makin sedikit hasilnya.",
        key="max_umur_dip"
    )
    min_turun_cepat = st.sidebar.number_input(
        "Min. Turun vs Rata-rata 1 Jam (%)", min_value=0.5, value=2.0, step=0.5,
        help="Harga Low sekarang minimal segini persen di bawah rata-rata Low 1 jam terakhir.",
        key="min_turun_cepat"
    )
    min_vol_cepat = st.sidebar.number_input(
        "Min. Volume per Jam — Dip Cepat", min_value=0, value=5, step=1,
        help="Supaya barangnya gampang dijual balik (berlaku untuk volume Low dan High). Item yang jarang laku disaring.",
        key="min_vol_cepat"
    )
    alert_detik = st.sidebar.number_input(
        "Alert Dip Baru Banget (detik)", min_value=5, max_value=300, value=60, step=5,
        help="Item yang dip-nya terjadi dalam X detik terakhir akan ditampilkan di kotak alert khusus (lengkap dengan umur dalam detik) dan memunculkan notifikasi toast.",
        key="alert_detik_dip"
    )

    st.sidebar.header("🛡️ Filter Shock Dip Detection (Tabel 1)")
    st.sidebar.caption("Metodologi lengkap dari poignanttech.com — Virtual Markets Part Four.")
    min_profit_total = st.sidebar.number_input(
        "Min. Profit Harian Disesuaikan — Tabel 1 (GP)", min_value=0, value=20000, step=5000,
        help="'AdjustedPotentialDailyProfit' — proyeksi profit HARIAN kalau kamu jual-beli sampai batas limit/volume. Item di bawah ini disaring.",
        key="min_profit_tabel1"
    )
    max_kandidat_dip = st.sidebar.number_input(
        "Maks. Kandidat Verifikasi 14/30 Hari", min_value=5, max_value=100, value=30, step=5,
        help="Tabel 1 memverifikasi kandidat teratas terhadap floor 14 & 30 hari via API timeseries -- dibatasi supaya scan tetap cepat. Diproses paralel.",
        key="max_kandidat_tabel1"
    )

    st.sidebar.header("↔️ Filter High-Low Spread (Tabel 2)")
    st.sidebar.caption("Metodologi lengkap dari poignanttech.com — Virtual Markets Part Two.")
    min_roi_spread = st.sidebar.number_input(
        "Min. ROI (%)", min_value=0.0, value=4.0, step=0.5,
        help="Sesuai artikel aslinya: ROI di bawah ini disaring, karena margin-nya terlalu tipis relatif ke modal.",
        key="min_roi_tabel2"
    )
    min_profit_spread = st.sidebar.number_input(
        "Min. Profit Harian Disesuaikan — Tabel 2 (GP)", min_value=0, value=20000, step=5000,
        help="'AdjustedPotentialDailyProfit' — proyeksi profit HARIAN kalau kamu jual-beli sampai batas limit/volume. Item di bawah ini disaring.",
        key="min_profit_tabel2"
    )
    min_vol_spread = st.sidebar.number_input(
        "Min. Volume per Jam (kedua sisi)", min_value=0, value=4, step=1,
        help="Sesuai artikel: item dengan volume Low ATAU High di bawah ini per jam dianggap terlalu tipis buat ditradingkan.",
        key="min_vol_tabel2"
    )
    max_kandidat_spread = st.sidebar.number_input(
        "Maks. Kandidat Verifikasi Bulanan", min_value=5, max_value=100, value=30, step=5,
        help="Tabel 2 memverifikasi kandidat teratas terhadap data bulanan (30 hari) & harian (24 jam) via API timeseries -- dibatasi supaya scan tetap cepat. Diproses paralel.",
        key="max_kandidat_tabel2"
    )

    st.sidebar.header("📊 Filter Lonjakan Volume (Tabel 3)")
    min_rasio_lonjakan = st.sidebar.number_input(
        "Min. Rasio Lonjakan (x normal)", min_value=1.0, value=2.0, step=0.5,
        help="Item dengan volume 1 jam terakhir di bawah X kali rata-rata per jam (dari data 24 jam) akan disaring.",
        key="min_rasio_lonjakan"
    )
    min_vol_absolut = st.sidebar.number_input(
        "Min. Volume Absolut per Jam", min_value=0, value=5, step=5,
        help="Buang item yang volumenya emang selalu kecil (lonjakan dari 1 ke 3 transaksi bukan sinyal berarti).",
        key="min_vol_absolut_tabel3"
    )

    st.sidebar.header("🔄 Refresh Data")
    st.sidebar.caption("Data di-cache 60 detik di balik layar. Nyalakan auto-refresh kalau sedang mantengin nunggu dip; matikan kalau lagi baca-baca santai.")
    aktifkan_auto_refresh = st.sidebar.checkbox(
        "Aktifkan Auto-Refresh", value=False,
        help="Kalau aktif, app otomatis ambil data baru tiap interval yang kamu atur -- tanpa perlu klik manual. Pilihan/scroll kamu TIDAK ikut ke-reset.",
        key="toggle_auto_refresh"
    )
    if aktifkan_auto_refresh:
        interval_refresh = st.sidebar.number_input(
            "Interval Auto-Refresh (detik)", min_value=15, max_value=300, value=30, step=5,
            help="Tabel Dip Cepat di-cache 15 detik, jadi interval 15-20 detik cocok buat Mode GE. Tabel lain di-cache 60 detik. Jangan di bawah 15 detik -- itu tidak sopan ke API wiki.",
            key="interval_auto_refresh"
        )
        st_autorefresh(interval=int(interval_refresh) * 1000, key="dip_auto_refresh")

    if st.sidebar.button("🔄 Refresh Sekarang"):
        fetch_market_data.clear()
        st.session_state['last_update'] = time.time()
        st.rerun()

    with st.spinner('Memindai seluruh pasar OSRS (F2P & Member)...'):
        master_data = fetch_market_data()

    if not master_data.empty:

        # ==========================================
        # VERIFIKASI BULANAN & HARIAN untuk Tabel 2 (High-Low Spread)
        # Metodologi: poignanttech.com "Virtual Markets Part Two". Butuh data
        # yang TIDAK ada di scan borongan (mapping/1h/24h/latest): rata-rata,
        # median, & maksimum harga/volume selama 30 hari (dari timeseries 24h)
        # dan median volume PER JAM selama 24 jam terakhir (dari timeseries 1h).
        # Dipanggil paralel (lihat ThreadPoolExecutor di bawah) supaya cepat.
        # ==========================================
        @st.cache_data(ttl=600)
        # ==========================================
        # VERIFIKASI LENGKAP (dipakai bareng Tabel 1 & Tabel 2)
        # Menghitung semua statistik historis yang dibutuhkan kedua metodologi
        # sekaligus dari 2 panggilan API (1h & 24h) per item, supaya tidak ada
        # panggilan API yang mubazir/duplikat kalau kedua tabel butuh data serupa:
        #   - Tabel 1 (Part Four): floor 14 hari (biweekly) & 30 hari (monthly)
        #   - Tabel 2 (Part Two): rata2/median volume bulanan, max bulanan, median volume harian
        # ==========================================
        @st.cache_data(ttl=600)
        def fetch_full_verification_stats(item_id):
            headers = {'User-Agent': 'Belajar_Data_Analisis_Bot_Lokal'}
            hasil = {
                'biweekly_floor': None,
                'monthly_floor': None,
                'monthly_mean_vol_low': 0, 'monthly_mean_vol_high': 0,
                'monthly_median_vol_low': 0, 'monthly_median_vol_high': 0,
                'monthly_max_high': None, 'monthly_max_low': None,
                'granular_daily_median_vol_low': 0, 'granular_daily_median_vol_high': 0,
                'error': None
            }
            errors = []
            num_cols = ['avgHighPrice', 'avgLowPrice', 'highPriceVolume', 'lowPriceVolume']

            # --- Histori per jam, ambil ~14 hari (biweekly floor + median volume 24 jam) ---
            try:
                url_1h = f"https://prices.runescape.wiki/api/v1/osrs/timeseries?timestep=1h&id={item_id}"
                resp = requests.get(url_1h, headers=headers, timeout=15)
                resp.raise_for_status()
                data = resp.json().get('data', [])
                if data:
                    df1h = pd.DataFrame(data).tail(14 * 24)
                    for c in num_cols:
                        if c in df1h.columns:
                            df1h[c] = pd.to_numeric(df1h[c], errors='coerce')
                    min_high = df1h['avgHighPrice'].min(skipna=True) if 'avgHighPrice' in df1h else None
                    min_low = df1h['avgLowPrice'].min(skipna=True) if 'avgLowPrice' in df1h else None
                    if pd.notna(min_high) and pd.notna(min_low):
                        hasil['biweekly_floor'] = (min_high + min_low) / 2.0
                    # 24 jam terakhir diambil dari tail 24 titik yang sama (gak perlu fetch lagi)
                    df_24h_slice = df1h.tail(24)
                    hasil['granular_daily_median_vol_low'] = float(df_24h_slice['lowPriceVolume'].median(skipna=True) or 0) if 'lowPriceVolume' in df_24h_slice else 0
                    hasil['granular_daily_median_vol_high'] = float(df_24h_slice['highPriceVolume'].median(skipna=True) or 0) if 'highPriceVolume' in df_24h_slice else 0
                else:
                    errors.append("1h: respons API kosong")
            except Exception as e:
                errors.append(f"1h: {type(e).__name__}")

            # --- Histori per hari, ambil 30 hari (monthly floor + mean/median/max) ---
            try:
                url_24h = f"https://prices.runescape.wiki/api/v1/osrs/timeseries?timestep=24h&id={item_id}"
                resp = requests.get(url_24h, headers=headers, timeout=15)
                resp.raise_for_status()
                data = resp.json().get('data', [])
                if data:
                    df30 = pd.DataFrame(data).tail(30)
                    for c in num_cols:
                        if c in df30.columns:
                            df30[c] = pd.to_numeric(df30[c], errors='coerce')
                    min_high = df30['avgHighPrice'].min(skipna=True) if 'avgHighPrice' in df30 else None
                    min_low = df30['avgLowPrice'].min(skipna=True) if 'avgLowPrice' in df30 else None
                    if pd.notna(min_high) and pd.notna(min_low):
                        hasil['monthly_floor'] = (min_high + min_low) / 2.0
                    hasil['monthly_mean_vol_low'] = float(df30['lowPriceVolume'].mean(skipna=True) or 0) if 'lowPriceVolume' in df30 else 0
                    hasil['monthly_mean_vol_high'] = float(df30['highPriceVolume'].mean(skipna=True) or 0) if 'highPriceVolume' in df30 else 0
                    hasil['monthly_median_vol_low'] = float(df30['lowPriceVolume'].median(skipna=True) or 0) if 'lowPriceVolume' in df30 else 0
                    hasil['monthly_median_vol_high'] = float(df30['highPriceVolume'].median(skipna=True) or 0) if 'highPriceVolume' in df30 else 0
                    if 'avgHighPrice' in df30 and df30['avgHighPrice'].notna().any():
                        hasil['monthly_max_high'] = float(df30['avgHighPrice'].max(skipna=True))
                    if 'avgLowPrice' in df30 and df30['avgLowPrice'].notna().any():
                        hasil['monthly_max_low'] = float(df30['avgLowPrice'].max(skipna=True))
                else:
                    errors.append("24h: respons API kosong")
            except Exception as e:
                errors.append(f"24h: {type(e).__name__}")

            hasil['error'] = "; ".join(errors) if errors else None
            return hasil

        # ==========================================
        # ⚡ DIP CEPAT (LIVE) -- buat dipakai saat lagi di Grand Exchange
        # Tanpa verifikasi histori 14/30 hari (itu yang bikin Tabel 1 lambat),
        # jadi cuma 2 panggilan API ringan (/latest & /5m, cache 15 detik).
        # Kunci kesegarannya: UMUR transaksi Low terakhir (lowTime dari /latest),
        # supaya kamu tau dip itu baru terjadi beberapa detik lalu atau sudah
        # basi 10 menit lalu. Target jual = rata-rata Low 1 jam (harga "normal"
        # yang jadi tujuan balik), jadi untungnya konservatif.
        # ==========================================
        st.subheader("⚡ Dip Cepat (Live)")
        st.write(
            "Harga Low yang baru saja jatuh di bawah rata-rata 1 jam terakhir, diurutkan dari potensi "
            "untung terbesar. Tanpa verifikasi historis, jadi **cepat tapi lebih rawan dip palsu** — "
            "selalu cek ulang harga di layar Grand Exchange sebelum pasang order."
        )

        try:
            df_fl = fetch_latest_fast()
            df_5m = fetch_5m_fast()
            data_cepat_ok = True
        except Exception as e:
            data_cepat_ok = False
            st.warning(f"Gagal ambil data cepat dari API ({type(e).__name__}). Coba klik Refresh Sekarang.")

        if data_cepat_ok:
            base_cepat = master_data[['id', 'mappingname', 'Tipe', 'mappinglimit', 'Hourly_Low', 'H_VolLow', 'H_VolHigh']].merge(
                df_fl, on='id', how='inner'
            ).merge(df_5m, on='id', how='left')
            for c in ['Avg5m_Low', 'Avg5m_High', 'Vol5m_Low', 'Vol5m_High']:
                base_cepat[c] = base_cepat[c].fillna(0)

            sekarang_epoch = time.time()
            base_cepat['Umur_Detik'] = sekarang_epoch - base_cepat['Fast_LowTime']
            base_cepat['Turun_Persen'] = (base_cepat['Hourly_Low'] - base_cepat['Fast_Low']) / base_cepat['Hourly_Low'] * 100

            df_cepat = base_cepat[
                (base_cepat['Fast_Low'] > 0) & (base_cepat['Hourly_Low'] > 0) &
                (base_cepat['Fast_LowTime'] > 0) &
                (base_cepat['Umur_Detik'] >= 0) &
                (base_cepat['Umur_Detik'] <= int(max_umur_dip) * 60) &
                (base_cepat['Turun_Persen'] >= min_turun_cepat) &
                (base_cepat['H_VolLow'] >= min_vol_cepat) &
                (base_cepat['H_VolHigh'] >= min_vol_cepat)
            ].copy()

            if not df_cepat.empty:
                df_cepat['Tax_Cepat'] = df_cepat['Hourly_Low'].apply(calc_ge_tax)
                df_cepat['Untung_Biji'] = df_cepat['Hourly_Low'] - df_cepat['Fast_Low'] - df_cepat['Tax_Cepat']
                df_cepat = df_cepat[df_cepat['Untung_Biji'] > 0].copy()

            if df_cepat.empty:
                st.info("💡 Belum ada dip segar yang lolos filter saat ini. Longgarkan 'Maks. Umur Dip' atau 'Min. Turun' di sidebar.")
            else:
                df_cepat['ROI_Cepat'] = (df_cepat['Untung_Biji'] / df_cepat['Fast_Low'] * 100).round(1)
                # Jumlah realistis yang bisa diambil: dibatasi limit beli (kalau ada) dan volume Low 1 jam terakhir
                df_cepat['Qty_Realistis'] = df_cepat.apply(
                    lambda r: min(r['mappinglimit'], r['H_VolLow']) if r['mappinglimit'] > 0 else r['H_VolLow'], axis=1
                )
                df_cepat['Profit_Potensial'] = (df_cepat['Untung_Biji'] * df_cepat['Qty_Realistis']).round()
                df_cepat = df_cepat.sort_values(by='Profit_Potensial', ascending=False).head(50)

                if 'cepat_item_sebelumnya' not in st.session_state:
                    st.session_state['cepat_item_sebelumnya'] = set()
                id_cepat_sebelumnya = st.session_state['cepat_item_sebelumnya']
                df_cepat['Baru?'] = df_cepat['id'].apply(
                    lambda x: '🆕 Baru' if (id_cepat_sebelumnya and x not in id_cepat_sebelumnya) else ''
                )
                st.session_state['cepat_item_sebelumnya'] = set(df_cepat['id'].tolist())

                df_cepat['Umur_Detik'] = df_cepat['Umur_Detik'].round().astype(int)
                df_cepat['Turun_Persen'] = df_cepat['Turun_Persen'].round(1)
                df_cepat['Vol_Perjam'] = (df_cepat['H_VolLow'] + df_cepat['H_VolHigh']).round().astype(int)
                df_cepat['Vol5m_Low'] = df_cepat['Vol5m_Low'].round().astype(int)

                jumlah_baru_cepat = (df_cepat['Baru?'] == '🆕 Baru').sum()
                info_baru = f" — {jumlah_baru_cepat} item baru muncul!" if jumlah_baru_cepat > 0 else ""
                st.success(f"⚡ {len(df_cepat)} dip segar terdeteksi{info_baru}")

                # --- 🔔 ALERT: dip yang baru terjadi beberapa detik lalu (pakai angka) ---
                df_alert = df_cepat[df_cepat['Umur_Detik'] <= int(alert_detik)].sort_values(by='Umur_Detik', ascending=True)
                if not df_alert.empty:
                    baris_alert = []
                    for _, r in df_alert.head(10).iterrows():
                        tanda_baru = " 🆕" if r['Baru?'] == '🆕 Baru' else ""
                        baris_alert.append(
                            f"🔔 **{r['mappingname']}**{tanda_baru} — dip **{int(r['Umur_Detik'])} detik lalu** · "
                            f"beli **{r['Fast_Low']:,.0f}** → target **{r['Hourly_Low']:,.0f}** · "
                            f"untung **{r['Untung_Biji']:,.0f}**/biji ({r['Turun_Persen']:.1f}% di bawah rata-rata 1 jam) · "
                            f"limit {int(r['mappinglimit']) if r['mappinglimit'] > 0 else '-'}"
                        )
                    st.error(
                        f"**{len(df_alert)} dip baru banget (≤ {int(alert_detik)} detik):**\n\n" + "\n\n".join(baris_alert)
                    )
                    # Toast cuma untuk item yang benar-benar baru muncul sejak refresh sebelumnya
                    try:
                        for _, r in df_alert[df_alert['Baru?'] == '🆕 Baru'].head(3).iterrows():
                            st.toast(
                                f"{r['mappingname']}: dip {int(r['Umur_Detik'])} detik lalu, beli {r['Fast_Low']:,.0f} → target {r['Hourly_Low']:,.0f}",
                                icon="🔔"
                            )
                    except Exception:
                        pass
                else:
                    st.caption(f"Belum ada dip yang umurnya ≤ {int(alert_detik)} detik saat ini.")

                df_cepat_display = df_cepat.rename(columns={
                    'mappingname': 'Nama Barang', 'Fast_Low': 'Harga Beli', 'Hourly_Low': 'Target Jual',
                    'Umur_Detik': 'Umur Dip (detik)', 'Turun_Persen': 'Turun vs 1 Jam (%)',
                    'Untung_Biji': 'Untung/Biji', 'ROI_Cepat': 'ROI (%)', 'Vol5m_Low': 'Vol Low 5 Menit',
                    'Vol_Perjam': 'Vol/Jam', 'mappinglimit': 'Limit Beli', 'Profit_Potensial': 'Profit Potensial'
                })
                st.dataframe(
                    df_cepat_display[['Baru?', 'Nama Barang', 'Tipe', 'Umur Dip (detik)', 'Harga Beli', 'Target Jual',
                                       'Turun vs 1 Jam (%)', 'Untung/Biji', 'ROI (%)', 'Vol Low 5 Menit', 'Vol/Jam',
                                       'Limit Beli', 'Profit Potensial']],
                    use_container_width=True
                )
                st.caption(
                    "**Umur Dip** = berapa detik sejak transaksi Low terakhir tercatat (makin kecil makin segar). "
                    "**Vol Low 5 Menit** = berapa banyak yang laku di harga rendah dalam 5 menit terakhir — kalau 0, "
                    "dip-nya mungkin cuma 1 transaksi aneh. **Profit Potensial** = Untung/Biji × jumlah realistis "
                    "(dibatasi limit beli & volume Low 1 jam). Data wiki dilaporkan oleh pemain via RuneLite, jadi ada "
                    "jeda sekitar semenit — layar GE di game tetap sumber kebenaran terakhir."
                )

        st.divider()

        if mode_ge:
            st.info("⚡ Mode GE aktif — tabel lain disembunyikan supaya refresh ringan. Matikan di sidebar untuk analisis lengkap.")
            st.stop()

        # ==========================================
        # TABEL 1: SHOCK DIP DETECTION (Metodologi Lengkap)
        # Disamakan persis dengan SQL final di artikel poignanttech.com —
        # "Virtual Markets Part Four: Shocks and Dip Detection". 2 tahap:
        # Stage 1 (borongan, cepat): kesegaran 1 jam, ROI, profit harian
        #   disesuaikan (AdjustedPotentialDailyProfit), cek real-time.
        # Stage 2 (verifikasi API per item, paralel): floor 14 & 30 hari,
        #   anti-inversi bulanan, likuiditas bulanan & harian.
        # ==========================================
        st.subheader("🛡️ Tabel 1: Shock Dip Detection")
        st.write(
            "Item yang mengalami shock dip beneran — bukan cuma turun harga biasa. Mengikuti metodologi "
            "lengkap [Virtual Markets Part Four](https://poignanttech.com/2024/03/18/virtual-markets-part-four-shocks-and-dip-detection/) "
            "dari poignanttech.com: kesegaran dip 1 jam, verifikasi rekor terendah 14 & 30 hari, "
            "anti-inversi, dan cek likuiditas — supaya tidak salah tangkap 'bekas spike' sebagai dip beneran."
        )

        # --- Stage 1: Filter cepat pakai data borongan (tanpa API tambahan) ---
        df_kandidat = master_data[
            (master_data['Live_Low'] > 0) &
            (master_data['Daily_Low'] > 0) &
            (master_data['Hourly_Low'] > (master_data['Live_Low'] * 1.02))
        ].copy()

        if not df_kandidat.empty:
            df_kandidat['Tax'] = df_kandidat['Daily_Low'].apply(calc_ge_tax)
            df_kandidat['ProfitPerUnit'] = df_kandidat['Daily_Low'] - df_kandidat['Live_Low'] - df_kandidat['Tax']
            df_kandidat['pctROI'] = (df_kandidat['ProfitPerUnit'] / df_kandidat['Live_Low']) * 100

            # Cek real-time (/latest) juga masih menunjukkan profit positif SEKARANG
            df_kandidat['Tax_Live'] = df_kandidat['Live_High'].apply(calc_ge_tax)
            df_kandidat = df_kandidat[(df_kandidat['Live_High'] - df_kandidat['Live_Low'] - df_kandidat['Tax_Live']) > 0]

            df_kandidat['NoBuyLimitProfit'] = df_kandidat['ProfitPerUnit'] * 24 * df_kandidat[['H_VolLow', 'H_VolHigh']].min(axis=1)
            df_kandidat['WithBuyLimitProfit'] = df_kandidat.apply(
                lambda r: r['ProfitPerUnit'] * r['mappinglimit'] if r['mappinglimit'] > 0 else np.inf, axis=1
            )
            df_kandidat['AdjustedPotentialDailyProfit'] = df_kandidat[['NoBuyLimitProfit', 'WithBuyLimitProfit']].min(axis=1)

            df_kandidat = df_kandidat[
                (df_kandidat['pctROI'] > 0) &
                (df_kandidat['AdjustedPotentialDailyProfit'] > min_profit_total)
            ].sort_values(by='AdjustedPotentialDailyProfit', ascending=False)

        if df_kandidat.empty:
            st.info("💡 Tidak ada kandidat yang lolos filter awal (kesegaran/ROI/profit) di sidebar saat ini.")
        else:
            # --- Stage 2: Verifikasi floor 14/30 hari & likuiditas (API paralel) ---
            kandidat_dip = df_kandidat.head(int(max_kandidat_dip))
            hasil_final_dip = []
            log_diagnostik_dip = []
            total_kandidat_dip = len(kandidat_dip)
            progress_dip = st.progress(0, text="Memverifikasi floor 14/30 hari Tabel 1...")

            selesai_dip = 0
            with ThreadPoolExecutor(max_workers=12) as executor:
                future_ke_row = {executor.submit(fetch_full_verification_stats, int(row['id'])): row for _, row in kandidat_dip.iterrows()}
                for future in as_completed(future_ke_row):
                    row = future_ke_row[future]
                    v = future.result()
                    selesai_dip += 1
                    progress_dip.progress(
                        selesai_dip / total_kandidat_dip,
                        text=f"Memverifikasi {row['mappingname']} ({selesai_dip}/{total_kandidat_dip})..."
                    )

                    lolos_14hari = (v['biweekly_floor'] is not None) and (row['Live_Low'] < v['biweekly_floor'])
                    lolos_30hari = (v['monthly_floor'] is not None) and (row['Live_Low'] < v['monthly_floor'])
                    lolos_anti_inversi = (
                        v['monthly_max_high'] is not None and v['monthly_max_low'] is not None and
                        v['monthly_max_high'] > v['monthly_max_low']
                    )
                    lolos_likuiditas = (
                        v['monthly_median_vol_low'] > 0 and v['monthly_median_vol_high'] > 0 and
                        v['granular_daily_median_vol_low'] > 0 and v['granular_daily_median_vol_high'] > 0
                    )
                    lolos_semua = lolos_14hari and lolos_30hari and lolos_anti_inversi and lolos_likuiditas

                    log_diagnostik_dip.append({
                        'Nama Barang': row['mappingname'],
                        'Harga Skrg': row['Live_Low'],
                        'Floor 14 Hari': round(v['biweekly_floor']) if v['biweekly_floor'] is not None else None,
                        'Floor 30 Hari': round(v['monthly_floor']) if v['monthly_floor'] is not None else None,
                        '14 Hari?': '✅' if lolos_14hari else '❌',
                        '30 Hari?': '✅' if lolos_30hari else '❌',
                        'Anti-Inversi?': '✅' if lolos_anti_inversi else '❌',
                        'Likuid?': '✅' if lolos_likuiditas else '❌',
                        'Status': '🟢 LOLOS' if lolos_semua else '⛔ Gagal',
                        'Error API': v['error'] if v['error'] else '-'
                    })

                    if lolos_semua:
                        hasil_final_dip.append(row)

            progress_dip.empty()

            if hasil_final_dip:
                df_verified = pd.DataFrame(hasil_final_dip).sort_values(by='AdjustedPotentialDailyProfit', ascending=False)
                df_verified['Vol per Jam'] = df_verified['H_VolLow'] + df_verified['H_VolHigh']
                df_verified['Vol Harian'] = df_verified['D_VolLow'] + df_verified['D_VolHigh']

                # --- Tandai item BARU (belum ada di scan sebelumnya) ---
                # Disimpan di session_state supaya "ingat" antar refresh manual.
                # Scan pertama kali di sesi ini sengaja TIDAK menandai apa pun sebagai
                # baru (belum ada pembanding), baru mulai menandai dari refresh ke-2.
                if 'tabel1_item_sebelumnya' not in st.session_state:
                    st.session_state['tabel1_item_sebelumnya'] = set()
                id_sebelumnya = st.session_state['tabel1_item_sebelumnya']
                df_verified['Baru?'] = df_verified['id'].apply(
                    lambda x: '🆕 Baru' if (id_sebelumnya and x not in id_sebelumnya) else ''
                )
                st.session_state['tabel1_item_sebelumnya'] = set(df_verified['id'].tolist())

                df_verified_display = df_verified.rename(columns={
                    'mappingname': 'Nama Barang', 'Live_Low': 'Harga Beli', 'mappinglimit': 'Limit Beli',
                    'ProfitPerUnit': 'Untung/Biji', 'pctROI': 'ROI (%)',
                    'AdjustedPotentialDailyProfit': 'Profit Harian Disesuaikan'
                })
                jumlah_baru = (df_verified_display['Baru?'] == '🆕 Baru').sum()
                pesan_baru = f" ({jumlah_baru} item baru muncul sejak scan sebelumnya!)" if jumlah_baru > 0 else ""
                st.success(f"✅ {len(df_verified_display)} item lolos verifikasi shock dip 14 & 30 hari!{pesan_baru}")
                st.dataframe(
                    df_verified_display[['Baru?', 'Nama Barang', 'Tipe', 'Harga Beli', 'Vol per Jam', 'Vol Harian', 'Limit Beli', 'Untung/Biji', 'ROI (%)', 'Profit Harian Disesuaikan']],
                    use_container_width=True
                )
            else:
                st.info("💡 Tidak ada kandidat yang lolos verifikasi 14/30 hari & likuiditas saat ini. Coba turunkan ambang profit di sidebar, atau naikkan jumlah kandidat diverifikasi.")

            with st.expander(f"🔍 Detail Diagnostik Tabel 1 ({total_kandidat_dip} kandidat diperiksa)"):
                st.caption(
                    "Kalau 'Error API' terisi, tabel kosong karena masalah koneksi — coba lagi nanti. Kalau "
                    "kosong tapi tetap ❌, item itu memang gagal salah satu syarat floor historis/likuiditas "
                    "dari metodologi artikel — bukan bug."
                )
                st.dataframe(pd.DataFrame(log_diagnostik_dip), use_container_width=True)

        st.divider()

        # ==========================================
        # TABEL 2: HIGH-LOW SPREAD (Metodologi Lengkap)
        # Metodologi: poignanttech.com "Virtual Markets, Part Two: Market
        # Fundamentals and the High-Low Spread". Beda dari Tabel 1 (berbasis
        # dip vs rata-rata 24 jam), tabel ini fokus ke celah Low-High yang
        # SELALU ada di item itu (bukan cuma pas lagi anjlok), disaring lewat
        # 8 langkah: spread, volume, pajak, buy limit, ROI, anti-manipulasi
        # RWT (real-world trading), likuiditas bulanan, & filter preferensi.
        # ==========================================
        st.subheader("↔️ Tabel 2: High-Low Spread")
        st.write(
            "Item dengan celah Low-High yang konsisten menguntungkan — mengikuti metodologi lengkap "
            "[Virtual Markets Part Two](https://poignanttech.com/2024/03/01/virtual-markets-part-two-market-fundamentals-and-the-high-low-spread/) "
            "dari poignanttech.com, termasuk filter anti barang 'zombie' (dipakai buat real-world trading) "
            "dan cek likuiditas bulanan — bukan cuma spread mentah yang gampang menipu."
        )

        # --- Stage 1: Filter cepat pakai data borongan (tanpa API tambahan) ---
        df_spread = master_data[
            (master_data['Hourly_Low'] > 0) &
            (master_data['Hourly_High'] > 0) &
            (master_data['H_VolLow'] > min_vol_spread) &
            (master_data['H_VolHigh'] > min_vol_spread)
        ].copy()

        if not df_spread.empty:
            df_spread['Tax_Spread'] = df_spread['Hourly_High'].apply(calc_ge_tax)
            df_spread['Untung_Per_Biji'] = df_spread['Hourly_High'] - df_spread['Hourly_Low'] - df_spread['Tax_Spread']
            df_spread = df_spread[df_spread['Untung_Per_Biji'] > 0]

            # Cek real-time (/latest) juga masih menunjukkan profit positif SEKARANG,
            # bukan cuma berdasarkan rata-rata 1 jam yang mungkin sudah basi
            df_spread['Tax_Live'] = df_spread['Live_High'].apply(calc_ge_tax)
            df_spread = df_spread[(df_spread['Live_High'] - df_spread['Live_Low'] - df_spread['Tax_Live']) > 0]

            df_spread['ROI_Persen'] = (df_spread['Untung_Per_Biji'] / df_spread['Hourly_Low']) * 100

            # AdjustedPotentialDailyProfit = MIN(profit tanpa batas limit, profit dengan batas limit)
            df_spread['NoBuyLimitProfit'] = df_spread['Untung_Per_Biji'] * 24 * df_spread[['H_VolLow', 'H_VolHigh']].min(axis=1)
            df_spread['WithBuyLimitProfit'] = df_spread.apply(
                lambda r: r['Untung_Per_Biji'] * r['mappinglimit'] if r['mappinglimit'] > 0 else np.inf, axis=1
            )
            df_spread['AdjustedPotentialDailyProfit'] = df_spread[['NoBuyLimitProfit', 'WithBuyLimitProfit']].min(axis=1)

            df_spread = df_spread[
                (df_spread['ROI_Persen'] > min_roi_spread) &
                (df_spread['AdjustedPotentialDailyProfit'] > min_profit_spread)
            ].sort_values(by='AdjustedPotentialDailyProfit', ascending=False)
        
        if df_spread.empty:
            st.info("💡 Tidak ada item yang lolos filter awal spread/ROI/profit di sidebar saat ini.")
        else:
            # --- Stage 2: Verifikasi bulanan & harian (API per item, PARALEL) ---
            kandidat_spread = df_spread.head(int(max_kandidat_spread))
            hasil_final = []
            log_diagnostik_spread = []
            total_kandidat_spread = len(kandidat_spread)
            progress_spread = st.progress(0, text="Memverifikasi likuiditas bulanan Tabel 2...")

            selesai_spread = 0
            with ThreadPoolExecutor(max_workers=12) as executor:
                future_ke_row = {executor.submit(fetch_full_verification_stats, int(row['id'])): row for _, row in kandidat_spread.iterrows()}
                for future in as_completed(future_ke_row):
                    row = future_ke_row[future]
                    m = future.result()
                    selesai_spread += 1
                    progress_spread.progress(
                        selesai_spread / total_kandidat_spread,
                        text=f"Memverifikasi {row['mappingname']} ({selesai_spread}/{total_kandidat_spread})..."
                    )

                    # Anti-manipulasi RWT: High-Low gak boleh pernah kebalik parah selama 30 hari
                    lolos_anti_inversi = (
                        m['monthly_max_high'] is not None and m['monthly_max_low'] is not None and
                        m['monthly_max_high'] > m['monthly_max_low']
                    )
                    # Likuiditas bulanan & harian harus konsisten ada, bukan cuma sesekali
                    lolos_likuiditas_bulanan = (
                        m['monthly_median_vol_low'] > 0 and m['monthly_median_vol_high'] > 0 and
                        m['granular_daily_median_vol_low'] > 0 and m['granular_daily_median_vol_high'] > 0
                    )
                    # Anti-shock: volume 1 jam sekarang gak boleh lebih dari 2x rata-rata bulanan
                    # (menyaring item yang tiba-tiba viral/dimanipulasi, bukan yang likuid wajar)
                    total_bulanan = m['monthly_mean_vol_low'] + m['monthly_mean_vol_high']
                    total_granular = row['H_VolLow'] + row['H_VolHigh']
                    lolos_anti_shock = total_bulanan > (12 * total_granular)

                    lolos_semua = lolos_anti_inversi and lolos_likuiditas_bulanan and lolos_anti_shock

                    log_diagnostik_spread.append({
                        'Nama Barang': row['mappingname'],
                        'Max High Bulanan': round(m['monthly_max_high']) if m['monthly_max_high'] is not None else None,
                        'Max Low Bulanan': round(m['monthly_max_low']) if m['monthly_max_low'] is not None else None,
                        'Anti-Inversi?': '✅' if lolos_anti_inversi else '❌',
                        'Likuid Bulanan?': '✅' if lolos_likuiditas_bulanan else '❌',
                        'Anti-Shock?': '✅' if lolos_anti_shock else '❌',
                        'Status': '🟢 LOLOS' if lolos_semua else '⛔ Gagal',
                        'Error API': m['error'] if m['error'] else '-'
                    })

                    if lolos_semua:
                        hasil_final.append(row)

            progress_spread.empty()

            if hasil_final:
                df_final_spread = pd.DataFrame(hasil_final).sort_values(by='AdjustedPotentialDailyProfit', ascending=False)
                df_final_spread['Modal Dibutuhkan (Full Limit)'] = df_final_spread['Live_Low'] * df_final_spread['mappinglimit']
                df_final_spread_display = df_final_spread.rename(columns={
                    'mappingname': 'Nama Barang', 'Hourly_Low': 'Harga Beli', 'Hourly_High': 'Harga Jual',
                    'mappinglimit': 'Limit Beli', 'ROI_Persen': 'ROI (%)',
                    'AdjustedPotentialDailyProfit': 'Profit Harian Disesuaikan'
                })
                st.success(f"✅ {len(df_final_spread_display)} item lolos verifikasi High-Low Spread lengkap!")
                st.dataframe(
                    df_final_spread_display[['Nama Barang', 'Tipe', 'Harga Beli', 'Harga Jual', 'Limit Beli',
                                              'Modal Dibutuhkan (Full Limit)', 'Profit Harian Disesuaikan', 'ROI (%)']],
                    use_container_width=True
                )
            else:
                st.info("💡 Tidak ada kandidat yang lolos verifikasi bulanan/harian saat ini. Coba turunkan ambang di sidebar, atau naikkan 'Maks. Kandidat Verifikasi Bulanan'.")

            with st.expander(f"🔍 Detail Diagnostik Tabel 2 ({total_kandidat_spread} kandidat diperiksa)"):
                st.caption(
                    "Kalau 'Error API' terisi, tabel kosong karena masalah koneksi — coba lagi. Kalau kosong "
                    "tapi tetap ❌, item itu memang gagal salah satu syarat likuiditas/anti-manipulasi bulanan "
                    "dari metodologi artikel — bukan bug."
                )
                st.dataframe(pd.DataFrame(log_diagnostik_spread), use_container_width=True)

        st.divider()

        # ==========================================
        # TABEL 3: LONJAKAN VOLUME
        # Beda fokus dari Tabel 1 (harga anjlok) & Tabel 2 (spread konsisten):
        # ini murni nyari item yang AKTIVITAS TRANSAKSINYA tiba-tiba ramai
        # dibanding biasanya -- mau harganya lagi naik, turun, atau belum
        # bergerak sama sekali. Lonjakan volume sering jadi "radar awal"
        # sebelum harga ikutan bergerak, jadi berguna buat investigasi lanjut.
        # Dihitung dari data borongan saja (H_Vol vs D_Vol/24 sebagai
        # baseline) -- TIDAK ada panggilan API tambahan, jadi instan.
        # ==========================================
        st.subheader("📊 Tabel 3: Lonjakan Volume")
        st.write(
            "Item yang volume transaksi 1 jam terakhirnya jauh di atas kebiasaan hariannya — "
            "sinyal ada sesuatu yang sedang terjadi (borongan beli, dump jual, atau cuma rame biasa). "
            "Cek kolom **Arah Harga** buat tau itu lagi dibeli borongan (naik) atau dijual borongan (turun)."
        )

        df_lonjakan = master_data[
            (master_data['D_VolLow'] + master_data['D_VolHigh'] > 0) &
            (master_data['Live_Low'] > 0)
        ].copy()

        if not df_lonjakan.empty:
            df_lonjakan['Vol_Perjam_Sekarang'] = df_lonjakan['H_VolLow'] + df_lonjakan['H_VolHigh']
            df_lonjakan['Vol_Baseline_Perjam'] = (df_lonjakan['D_VolLow'] + df_lonjakan['D_VolHigh']) / 24
            df_lonjakan = df_lonjakan[df_lonjakan['Vol_Perjam_Sekarang'] >= min_vol_absolut]
            df_lonjakan['Rasio_Lonjakan'] = df_lonjakan.apply(
                lambda r: (r['Vol_Perjam_Sekarang'] / r['Vol_Baseline_Perjam']) if r['Vol_Baseline_Perjam'] > 0 else None,
                axis=1
            )
            df_lonjakan = df_lonjakan[
                df_lonjakan['Rasio_Lonjakan'].notna() & (df_lonjakan['Rasio_Lonjakan'] >= min_rasio_lonjakan)
            ].sort_values(by='Rasio_Lonjakan', ascending=False)

            def arah_harga(row):
                if row['Hourly_Low'] <= 0:
                    return '❓ N/A'
                selisih_persen = ((row['Live_Low'] - row['Hourly_Low']) / row['Hourly_Low']) * 100
                if selisih_persen >= 1:
                    return '📈 Naik'
                elif selisih_persen <= -1:
                    return '📉 Turun'
                else:
                    return '➖ Stabil'
            df_lonjakan['Arah Harga'] = df_lonjakan.apply(arah_harga, axis=1)
            df_lonjakan['Rasio_Lonjakan'] = df_lonjakan['Rasio_Lonjakan'].round(1)
            df_lonjakan['Vol_Perjam_Sekarang'] = df_lonjakan['Vol_Perjam_Sekarang'].round().astype(int)

        if df_lonjakan.empty:
            st.info("💡 Tidak ada item dengan lonjakan volume signifikan saat ini (coba turunkan ambang di sidebar).")
        else:
            df_lonjakan_display = df_lonjakan.rename(columns={
                'mappingname': 'Nama Barang', 'Live_Low': 'Harga Beli', 'Live_High': 'Harga Jual',
                'Vol_Perjam_Sekarang': 'Vol/Jam Sekarang', 'Rasio_Lonjakan': 'Rasio Lonjakan'
            })
            st.dataframe(
                df_lonjakan_display[['Nama Barang', 'Tipe', 'Harga Beli', 'Harga Jual', 'Vol/Jam Sekarang', 'Rasio Lonjakan', 'Arah Harga']],
                use_container_width=True
            )

        st.divider()


        # ==========================================
        # DUAL CHART (SEMUA ITEM)
        # ==========================================
        st.header("📈 Dual Chart Analisis (Semua Item)")
        st.write("Pilih barang apa saja dari seluruh item OSRS (F2P & Member) untuk melihat grafik 5m & 1h secara bersamaan.")

        daftar_item = master_data.sort_values(by='mappingname')[['id', 'mappingname']].drop_duplicates()
        pilihan_nama = st.selectbox("Pilih Barang:", daftar_item['mappingname'].tolist(), index=0)
        id_terpilih = daftar_item[daftar_item['mappingname'] == pilihan_nama]['id'].values[0]

        @st.cache_data(ttl=180)
        def fetch_chart_data(item_id, timestep):
            headers = {'User-Agent': 'Belajar_Data_Analisis_Bot_Lokal'}
            url = f"https://prices.runescape.wiki/api/v1/osrs/timeseries?timestep={timestep}&id={item_id}"
            try:
                res = requests.get(url, headers=headers).json()
                if 'data' in res and len(res['data']) > 0:
                    df_chart = pd.DataFrame(res['data'])
                    df_chart['Waktu'] = pd.to_datetime(df_chart['timestamp'], unit='s', utc=True).dt.tz_convert('Asia/Jakarta').dt.tz_localize(None)
                    df_chart['avgLowPrice'] = df_chart['avgLowPrice'].ffill().bfill()
                    df_chart['avgHighPrice'] = df_chart['avgHighPrice'].ffill().bfill()
                    for vcol in ['lowPriceVolume', 'highPriceVolume']:
                        if vcol in df_chart.columns:
                            df_chart[vcol] = pd.to_numeric(df_chart[vcol], errors='coerce').fillna(0)
                        else:
                            df_chart[vcol] = 0
                    return df_chart
            except Exception:
                pass
            return pd.DataFrame()

        def render_chart(timestep_label, timestep_code):
            st.subheader(f"⏱️ Interval: {timestep_label}")
            df_c = fetch_chart_data(id_terpilih, timestep_code)
            if not df_c.empty and len(df_c) > 10:
                df_c = df_c.sort_values('Waktu').reset_index(drop=True)
                df_c['MA_Low'] = df_c['avgLowPrice'].rolling(window=6, min_periods=1).mean()
                df_c['MA_High'] = df_c['avgHighPrice'].rolling(window=6, min_periods=1).mean()
                df_c['Saran_Beli'] = df_c.apply(lambda r: r['avgLowPrice'] if r['avgLowPrice'] < (r['MA_Low'] / 1.02) else None, axis=1)
                df_c['Saran_Jual'] = df_c.apply(lambda r: r['avgHighPrice'] if r['avgHighPrice'] > (r['MA_High'] * 1.015) else None, axis=1)

                # --- Deteksi lonjakan volume (konfirmasi shock, bukan cuma noise) ---
                # Total_Vol = gabungan volume transaksi Low + High per periode.
                # Vol_MA = rata-rata volume 6 periode SEBELUMNYA (di-shift, supaya
                # periode saat ini tidak ikut mempengaruhi baseline-nya sendiri).
                df_c['Total_Vol'] = df_c['lowPriceVolume'] + df_c['highPriceVolume']
                df_c['Vol_MA'] = df_c['Total_Vol'].rolling(window=6, min_periods=1).mean().shift(1)
                vol_now = df_c['Total_Vol'].iloc[-1]
                vol_baseline = df_c['Vol_MA'].iloc[-1]
                if pd.notna(vol_baseline) and vol_baseline > 0:
                    rasio_vol = vol_now / vol_baseline
                else:
                    rasio_vol = None

                test_steps = min(6, int(len(df_c) * 0.2))
                train_end = len(df_c) - test_steps
                train_d = df_c.iloc[max(0, train_end-15):train_end].copy()
                test_d = df_c.iloc[train_end:].copy()
            
                df_eval = pd.DataFrame(columns=['Waktu', 'Proyeksi_Beli', 'Proyeksi_Jual'])
                acc_l, acc_h = 0.0, 0.0
                ada_forecast = len(train_d) > 2
                if ada_forecast:
                    x_tr = np.arange(len(train_d))
                    p_l = np.polyfit(x_tr, train_d['avgLowPrice'], 1)
                    p_h = np.polyfit(x_tr, train_d['avgHighPrice'], 1)
                    x_te = np.arange(len(train_d) - 1, len(train_d) + test_steps)
                    dates_c = [train_d['Waktu'].iloc[-1]] + test_d['Waktu'].tolist()
                    pr_l = np.polyval(p_l, x_te)
                    pr_h = np.polyval(p_h, x_te)
                    df_eval = pd.DataFrame({'Waktu': dates_c, 'Proyeksi_Beli': pr_l, 'Proyeksi_Jual': pr_h})
                
                    err_l = np.mean(np.abs((test_d['avgLowPrice'].values - pr_l[1:]) / test_d['avgLowPrice'].values)) * 100
                    err_h = np.mean(np.abs((test_d['avgHighPrice'].values - pr_h[1:]) / test_d['avgHighPrice'].values)) * 100
                    acc_l = max(0.0, 100.0 - err_l)
                    acc_h = max(0.0, 100.0 - err_h)

                if ada_forecast:
                    c1, c2, c3 = st.columns(3)
                    c1.metric(f"🎯 Akurasi Beli ({timestep_label})", f"{acc_l:.1f}%")
                    c2.metric(f"🎯 Akurasi Jual ({timestep_label})", f"{acc_h:.1f}%")
                else:
                    c3 = st.columns(1)[0]

                if rasio_vol is not None:
                    label_vol = "🚀 Lonjakan Volume!" if rasio_vol >= 2 else ("📈 Sedikit Naik" if rasio_vol >= 1.2 else "➖ Normal/Sepi")
                    c3.metric("📊 Volume vs Rata-rata", f"{rasio_vol:.1f}x", label_vol)
                else:
                    c3.metric("📊 Volume vs Rata-rata", "N/A")

                # --- Deteksi apakah dip SUDAH MULAI PULIH (supaya tidak kejebak beli kemahalan) ---
                # Ambil titik harga TERENDAH dalam beberapa periode terakhir (window sama seperti
                # MA), lalu cek seberapa jauh harga SEKARANG sudah naik dari titik itu. Ini pakai
                # data yang sudah ke-fetch, tidak ada panggilan API tambahan.
                window_recent = df_c.tail(6).reset_index(drop=True)
                idx_min = window_recent['avgLowPrice'].idxmin()
                titik_terendah = window_recent['avgLowPrice'].iloc[idx_min]
                waktu_terendah = window_recent['Waktu'].iloc[idx_min]
                waktu_sekarang = df_c['Waktu'].iloc[-1]
                harga_sekarang = df_c['avgLowPrice'].iloc[-1]

                if titik_terendah > 0:
                    recovery_pct = (harga_sekarang - titik_terendah) / titik_terendah * 100
                    menit_sejak_terendah = (waktu_sekarang - waktu_terendah).total_seconds() / 60
                    waktu_label = f"{menit_sejak_terendah:.0f} menit lalu" if timestep_code == '5m' else f"{menit_sejak_terendah/60:.1f} jam lalu"

                    if recovery_pct <= 0.3:
                        st.success(f"🟢 **Masih di titik terendah** (tercatat {waktu_label}) — belum terlambat, harga belum naik berarti dari dasarnya.")
                    elif recovery_pct <= 1.5:
                        st.warning(f"🟡 **Sudah mulai pulih** — harga naik {recovery_pct:.1f}% dari titik terendah ({waktu_label}). Masih ada peluang, tapi jangan ditunda lagi.")
                    else:
                        st.error(f"🔴 **Kemungkinan sudah terlambat** — harga sudah naik {recovery_pct:.1f}% dari titik terendah ({waktu_label}). Dip ini kemungkinan sudah banyak diambil orang lain.")

                l_low = alt.Chart(df_c).mark_line(color='#00a8ff', strokeWidth=2).encode(x=alt.X('Waktu:T', title='Waktu (WIB)'), y=alt.Y('avgLowPrice:Q', title='Harga (GP)', scale=alt.Scale(zero=False)))
                l_high = alt.Chart(df_c).mark_line(color='#e84118', strokeWidth=2).encode(x='Waktu:T', y='avgHighPrice:Q')
                l_f_low = alt.Chart(df_eval).mark_line(color='#00d2d3', strokeDash=[4, 4], strokeWidth=3).encode(x='Waktu:T', y='Proyeksi_Beli:Q')
                l_f_high = alt.Chart(df_eval).mark_line(color='#ff9f43', strokeDash=[4, 4], strokeWidth=3).encode(x='Waktu:T', y='Proyeksi_Jual:Q')
                pt_buy = alt.Chart(df_c.dropna(subset=['Saran_Beli'])).mark_point(shape='triangle-up', size=160, color='#00e676', filled=True).encode(x='Waktu:T', y='Saran_Beli:Q')
                pt_sell = alt.Chart(df_c.dropna(subset=['Saran_Jual'])).mark_point(shape='triangle-down', size=160, color='#ff1744', filled=True).encode(x='Waktu:T', y='Saran_Jual:Q')

                final_chart = alt.layer(l_low, l_high, l_f_low, l_f_high, pt_buy, pt_sell).interactive()
                st.altair_chart(final_chart, use_container_width=True)

                # --- Bar chart volume (konfirmasi visual shock vs noise) ---
                st.caption("📊 Volume transaksi per periode — cari **batang yang mendadak jauh lebih tinggi** dari batang-batang di sekitarnya, itu tanda shock beneran (bandingkan posisinya dengan titik jatuhnya harga di grafik atas).")
                bar_vol = alt.Chart(df_c).mark_bar(color='#a4b0be').encode(
                    x=alt.X('Waktu:T', title='Waktu (WIB)'),
                    y=alt.Y('Total_Vol:Q', title='Volume (Low+High)')
                )
                line_vol_ma = alt.Chart(df_c).mark_line(color='#2f3542', strokeDash=[3, 3], strokeWidth=1.5).encode(
                    x='Waktu:T', y='Vol_MA:Q'
                )
                st.altair_chart(alt.layer(bar_vol, line_vol_ma).interactive(), use_container_width=True)
            else:
                st.warning(f"Data historis tidak cukup untuk interval {timestep_label}.")

        # Tampilkan Dual Chart
        render_chart("5 Menit (Scalping / Jangka Pendek)", "5m")
        st.divider()
        render_chart("1 Jam (Macro / Tren Utama)", "1h")

        st.divider()

    else:
        st.error("Gagal memuat data master pasar. Silakan klik tombol perbarui.")

elif halaman == "🛡️ Barrows Repair":
    st.title("🛡️ Barrows Repair: Harga 0 vs Full")
    st.write(
        "Bandingkan harga Barrows **rusak total (0)** dengan versi **full repair**, lengkap dengan "
        "biaya repair di armour stand POH (tergantung level Smithing-mu) dan pajak GE."
    )

    # (set, slot, nama versi full, id full, id versi 0, biaya dasar NPC)
    BARROWS_PIECES = [
        ("Karil", "Body", "Karil's leathertop", 4736, 4944, 90000),
        ("Ahrim", "Body", "Ahrim's robetop", 4712, 4872, 90000),
        ("Torag", "Body", "Torag's platebody", 4749, 4968, 90000),
        ("Dharok", "Body", "Dharok's platebody", 4720, 4896, 90000),
        ("Guthan", "Body", "Guthan's platebody", 4728, 4920, 90000),
        ("Verac", "Body", "Verac's brassard", 4757, 4992, 90000),
        ("Karil", "Helm", "Karil's coif", 4732, 4932, 60000),
        ("Ahrim", "Helm", "Ahrim's hood", 4708, 4860, 60000),
        ("Torag", "Helm", "Torag's helm", 4745, 4956, 60000),
        ("Dharok", "Helm", "Dharok's helm", 4716, 4884, 60000),
        ("Guthan", "Helm", "Guthan's helm", 4724, 4908, 60000),
        ("Verac", "Helm", "Verac's helm", 4753, 4980, 60000),
        ("Karil", "Legs", "Karil's leatherskirt", 4738, 4950, 80000),
        ("Ahrim", "Legs", "Ahrim's robeskirt", 4714, 4878, 80000),
        ("Torag", "Legs", "Torag's platelegs", 4751, 4974, 80000),
        ("Dharok", "Legs", "Dharok's platelegs", 4722, 4902, 80000),
        ("Guthan", "Legs", "Guthan's chainskirt", 4730, 4926, 80000),
        ("Verac", "Legs", "Verac's plateskirt", 4759, 4998, 80000),
        ("Karil", "Weapon", "Karil's crossbow", 4734, 4938, 100000),
        ("Ahrim", "Weapon", "Ahrim's staff", 4710, 4866, 100000),
        ("Torag", "Weapon", "Torag's hammers", 4747, 4962, 100000),
        ("Dharok", "Weapon", "Dharok's greataxe", 4718, 4890, 100000),
        ("Guthan", "Weapon", "Guthan's warspear", 4726, 4914, 100000),
        ("Verac", "Weapon", "Verac's flail", 4755, 4986, 100000),
    ]
    SET_BARROWS = ["Ahrim", "Dharok", "Guthan", "Karil", "Torag", "Verac"]

    st.sidebar.header("🛡️ Pengaturan Barrows Repair")
    level_smithing = st.sidebar.number_input(
        "Level Smithing (termasuk boost)", min_value=1, max_value=120, value=83, step=1,
        help="Biaya repair di armour stand = biaya NPC × (1 − level Smithing ÷ 200). Boost sementara (misal stew) ikut dihitung.",
        key="level_smithing_barrows"
    )
    set_pilihan = st.sidebar.multiselect(
        "Filter Set", options=SET_BARROWS, default=SET_BARROWS, key="set_pilihan_barrows"
    )
    sembunyikan_rugi = st.sidebar.checkbox(
        "Sembunyikan yang rugi (skenario cepat)", value=False, key="sembunyikan_rugi_barrows"
    )
    if st.sidebar.button("🔄 Refresh Harga Barrows", key="refresh_barrows"):
        fetch_latest.clear()
        fetch_1h.clear()
        st.rerun()

    faktor_repair = max(0.0, 1 - level_smithing / 200)
    st.info(
        f"Level Smithing **{level_smithing}** → biaya repair **{faktor_repair * 100:.1f}%** dari biaya NPC "
        f"(Helm {round(60000 * faktor_repair):,} · Body {round(90000 * faktor_repair):,} · "
        f"Legs {round(80000 * faktor_repair):,} · Weapon {round(100000 * faktor_repair):,} GP)."
    )

    with st.spinner("Memuat harga Barrows..."):
        df_map_b = fetch_mapping()
        df_lat_b = fetch_latest()
        df_1h_b = fetch_1h()
    ref_b = df_map_b.merge(df_lat_b, on='id', how='left').merge(df_1h_b, on='id', how='left').set_index('id')

    def ambil_b(item_id):
        if item_id not in ref_b.index:
            return None
        r = ref_b.loc[item_id]
        return r.iloc[0] if isinstance(r, pd.DataFrame) else r

    def angka_b(x):
        return float(x) if pd.notna(x) else 0.0

    baris_b = []
    lewat_b = []
    for set_b, slot_b, nama_b, id_full, id_nol, base_b in BARROWS_PIECES:
        r_full, r_nol = ambil_b(id_full), ambil_b(id_nol)
        if r_full is None or r_nol is None:
            lewat_b.append({'Piece': nama_b, 'Masalah': 'ID barang tidak ditemukan di /mapping'})
            continue
        low0, high0 = angka_b(r_nol.get('Live_Low')), angka_b(r_nol.get('Live_High'))
        lowF, highF = angka_b(r_full.get('Live_Low')), angka_b(r_full.get('Live_High'))
        if min(low0, high0, lowF, highF) <= 0:
            lewat_b.append({'Piece': nama_b, 'Masalah': 'Data harga belum lengkap (salah satu versi jarang diperdagangkan)'})
            continue

        biaya = round(base_b * faktor_repair)
        tax_cepat = calc_ge_tax(lowF)     # jual cepat di harga Low
        tax_sabar = calc_ge_tax(highF)    # jual sabar di harga High
        modal_cepat = high0 + biaya       # beli versi 0 langsung (insta-buy di harga High)
        modal_sabar = low0 + biaya        # beli versi 0 pasang bid di harga Low
        untung_cepat = lowF - tax_cepat - modal_cepat
        untung_sabar = highF - tax_sabar - modal_sabar

        baris_b.append({
            'Set': set_b, 'Slot': slot_b, 'Piece': nama_b,
            'Harga 0 (Low)': round(low0), 'Harga 0 (High)': round(high0),
            'Harga Full (Low)': round(lowF), 'Harga Full (High)': round(highF),
            'Selisih Full-0': round(lowF - low0),
            'Biaya Repair': biaya,
            'Untung Cepat': round(untung_cepat),
            'Untung Sabar': round(untung_sabar),
            'ROI Cepat (%)': round(untung_cepat / modal_cepat * 100, 1),
            'ROI Sabar (%)': round(untung_sabar / modal_sabar * 100, 1),
            'Maks Beli 0 (BEP)': round(lowF - tax_cepat - biaya),
            'Vol 0/Jam': round(angka_b(r_nol.get('H_VolLow')) + angka_b(r_nol.get('H_VolHigh'))),
            'Vol Full/Jam': round(angka_b(r_full.get('H_VolLow')) + angka_b(r_full.get('H_VolHigh'))),
            'Limit Beli 0': int(angka_b(r_nol.get('mappinglimit'))),
        })

    df_b = pd.DataFrame(baris_b)
    if df_b.empty:
        st.warning("Belum ada data harga Barrows yang lengkap. Coba klik Refresh Harga Barrows.")
    else:
        df_b_tampil = df_b[df_b['Set'].isin(set_pilihan)].copy()
        if sembunyikan_rugi:
            df_b_tampil = df_b_tampil[df_b_tampil['Untung Cepat'] > 0]
        df_b_tampil = df_b_tampil.sort_values(by='Untung Cepat', ascending=False)

        jumlah_untung = int((df_b['Untung Cepat'] > 0).sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("Piece menguntungkan (cepat)", f"{jumlah_untung} dari {len(df_b)}")
        terbaik = df_b.sort_values(by='Untung Cepat', ascending=False).iloc[0]
        c2.metric("Terbaik (skenario cepat)", terbaik['Piece'], f"{terbaik['Untung Cepat']:,.0f} GP")
        c3.metric("Biaya repair rata-rata", f"{df_b['Biaya Repair'].mean():,.0f} GP")

        st.subheader("📋 Perbandingan Harga 0 vs Full per Piece")
        st.caption(
            "**Cepat** = beli versi 0 langsung (harga High), jual Full langsung (harga Low) — paling pasti tapi untung terkecil. "
            "**Sabar** = pasang bid beli versi 0 di harga Low, jual Full di harga High — untung lebih besar tapi butuh menunggu. "
            "**Maks Beli 0 (BEP)** = harga tertinggi yang boleh kamu bayar untuk versi 0 supaya skenario jual cepat tidak rugi. "
            "Cek **Vol 0/Jam** dan **Vol Full/Jam**: Barrows jarang diperdagangkan, jadi untung besar dengan volume tipis berarti bisa lama laku."
        )
        st.dataframe(
            df_b_tampil[['Set', 'Slot', 'Piece', 'Harga 0 (Low)', 'Harga 0 (High)', 'Harga Full (Low)', 'Harga Full (High)',
                         'Selisih Full-0', 'Biaya Repair', 'Untung Cepat', 'Untung Sabar', 'ROI Cepat (%)', 'ROI Sabar (%)',
                         'Maks Beli 0 (BEP)', 'Vol 0/Jam', 'Vol Full/Jam', 'Limit Beli 0']],
            use_container_width=True
        )

        # --- Ringkasan per set (hanya set yang keempat piece-nya lengkap) ---
        st.subheader("🧩 Ringkasan Per Set (Helm + Body + Legs + Weapon)")
        ringkasan = []
        for s in SET_BARROWS:
            d = df_b[df_b['Set'] == s]
            if len(d) == 4:
                ringkasan.append({
                    'Set': s,
                    'Total Harga 0 (Low)': int(d['Harga 0 (Low)'].sum()),
                    'Total Biaya Repair': int(d['Biaya Repair'].sum()),
                    'Total Harga Full (Low)': int(d['Harga Full (Low)'].sum()),
                    'Total Harga Full (High)': int(d['Harga Full (High)'].sum()),
                    'Untung Cepat': int(d['Untung Cepat'].sum()),
                    'Untung Sabar': int(d['Untung Sabar'].sum()),
                })
        if ringkasan:
            st.dataframe(pd.DataFrame(ringkasan).sort_values(by='Untung Cepat', ascending=False), use_container_width=True)
        else:
            st.caption("Belum ada set dengan data harga lengkap untuk keempat piece-nya.")

    with st.expander("📐 Biaya repair per level Smithing"):
        level_contoh = sorted(set([60, 70, 75, 80, 83, 85, 90, 99, int(level_smithing)]))
        tabel_level = []
        for lv in level_contoh:
            f_lv = max(0.0, 1 - lv / 200)
            tabel_level.append({
                'Level Smithing': lv, 'Faktor': f"{f_lv * 100:.1f}%",
                'Helm': round(60000 * f_lv), 'Body': round(90000 * f_lv),
                'Legs': round(80000 * f_lv), 'Weapon': round(100000 * f_lv),
            })
        st.dataframe(pd.DataFrame(tabel_level), use_container_width=True)
        st.caption("Rumus dari OSRS Wiki: biaya = biaya NPC × (1 − level Smithing ÷ 200). Pastikan juga armour stand sudah ada di POH-mu.")

    if lewat_b:
        with st.expander(f"🔍 Piece yang dilewati ({len(lewat_b)})"):
            st.dataframe(pd.DataFrame(lewat_b), use_container_width=True)

else:
    st.title("🏭 Low-Effort Processing")
    st.write(
        "Margin dari mengubah **bahan setengah jadi** (intermediate goods) menjadi **barang jadi** "
        "(final goods) lewat proses NPC yang cepat & minim usaha — decanting, crushing, repair "
        "Barrows, rakit Voidwaker/Godsword/Torva, dan lain-lain."
    )
    st.caption(
        "Metodologi mengikuti poignanttech.com — *Virtual Markets Part Five: Low-Effort Processing*. "
        "⚠️ Beda dari radar shock-dip di Home: strategi ini butuh **modal jauh lebih besar per eksekusi** "
        "(beberapa resep butuh ratusan juta GP sekali jalan), ROI per transaksi cenderung kecil, dan "
        "beberapa resep butuh syarat skill/quest tertentu — selalu cek kolom **Syarat** sebelum eksekusi."
    )

    # ==========================================
    # SYARAT PER METODE (skill/quest/area requirement)
    # ==========================================
    RECIPE_REQUIREMENTS = {
        'Decant 3 to 4 (Bob Barter)': 'Tidak ada syarat skill — NPC Bob Barter di GE, harus Member',
        'Decant 4 to 1 (Bob Barter)': 'Tidak ada syarat skill — NPC Bob Barter di GE, harus Member',
        'Create Unfinished Potions (Zahur)': 'Desert Diary (Hard) ATAU Herblore cape — NPC Zahur di gurun',
        'Create Unfinished Blood Potions (Zahur)': 'Desert Diary (Hard) ATAU Herblore cape — NPC Zahur di gurun',
        'Crushing Nihil Shards (Wesley)': 'Tidak ada syarat skill — NPC Wesley di gurun',
        'Crushing Bird Nests (Wesley)': 'Tidak ada syarat skill — NPC Wesley di gurun',
        'Crushing Kebbit Teeth (Wesley)': 'Tidak ada syarat skill — NPC Wesley di gurun',
        'Crushing Dragon Scales (Wesley)': 'Tidak ada syarat skill — NPC Wesley di gurun',
        'Crushing Unicorn Horns (Wesley)': 'Tidak ada syarat skill — NPC Wesley di gurun',
        'Crushing Goat Horns (Wesley)': 'Tidak ada syarat skill — NPC Wesley di gurun',
        'Repair Broken Armour (POH - 80 smithing)': 'Smithing 80+, armour stand di POH (rumah sendiri)',
        'Repair Broken Weapon (POH - 80 smithing)': 'Smithing 80+, armour stand di POH (rumah sendiri)',
        'Bawa Hilt+Blade+Gem & 500K GP ke Madam Sikaro': 'Tidak ada syarat skill — + biaya tetap 500.000 GP, ke Ferox Enclave',
        'Gabungkan hilt + godsword blade': 'Tidak ada syarat',
        'Anvil + Broken Armour + 1 Bandosian Component (90 smithing)': 'Smithing 90+, The Frozen Door (akses Ancient Forge)',
        'Anvil + Broken Armour + 2 Bandosian Components (90 smithing)': 'Smithing 90+, The Frozen Door (akses Ancient Forge)',
        'Gabungkan Hydra Claw + Zamorakian Hasta': 'Tidak ada syarat',
        'Gabungkan Bandos Boots + Black tourmaline core': 'Tidak ada syarat',
        'Anvil + Anti-dragon shield + Draconic Visage (90 smithing)': 'Smithing 90+',
        'Gabungkan Master Wand + Kodai insignia': 'Tidak ada syarat',
        'Uncharge Black mask (10)': 'Tidak ada syarat',
        'Gabungkan 5 Venator shards': 'Tidak ada syarat',
    }


    @st.cache_data(ttl=3600)
    def load_recipes():
        path = Path(__file__).resolve().parent / "low_effort_recipes.csv"
        return pd.read_csv(path, na_values=["null", ""])


    with st.spinner("Memuat data resep & harga pasar terkini..."):
        recipes = load_recipes()
        df_map = fetch_mapping()
        df_latest = fetch_latest()
        df_1h = fetch_1h()
        df_24h = fetch_24h()

    price_ref = df_map.merge(df_latest, on='id', how='left').merge(df_1h, on='id', how='left').merge(df_24h, on='id', how='left').set_index('id')


    def get_ref(item_id):
        """Ambil baris referensi harga/limit/volume untuk 1 ID barang, atau None kalau tidak ada."""
        if pd.isna(item_id):
            return None
        try:
            item_id = int(item_id)
        except (ValueError, TypeError):
            return None
        if item_id not in price_ref.index:
            return None
        row = price_ref.loc[item_id]
        if isinstance(row, pd.DataFrame):  # jaga-jaga kalau ada id duplikat
            row = row.iloc[0]
        return row


    # ==========================================
    # HITUNG EKONOMI TIAP RESEP
    # ==========================================
    hasil_rows = []
    log_diagnostik = []

    for _, r in recipes.iterrows():
        nama_produk = r['ProductName']
        tipe_resep = r['RecipeType']
        product_ref = get_ref(r['id'])

        if product_ref is None:
            log_diagnostik.append({
                'Produk': nama_produk,
                'Masalah': f"ID produk {int(r['id'])} tidak ditemukan di /mapping — kemungkinan barang sudah berubah/dihapus sejak tabel resep ini dibuat (2024)."
            })
            continue

        total_low_cost = 0.0
        limit_kandidat = []
        ingredient_detail = []
        ingredient_bermasalah = False

        for n in [1, 2, 3]:
            ing_id = r.get(f'ingredient{n}id')
            ing_qty = r.get(f'ingredient{n}Qty')
            if pd.isna(ing_id) or pd.isna(ing_qty) or ing_qty == 0:
                continue

            ing_ref = get_ref(ing_id)
            if ing_ref is None:
                log_diagnostik.append({'Produk': nama_produk, 'Masalah': f"ID bahan {int(ing_id)} tidak ditemukan di /mapping — resep dilewati."})
                ingredient_bermasalah = True
                break

            harga_bahan = ing_ref['Live_Low']
            if not harga_bahan or harga_bahan <= 0:
                log_diagnostik.append({'Produk': nama_produk, 'Masalah': f"Bahan '{ing_ref['mappingname']}' tidak ada data harga saat ini — resep dilewati."})
                ingredient_bermasalah = True
                break

            total_low_cost += harga_bahan * ing_qty

            # Batas eksekusi per 4 jam: dari buy limit (sudah per 4 jam) & volume 1 jam x 4
            buy_limit = ing_ref['mappinglimit']
            vol_1h = ing_ref['H_VolLow']
            if buy_limit and buy_limit > 0:
                limit_kandidat.append(buy_limit / ing_qty)
            if vol_1h and vol_1h > 0:
                limit_kandidat.append((vol_1h * 4) / ing_qty)

            ingredient_detail.append({
                'Bahan': ing_ref['mappingname'], 'Qty Dibutuhkan': ing_qty,
                'Harga Satuan': round(harga_bahan), 'Subtotal': round(harga_bahan * ing_qty)
            })

        if ingredient_bermasalah:
            continue

        qty_produced = r['QtyProduced'] if pd.notna(r['QtyProduced']) and r['QtyProduced'] > 0 else 1
        processing_cost = r['ProcessingCost'] if pd.notna(r['ProcessingCost']) else 0

        live_low = product_ref['Live_Low']
        live_high = product_ref['Live_High']
        if not live_low or not live_high or live_low <= 0 or live_high <= 0:
            log_diagnostik.append({'Produk': nama_produk, 'Masalah': "Produk tidak ada data harga terkini — resep dilewati."})
            continue

        # --- Volume JUAL produk (beda dari volume BAHAN yang dipakai buat batas beli) ---
        # Ini pakai data 1 jam & 24 jam yang sudah ke-fetch (tidak ada API tambahan). Resep bisa
        # untung di atas kertas tapi produknya jarang ada pembeli -- ini buat deteksi itu, ditampilkan
        # sebagai ANGKA asli (bukan cuma label kategori) biar lebih presisi buat kamu nilai sendiri.
        vol_low_p = product_ref['H_VolLow'] if pd.notna(product_ref.get('H_VolLow')) else 0
        vol_high_p = product_ref['H_VolHigh'] if pd.notna(product_ref.get('H_VolHigh')) else 0
        vol_produk_1h = vol_low_p + vol_high_p

        vol_low_p_24h = product_ref['D_VolLow'] if pd.notna(product_ref.get('D_VolLow')) else 0
        vol_high_p_24h = product_ref['D_VolHigh'] if pd.notna(product_ref.get('D_VolHigh')) else 0
        vol_produk_24h = vol_low_p_24h + vol_high_p_24h

        if vol_produk_1h >= 100:
            status_vol_produk = '🟢 Tinggi'
        elif vol_produk_1h >= 10:
            status_vol_produk = '🟡 Sedang'
        elif vol_produk_1h >= 1:
            status_vol_produk = '🟠 Rendah'
        else:
            status_vol_produk = '🔴 Sangat Rendah/Tidak Ada'

        # Pajak dihitung terpisah untuk skenario jual di Low vs High (lebih akurat
        # daripada memakai satu nilai pajak untuk keduanya)
        tax_low = calc_ge_tax(live_low)
        tax_high = calc_ge_tax(live_high)

        modal_per_eksekusi = total_low_cost + processing_cost
        untung_low = (qty_produced * live_low) - modal_per_eksekusi - (qty_produced * tax_low)
        untung_high = (qty_produced * live_high) - modal_per_eksekusi - (qty_produced * tax_high)

        if (untung_low + untung_high) <= 0:
            continue  # kriteria artikel: buang resep yang totalnya negatif

        maks_eksekusi_likuiditas = min(limit_kandidat) if limit_kandidat else None

        roi_persen = (untung_low / modal_per_eksekusi * 100) if modal_per_eksekusi > 0 else 0

        # --- Rasio Volume/Untung: seberapa besar volume pasar per 1000 GP untung ---
        # Makin TINGGI rasio ini, makin banyak volume transaksi yang mendukung tiap
        # 1000 GP potensi untung -- artinya lebih aman/gampang dijual. Makin RENDAH
        # (mendekati 0), berarti untungnya besar tapi volumenya tipis -- untungnya
        # kelihatan bagus di atas kertas, tapi bisa susah/lama buat benar-benar dijual.
        if untung_high > 0:
            rasio_vol_profit = round((vol_produk_1h / untung_high) * 1000, 3)
        else:
            rasio_vol_profit = None

        hasil_rows.append({
            'Produk': nama_produk,
            'Metode': tipe_resep,
            'Syarat': RECIPE_REQUIREMENTS.get(tipe_resep, 'Cek OSRS Wiki'),
            'Modal/Eksekusi': round(modal_per_eksekusi),
            'Untung/Eksekusi (Low)': round(untung_low),
            'Untung/Eksekusi (High)': round(untung_high),
            'Maks Eksekusi (Likuiditas, 4 Jam)': int(maks_eksekusi_likuiditas) if maks_eksekusi_likuiditas is not None else None,
            'ROI (%)': round(roi_persen, 1),
            'Volume Jual Produk (1 Jam)': round(vol_produk_1h),
            'Volume Jual Produk (24 Jam)': round(vol_produk_24h),
            'Status Volume Jual': status_vol_produk,
            'Rasio Volume/Untung (per 1000 GP)': rasio_vol_profit,
            '_ingredients': ingredient_detail,
            '_qty_produced': qty_produced,
        })

    df_hasil = pd.DataFrame(hasil_rows)

    # ==========================================
    # MODAL & FILTER
    # ==========================================
    st.sidebar.header("⚙️ Pengaturan Low-Effort Processing")
    modal_tersedia = st.sidebar.number_input(
        "Modal Tersedia untuk Strategi Ini (GP):", min_value=0, value=5_000_000, step=500_000, format="%d",
        help="Terpisah dari modal radar shock-dip di Home. Dipakai untuk menghitung berapa kali kamu REALISTIS bisa eksekusi resep dengan modal ini."
    )

    if not df_hasil.empty:
        df_hasil['Maks Eksekusi (Modal)'] = df_hasil['Modal/Eksekusi'].apply(
            lambda m: int(modal_tersedia // m) if m > 0 else None
        )
        df_hasil['Maks Eksekusi Realistis'] = df_hasil.apply(
            lambda row: min(x for x in [row['Maks Eksekusi (Likuiditas, 4 Jam)'], row['Maks Eksekusi (Modal)']] if x is not None)
            if (row['Maks Eksekusi (Likuiditas, 4 Jam)'] is not None or row['Maks Eksekusi (Modal)'] is not None) else 0,
            axis=1
        )
        df_hasil['Profit Realistis (Low)'] = df_hasil['Untung/Eksekusi (Low)'] * df_hasil['Maks Eksekusi Realistis']
        df_hasil['Profit Realistis (High)'] = df_hasil['Untung/Eksekusi (High)'] * df_hasil['Maks Eksekusi Realistis']
        df_hasil['Bisa Dijalankan?'] = df_hasil['Modal/Eksekusi'].apply(lambda m: '✅' if m <= modal_tersedia else '🔴 Modal Kurang')

    metode_tersedia = sorted(df_hasil['Metode'].unique().tolist()) if not df_hasil.empty else []
    metode_pilihan = st.sidebar.multiselect("Filter Kategori Resep", options=metode_tersedia, default=metode_tersedia)
    sembunyikan_modal_kurang = st.sidebar.checkbox("Sembunyikan resep yang modalnya kurang", value=False)
    sembunyikan_vol_rendah = st.sidebar.checkbox(
        "Sembunyikan produk dengan volume jual rendah/sangat rendah", value=False,
        help="Buang resep yang produk jadinya (🟠 Rendah / 🔴 Sangat Rendah) jarang ada pembeli, meski marginnya kelihatan bagus."
    )

    st.divider()

    if df_hasil.empty:
        st.warning("Tidak ada resep yang menghasilkan margin positif saat ini.")
    else:
        df_tampil = df_hasil[df_hasil['Metode'].isin(metode_pilihan)].copy()
        if sembunyikan_modal_kurang:
            df_tampil = df_tampil[df_tampil['Bisa Dijalankan?'] == '✅']
        if sembunyikan_vol_rendah:
            df_tampil = df_tampil[~df_tampil['Status Volume Jual'].isin(['🟠 Rendah', '🔴 Sangat Rendah/Tidak Ada'])]
        df_tampil = df_tampil.sort_values(by='Profit Realistis (High)', ascending=False)

        st.subheader(f"📋 {len(df_tampil)} Resep Menguntungkan Ditemukan")
        st.caption(
            "Diurutkan dari **Profit Realistis (High)** tertinggi — sudah memperhitungkan batas modal & "
            "likuiditas bahan, bukan cuma margin per unit. 'Untung/Eksekusi (Low/High)' = profit SEKALI proses "
            "kalau produk terjual di harga Low (cepat) atau High (lebih untung, lebih lama). Kolom "
            "**Volume Jual Produk (1 Jam)** & **(24 Jam)** = angka asli transaksi produk JADINYA (bukan bahan) "
            "dalam 1 jam & 24 jam terakhir. Kolom **Rasio Volume/Untung** = volume per 1000 GP untung — "
            "makin TINGGI makin aman (banyak pembeli mendukung untungnya), makin RENDAH (dekat 0) berarti "
            "untungnya besar tapi pasarnya tipis, bisa numpuk lama sebelum laku meski kelihatan bagus di atas kertas."
        )
        st.dataframe(
            df_tampil[['Produk', 'Metode', 'Syarat', 'Bisa Dijalankan?', 'Volume Jual Produk (1 Jam)', 'Volume Jual Produk (24 Jam)',
                       'Rasio Volume/Untung (per 1000 GP)', 'Modal/Eksekusi',
                       'Untung/Eksekusi (Low)', 'Untung/Eksekusi (High)', 'Maks Eksekusi Realistis',
                       'Profit Realistis (Low)', 'Profit Realistis (High)', 'ROI (%)']],
            use_container_width=True
        )

        st.divider()

        # ==========================================
        # DETAIL RESEP TERPILIH (rincian bahan)
        # ==========================================
        st.subheader("🔍 Rincian Bahan per Resep")
        if not df_tampil.empty:
            produk_pilihan = st.selectbox("Pilih produk untuk lihat rincian bahan:", df_tampil['Produk'].tolist())
            baris = df_hasil[df_hasil['Produk'] == produk_pilihan].iloc[0]
            st.write(f"**Metode:** {baris['Metode']} · **Syarat:** {baris['Syarat']}")
            st.write(f"1 kali eksekusi menghasilkan **{baris['_qty_produced']:g}x {produk_pilihan}**, butuh bahan:")
            st.dataframe(pd.DataFrame(baris['_ingredients']), use_container_width=True)
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Modal per Eksekusi", f"{baris['Modal/Eksekusi']:,.0f} GP")
            c2.metric("Maks Eksekusi Realistis", f"{baris['Maks Eksekusi Realistis']:,.0f}x")
            c3.metric("Profit Realistis (High)", f"{baris['Profit Realistis (High)']:,.0f} GP")
            c4.metric("Vol Jual/Jam", f"{baris['Volume Jual Produk (1 Jam)']:,.0f}")
            c5.metric("Vol Jual/Hari", f"{baris['Volume Jual Produk (24 Jam)']:,.0f}")
        else:
            st.info("Tidak ada resep yang cocok dengan filter saat ini.")

    with st.expander(f"🔍 Detail Diagnostik ({len(log_diagnostik)} resep dilewati) — cek di sini kalau ada resep yang hilang"):
        st.caption(
            "Tabel resep berasal dari data yang dipublikasikan April 2024 dan tidak lagi di-update oleh penulis "
            "aslinya, jadi beberapa ID barang bisa jadi sudah berubah. Baris di sini menunjukkan resep mana yang "
            "dilewati beserta alasannya."
        )
        if log_diagnostik:
            st.dataframe(pd.DataFrame(log_diagnostik), use_container_width=True)
        else:
            st.write("Tidak ada masalah ID — semua 79 resep berhasil diproses.")
