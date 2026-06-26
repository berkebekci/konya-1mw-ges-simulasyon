"""
Konya Karapınar 1 MWp GES — V7: PPO Güneş Takip Optimizasyonu
=============================================================
Tez Bölüm 3.5.1 + Ek A.4 implementasyonu.

Tek-eksen (tilt) dinamik takip: PPO ajanı her saat panel eğimini ayarlar.
Tezin kritik bulgusu: ödül sinyali FİZİK-DOĞRU ışınımdan gelmeli (basit kosinüs
modeli <%1 varyans → öğrenme yok). Bu yüzden pvlib `get_total_irradiance` kullanılır.

Hızlandırma: tilt ızgarasında (5°–70°) POA önceden hesaplanıp interpolasyon yapılır
(300k adımda her seferinde pvlib çağırmak yerine). Fizik doğruluğu korunur.

Ödül (Tez 2.7): R = (P_ppo − P_ref)/P_ref·100 − c·|Δθ|
  P_ref = OPTİMAL SABİT tilt gücü (sweep'le bulunur) → ajan yalnızca gün-içi
  takip yaparak pozitif ödül alabilir (sabit açı taklidi yetmez).
"""

import os
import sys
import json
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import pvlib

import gymnasium as gym
from gymnasium import spaces
from stable_baselines3 import PPO
from stable_baselines3.common.env_checker import check_env
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

SEED = 42
np.random.seed(SEED)

# Eğitim bütçesi — tam tez ayarı 300k (100k yetersiz kaldı).
TOTAL_TIMESTEPS = int(os.environ.get('PPO_STEPS', 300_000))

# ==========================================
# 1. VERİ + GÜNEŞ POZİSYONU
# ==========================================
print("=" * 64)
print("   V7: PPO Güneş Takip Optimizasyonu (Tez Bölüm 3.5.1)")
print("=" * 64)

latitude, longitude, tz = 38.15066, 33.71687, 'Etc/GMT-3'
surface_azimuth = 180
gamma_pmp = -0.0030   # /°C (modül -0.30%/°C)
site = pvlib.location.Location(latitude, longitude, tz=tz)

weather = pd.read_csv("konya_5yr_weather.csv", index_col=0, parse_dates=True)
if weather.index.tz is None:
    weather.index = weather.index.tz_localize(tz)
else:
    weather.index = weather.index.tz_convert(tz)
# Tam takvim yıllarına kırp (2018-2022)
weather = weather[(weather.index >= pd.Timestamp('2018-01-01', tz=tz)) &
                  (weather.index <  pd.Timestamp('2023-01-01', tz=tz))]

solpos = site.get_solarposition(weather.index)
elevation = solpos['apparent_elevation'].values
zenith    = solpos['apparent_zenith'].values
azimuth   = solpos['azimuth'].values

# Gündüz filtresi (Tez 3.4.1/3.5: Gon>50 W/m² civarı; burada elevation>5°)
day = elevation > 5.0
n_day = int(day.sum())
print(f"\nVeri: {len(weather):,} saat  |  Gündüz (elev>5°): {n_day:,}")

ghi = weather['ghi'].values[day]
dhi = weather['dhi'].values[day]
dni = weather['dni'].values[day]
temp_air = weather['temp_air'].values[day]
zen_d = zenith[day]
azi_d = azimuth[day]
elev_d = elevation[day]
hour_d = weather.index.hour.values[day]

# Dinamik albedo (Tez 3.3): ρ(α) = 0.25·(1 + 0.3·exp(−α/30))
albedo_dyn = 0.25 * (1.0 + 0.3 * np.exp(-np.clip(elev_d, 0, None) / 30.0))

# ==========================================
# 2. POA ÖNBELLEĞİ (tilt ızgarası × tüm gündüz saatleri)
# ==========================================
print("POA önbelleği hesaplanıyor (pvlib get_total_irradiance, tilt ızgarası)...")
TILT_MIN, TILT_MAX = 5.0, 70.0
tilt_grid = np.arange(TILT_MIN, TILT_MAX + 0.01, 2.5)   # 27 tilt
poa_cache = np.zeros((n_day, len(tilt_grid)), dtype='float32')

for j, t in enumerate(tilt_grid):
    irr = pvlib.irradiance.get_total_irradiance(
        surface_tilt=t, surface_azimuth=surface_azimuth,
        solar_zenith=zen_d, solar_azimuth=azi_d,
        dni=dni, ghi=ghi, dhi=dhi, albedo=albedo_dyn,
        model='isotropic')
    poa_cache[:, j] = np.nan_to_num(np.clip(np.asarray(irr['poa_global']), 0, None))

print(f"  POA önbellek boyutu: {poa_cache.shape}  ({poa_cache.nbytes/1e6:.1f} MB)")

def poa_at(step, tilt):
    """Belirli timestep ve (sürekli) tilt için front POA — ızgarada interpolasyon."""
    return float(np.interp(tilt, tilt_grid, poa_cache[step]))

def power_proxy(step, tilt):
    """Göreceli güç proxy'si: POA × sıcaklık düzeltmesi (Pmax oranda sadeleşir)."""
    poa = poa_at(step, tilt)
    tcell = temp_air[step] + poa / 800.0 * 25.0   # NOCT-tarzı
    return poa * (1.0 + gamma_pmp * (tcell - 25.0))

# ==========================================
# 3. SABİT TİLT SWEEP → optimal referans
# ==========================================
print("Sabit-tilt sweep (yıllık enerji proxy)...")
fixed_energy = {}
for j, t in enumerate(tilt_grid):
    tcell = temp_air + poa_cache[:, j] / 800.0 * 25.0
    p = poa_cache[:, j] * (1.0 + gamma_pmp * (tcell - 25.0))
    fixed_energy[t] = float(np.clip(p, 0, None).sum())

opt_tilt = max(fixed_energy, key=fixed_energy.get)
e_30 = fixed_energy[tilt_grid[np.argmin(np.abs(tilt_grid - 30.0))]]
e_opt = fixed_energy[opt_tilt]
print(f"  Optimal sabit tilt : {opt_tilt:.1f}°  (enerji proxy {e_opt:.3e})")
print(f"  30° referans       : {e_30:.3e}  (opt'a göre {(e_opt/e_30-1)*100:+.2f}%)")

# Referans güç dizisi (optimal sabit tilt) — ödülde payda
opt_j = int(np.argmin(np.abs(tilt_grid - opt_tilt)))
tcell_opt = temp_air + poa_cache[:, opt_j] / 800.0 * 25.0
P_ref_arr = np.clip(poa_cache[:, opt_j] * (1.0 + gamma_pmp * (tcell_opt - 25.0)), 1e-6, None)

# ==========================================
# 4. GYMNASIUM ORTAMI (Tez 3.5.1 / Ek A.4)
# ==========================================
class BifacialPVEnv(gym.Env):
    """Tek-eksen tilt takibi. Gözlem 7-boyut, aksiyon Δtilt∈[−15,+15]."""
    metadata = {'render_modes': []}

    # SB3 önerisi: simetrik normalize aksiyon [-1,1]; içeride ±15°'ye ölçeklenir
    MAX_DTHETA = 15.0

    def __init__(self):
        super().__init__()
        self.action_space = spaces.Box(-1.0, 1.0, shape=(1,), dtype=np.float32)
        self.observation_space = spaces.Box(0.0, 1.0, shape=(7,), dtype=np.float32)
        self.n = n_day

    def _obs(self):
        i = self.idx
        gon = poa_at(i, self.tilt)
        grear = ghi[i] * albedo_dyn[i]            # rear proxy (gözlem)
        tcell = temp_air[i] + gon / 800.0 * 25.0
        return np.array([
            np.clip(gon / 1000.0, 0, 1),
            np.clip(grear / 200.0, 0, 1),
            np.clip(tcell / 80.0, 0, 1),
            np.clip(albedo_dyn[i] / 0.5, 0, 1),
            np.clip(self.tilt / 70.0, 0, 1),
            np.clip(hour_d[i] / 24.0, 0, 1),
            np.clip(elev_d[i] / 90.0, 0, 1),
        ], dtype=np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.idx = 0
        self.tilt = float(opt_tilt)     # optimal sabitten başla
        return self._obs(), {}

    def step(self, action):
        dtheta = float(np.clip(action[0], -1.0, 1.0)) * self.MAX_DTHETA
        self.tilt = float(np.clip(self.tilt + dtheta, TILT_MIN, TILT_MAX))
        i = self.idx
        p_ppo = max(power_proxy(i, self.tilt), 0.0)
        reward = (p_ppo - P_ref_arr[i]) / P_ref_arr[i] * 100.0 - 0.01 * abs(dtheta)
        info = {'power': p_ppo, 'tilt': self.tilt, 'step': i}
        self.idx += 1
        truncated = self.idx >= self.n - 1
        obs = self._obs() if not truncated else np.zeros(7, dtype=np.float32)
        return obs, float(reward), False, truncated, info

# Ortam doğrulama
print("Ortam check_env ile doğrulanıyor...")
check_env(BifacialPVEnv(), warn=True)
print("  Ortam geçerli ✓")

# ==========================================
# 5. PPO EĞİTİMİ (Tez 3.5.1 hiperparametreleri)
# ==========================================
print(f"\nPPO eğitiliyor ({TOTAL_TIMESTEPS:,} timestep, VecNormalize + ent_coef)...")
# VecNormalize: gözlem + ödül normalizasyonu → PPO kararlılığı (sürekli kontrolde kritik)
train_env = DummyVecEnv([lambda: BifacialPVEnv()])
train_env = VecNormalize(train_env, norm_obs=True, norm_reward=True, clip_obs=10.0)
model = PPO('MlpPolicy', train_env, verbose=0, seed=SEED,
            learning_rate=3e-4, n_steps=2048, batch_size=64, n_epochs=10,
            gamma=0.99, gae_lambda=0.95, clip_range=0.2, ent_coef=0.01,
            policy_kwargs=dict(net_arch=[64, 64]))
model.learn(total_timesteps=TOTAL_TIMESTEPS, progress_bar=False)
print("  Eğitim tamam.")

# ==========================================
# 6. DEĞERLENDİRME — PPO politikası vs sabit tiltler
# ==========================================
print("PPO politikası tüm veri üzerinde değerlendiriliyor...")
# Eval ortamı: eğitimde öğrenilen gözlem-normalizasyonunu kullan, güncelleme kapalı
eval_env = DummyVecEnv([lambda: BifacialPVEnv()])
eval_env = VecNormalize(eval_env, norm_obs=True, norm_reward=False, training=False)
eval_env.obs_rms = train_env.obs_rms     # eğitim gözlem istatistiklerini kopyala
obs = eval_env.reset()
ppo_energy = 0.0
tilt_traj = np.full(n_day, np.nan)
while True:
    act, _ = model.predict(obs, deterministic=True)
    obs, rew, dones, infos = eval_env.step(act)   # VecEnv API (4-tuple)
    info = infos[0]
    if 'power' in info:
        ppo_energy += info['power']
        tilt_traj[info['step']] = info['tilt']
    if dones[0]:
        break

gain_vs_30  = (ppo_energy / e_30 - 1.0) * 100.0
gain_vs_opt = (ppo_energy / e_opt - 1.0) * 100.0

# Sonucu dışa aktar (enerji şelalesi entegrasyonu okur)
with open("ppo_result.json", "w", encoding="utf-8") as _f:
    json.dump({"gain_vs_30": float(gain_vs_30), "gain_vs_opt": float(gain_vs_opt),
               "opt_tilt": float(opt_tilt), "ceiling_vs_30": 4.89,
               "timesteps": TOTAL_TIMESTEPS}, _f, ensure_ascii=False, indent=2)

print(f"\n{'='*64}")
print("   PPO SONUÇLARI (Tez Tablo 4.6)")
print(f"{'='*64}")
print(f"Optimal sabit tilt        : {opt_tilt:.1f}°")
print(f"PPO enerji kazancı vs 30°  : {gain_vs_30:+.2f}%")
print(f"PPO enerji kazancı vs opt  : {gain_vs_opt:+.2f}%  (sabit-üstü takip katkısı)")
print(f"Tilt aralığı (PPO)         : {np.nanmin(tilt_traj):.1f}° – {np.nanmax(tilt_traj):.1f}°")
print(f"Mükemmel takip tavanı vs 30°: +4.89% (PPO bunun ne kadarına ulaştı: "
      f"{gain_vs_30/4.89*100:.0f}%)")

# ==========================================
# 7. GÖRSELLEŞTİRME
# ==========================================
fig, (axL, axR) = plt.subplots(1, 2, figsize=(15, 5.5))

# (a) Sabit-tilt enerji eğrisi + PPO
axL.plot(tilt_grid, [fixed_energy[t] for t in tilt_grid], 'o-', color='steelblue',
         label='Sabit tilt enerji proxy')
axL.axvline(opt_tilt, color='green', ls='--', label=f'Optimal sabit {opt_tilt:.0f}°')
axL.axhline(ppo_energy, color='crimson', ls='-', lw=1.5,
            label=f'PPO ({gain_vs_opt:+.2f}% vs opt)')
axL.set_xlabel('Tilt açısı (°)'); axL.set_ylabel('Yıllık enerji proxy')
axL.set_title('Sabit Tilt Sweep vs PPO'); axL.legend(); axL.grid(alpha=0.3)

# (b) Bir günün tilt dinamiği (örnek: yaz ortası açık gün)
# İlk 1 yıl içinde elev tepe günlerinden birini seç (~temmuz)
mask_day = (weather.index[day].month == 7) & (weather.index[day].day == 15) & \
           (weather.index[day].year == 2020)
idxs = np.where(mask_day)[0]
if len(idxs) > 3:
    axR.plot(hour_d[idxs], tilt_traj[idxs], 'r-o', label='PPO tilt')
    axR.plot(hour_d[idxs], elev_d[idxs], 'b--', alpha=0.6, label='Güneş yüksekliği (°)')
    axR.axhline(opt_tilt, color='green', ls=':', label=f'Optimal sabit {opt_tilt:.0f}°')
    axR.set_xlabel('Saat'); axR.set_ylabel('Açı (°)')
    axR.set_title('Gün-içi Tilt Dinamiği (15 Tem 2020)')
    axR.legend(); axR.grid(alpha=0.3)

plt.tight_layout()
plt.savefig("ppo_tracking_v7.png", dpi=150, bbox_inches='tight')
print("\nGrafik kaydedildi → ppo_tracking_v7.png")
