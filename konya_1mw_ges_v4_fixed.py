"""
Konya Karapınar 1 MWp GES - V4 DDM Fixed
Düzeltmeler:
  - STC Nominal POA tabanlı hesaplama
  - Bifacial POA NaN/clip koruması
  - Loss diagram oranları düzeltildi (bir önceki bara göre %)
  - Enerji doğrulama prints eklendi
"""

import sys
import json
import pvlib
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
from scipy.optimize import least_squares, brentq, minimize
from scipy.interpolate import RegularGridInterpolator

# Windows terminallerinde (cp1254) → ² ≈ gibi karakterler için UTF-8 zorla
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# ==========================================
# 1. KONUM & KURULUM PARAMETRELERİ
# ==========================================
latitude, longitude, tz = 38.15066, 33.71687, 'Etc/GMT-3'
site = pvlib.location.Location(latitude, longitude, tz=tz, name='Konya_Karapinar_GES')

surface_tilt    = 30    # 45 → 30: yıllık ortalama için daha iyi
surface_azimuth = 180
# Dizi yerleşimi — 2-up portre (kullanıcı kararı 2026-06-24). GCR VARSAYILMAZ,
# modül boyutundan TÜRETİLİR (profesyonel gölge modeli için tutarlılık şart).
module_length   = 1.981                      # m (modül uzun kenar — CEC 'Length')
n_up            = 2                           # sıra başına dikey modül (2-up portre)
collector_width = module_length * n_up       # 3.962 m (kolektör eğik genişliği)
pitch           = 10.0                        # m (sıra aralığı)
gcr             = collector_width / pitch     # 0.396 (türetildi)
albedo          = 0.25
clearance_height = 1.2                        # m (panel alt kenarı - zemin)
axis_azimuth    = surface_azimuth - 90.0      # 90° — sıra ekseni D-B (gölge geom.)
# Saha sıra sayısı (finite-array / kenar-sıra düzeltmesi). Kareye yakın saha
# varsayımı: ~117×117 m / pitch 10 → ~12 sıra, ~178 modül/sıra. Ayarlanabilir.
n_rows          = 12
# Gölge elektriksel mismatch modeli (Martinez 2010): bypass blokları
bypass_per_module = 3                         # 96 hücreli modül → 3 bypass diyot (tipik)
total_blocks    = bypass_per_module * n_up    # 6 (gölge yönünde dikey blok sayısı)

# ==========================================
# 2. KAYIP FAKTÖRLERİ
# ==========================================
# Aylık soiling (Ocak-Aralık)
soiling_losses = np.array([0.02, 0.02, 0.02, 0.03, 0.04, 0.05,
                            0.06, 0.06, 0.05, 0.03, 0.02, 0.02])
loss_mismatch    = 0.020
loss_lid         = 0.015
loss_dc_wiring   = 0.015
loss_ac_wiring   = 0.010
loss_availability = 0.010

# ==========================================
# 3. MODÜL & İNVERTER SEÇİMİ
# ==========================================
print("Donanım veritabanları yükleniyor...")
cec_modules      = pvlib.pvsystem.retrieve_sam('cecmod')
sandia_inverters = pvlib.pvsystem.retrieve_sam('sandiainverter')

# ≥500 W'lık ilk bifacial uyumlu modülü seç
modern      = cec_modules.columns[(cec_modules.loc['I_mp_ref'] * cec_modules.loc['V_mp_ref']) >= 500]
module_bifi = cec_modules[modern[0]]
p_nom_panel = float(module_bifi['I_mp_ref'] * module_bifi['V_mp_ref'])
print(f"Seçilen modül : {modern[0]}  |  P_nom = {p_nom_panel:.1f} W")

# ≥1 MW'lık inverter
high_power = sandia_inverters.columns[sandia_inverters.loc['Paco'] >= 1_000_000]
inverter   = sandia_inverters[high_power[0]] if len(high_power) > 0 else sandia_inverters.iloc[:, -1]
print(f"Seçilen inverter: {high_power[0] if len(high_power) > 0 else 'son inverter'}")

modules_per_string  = 26
strings_per_inverter = 80
n_panels    = modules_per_string * strings_per_inverter
dc_capacity = n_panels * p_nom_panel          # W (DC peak)
print(f"Toplam panel : {n_panels}  |  DC kapasite: {dc_capacity/1e6:.3f} MWp")

# ==========================================
# 4. SDM → DDM OPTİMİZASYONU (Bootstrap L-BFGS-B, Tez Bölüm 3.2 / Ek A.1)
# ==========================================
print("\nSDM → DDM geçişi (Bootstrap L-BFGS-B, Tifidat 2024 metodolojisi)...")

Iph_sdm = float(module_bifi['I_L_ref'])
Io_sdm  = float(module_bifi['I_o_ref'])
Rs_sdm  = float(module_bifi['R_s'])
Rsh_sdm = float(module_bifi['R_sh_ref'])

k_B   = 1.380649e-23
q_e   = 1.60217663e-19
T_stc = 298.15
N_s   = float(module_bifi['N_s'])
V_t   = N_s * k_B * T_stc / q_e   # termal voltaj (seri bağlı hücreler)

# Adım 3 (Tez 3.2): SDM'den 5 ışınım × 10 I-V noktası = 50 referans gözlem
G_levels = [200, 400, 600, 800, 1000]
N_PTS    = 10   # voltaj noktası / ışınım seviyesi

def _sdm_current(V_arr, Iph_G, Io_s, Rs_s, Rsh_s, nVt):
    """SDM Newton-Raphson I çözücüsü — DDM bootstrap referansı için."""
    I = np.ones_like(V_arr, dtype=float) * Iph_G * 0.8
    for _ in range(60):
        Vd = V_arr + I * Rs_s
        e1 = np.exp(np.clip(Vd / nVt, -50, 50))
        f  = Iph_G - Io_s * (e1 - 1.0) - Vd / Rsh_s - I
        df = -Io_s * e1 * Rs_s / nVt - Rs_s / Rsh_s - 1.0
        I -= f / df
        if np.max(np.abs(f / df)) < 1e-9:
            break
    return np.clip(I, 0.0, None)

# Tez Step 3: "Iph scaled proportionally: Iph(G) = Iph_SDM · (G/1000)"
# Yalnızca Iph ölçeklenir; Io, Rs, Rsh, nNsVth STC değerlerinde sabit kalır.
# Bu, DDM loss fonksiyonuyla öz-tutarlıdır (ikisi de aynı ölçeklemeyi kullanır).
nNsVth_stc = float(module_bifi['a_ref'])  # n_sdm × N_s × Vt(25°C) — CEC veri tabanından

v_all, i_all, g_all = [], [], []

for G in G_levels:
    Iph_G   = Iph_sdm * (G / 1000.0)       # yalnızca Iph ölçeklenir
    dc_pts  = pvlib.pvsystem.singlediode(Iph_G, Io_sdm, Rs_sdm, Rsh_sdm, nNsVth_stc)
    Voc_G   = float(dc_pts['v_oc'])
    V_grid  = np.linspace(0.0, Voc_G * 0.95, N_PTS)
    I_sdm_G = _sdm_current(V_grid, Iph_G, Io_sdm, Rs_sdm, Rsh_sdm, nNsVth_stc)
    v_all.extend(V_grid.tolist())
    i_all.extend(I_sdm_G.tolist())
    g_all.extend([G] * N_PTS)

v_all = np.array(v_all)
i_all = np.array(i_all)
g_all = np.array(g_all)

# Adım 4 (Tez Bölüm 2.3.3 + Ek A.1): 7-parametreli L-BFGS-B, Io1/Io2 LOG UZAYINDA
# Io1,Io2 ~ 1e-13 civarında → sayısal Jacobian için adım boyutu 1e-8*1e-13=1e-21 olur
# (double precision sınırının altı). Çözüm: log10(Io) optimize et, O(10) ölçeğe getirir.
def ddm_loss_log(params):
    """Çift-diyot artık kareler toplamı — Io1,Io2 log10 uzayında."""
    Iph, lIo1, lIo2, n1, n2, Rs, Rsh = params
    Io1 = 10.0 ** lIo1
    Io2 = 10.0 ** lIo2
    Iph_dyn = Iph * (g_all / 1000.0)
    Vd   = v_all + i_all * Rs
    exp1 = np.expm1(np.clip(Vd / (n1 * V_t), -50, 50))
    exp2 = np.expm1(np.clip(Vd / (n2 * V_t), -50, 50))
    res  = Iph_dyn - Io1 * exp1 - Io2 * exp2 - Vd / Rsh - i_all
    return float(np.sum(res ** 2))

# Bootstrap (Tez Ek A.1): Io2_init = 10 × Io_SDM → log10 uzayında
p0_ddm = [Iph_sdm,
          np.log10(Io_sdm),       # lIo1 ≈ -12.5
          np.log10(Io_sdm * 10),  # lIo2 ≈ -11.5
          1.0, 2.0,               # n1, n2
          Rs_sdm, Rsh_sdm]        # Rs, Rsh
bounds_ddm = [
    (Iph_sdm * 0.95, Iph_sdm * 1.05),  # Iph
    (-15.0, -6.0),                       # log10(Io1)  difüzyon
    (-15.0, -4.0),                       # log10(Io2)  rekombinasyon
    (0.8,   1.5),                        # n1
    (1.5,   2.5),                        # n2
    (0.01,  2.0),                        # Rs (Ohm)
    (10.0,  5000.0),                     # Rsh (Ohm)
]

result_ddm = minimize(ddm_loss_log, p0_ddm, method='L-BFGS-B', bounds=bounds_ddm,
                      options={'maxiter': 20000, 'ftol': 1e-20, 'gtol': 1e-12})
Iph_ddm, lIo1_opt, lIo2_opt, n1_ddm, n2_ddm, Rs_ddm, Rsh_ddm = result_ddm.x
Io1_ddm = 10.0 ** lIo1_opt
Io2_ddm = 10.0 ** lIo2_opt

# RMSE ve sınır analizi
Vd_fit  = v_all + i_all * Rs_ddm
res_fit = (Iph_ddm * (g_all / 1000.0)
           - Io1_ddm * np.expm1(np.clip(Vd_fit / (n1_ddm * V_t), -50, 50))
           - Io2_ddm * np.expm1(np.clip(Vd_fit / (n2_ddm * V_t), -50, 50))
           - Vd_fit / Rsh_ddm - i_all)
fit_rmse = np.sqrt(np.mean(res_fit ** 2))
n_at_bounds = sum(1 for v, (lo, hi) in zip(result_ddm.x, bounds_ddm)
                  if abs(v - lo) / (hi - lo + 1e-30) < 0.002
                  or abs(v - hi) / (hi - lo + 1e-30) < 0.002)

print(f"DDM Io1: {Io1_ddm:.3e} A  |  Io2: {Io2_ddm:.3e} A  (Io2/Io1 = {Io2_ddm/Io1_ddm:.2e})")
print(f"DDM n1 : {n1_ddm:.4f}       |  n2 : {n2_ddm:.4f}")
print(f"DDM Rs : {Rs_ddm:.4f} Ohm  |  Rsh: {Rsh_ddm:.1f} Ohm")
print(f"Fit RMSE: {fit_rmse:.3e} A  ({result_ddm.nit} iter)  |  Sınırda: {n_at_bounds}/7  |  OK: {result_ddm.success}")
print(f"  Optimizer: {result_ddm.message}")
# Per-irradiance RMSE (Tez Tablo 4.2 karşılaştırması)
for G in G_levels:
    mask = g_all == G
    print(f"  G={G:4d} W/m2 RMSE: {np.sqrt(np.mean(res_fit[mask]**2)):.4f} A")

# ==========================================
# 4b. GERÇEK DDM I-V ÇÖZÜCÜ + MPP (Newton) + LUT
# ==========================================
print("\nGerçek DDM I-V motoru kuruluyor (çift-diyot, sıcaklık fizikli)...")

alpha_sc = float(module_bifi['alpha_sc'])      # Isc sıcaklık katsayısı (A/°C)
Voc_ref  = float(module_bifi.get('V_oc_ref', 1.3 * module_bifi['V_mp_ref']))

def ddm_solve_current(V, Iph_T, Io1_T, Io2_T, Vt1, Vt2, Rs, Rsh):
    """Verilen V dizisi için DDM denklemini I için Newton-Raphson ile çöz."""
    I = np.zeros_like(V)
    for _ in range(50):
        Vd = V + I * Rs
        e1 = np.exp(np.clip(Vd / Vt1, -50, 50))
        e2 = np.exp(np.clip(Vd / Vt2, -50, 50))
        f  = Iph_T - Io1_T * (e1 - 1) - Io2_T * (e2 - 1) - Vd / Rsh - I
        df = -Io1_T * Rs * e1 / Vt1 - Io2_T * Rs * e2 / Vt2 - Rs / Rsh - 1.0
        step = f / df
        I = I - step
        if np.max(np.abs(step)) < 1e-9:
            break
    return I

def ddm_mpp(G, T_c, Eg_J):
    """Işınım (W/m²) ve hücre sıcaklığında (°C) panel MPP gücü (W) — gerçek DDM.
    Eg_J: doyma akımı sıcaklık modelinde kullanılan etkin bant aralığı (J)."""
    if G < 10:
        return 0.0
    Tk = T_c + 273.15
    # Sıcaklık & ışınım fiziği (De Soto / çift-diyot)
    Iph_T = (G / 1000.0) * (Iph_ddm + alpha_sc * (T_c - 25.0))
    Io1_T = Io1_ddm * (Tk / T_stc) ** 3   * np.exp((Eg_J / k_B)       * (1 / T_stc - 1 / Tk))
    Io2_T = Io2_ddm * (Tk / T_stc) ** 2.5 * np.exp((Eg_J / (2 * k_B)) * (1 / T_stc - 1 / Tk))
    Rsh_T = Rsh_ddm * (1000.0 / max(G, 1.0))    # De Soto: Rsh ∝ 1/G
    Vt1   = n1_ddm * N_s * k_B * Tk / q_e
    Vt2   = n2_ddm * N_s * k_B * Tk / q_e

    V = np.linspace(0, Voc_ref * 1.25, 250)
    I = ddm_solve_current(V, Iph_T, Io1_T, Io2_T, Vt1, Vt2, Rs_ddm, Rsh_T)
    P = V * np.clip(I, 0, None)
    return float(P.max())

# ---- TERMAL KALİBRASYON: DDM gamma_Pmp'yi modülün nameplate gamma_r'ına oturt ----
def ddm_gamma_pmp(Eg_eV_use, G=1000.0):
    """DDM'in Pmp sıcaklık katsayısı (%/°C), 25°C civarı türev."""
    Eg_use = Eg_eV_use * q_e
    p15 = ddm_mpp(G, 15.0, Eg_use)
    p35 = ddm_mpp(G, 35.0, Eg_use)
    p25 = ddm_mpp(G, 25.0, Eg_use)
    return (p35 - p15) / (p25 * 20.0) * 100.0

gamma_r_target = float(module_bifi['gamma_r'])            # modül nameplate Pmp katsayısı (%/°C)
gamma_phys     = ddm_gamma_pmp(1.121)                     # kalibrasyon öncesi (Eg=1.121 eV)
print(f"  Modül nameplate gamma_r : {gamma_r_target:+.3f} %/°C")
print(f"  DDM gamma_Pmp (Eg=1.121): {gamma_phys:+.3f} %/°C  (kalibrasyon öncesi)")

try:
    Eg_eV_cal = brentq(lambda e: ddm_gamma_pmp(e) - gamma_r_target, 0.1, 3.0, xtol=1e-4)
    gamma_cal = ddm_gamma_pmp(Eg_eV_cal)
    print(f"  Kalibre Eg              : {Eg_eV_cal:.3f} eV")
    print(f"  DDM gamma_Pmp (kalibre) : {gamma_cal:+.3f} %/°C  → hedefle eşleşti ✓")
except ValueError:
    Eg_eV_cal = 1.121
    print(f"  ⚠️ Kalibrasyon bracket başarısız; fiziksel Eg=1.121 eV korunuyor")

Eg_J_cal = Eg_eV_cal * q_e

# --- (G, T) ızgarasında MPP Lookup Table (LUT) — KALİBRE Eg ile ---
G_grid = np.concatenate([[10.0], np.arange(50.0, 1251.0, 50.0)])   # W/m²
T_grid = np.arange(-15.0, 76.0, 5.0)                                # °C
P_lut  = np.zeros((len(G_grid), len(T_grid)))
for ig, Gv in enumerate(G_grid):
    for it, Tv in enumerate(T_grid):
        P_lut[ig, it] = ddm_mpp(Gv, Tv, Eg_J_cal)

ddm_interp = RegularGridInterpolator((G_grid, T_grid), P_lut,
                                     bounds_error=False, fill_value=None)

p_stc_ddm = ddm_mpp(1000.0, 25.0, Eg_J_cal)
print(f"  DDM @ STC (1000 W/m², 25°C): {p_stc_ddm:.1f} W  (nameplate {p_nom_panel:.0f} W)")
print(f"  DDM @ 800 W/m², 50°C       : {ddm_mpp(800.0, 50.0, Eg_J_cal):.1f} W")
print(f"  LUT boyutu: {P_lut.shape[0]}×{P_lut.shape[1]} = {P_lut.size} nokta")

# ==========================================
# 5. 5 YILLIK PVGIS VERİSİ (2018-2022)
# ==========================================
print("\n5 Yıllık (2018-2022) PVGIS verisi çekiliyor...")
cache_file = "konya_5yr_weather.csv"

if os.path.exists(cache_file):
    print("  Önbellekten yükleniyor...")
    weather = pd.read_csv(cache_file, index_col=0, parse_dates=True)
    if weather.index.tz is None:
        weather.index = weather.index.tz_localize(tz)
    else:
        weather.index = weather.index.tz_convert(tz)
else:
    print("  PVGIS API'den indiriliyor (birkaç dakika sürebilir)...")
    pvgis_result = pvlib.iotools.get_pvgis_hourly(
        latitude, longitude,
        start=2018, end=2022,
        map_variables=True, components=True,
        surface_tilt=0, surface_azimuth=0
    )
    data = pvgis_result[0]
    # PVGIS zaman damgaları UTC'dir → yerel saate ÇEVİR (kaydır), sadece etiketleme!
    # (Eski hata: tz_localize(None).tz_localize(tz) → ışınım/güneş açısı 3 saat kayıyordu)
    if data.index.tz is None:
        data.index = data.index.tz_localize('UTC')
    data.index = data.index.tz_convert(tz)
    # PVGIS-SARAH zaman damgası saat ortasını (HH:10) gösterir; güneş pozisyonu için
    # damgayı olduğu gibi kullanmak yeterli (kalan ~10 dk ofset ihmal edilebilir).

    print(f"  PVGIS sütunları: {list(data.columns)}")

    def col(df, keys, default=0.0):
        for k in keys:
            if k in df.columns:
                return df[k].fillna(0)
        return pd.Series(default, index=df.index)

    # PVGIS (components=True, surface_tilt=0) YATAY düzlem bileşenlerini döndürür:
    #   poa_direct      -> yatay direkt ışınım (BHI = DNI·cos z)
    #   poa_sky_diffuse -> yatay difüz ışınım (≈ DHI)
    # Doğru dönüşüm:
    #   GHI = BHI + DHI ,  DHI = sky_diffuse ,  DNI = BHI / cos(zenith)
    beam_horiz  = col(data, ['poa_direct', 'Gb(i)', 'Gb(n)'])
    sky_diffuse = col(data, ['poa_sky_diffuse', 'Gd(i)'])

    solar_pos_tmp = site.get_solarposition(times=data.index)
    zenith = solar_pos_tmp['zenith']
    cos_z  = np.cos(np.radians(zenith)).clip(lower=0.035)   # ~88° altı için koruma

    weather = pd.DataFrame(index=data.index)
    weather['ghi'] = (beam_horiz + sky_diffuse).clip(lower=0)
    weather['dhi'] = sky_diffuse.clip(lower=0)
    weather['dni'] = (beam_horiz / cos_z).clip(0, 1200)      # yatay direkt -> normal direkt
    weather.loc[zenith >= 90, 'dni'] = 0.0                   # güneş ufkun altında
    weather['temp_air']   = col(data, ['temp_air', 'T2m'])
    weather['wind_speed'] = col(data, ['wind_speed', 'WS10m'])

    weather = weather.fillna(0)
    weather.to_csv(cache_file)
    print(f"  Kaydedildi → {cache_file}")

# tz çevrimi sonrası taşan kısmi yılları at → sadece tam takvim yılları (2018-2022)
start_yr = pd.Timestamp('2018-01-01', tz=tz)
end_yr   = pd.Timestamp('2023-01-01', tz=tz)
weather  = weather[(weather.index >= start_yr) & (weather.index < end_yr)]

solar_position = site.get_solarposition(times=weather.index)

# Veri kalite özeti
print(f"\n  Veri aralığı   : {weather.index[0]}  →  {weather.index[-1]}")
print(f"  Toplam saat    : {len(weather):,}")
print(f"  Ort. GHI       : {weather['ghi'].mean():.1f} W/m²")
print(f"  Ort. DNI       : {weather['dni'].mean():.1f} W/m²")
print(f"  Yıllık GHI     : {weather['ghi'].sum()/5/1000:.0f} kWh/m²/yıl")

# ==========================================
# 6. BİFACİAL OPTİK SİMÜLASYONU
# ==========================================
print("\nBifacial infinite-sheds ışınım modeli çalışıyor...")

soiling_series = pd.Series(0.0, index=weather.index)
for month in range(1, 13):
    soiling_series[weather.index.month == month] = soiling_losses[month - 1]

try:
    irrad_array = pvlib.bifacial.infinite_sheds.get_irradiance(
        surface_tilt, surface_azimuth,
        solar_position['apparent_zenith'], solar_position['azimuth'],
        gcr, clearance_height, pitch,
        weather['ghi'], weather['dhi'], weather['dni'],
        albedo=albedo, npoints=100
    )
    poa_front = irrad_array['poa_front'].fillna(0).clip(lower=0)
    poa_back  = irrad_array['poa_back'].fillna(0).clip(lower=0)
except Exception as e:
    print(f"  Bifacial infinite_sheds hatası ({e}), isotropic fallback kullanılıyor...")
    # Fallback: tek yüz isotropic transposition
    irrad_simple = pvlib.irradiance.get_total_irradiance(
        surface_tilt, surface_azimuth,
        solar_position['apparent_zenith'], solar_position['azimuth'],
        weather['dni'], weather['ghi'], weather['dhi']
    )
    poa_front = irrad_simple['poa_global'].fillna(0).clip(lower=0)
    poa_back  = poa_front * albedo * 0.15   # arka yüz kaba tahmini

bifacial_factor = 0.70   # arka yüz verimliliği (bifaciality)
poa_clean  = poa_front + poa_back * bifacial_factor
poa_soiled = (poa_clean * (1 - soiling_series)).fillna(0).clip(lower=0)

print(f"  Ort. POA front : {poa_front.mean():.1f} W/m²")
print(f"  Ort. POA back  : {poa_back.mean():.1f} W/m²")
print(f"  Yıllık POA     : {poa_clean.sum()/5/1000:.0f} kWh/m²/yıl")

# ==========================================
# 6b. GÖLGE KAYIPLARI AYRIŞTIRMA (PVsyst-tarzı near shading — profesyonel)
# ==========================================
# infinite_sheds zaten OPTİK gölgeyi (beam + difüz view-factor) poa_front'a gömülü
# hesaplıyor. Burada bunu AÇIK kalemlere ayrıştırıp, EKSİK olan ELEKTRİKSEL mismatch'i
# (Martinez 2010) ekliyoruz. 4 mekanizma: (A) beam, (B) difüz, (C) elektriksel, (D) ufuk.
print("\nGölge kayıpları ayrıştırılıyor (beam + difüz + elektriksel mismatch)...")

zen = solar_position['apparent_zenith']
azi = solar_position['azimuth']

# Gölgesiz referans ön yüz POA (tek sıra, isotropic) — gölge teşhis tabanı
unshaded = pvlib.irradiance.get_total_irradiance(
    surface_tilt, surface_azimuth, zen, azi,
    weather['dni'], weather['ghi'], weather['dhi'],
    albedo=albedo, model='isotropic')
poa_unshaded_front = unshaded['poa_global'].fillna(0).clip(lower=0)
poa_direct_un      = unshaded['poa_direct'].fillna(0).clip(lower=0)   # tilted beam

# (A) Beam (direkt) sıra-arası gölge kesri — geometrik (shaded_fraction1d)
#     axis_azimuth=90 (D-B sıra ekseni), shaded_row_rotation=+tilt (doğrulanmış konv.)
fb = pvlib.shading.shaded_fraction1d(
    zen, azi, axis_azimuth=axis_azimuth, shaded_row_rotation=surface_tilt,
    collector_width=collector_width, pitch=pitch)
fb = pd.Series(np.nan_to_num(np.clip(np.asarray(fb, dtype=float), 0.0, 1.0)),
               index=weather.index)

# (C) Elektriksel mismatch (Martinez 2010, denklem 6): bypass blok step-etkisi
#     F_ES = 1 − (1−F_GS)·(1 − N_SB/(N_TB+1)) ,  N_SB = ceil(F_GS·N_TB)
N_SB = np.ceil(fb * total_blocks)
F_ES = 1.0 - (1.0 - fb) * (1.0 - N_SB / (total_blocks + 1))
beam_frac = (poa_direct_un / poa_unshaded_front.replace(0, np.nan)).fillna(0.0).clip(0, 1)
elec_loss_frac = (beam_frac * (F_ES - fb)).clip(lower=0.0)   # YALNIZCA elektriksel surplus

# (B) Difüz masking açısı (Passias) — raporlama (optik kaybın difüz bileşeni)
psi_mask = float(pvlib.shading.masking_angle_passias(surface_tilt, gcr))

# (D) Ufuk/uzak gölge: Karapınar düz ova → ihmal (parametrik yer tutucu)
horizon_loss_pct = 0.0

# --- Enerji-ağırlıklı yıllık bileşenler (gündüz, Gon>50) ---
day = poa_unshaded_front > 50.0
G_un = poa_unshaded_front[day].sum()
beam_loss_pct    = float((fb[day] * poa_direct_un[day]).sum() / G_un * 100)
optical_loss_pct = float((poa_unshaded_front[day] - poa_front[day]).sum() / G_un * 100)
diffuse_loss_pct = max(optical_loss_pct - beam_loss_pct, 0.0)
elec_loss_pct    = float((elec_loss_frac[day] * poa_unshaded_front[day]).sum() / G_un * 100)
total_shading_pct = optical_loss_pct + elec_loss_pct + horizon_loss_pct

print(f"  Dizi: 2-up portre, collector_W={collector_width:.2f} m, "
      f"pitch={pitch:.0f} m, GCR={gcr:.3f}")
print(f"  (A) Beam (direkt) sıra-arası gölge      : {beam_loss_pct:.2f}%")
print(f"  (B) Difüz + view-factor masking         : {diffuse_loss_pct:.2f}%  "
      f"(infinite_sheds; Passias açısı ψ={psi_mask:.1f}°)")
print(f"  (C) Elektriksel mismatch (Martinez)     : {elec_loss_pct:.3f}%  "
      f"({total_blocks} blok = {bypass_per_module} bypass × {n_up}-up)")
print(f"  (D) Ufuk/uzak gölge (Karapınar düz ova) : {horizon_loss_pct:.2f}%")
print(f"  ── TOPLAM near-shading kaybı            : {total_shading_pct:.2f}%")
print(f"  (beam gölge yalnız gündüzün %{(fb[day]>0.001).mean()*100:.1f}'inde aktif — düşük güneşte;")
print(f"   GCR→0 model tabanı ~0.25% → gerçek sıra-arası net ~{optical_loss_pct-0.25:.2f}%)")

# --- FINITE-ARRAY (kenar-sıra) DÜZELTMESİ ---
# infinite_sheds TÜM sıraları iç-sıra (önünde+arkasında komşu) sayar. Gerçek sahada
# İLK sıranın ön yüzü gölgesizdir (önünde sıra yok). N sıra ortalaması:
#   1 gölgesiz ön sıra + (N−1) iç-sıra (infinite-shed gibi).
print("\nFinite-array (kenar-sıra) düzeltmesi uygulanıyor...")
poa_front_finite = (poa_unshaded_front + (n_rows - 1) * poa_front) / n_rows
finite_gain_pct = float((poa_front_finite[day] - poa_front[day]).sum()
                        / poa_front[day].sum() * 100)
print(f"  Saha sıra sayısı N = {n_rows}  (ilk sıra ön yüzü gölgesiz)")
print(f"  Ön-yüz enerji kazancı (infinite→finite): +{finite_gain_pct:.2f}%")
print("  N-sıra duyarlılığı (kenar etkisi sıra sayısıyla azalır):")
for N in (6, 12, 24, 48):
    g = float(((poa_unshaded_front[day] + (N - 1) * poa_front[day]) / N
               - poa_front[day]).sum() / poa_front[day].sum() * 100)
    print(f"    N={N:>2} sıra → +{g:.2f}%")

# Rear (son sıra) kenar etkisi: SON sıranın arkasında sıra yok → açık zemin/gök,
# arka yüzü daha az engellenir. Açık rear'i infinite_sheds'i GENİŞ pitch'te (komşusuz)
# çağırarak yaklaşıkla; sonra N-sıra ortalaması (1 açık + (N−1) iç-sıra).
ish_open = pvlib.bifacial.infinite_sheds.get_irradiance(
    surface_tilt, surface_azimuth, zen, azi,
    collector_width / 200.0, clearance_height, 200.0,
    weather['ghi'], weather['dhi'], weather['dni'], albedo=albedo, npoints=100)
poa_back_open   = ish_open['poa_back'].fillna(0).clip(lower=0)
poa_back_finite = (poa_back_open + (n_rows - 1) * poa_back) / n_rows
rear_gain_pct = float((poa_back_finite[day] - poa_back[day]).sum()
                      / poa_back[day].sum() * 100)
print(f"  Rear (son sıra) kenar etkisi: açık arka yüz → rear +{rear_gain_pct:.2f}%")

# Enerji yolunu HEM finite ön HEM finite arka yüzle GÜNCELLE
poa_clean  = poa_front_finite + poa_back_finite * bifacial_factor
poa_soiled = (poa_clean * (1 - soiling_series)).fillna(0).clip(lower=0)
print(f"  Güncel yıllık POA (finite-array, ön+arka): {poa_clean.sum()/5/1000:.0f} kWh/m²/yıl")

# ==========================================
# 7. HÜCRE SICAKLIĞI & DDM GÜÇ SİMÜLASYONU
# ==========================================
print("Saatlik DDM güç hesabı (LUT interpolasyonu, 43.800+ saat)...")
u0, u1 = 25.0, 6.84    # Ross modeli katsayıları
temp_cell  = weather['temp_air'] + (poa_soiled / (u0 + u1 * weather['wind_speed'])).fillna(0)

# Gerçek DDM LUT'undan saatlik MPP gücü (W/panel) — ızgara dışına clip
G_pts = np.clip(poa_soiled.values, 0.0, G_grid[-1])
T_pts = np.clip(temp_cell.values, T_grid[0], T_grid[-1])
p_dc_panel = ddm_interp(np.column_stack([G_pts, T_pts]))
p_dc_panel = np.clip(p_dc_panel, 0.0, None)   # W/panel

# Gölge ELEKTRİKSEL mismatch derate (Martinez) — optik gölge zaten POA'da gömülü,
# bu yalnızca bypass-blok kaynaklı EK elektriksel kaybı uygular (çifte sayım yok).
p_dc_panel = p_dc_panel * (1.0 - elec_loss_frac.values)

# Fiziksel doğrulama
p_dc_peak = p_dc_panel.max()
print(f"  Maks. panel gücü: {p_dc_peak:.1f} W  (beklenen ~{p_nom_panel:.0f} W)")

# ==========================================
# 7b. PINN VERİ-SETİ EXPORT (V5 için — Tez Bölüm 3.4.1)
# ==========================================
# V5 (PINN-Attention-CNN-LSTM) bu DDM çıktısını ground-truth olarak eğitimde kullanır.
# 8 özellik (Tez 3.4.1): Gon, Grear, Tcell, dinamik albedo + 4 zaman kodlaması.
# Hedef: panel başına bifacial DC güç (W) — gerçek DDM I-V çözümünden.
print("\nPINN veri-seti hazırlanıyor (V5 için, Tez Bölüm 3.4.1)...")

# Dinamik albedo (Tez Bölüm 3.3 / Su et al. 2024): ρ(α) = 0.25·(1 + 0.3·exp(−α/30))
solar_elev = solar_position['apparent_elevation'].clip(lower=0.0)
albedo_dynamic = albedo * (1.0 + 0.3 * np.exp(-solar_elev / 30.0))

pinn_df = pd.DataFrame({
    'Gon':            poa_front.values,             # ön yüz POA (W/m²)
    'Grear':          poa_back.values,              # arka yüz POA (W/m²)
    'Tcell':          temp_cell.values,             # hücre sıcaklığı (°C)
    'albedo_dynamic': albedo_dynamic.values,        # dinamik zemin albedosu
    'hour':           weather.index.hour,           # saat (0-23)
    'month':          weather.index.month,          # ay (1-12)
    'P_bifacial':     p_dc_panel,                   # HEDEF: panel DC gücü (W)
}, index=weather.index)

# Gündüz filtresi (Tez 3.4.1): Gon > 50 W/m² — geçişsel şafak/akşam dışla
pinn_df = pinn_df[pinn_df['Gon'] > 50.0]
pinn_csv = "konya_pinn_dataset.csv"
pinn_df.to_csv(pinn_csv)
print(f"  Gündüz örnek sayısı: {len(pinn_df):,}  (Gon > 50 W/m²)")
print(f"  Hedef P_bifacial    : ort {pinn_df['P_bifacial'].mean():.1f} W, "
      f"maks {pinn_df['P_bifacial'].max():.1f} W")
print(f"  Kaydedildi → {pinn_csv}")

# ==========================================
# 8. KAYIP ŞELALESİ & AC ÇIKIŞ
# ==========================================
dc_power_total    = pd.Series(p_dc_panel * n_panels, index=weather.index)   # W toplam DC
dc_power_mismatch = dc_power_total    * (1 - loss_mismatch)
dc_power_lid      = dc_power_mismatch * (1 - loss_lid)
dc_power_wiring   = dc_power_lid      * (1 - loss_dc_wiring)

inverter_eff = 0.98
paco         = float(inverter['Paco'])
ac_power_raw  = np.clip(dc_power_wiring * inverter_eff, 0, paco)
ac_power_wire = ac_power_raw   * (1 - loss_ac_wiring)
ac_power_final = ac_power_wire * (1 - loss_availability)

results = pd.DataFrame({'ac_output': ac_power_final, 'poa': poa_clean}, index=weather.index)

# ==========================================
# 9. P50 / P75 / P90 & PERFORMANS ORANI
# ==========================================
annual_yields = results['ac_output'].resample('YE').sum() / 1e6   # MWh/yıl
years_data    = annual_yields.values

mean_yield = np.mean(years_data)
std_yield  = np.std(years_data, ddof=0)

p50 = mean_yield
p75 = mean_yield - 0.674 * std_yield
p90 = mean_yield - 1.282 * std_yield

avg_annual_poa = (results['poa'].resample('YE').sum() / 1000).mean()   # kWh/m²/yıl
# PR = E_AC / (P_STC × Y_r)  ;  Y_r = H_POA / G_STC = avg_annual_poa (kWh/m² / 1kW/m²)
# E_AC[Wh]=p50·1e6 , P_STC[W]=dc_capacity , H_POA/G_STC=avg_annual_poa
pr_ratio = (p50 * 1e6) / (dc_capacity * avg_annual_poa) * 100  # %

print(f"\n{'='*45}")
print("    5 YILLIK ÜRETİM İSTATİSTİKLERİ (V4)")
print(f"{'='*45}")
print(f"Yıllar           : {[int(y.year) for y in annual_yields.index]}")
print(f"Yıllık üretimler : {[f'{v:.1f}' for v in years_data]} MWh")
print(f"Ort. POA          : {avg_annual_poa:.0f} kWh/m²/yıl")
print(f"Std. sapma        : {std_yield:.2f} MWh")
print(f"P50               : {p50:.1f} MWh/yıl")
print(f"P75               : {p75:.1f} MWh/yıl")
print(f"P90               : {p90:.1f} MWh/yıl")
print(f"Performans Oranı  : %{pr_ratio:.1f}")

# ==========================================
# 10. ENERJİ ŞELALESİ (GHI → AC, optik + bifacial + kayıplar)
# ==========================================
cap_mw = dc_capacity / 1e6

def poa_energy(series):
    """Işınım serisini (W/m²) STC-verim referansıyla yıllık enerjiye (MWh) çevir."""
    return (series.sum() / 5 / 1000) * cap_mw   # kWh/m²/yıl × MW = MWh/yıl

# Düğüm enerjileri (sırayla) — gölge artık AYRI kalem (Eğim ↔ Sıra-arası gölge)
energies = [
    poa_energy(weather['ghi']),               # 0: GHI yatay referans
    poa_energy(poa_unshaded_front),            # 1: + Eğim (gölgesiz transpozisyon)
    poa_energy(poa_front_finite),              # 2: − Sıra-arası gölge (finite-array, kenar düzeltmeli)
    poa_energy(poa_clean),                     # 3: + Bifacial arka yüz kazancı
    poa_energy(poa_soiled),                    # 4: − Kirlenme (soiling)
    (dc_power_total.sum()    / 5) / 1e6,       # 5: − Termal & DDM (+ elektriksel gölge mismatch)
    (dc_power_mismatch.sum() / 5) / 1e6,       # 6: − Mismatch
    (dc_power_wiring.sum()   / 5) / 1e6,       # 7: − LID + DC kablo
    (ac_power_raw.sum()      / 5) / 1e6,       # 8: − İnverter
    p50                                         # 9: − AC kablo + erişilebilirlik (P50)
]

labels = [
    'GHI Yatay\n(referans)',
    'Eğim\n(gölgesiz)',
    'Sıra-arası\ngölge',
    'Bifacial\n(arka yüz)',
    'Kirlenme\n(Soiling)',
    'Termal &\nDDM',
    'Mismatch',
    'DC Kayıplar\n(LID+Kablo)',
    'İnverter',
    'AC Final\n(P50)'
]

# Şelale düğümlerini dışa aktar (V7 PPO entegrasyonu okur)
with open("v4_energy_nodes.json", "w", encoding="utf-8") as _f:
    json.dump({"energies": [float(e) for e in energies],
               "labels": labels, "p50": float(p50),
               "pr": float(pr_ratio), "cap_mw": float(cap_mw)}, _f, ensure_ascii=False, indent=2)

# İlk = referans (mavi), son = sonuç (teal); aradakiler kazanç(yeşil)/kayıp(kırmızı)
fig, ax = plt.subplots(figsize=(15, 7.5))
e_max = max(energies)

for i, (lbl, eng) in enumerate(zip(labels, energies)):
    if i == 0:
        clr = '#1f77b4'                         # GHI referans (mavi)
    elif i == len(energies) - 1:
        clr = '#17becf'                         # AC final (teal)
    else:
        clr = '#2ca02c' if eng >= energies[i-1] else '#d62728'  # kazanç/kayıp

    ax.bar(i, eng, color=clr, edgecolor='black', linewidth=0.8, width=0.7)
    ax.text(i, eng / 2, f"{eng:.0f}\nMWh", ha='center', va='center',
            color='white', fontweight='bold', fontsize=8.5)

    # Adım yüzdesi (bir önceki düğüme göre)
    if i > 0:
        prev = energies[i - 1]
        delta_pct = (eng - prev) / prev * 100
        sign = '+' if delta_pct >= 0 else '−'
        tclr = 'green' if delta_pct >= 0 else 'red'
        ax.text(i, eng + e_max * 0.015, f"{sign}{abs(delta_pct):.1f}%",
                ha='center', va='bottom', color=tclr, fontweight='bold', fontsize=9.5)

ax.plot(range(len(energies)), energies, 'k--o', alpha=0.4, markersize=4)
ax.set_xticks(range(len(labels)))
ax.set_xticklabels(labels, fontsize=9)

# Optik kazanç toplamı (GHI → POA clean)
optik_kazanc = (energies[3] - energies[0]) / energies[0] * 100   # GHI → bifacial (energies[3])

ax.set_title(
    f"Konya Karapınar 1 MWp GES: Enerji Şelalesi (V4 DDM Modeli)\n"
    f"Optik+Bifacial Kazanç: +%{optik_kazanc:.1f}  |  PR: %{pr_ratio:.1f}  |  "
    f"P50: {p50:.0f} MWh/yıl  |  Kapasite: {cap_mw:.2f} MWp",
    fontsize=11
)
ax.set_ylabel("Enerji (MWh / Yıl)", fontsize=11)
ax.set_ylim(0, e_max * 1.15)
ax.grid(axis='y', linestyle='--', alpha=0.35)
plt.tight_layout()
plt.savefig("loss_waterfall_v4.png", dpi=150, bbox_inches='tight')
plt.show()
print("Grafik kaydedildi → loss_waterfall_v4.png")

# ==========================================
# 11. AYLIK ÜRETİM PROFİLİ
# ==========================================
monthly_ac = results['ac_output'].resample('ME').sum() / 1e6 / 5   # ortalama MWh/ay
monthly_poa = results['poa'].resample('ME').mean()                  # W/m² ortalama

fig2, ax1 = plt.subplots(figsize=(12, 5))
ax2 = ax1.twinx()

months_lbl = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz',
               'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara']

# Ay bazında ortalama al
monthly_avg = results['ac_output'].groupby(results.index.month).sum() / 5 / 1e6
poa_avg     = results['poa'].groupby(results.index.month).mean()

bar_pos = np.arange(12)
bars = ax1.bar(bar_pos, monthly_avg.values, color='steelblue', alpha=0.8, label='AC Üretim (MWh)')
ax2.plot(bar_pos, poa_avg.values, 'r-o', linewidth=2, markersize=6, label='Ort. POA (W/m²)')

ax1.set_xticks(bar_pos)
ax1.set_xticklabels(months_lbl)
ax1.set_xlabel("Ay")
ax1.set_ylabel("Aylık AC Üretim (MWh)", color='steelblue')
ax2.set_ylabel("Ort. Düzlem İrradyansı (W/m²)", color='red')
ax1.tick_params(axis='y', labelcolor='steelblue')
ax2.tick_params(axis='y', labelcolor='red')

ax1.set_title(f"Konya Karapınar 1 MWp GES — Aylık Ortalama Üretim Profili (V4)\n"
              f"Yıllık P50 = {p50:.0f} MWh  |  PR = %{pr_ratio:.1f}")
ax1.legend(loc='upper left')
ax2.legend(loc='upper right')
ax1.grid(axis='y', linestyle='--', alpha=0.3)
plt.tight_layout()
plt.savefig("monthly_profile_v4.png", dpi=150, bbox_inches='tight')
plt.show()
print("Grafik kaydedildi → monthly_profile_v4.png")
