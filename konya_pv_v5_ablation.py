"""
Konya Karapınar 1 MWp GES — V5 Ablasyon: Model Progresyon Analizi
==================================================================
Tez Tablo 4.4 (Deep Learning Model Performance Progression) yeniden üretimi.

Amaç: nRMSE iyileşmesini iki eksende izole etmek —
  (A) MİMARİ katkısı : CNN-LSTM → Attention-CNN-LSTM (aynı 1-yıl veri)
  (B) VERİ  katkısı  : 1 yıl → 5 yıl (aynı Attention mimarisi)
  (C) FİZİK katkısı  : baseline → PINN kısıtı (aynı 5-yıl Attention)

4 model, SABİT test seti (2022) üzerinde adil karşılaştırma:
  1. CNN-LSTM            (1 yıl)   — temel
  2. Attention-CNN-LSTM  (1 yıl)   — +attention
  3. Attention-CNN-LSTM  (5 yıl)   — +veri
  4. PINN+Attention      (5 yıl)   — +fizik

Ölçek (x/y) yalnızca EĞİTİM verisine fit edilir → test sızıntısı yok.
"""

import os
import sys
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2'
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import r2_score, mean_absolute_error

import tensorflow as tf
from tensorflow.keras.models import Model
from tensorflow.keras.layers import (Input, Conv1D, Dropout, LSTM,
                                      MultiHeadAttention, LayerNormalization,
                                      Flatten, Dense)
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
from tensorflow.keras.optimizers import Adam

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

SEED = 42

# ==========================================
# 1. VERİ + ÖZELLİK MÜHENDİSLİĞİ (Tez 3.4.1)
# ==========================================
print("=" * 64)
print("   V5 ABLASYON: Model Progresyon Analizi (Tez Tablo 4.4)")
print("=" * 64)

df = pd.read_csv("konya_pinn_dataset.csv", index_col=0, parse_dates=True)
df['sin_hour']  = np.sin(2 * np.pi * df['hour']  / 24.0)
df['cos_hour']  = np.cos(2 * np.pi * df['hour']  / 24.0)
df['sin_month'] = np.sin(2 * np.pi * df['month'] / 12.0)
df['cos_month'] = np.cos(2 * np.pi * df['month'] / 12.0)

FEATURES = ['Gon', 'Grear', 'Tcell', 'albedo_dynamic',
            'sin_hour', 'cos_hour', 'sin_month', 'cos_month']
TARGET = 'P_bifacial'
WINDOW = 24

years = df.index.year
TRAIN_YEARS_5 = [2018, 2019, 2020, 2021]   # 5-yıllık eğitim (2022 test)
TRAIN_YEARS_1 = [2021]                      # 1-yıllık eğitim (en güncel yıl)
TEST_YEAR     = 2022

# Ölçekleyiciler YALNIZCA 5-yıl eğitim verisine fit (tüm modeller için ortak →
# nRMSE karşılaştırılabilir). Test (2022) fit'e girmez → sızıntı yok.
train_mask_5 = np.isin(years, TRAIN_YEARS_5)
x_scaler = MinMaxScaler().fit(df.loc[train_mask_5, FEATURES].values.astype('float32'))
y_scaler = MinMaxScaler().fit(df.loc[train_mask_5, [TARGET]].values.astype('float32'))

X_all = x_scaler.transform(df[FEATURES].values.astype('float32'))
y_all = y_scaler.transform(df[[TARGET]].values.astype('float32'))

def make_sequences_for_years(year_list):
    """Belirtilen yıllara ait satırlardan 24-saat kayan pencere üret (yıl-içi)."""
    mask = np.isin(years, year_list)
    Xb, yb = X_all[mask], y_all[mask]
    Xs, ys = [], []
    for i in range(len(Xb) - WINDOW):
        Xs.append(Xb[i:i + WINDOW]); ys.append(yb[i + WINDOW])
    return np.array(Xs, dtype='float32'), np.array(ys, dtype='float32')

X_test,  y_test  = make_sequences_for_years([TEST_YEAR])
X_tr5,   y_tr5   = make_sequences_for_years(TRAIN_YEARS_5)
X_tr1,   y_tr1   = make_sequences_for_years(TRAIN_YEARS_1)
print(f"\nEğitim 1-yıl: {X_tr1.shape[0]:,}  |  Eğitim 5-yıl: {X_tr5.shape[0]:,}  |  "
      f"Test (2022): {X_test.shape[0]:,}")

# ==========================================
# 2. MİMARİLER
# ==========================================
def build_cnn_lstm(input_shape):
    """Saf CNN-LSTM (attention YOK) — son LSTM final durumu döndürür (Tez v1)."""
    inputs = Input(shape=input_shape)
    x = Conv1D(64, 3, activation='relu', padding='same')(inputs)
    x = Conv1D(32, 3, activation='relu', padding='same')(x)
    x = Dropout(0.2)(x)
    x = LSTM(64, return_sequences=True)(x)
    x = Dropout(0.2)(x)
    x = LSTM(32, return_sequences=False)(x)        # final durum (attention yok)
    x = Dense(32, activation='relu')(x)
    x = Dropout(0.1)(x)
    return Model(inputs, Dense(1, activation='linear')(x))

def build_attention_cnn_lstm(input_shape):
    """Attention-CNN-LSTM (Tez 3.4.2 / Ek A.3)."""
    inputs = Input(shape=input_shape)
    x = Conv1D(64, 3, activation='relu', padding='same')(inputs)
    x = Conv1D(32, 3, activation='relu', padding='same')(x)
    x = Dropout(0.2)(x)
    x = LSTM(64, return_sequences=True)(x)
    x = Dropout(0.2)(x)
    x = LSTM(32, return_sequences=True)(x)
    attn = MultiHeadAttention(num_heads=8, key_dim=16)(x, x)
    x = LayerNormalization()(x + attn)
    x = Flatten()(x)
    x = Dense(32, activation='relu')(x)
    x = Dropout(0.1)(x)
    return Model(inputs, Dense(1, activation='linear')(x))

def pinn_loss(lambda_p=0.1):
    def loss(y_true, y_pred):
        mse     = tf.reduce_mean(tf.square(y_true - y_pred))
        neg_pen = tf.reduce_mean(tf.square(tf.nn.relu(-y_pred)))
        lim_pen = tf.reduce_mean(tf.square(tf.nn.relu(y_pred - 1.0)))
        return mse + lambda_p * (neg_pen + lim_pen)
    return loss

# ==========================================
# 3. EĞİT & DEĞERLENDİR
# ==========================================
def run(tag, builder, X_tr, y_tr, loss_fn='mse'):
    tf.keras.utils.set_random_seed(SEED)   # her model özdeş başlangıç → adil
    print(f"\n{'─'*64}\n  {tag}  (eğitim örneği: {X_tr.shape[0]:,})\n{'─'*64}")
    model = builder((WINDOW, len(FEATURES)))
    model.compile(optimizer=Adam(1e-3), loss=loss_fn, metrics=['mae'])
    cbs = [EarlyStopping('val_loss', patience=15, restore_best_weights=True),
           ReduceLROnPlateau('val_loss', factor=0.5, patience=7, min_lr=1e-6)]
    model.fit(X_tr, y_tr, validation_split=0.20, epochs=100, batch_size=64,
              callbacks=cbs, verbose=2)

    y_pred_s = model.predict(X_test, verbose=0)
    nrmse = float(np.sqrt(np.mean((y_test - y_pred_s) ** 2))) * 100.0
    y_true_w = y_scaler.inverse_transform(y_test)
    y_pred_w = y_scaler.inverse_transform(y_pred_s)
    r2  = r2_score(y_true_w, y_pred_w)
    mae = mean_absolute_error(y_true_w, y_pred_w)
    n_neg = int(np.sum(y_pred_s < 0.0))
    n_params = model.count_params()
    print(f"  → nRMSE={nrmse:.2f}%  R²={r2:.4f}  MAE={mae:.1f}W  "
          f"negatif={n_neg}  param={n_params:,}")
    return dict(tag=tag, nrmse=nrmse, r2=r2, mae=mae, n_neg=n_neg, params=n_params)

results = []
results.append(run("1. CNN-LSTM            (1 yıl)", build_cnn_lstm,           X_tr1, y_tr1))
results.append(run("2. Attention-CNN-LSTM  (1 yıl)", build_attention_cnn_lstm, X_tr1, y_tr1))
results.append(run("3. Attention-CNN-LSTM  (5 yıl)", build_attention_cnn_lstm, X_tr5, y_tr5))
results.append(run("4. PINN+Attention      (5 yıl)", build_attention_cnn_lstm, X_tr5, y_tr5,
                   loss_fn=pinn_loss(0.1)))

# ==========================================
# 4. ÖZET TABLO + KATKI İZOLASYONU (Tez Tablo 4.4)
# ==========================================
print(f"\n{'='*64}")
print("   MODEL PROGRESYON ANALİZİ (Tez Tablo 4.4)")
print(f"{'='*64}")
print(f"{'Model':<34}{'nRMSE%':>8}{'R²':>9}{'MAE(W)':>9}{'param':>9}")
print("─" * 69)
for r in results:
    print(f"{r['tag']:<34}{r['nrmse']:>8.2f}{r['r2']:>9.4f}{r['mae']:>9.1f}{r['params']:>9,}")
print("─" * 69)

d_arch = results[0]['nrmse'] - results[1]['nrmse']   # 1→2: mimari (1 yıl)
d_data = results[1]['nrmse'] - results[2]['nrmse']   # 2→3: veri
d_phys = results[2]['nrmse'] - results[3]['nrmse']   # 3→4: fizik
print(f"Katkı izolasyonu (nRMSE düşüşü, pp):")
print(f"  (A) Mimari  CNN-LSTM → +Attention (1 yıl) : {d_arch:+.2f} pp")
print(f"  (B) Veri    1 yıl → 5 yıl (Attention)     : {d_data:+.2f} pp")
print(f"  (C) Fizik   baseline → +PINN (5 yıl)      : {d_phys:+.2f} pp")
winner = "VERİ" if d_data > d_arch else "MİMARİ"
print(f"  → Baskın iyileştirme ekseni: {winner}  "
      f"(tez bulgusu: VERİ; {d_data:.2f} vs {d_arch:.2f} pp)")

# ==========================================
# 5. GÖRSELLEŞTİRME
# ==========================================
fig, (axL, axR) = plt.subplots(1, 2, figsize=(15, 5.5))
tags_short = ['CNN-LSTM\n(1 yıl)', 'Attention\n(1 yıl)', 'Attention\n(5 yıl)', 'PINN+Attn\n(5 yıl)']
nrmses = [r['nrmse'] for r in results]
r2s    = [r['r2'] for r in results]
colors = ['#9e9e9e', '#ff9800', '#2196f3', '#4caf50']

bars = axL.bar(range(4), nrmses, color=colors, edgecolor='black', linewidth=0.8)
for i, (b, v) in enumerate(zip(bars, nrmses)):
    axL.text(b.get_x()+b.get_width()/2, v+0.12, f"{v:.2f}%", ha='center',
             va='bottom', fontweight='bold')
axL.set_xticks(range(4)); axL.set_xticklabels(tags_short)
axL.set_ylabel("nRMSE (%)"); axL.set_title("Model Progresyonu — nRMSE (düşük = iyi)")
axL.grid(axis='y', alpha=0.3)
top = max(nrmses)
axL.set_ylim(0, top + 2.6)   # katkı bracket'leri için tepe boşluğu

# Katkı bracket'leri (barların ÜSTÜNDE, çakışmasız)
def _bracket(ax, x0, x1, y, text, color):
    ax.plot([x0, x0, x1, x1], [y - 0.18, y, y, y - 0.18],
            color=color, lw=1.4, clip_on=False)
    ax.text((x0 + x1) / 2, y + 0.08, text, ha='center', va='bottom',
            color=color, fontweight='bold', fontsize=9.5)

yb = top + 0.9
_bracket(axL, 0, 1, yb, f"Mimari {d_arch:+.2f}pp", '#ff9800')
_bracket(axL, 1, 2, yb, f"Veri {d_data:+.2f}pp",   '#2196f3')
_bracket(axL, 2, 3, yb, f"Fizik {d_phys:+.2f}pp",  '#4caf50')

axR.bar(range(4), r2s, color=colors, edgecolor='black', linewidth=0.8)
for i, v in enumerate(r2s):
    axR.text(i, v+0.005, f"{v:.3f}", ha='center', fontweight='bold')
axR.set_xticks(range(4)); axR.set_xticklabels(tags_short)
axR.set_ylabel("R²"); axR.set_title("Model Progresyonu — R² (yüksek = iyi)")
axR.set_ylim(0, 1.0); axR.grid(axis='y', alpha=0.3)

plt.tight_layout()
plt.savefig("ablation_progression_v5.png", dpi=150, bbox_inches='tight')
print("\nGrafik kaydedildi → ablation_progression_v5.png")
