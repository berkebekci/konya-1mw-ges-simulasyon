# -*- coding: utf-8 -*-
"""
Konya GES — PPO Takip Kazancının Enerji Şelalesine Entegrasyonu
================================================================
V4 (sabit 30°) enerji şelalesi düğümlerini + V7 PPO tracking kazancını birleştirir.
Şelaleye yeşil bir "+PPO Takip (gün-içi)" düğümü ekler → tracking kazancı görünür olur.

Girdi : v4_energy_nodes.json  (V4 üretir)  ·  ppo_result.json  (V7 üretir)
Çıktı : loss_waterfall_ppo_v7.png
"""
import sys, json
import numpy as np
import matplotlib.pyplot as plt
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

v4  = json.load(open("v4_energy_nodes.json", encoding="utf-8"))
ppo = json.load(open("ppo_result.json", encoding="utf-8"))

E, L = v4["energies"], v4["labels"]
gain = ppo["gain_vs_30"] / 100.0          # +3.45% → 0.0345
g = 1.0 + gain

# "+PPO Takip" düğümünü Bifacial'dan (indeks 3) SONRA ekle; sonraki düğümler ölçeklenir.
# (Tracking tilt'i optimize eder → ön-yüz capture'ını artırır; downstream kayıplar oransal.)
k = 3
energies = E[:k+1] + [E[k]*g] + [e*g for e in E[k+1:]]
labels   = L[:k+1] + ["+PPO Takip\n(gün-içi)"] + L[k+1:]
labels[-1] = "AC Final\n(PPO Takip)"

fixed_final = E[-1]
ppo_final   = energies[-1]
d_mwh = ppo_final - fixed_final

print(f"Sabit 30° AC final : {fixed_final:.0f} MWh/yıl")
print(f"PPO takip AC final : {ppo_final:.0f} MWh/yıl")
print(f"Tracking kazancı   : +{gain*100:.2f}%  (+{d_mwh:.0f} MWh/yıl)  "
      f"[tavanın %{gain*100/ppo['ceiling_vs_30']*100:.0f}'i]")

# --- Şelale çizimi ---
fig, ax = plt.subplots(figsize=(15, 7.5))
e_max = max(energies)
for i, (lbl, eng) in enumerate(zip(labels, energies)):
    if i == 0:
        clr = '#1f77b4'                                  # GHI referans (mavi)
    elif i == len(energies) - 1:
        clr = '#17becf'                                  # AC final (teal)
    elif lbl.startswith("+PPO"):
        clr = '#8e44ad'                                  # PPO takip (mor — ayırt edici)
    else:
        clr = '#2ca02c' if eng >= energies[i-1] else '#d62728'
    ax.bar(i, eng, color=clr, edgecolor='black', linewidth=0.8, width=0.7)
    ax.text(i, eng/2, f"{eng:.0f}\nMWh", ha='center', va='center',
            color='white', fontweight='bold', fontsize=8.3)
    if i > 0:
        d = (eng - energies[i-1]) / energies[i-1] * 100
        sign = '+' if d >= 0 else '−'
        tclr = '#8e44ad' if labels[i].startswith("+PPO") else ('green' if d >= 0 else 'red')
        ax.text(i, eng + e_max*0.015, f"{sign}{abs(d):.1f}%", ha='center', va='bottom',
                color=tclr, fontweight='bold', fontsize=9.5)

# Sabit-30° final referans çizgisi → tracking uplift görünür
ax.axhline(fixed_final, color='gray', ls='--', lw=1.3, alpha=0.8)
ax.text(0.2, fixed_final - e_max*0.045, f"Sabit 30° final: {fixed_final:.0f} MWh",
        color='gray', fontsize=10, fontweight='bold')

ax.plot(range(len(energies)), energies, 'k--o', alpha=0.4, markersize=4)
ax.set_xticks(range(len(labels)))
ax.set_xticklabels(labels, fontsize=8.5)
ax.set_title(
    f"Konya Karapınar 1 MWp GES: Enerji Şelalesi + PPO Gün-içi Tilt Takibi\n"
    f"PPO Takip Kazancı: +%{gain*100:.2f}  (+{d_mwh:.0f} MWh/yıl)  |  "
    f"Sabit 30°: {fixed_final:.0f} → PPO Takip: {ppo_final:.0f} MWh/yıl  |  "
    f"tavanın %{gain*100/ppo['ceiling_vs_30']*100:.0f}'i", fontsize=11)
ax.set_ylabel("Enerji (MWh / Yıl)", fontsize=11)
ax.set_ylim(0, e_max*1.15)
ax.grid(axis='y', linestyle='--', alpha=0.35)
plt.tight_layout()
plt.savefig("loss_waterfall_ppo_v7.png", dpi=150, bbox_inches='tight')
print("Grafik kaydedildi → loss_waterfall_ppo_v7.png")
