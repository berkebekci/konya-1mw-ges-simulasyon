# -*- coding: utf-8 -*-
"""
Konya GES — TÜM SİMÜLASYONLARI SIRAYLA ÇALIŞTIRAN YARDIMCI
==========================================================
Scriptleri doğru bağımlılık sırasında çalıştırır. Aşağıdaki anahtarlarla
hangi bölümlerin koşacağını seç. VS Code'da: bu dosyayı aç → Run (▶) butonu.

  python run_all.py
"""
import subprocess, sys, os, time

try:
    sys.stdout.reconfigure(encoding='utf-8')   # Windows cp1254 koruması (Türkçe/kutu karakter)
except Exception:
    pass

os.chdir(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable   # aktif Python yorumlayıcısı

# ============ NE ÇALIŞSIN? (True/False ile seç) ============
RUN_FIZIK = True    # V4 fizik motoru + bankable + gölge GCR  (~2-3 dk, ÖNCE bu)
RUN_ML    = False   # V5 PINN + ablasyon  (TensorFlow, ~40 dk TOPLAM)
RUN_PPO   = False   # V7 PPO güneş takip  (UZUN; PPO_STEPS ile süre ayarla)
RUN_SUNUM = True    # build_deck.py → PPTX  (PNG'ler hazırsa)
PPO_STEPS = "100000"  # V7 eğitim adımı (tez ayarı 300000; kısa test 100000)
# ===========================================================

steps = []
if RUN_FIZIK:
    steps += [
        ("V4 Fizik Motoru (DDM + bifacial + gölge + finite-array)", "konya_1mw_ges_v4_fixed.py", {}),
        ("Bankable Faktör Analizi (P90, degradasyon, kırpma)",       "bankable_factor_analysis.py", {}),
        ("Gölge GCR-Duyarlılık (beam/difüz/elektriksel)",            "konya_shading_gcr_sensitivity.py", {}),
        ("PVGIS Çapraz-Doğrulama (bağımsız tahmin)",                 "konya_pvgis_crossvalidation.py", {}),
    ]
if RUN_ML:
    steps += [
        ("V5 PINN Eğitimi (Attention-CNN-LSTM, ~15 dk)", "konya_pv_v5_pinn.py", {}),
        ("V5 Ablasyon (Tablo 4.4 progresyonu, ~25 dk)",  "konya_pv_v5_ablation.py", {}),
    ]
if RUN_PPO:
    steps += [
        (f"V7 PPO Güneş Takip ({PPO_STEPS} adım)", "konya_pv_v7_ppo.py", {"PPO_STEPS": PPO_STEPS}),
        ("PPO Kazancı → Enerji Şelalesi Entegrasyonu", "konya_ppo_integration.py", {}),
    ]
if RUN_SUNUM:
    steps += [
        ("Sunum Üretimi (PPTX, 12 slayt)", "build_deck.py", {}),
        ("1 Sayfalık Özet (Word handout)", "build_summary.py", {}),
    ]

print("=" * 64)
print(f"  ÇALIŞTIRILACAK: {len(steps)} adım")
print("=" * 64)

t0 = time.time()
for i, (ad, script, env_extra) in enumerate(steps, 1):
    print(f"\n{'─'*64}\n[{i}/{len(steps)}]  {ad}\n         → {script}\n{'─'*64}")
    env = dict(os.environ); env.update(env_extra)
    ts = time.time()
    r = subprocess.run([PY, script], env=env)
    dt = time.time() - ts
    if r.returncode != 0:
        print(f"\n❌ HATA: {script} (çıkış kodu {r.returncode}). Akış durduruldu.")
        sys.exit(r.returncode)
    print(f"✅ {script} tamam  ({dt:.0f} sn)")

print(f"\n{'='*64}\n  HEPSİ TAMAM — toplam {time.time()-t0:.0f} sn")
print("  Çıktılar: *.png figürler + Konya_GES_Sunum.pptx")
print("=" * 64)
