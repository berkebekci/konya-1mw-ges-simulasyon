"""
Konya GES — Bankable Faktör Analizi (ÖĞRETİM / GÖSTERİM)
========================================================
Amaç: mühendislik tahmininden (mevcut V4) bankable tahmine geçişte her faktörün
etkisini TEK TEK, sayısal olarak göstermek. V4 kodunu DEĞİŞTİRMEZ — sadece mevcut
çıktının üzerine faktör etkilerini hesaplar.

En kritik faktör (inverter kırpması) GERÇEK saatlik DC veriden hesaplanır
(konya_pinn_dataset.csv). Diğerleri şeffaf, gerekçeli yüzdelerle uygulanır.
"""
import sys
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# --- Mevcut mühendislik sonucu (V4, gölge+finite dahil) ---
ENG_P50 = 2005.8        # MWh/yıl (mevcut V4 P50)
n_panels = 2080
p_nom = 510.0
dc_capacity = n_panels * p_nom          # 1,060,800 W (1.061 MWp)
print("=" * 64)
print("   BANKABLE FAKTÖR ANALİZİ — mühendislik → bankable (öğretim)")
print("=" * 64)
print(f"Başlangıç (mühendislik P50): {ENG_P50:.1f} MWh/yıl, DC={dc_capacity/1e6:.3f} MWp")

# === FAKTÖR 1: İNVERTER KIRPMASI (gerçek saatlik DC veriden) ===
# konya_pinn_dataset.csv: P_bifacial = panel DC gücü (W), gündüz saatleri.
df = pd.read_csv("konya_pinn_dataset.csv", index_col=0, parse_dates=True)
dc_total = df['P_bifacial'].values * n_panels                    # W toplam DC (dizi)
# İnverter girişine kadar DC kayıpları (mismatch %2, LID %1.5, DC kablo %1.5)
dc_inv = dc_total * (1 - 0.02) * (1 - 0.015) * (1 - 0.015)
inv_eff = 0.98

print("\n[FAKTÖR 1] İnverter boyutu (DC/AC) → kırpma kaybı:")
print(f"  {'DC/AC':>6} {'Paco(kW)':>9} {'kırpma%':>9} {'açıklama':>20}")
clip_by_ratio = {}
for r in [0.58, 1.00, 1.10, 1.15, 1.20, 1.25, 1.30]:
    paco = dc_capacity / r
    ac_noclip = dc_inv * inv_eff
    ac_clip   = np.minimum(dc_inv * inv_eff, paco)
    clip_pct  = (ac_noclip.sum() - ac_clip.sum()) / ac_noclip.sum() * 100
    clip_by_ratio[r] = clip_pct
    tag = "mevcut (aşırı büyük)" if r == 0.58 else ("önerilen" if r == 1.15 else "")
    print(f"  {r:>6.2f} {paco/1e3:>9.0f} {clip_pct:>9.2f} {tag:>20}")

# === BANKABLE FAKTÖR ŞELALESİ (her adım ayrı) ===
# Seçilen senaryo: STANDART bankable
DCAC = 1.15
clip_loss   = clip_by_ratio[DCAC] / 100.0      # gerçek hesaplanan kırpma
soil_extra  = 0.015     # Karapınar tozu: +%1.5 ek soiling (kuru/tozlu bölge)
trafo_aux   = 0.020     # trafo + OG kablo + yardımcı tüketim ~%2 (modelde yoktu)
degr_year   = 0.005     # yıllık degradasyon %0.5 (garanti)
LIFE        = 25        # proje ömrü (yıl)

print("\n[BANKABLE ŞELALESİ] mühendislik → bankable P50:")
steps = []
e = ENG_P50
steps.append(("Mühendislik P50", e, ""))
e1 = e * (1 - clip_loss)
steps.append((f"− İnverter kırpma (DC/AC {DCAC})", e1, f"−{clip_loss*100:.2f}%"))
e2 = e1 * (1 - soil_extra)
steps.append(("− Karapınar tozu (ek soiling)", e2, f"−{soil_extra*100:.1f}%"))
e3 = e2 * (1 - trafo_aux)
steps.append(("− Trafo + OG + yardımcı tüketim", e3, f"−{trafo_aux*100:.1f}%"))
BANK_P50 = e3
steps.append(("= Bankable P50 (Yıl-1)", BANK_P50, ""))
for name, val, delta in steps:
    print(f"  {name:<34} {val:>8.1f} MWh  {delta:>8}")

# === FAKTÖR 4: DEGRADASYON (25 yıl) ===
years = np.arange(1, LIFE + 1)
energy_y = BANK_P50 * (1 - degr_year) ** (years - 1)
avg_life = energy_y.mean()
print(f"\n[FAKTÖR 4] Degradasyon %{degr_year*100:.1f}/yıl, {LIFE} yıl:")
print(f"  Yıl-1 : {energy_y[0]:.1f} MWh   Yıl-25: {energy_y[-1]:.1f} MWh")
print(f"  Ömür ortalaması: {avg_life:.1f} MWh/yıl  (Yıl-1'in %{avg_life/BANK_P50*100:.1f}'i)")

# === FAKTÖR 5: P90 BELİRSİZLİK BÜTÇESİ (karede toplama) ===
unc = {
    'İklim değişkenliği (5-yıl std)': 1.8,
    'Solar kaynak (PVGIS-SARAH)':     4.0,
    'Transpozisyon/model':            2.5,
    'Soiling belirsizliği':           1.0,
    'Degradasyon belirsizliği':       1.0,
    'İnverter/erişilebilirlik':       1.0,
}
sigma_tot = np.sqrt(sum(v**2 for v in unc.values()))
P90 = BANK_P50 * (1 - 1.282 * sigma_tot / 100)
P99 = BANK_P50 * (1 - 2.326 * sigma_tot / 100)
print(f"\n[FAKTÖR 5] P90 belirsizlik bütçesi:")
for k, v in unc.items():
    print(f"  σ {k:<32}: ±{v:.1f}%")
print(f"  σ_toplam (karede) = {sigma_tot:.1f}%")
print(f"  Bankable P50={BANK_P50:.0f}  P90={P90:.0f}  P99={P99:.0f} MWh")

# === ÖZET ===
print(f"\n{'='*64}")
print(f"  ÖZET: Mühendislik P50 {ENG_P50:.0f}  →  Bankable P50 {BANK_P50:.0f}  "
      f"→  Bankable P90 {P90:.0f} MWh")
pr_eng, pr_bank = 87.3, 87.3 * BANK_P50 / ENG_P50
print(f"  PR: mühendislik %{pr_eng:.1f} → bankable ~%{pr_bank:.1f}")
print(f"  Spesifik üretim (P90): {P90*1000/ (dc_capacity/1e3):.0f} kWh/kWp/yıl")

# === GÖRSEL: kırpma eğrisi + bankable şelale ===
fig, (axL, axR) = plt.subplots(1, 2, figsize=(15, 6))
rr = [1.00, 1.10, 1.15, 1.20, 1.25, 1.30]
axL.plot(rr, [clip_by_ratio[r] for r in rr], 'o-', color='#d62728', lw=2)
axL.axvline(DCAC, color='green', ls='--', label=f'Önerilen DC/AC={DCAC}')
axL.set_xlabel('DC/AC oranı'); axL.set_ylabel('İnverter kırpma kaybı (%)')
axL.set_title('İnverter Boyutlandırma — Kırpma Trade-off')
axL.legend(); axL.grid(alpha=0.3)

names = ['Müh.\nP50', 'İnverter\nkırpma', 'Karapınar\ntozu', 'Trafo+\nyardımcı',
         'Bankable\nP50', 'Bankable\nP90']
vals  = [ENG_P50, e1, e2, e3, BANK_P50, P90]
colors = ['#1f77b4', '#d62728', '#d62728', '#d62728', '#ff9800', '#7f1d1d']
axR.bar(range(len(vals)), vals, color=colors, edgecolor='black')
for i, v in enumerate(vals):
    axR.text(i, v + 8, f"{v:.0f}", ha='center', fontweight='bold', fontsize=9)
axR.set_xticks(range(len(names))); axR.set_xticklabels(names, fontsize=8.5)
axR.set_ylabel('Enerji (MWh/yıl)')
axR.set_title('Mühendislik → Bankable (faktör şelalesi)')
axR.set_ylim(0, ENG_P50 * 1.12); axR.grid(axis='y', alpha=0.3)

# Sonuçları dışa aktar (PVGIS çapraz-doğrulama okur)
with open("bankable_result.json", "w", encoding="utf-8") as _f:
    json.dump({"eng_p50": float(ENG_P50), "bank_p50": float(BANK_P50),
               "p90": float(P90), "p99": float(P99), "sigma_tot": float(sigma_tot),
               "pr_bank": float(pr_bank), "kwp": float(dc_capacity/1e3),
               "spec_p90": float(P90*1000/(dc_capacity/1e3))}, _f, ensure_ascii=False, indent=2)

plt.tight_layout()
plt.savefig("bankable_analysis.png", dpi=150, bbox_inches='tight')
print("\nGrafik kaydedildi → bankable_analysis.png")
