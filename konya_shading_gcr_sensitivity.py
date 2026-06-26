"""
Konya Karapınar GES — Gölge Kaybı GCR-Duyarlılık Analizi
=========================================================
V4'ün near-shading ayrıştırmasını (beam + difüz + elektriksel mismatch) farklı
GCR (sıra yoğunluğu) değerlerinde tekrarlar. Amaç: gölge bileşenlerinin — özellikle
ELEKTRİKSEL mismatch'in (Martinez 2010) — sıkı aralıkta nasıl büyüdüğünü göstermek.

Sabit: modül (2-up portre, collector_W=3.962 m), tilt 30°, clearance 1.2 m.
Değişken: pitch = collector_W / GCR  (GCR ↑ → sıralar sıkışır → gölge ↑).

Çıktı: shading_gcr_sensitivity_v4.png
"""
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import pvlib
import warnings
warnings.filterwarnings('ignore')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# --- Sabit parametreler (V4 ile birebir) ---
lat, lon, tz = 38.15066, 33.71687, 'Etc/GMT-3'
surface_tilt, surface_azimuth = 30.0, 180.0
axis_azimuth = surface_azimuth - 90.0
module_length, n_up = 1.981, 2
collector_width = module_length * n_up        # 3.962 m
clearance_height, albedo = 1.2, 0.25
bypass_per_module = 3
total_blocks = bypass_per_module * n_up        # 6
GCR_DESIGN = collector_width / 10.0            # 0.396 (pitch=10 tasarım noktası)

site = pvlib.location.Location(lat, lon, tz=tz)

# --- Veri (gündüz) ---
print("Veri yükleniyor...")
w = pd.read_csv("konya_5yr_weather.csv", index_col=0, parse_dates=True)
w.index = w.index.tz_localize(tz) if w.index.tz is None else w.index.tz_convert(tz)
w = w[(w.index >= pd.Timestamp('2018-01-01', tz=tz)) &
      (w.index <  pd.Timestamp('2023-01-01', tz=tz))]
sp = site.get_solarposition(w.index)
zen, azi = sp['apparent_zenith'], sp['azimuth']

# Gölgesiz referans (tek sıra) — GCR'dan bağımsız, bir kez
un = pvlib.irradiance.get_total_irradiance(
    surface_tilt, surface_azimuth, zen, azi,
    w['dni'], w['ghi'], w['dhi'], albedo=albedo, model='isotropic')
poa_un = un['poa_global'].fillna(0).clip(lower=0)
poa_dir_un = un['poa_direct'].fillna(0).clip(lower=0)
day = poa_un > 50.0
G_un = poa_un[day].sum()
beam_frac = (poa_dir_un / poa_un.replace(0, np.nan)).fillna(0).clip(0, 1)

# --- GCR taraması ---
gcr_list = np.round(np.arange(0.20, 0.71, 0.05), 3)
res = {'gcr': [], 'pitch': [], 'beam': [], 'diffuse': [], 'elec': [], 'total': []}

print(f"{'GCR':>5} {'pitch':>6} {'beam%':>7} {'difüz%':>7} {'elek%':>7} {'toplam%':>8}")
for gcr in gcr_list:
    pitch = collector_width / gcr
    # Beam gölge kesri
    fb = pvlib.shading.shaded_fraction1d(
        zen, azi, axis_azimuth=axis_azimuth, shaded_row_rotation=surface_tilt,
        collector_width=collector_width, pitch=pitch)
    fb = pd.Series(np.nan_to_num(np.clip(np.asarray(fb, float), 0, 1)), index=w.index)
    # Optik (beam+difüz) — infinite_sheds vs gölgesiz
    ish = pvlib.bifacial.infinite_sheds.get_irradiance(
        surface_tilt, surface_azimuth, zen, azi, gcr, clearance_height, pitch,
        w['ghi'], w['dhi'], w['dni'], albedo=albedo, npoints=100)
    poa_front = ish['poa_front'].fillna(0).clip(lower=0)
    # Elektriksel mismatch (Martinez eşd. 6)
    N_SB = np.ceil(fb * total_blocks)
    F_ES = 1.0 - (1.0 - fb) * (1.0 - N_SB / (total_blocks + 1))
    elec_frac = (beam_frac * (F_ES - fb)).clip(lower=0)
    # Enerji-ağırlıklı yüzdeler
    beam = float((fb[day] * poa_dir_un[day]).sum() / G_un * 100)
    optical = float((poa_un[day] - poa_front[day]).sum() / G_un * 100)
    diffuse = max(optical - beam, 0.0)
    elec = float((elec_frac[day] * poa_un[day]).sum() / G_un * 100)
    total = optical + elec
    for k, v in zip(res, [gcr, pitch, beam, diffuse, elec, total]):
        res[k].append(v)
    print(f"{gcr:>5.2f} {pitch:>6.1f} {beam:>7.2f} {diffuse:>7.2f} {elec:>7.3f} {total:>8.2f}")

# --- Görselleştirme: yığılı alan (beam+difüz+elektriksel) + toplam ---
g = np.array(res['gcr'])
beam = np.array(res['beam']); diff = np.array(res['diffuse']); elec = np.array(res['elec'])

fig, ax = plt.subplots(figsize=(11, 6.5))
ax.stackplot(g, diff, beam, elec,
             labels=['Difüz + view-factor masking', 'Beam (direkt) sıra-arası',
                     'Elektriksel mismatch (Martinez)'],
             colors=['#2196f3', '#ff9800', '#d62728'], alpha=0.9)
ax.plot(g, np.array(res['total']), 'k--o', lw=1.5, ms=4, label='Toplam near-shading')

# Tasarım noktası (GCR=0.396)
ax.axvline(GCR_DESIGN, color='green', ls=':', lw=2)
ax.annotate(f'Tasarım\nGCR={GCR_DESIGN:.3f}\n(pitch 10 m)',
            xy=(GCR_DESIGN, 0.4), xytext=(GCR_DESIGN + 0.015, 1.2),
            color='green', fontweight='bold', fontsize=9)

ax.set_xlabel('GCR (ground coverage ratio = kolektör / pitch)')
ax.set_ylabel('Gölge kaybı (yıllık enerji %, gölgesiz referansa göre)')
ax.set_title('Konya GES — Gölge Kaybı GCR-Duyarlılığı (bileşen ayrıştırması)\n'
             'Sıralar sıkıştıkça (GCR ↑) beam ve elektriksel mismatch hızla büyür')
ax.legend(loc='upper left', framealpha=0.95)
ax.grid(alpha=0.3)
ax.set_xlim(g.min(), g.max())
ax.set_ylim(0, None)

plt.tight_layout()
plt.savefig("shading_gcr_sensitivity_v4.png", dpi=150, bbox_inches='tight')
print("\nGrafik kaydedildi → shading_gcr_sensitivity_v4.png")
