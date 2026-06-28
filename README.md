# Konya Karapınar 1 MWp Bifacial GES — Enerji Üretim Simülasyonu

Konya Karapınar sahası için **1 MWp çift-yüzeyli (bifacial) güneş santralinin** yıllık
enerji üretimini, **gölge kayıpları dahil**, gerçek meteoroloji verisiyle ve fiziksel
doğrulukla modelleyen bir simülasyon projesi.

Modelin elektriksel kalbi **Çift Diyot Modeli (Double Diode Model — DDM)** optimizasyonuna
dayanır; üretim, panel datasheet değerleriyle doğrulanmıştır (DDM @ STC = 510 W).

---

## Başlıca Sonuçlar

| Metrik | Mühendislik (P50) | Bankable (P90) |
|--------|-------------------|----------------|
| Yıllık üretim | **2006 MWh/yıl** | **1791 MWh/yıl** |
| Performans Oranı (PR) | %87.3 | ~%84 |
| Spesifik üretim | 1890 kWh/kWp | 1688 kWh/kWp |

> **Sunulan gerçekçi rakam: ≈ 1.790 MWh/yıl (P90)** — yatırımcı/banka bazında güvenle
> taahhüt edilebilir değer.

**Bağımsız doğrulama:** Monofacial-eşdeğer bazda bankable P90 (1534 kWh/kWp), bağımsız
referans **PVGIS** tahminiyle (1560 kWh/kWp) **%1.6 içinde** örtüşür → sonuç savunulabilir.

---

## Saha Bilgileri

| Parametre | Değer |
|-----------|-------|
| Konum | Konya / Karapınar (38.15066, 33.71687) |
| DC Kapasite | ~1.06 MWp (2080 panel × 510 W) |
| Modül | Sunpreme HJT bifacial 510 W |
| Dizilim | 2-up portre, 30° eğim / 180° azimut |
| GCR / pitch | 0.40 / 10 m |
| Veri kaynağı | PVGIS-SARAH, 5 yıllık saatlik (2018–2022) |

---

## Metodoloji

1. **DDM elektrik modeli** — 7 fiziksel parametre (Iph, Io1, Io2, n1, n2, Rs, Rsh),
   Bootstrap L-BFGS-B optimizasyonuyla (log₁₀ uzayında Io1/Io2) çözülür. DDM sıcaklık
   katsayısı modülün datasheet γ değerine kalibre edilir.
2. **Bifacial optik** — `pvlib infinite_sheds` view-factor modeli + güneş yüksekliğine
   bağlı dinamik albedo.
3. **4-mekanizmalı gölge analizi (near-shading):**
   - (A) Beam (direkt) sıra-arası gölge — geometrik
   - (B) Difüz + view-factor masking — baskın bileşen
   - (C) Elektriksel mismatch — Martinez (2010) bypass-blok modeli
   - (D) Ufuk / uzak gölge — düz ova (Karapınar) için ~0
   - Finite-array (kenar-sıra) düzeltmesi dahil. **Toplam: %2.14.**
4. **Kayıp ağacı** — PVsyst tarzı enerji şelalesi (GHI → AC), soiling, termal, mismatch,
   LID, kablo, inverter kayıpları.
5. **Bankable analiz** — inverter kırpma, ek soiling (toz), trafo/yardımcı tüketim,
   degradasyon, P90 belirsizlik bütçesi.

---

## Çalıştırma

```powershell
# Bağımlılıklar
pip install pvlib pandas numpy scipy matplotlib

# Tüm fizik akışını sırayla çalıştır
python run_all.py

# veya tek tek:
python konya_1mw_ges_v4_fixed.py     # Ana fizik motoru (DDM + bifacial + gölge)
python bankable_factor_analysis.py   # Bankable P90 analizi
python konya_pvgis_crossvalidation.py # PVGIS bağımsız doğrulama
```

İlk çalıştırma PVGIS API'den veri çeker; sonraki çalıştırmalar `konya_5yr_weather.csv`
önbelleğinden hızlı başlar.

---

## Dosyalar

| Dosya | Açıklama |
|-------|----------|
| `konya_1mw_ges_v4_fixed.py` | **Ana fizik motoru** — DDM + bifacial optik + 4-mekanizmalı gölge |
| `bankable_factor_analysis.py` | Mühendislik → bankable (P90) faktör analizi |
| `konya_pvgis_crossvalidation.py` | PVGIS ile bağımsız çapraz-doğrulama |
| `konya_shading_gcr_sensitivity.py` | Gölge bileşenlerinin GCR'a duyarlılığı |
| `konya_pv_v5_pinn.py` | (İleri analiz) PINN-Attention-CNN-LSTM güç tahmini |
| `konya_pv_v5_ablation.py` | (İleri analiz) model ablasyon progresyonu |
| `konya_pv_v7_ppo.py` | (İleri analiz) PPO ile güneş-takip optimizasyonu |
| `konya_ppo_integration.py` | PPO takip kazancını enerji şelalesine ekler |
| `run_all.py` | Orkestratör — scriptleri doğru sırada çalıştırır |

### Önemli çıktılar
- `loss_waterfall_v4.png` — enerji şelalesi (GHI → AC), gölge kaybı görünür
- `loss_waterfall_ppo_v7.png` — enerji şelalesi + PPO gün-içi takip kazancı
- `pvgis_crossvalidation.png` — PVGIS bağımsız doğrulama karşılaştırması
- `shading_gcr_sensitivity_v4.png` — gölge bileşenleri vs GCR
- `Konya_GES_Ozet.pdf` — 1 sayfalık teknik özet (yönetici özeti dahil)
- `Konya_GES_Tek_Hat_Semasi.pdf` — santralin tek hat şeması (PV → şebeke, SPD korumalı; AutoCAD)

---

## Ortam

Python 3.13 · `pvlib`, `pandas`, `numpy`, `scipy`, `matplotlib` · (ileri analiz için
`tensorflow`, `scikit-learn`, `stable-baselines3`, `gymnasium`)

---

*Berke Bekçi — Haziran 2026*
