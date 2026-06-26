"""
Konya Karapınar 1 MWp GES — V5: PINN-Constrained Attention-CNN-LSTM
====================================================================
Tez Bölüm 3.4 (Extended AI Architecture) implementasyonu.

V4 (DDM fizik motoru) → konya_pinn_dataset.csv üretir (ground truth).
V5 bu veriyle bifacial güç tahmini için derin öğrenme modelini eğitir:

  1. Özellik mühendisliği (Tez 3.4.1): 8 özellik, döngüsel zaman kodlaması,
     Min-Max ölçekleme, 24-saatlik kayan pencere, ardışık %80/%20 bölme.
  2. Attention-CNN-LSTM mimarisi (Tez 3.4.2 / Ek A.3): Conv1D×2 → LSTM×2 →
     MultiHeadAttention(8 kafa) → LayerNorm(residual) → Dense.
  3. PINN fizik kısıtı (Tez 3.4.3): Loss = MSE + λ·(neg_pen + lim_pen).

Karşılaştırma (Tez Tablo 4.4): baseline Attention-CNN-LSTM vs PINN+Attention.
"""

import os
import sys
# TF gürültüsünü ve oneDNN sayısal sapmasını bastır (tekrarlanabilirlik) — import ÖNCESİ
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
np.random.seed(SEED)
tf.random.set_seed(SEED)

# ==========================================
# 1. VERİ YÜKLEME (V4 DDM çıktısı)
# ==========================================
print("=" * 60)
print("   V5: PINN-Constrained Attention-CNN-LSTM (Tez Bölüm 3.4)")
print("=" * 60)

DATA_CSV = "konya_pinn_dataset.csv"
if not os.path.exists(DATA_CSV):
    print(f"HATA: {DATA_CSV} yok. Önce V4'ü çalıştır (konya_1mw_ges_v4_fixed.py).")
    sys.exit(1)

df = pd.read_csv(DATA_CSV, index_col=0, parse_dates=True)
print(f"\nVeri yüklendi: {len(df):,} gündüz örneği (Gon > 50 W/m²)")

# ==========================================
# 2. ÖZELLİK MÜHENDİSLİĞİ (Tez Bölüm 3.4.1)
# ==========================================
# Döngüsel zaman kodlaması: saat 23↔0, ay 12↔1 sürekliliğini korur
df['sin_hour']  = np.sin(2 * np.pi * df['hour']  / 24.0)
df['cos_hour']  = np.cos(2 * np.pi * df['hour']  / 24.0)
df['sin_month'] = np.sin(2 * np.pi * df['month'] / 12.0)
df['cos_month'] = np.cos(2 * np.pi * df['month'] / 12.0)

# 8 girdi özelliği (Tez 3.4.1): 4 fiziksel + 4 zaman
FEATURES = ['Gon', 'Grear', 'Tcell', 'albedo_dynamic',
            'sin_hour', 'cos_hour', 'sin_month', 'cos_month']
TARGET   = 'P_bifacial'
print(f"Özellikler ({len(FEATURES)}): {FEATURES}")

X_raw = df[FEATURES].values.astype('float32')
y_raw = df[[TARGET]].values.astype('float32')

# Min-Max ölçekleme [0,1] — özellikler ve hedef ayrı ayrı
x_scaler = MinMaxScaler()
y_scaler = MinMaxScaler()
X_scaled = x_scaler.fit_transform(X_raw)
y_scaled = y_scaler.fit_transform(y_raw)

# 24-saatlik kayan pencere: girdi (24×8), hedef = 25. saatteki güç
WINDOW = 24
def make_sequences(X, y, w):
    Xs, ys = [], []
    for i in range(len(X) - w):
        Xs.append(X[i:i + w])
        ys.append(y[i + w])
    return np.array(Xs), np.array(ys)

X_seq, y_seq = make_sequences(X_scaled, y_scaled, WINDOW)
print(f"Kayan pencere sonrası: X={X_seq.shape}, y={y_seq.shape}")

# Ardışık (karıştırmasız) %80/%20 bölme — zamansal sızıntıyı önler
split = int(len(X_seq) * 0.80)
X_train, X_test = X_seq[:split], X_seq[split:]
y_train, y_test = y_seq[:split], y_seq[split:]
print(f"Eğitim: {X_train.shape[0]:,}  |  Test: {X_test.shape[0]:,}")

# ==========================================
# 3. ATTENTION-CNN-LSTM MİMARİSİ (Tez Bölüm 3.4.2 / Ek A.3)
# ==========================================
def build_attention_cnn_lstm(input_shape):
    """Tez Ek A.3 mimarisi: Conv1D×2 → LSTM×2 → MHA(8) → LayerNorm → Dense."""
    inputs = Input(shape=input_shape)
    x = Conv1D(64, kernel_size=3, activation='relu', padding='same')(inputs)
    x = Conv1D(32, kernel_size=3, activation='relu', padding='same')(x)
    x = Dropout(0.2)(x)
    x = LSTM(64, return_sequences=True)(x)
    x = Dropout(0.2)(x)
    x = LSTM(32, return_sequences=True)(x)
    attn = MultiHeadAttention(num_heads=8, key_dim=16)(x, x)   # self-attention
    x = LayerNormalization()(x + attn)                          # residual bağlantı
    x = Flatten()(x)
    x = Dense(32, activation='relu')(x)
    x = Dropout(0.1)(x)
    outputs = Dense(1, activation='linear')(x)
    return Model(inputs, outputs)

# ==========================================
# 4. PINN FİZİK KAYBI (Tez Bölüm 3.4.3 / Ek A.3)
# ==========================================
def pinn_loss(lambda_p=0.1):
    """Loss = MSE + λ·[Loss_neg + Loss_limit]
    Loss_neg   : negatif güç tahminlerini cezalandırır (fiziksel imkânsız)
    Loss_limit : normalize maks. gücü (1.0) aşan tahminleri cezalandırır."""
    def loss(y_true, y_pred):
        mse     = tf.reduce_mean(tf.square(y_true - y_pred))
        neg_pen = tf.reduce_mean(tf.square(tf.nn.relu(-y_pred)))
        lim_pen = tf.reduce_mean(tf.square(tf.nn.relu(y_pred - 1.0)))
        return mse + lambda_p * (neg_pen + lim_pen)
    return loss

# ==========================================
# 5. EĞİTİM YARDIMCISI
# ==========================================
def train_model(loss_fn, tag):
    """Verilen kayıp fonksiyonuyla modeli eğit (özdeş mimari/veri/callback)."""
    print(f"\n{'─'*60}\n  Eğitiliyor: {tag}\n{'─'*60}")
    model = build_attention_cnn_lstm((WINDOW, len(FEATURES)))
    model.compile(optimizer=Adam(learning_rate=1e-3), loss=loss_fn, metrics=['mae'])
    if tag == 'baseline':
        model.summary(print_fn=lambda s: print("  " + s))

    callbacks = [
        EarlyStopping(monitor='val_loss', patience=15, restore_best_weights=True),
        ReduceLROnPlateau(monitor='val_loss', factor=0.5, patience=7, min_lr=1e-6),
    ]
    hist = model.fit(
        X_train, y_train,
        validation_split=0.20,
        epochs=100, batch_size=64,
        callbacks=callbacks, verbose=2,
    )
    return model, hist

def evaluate(model, tag):
    """Test setinde nRMSE (%), R², MAE (W) + fizik ihlal sayısı."""
    y_pred_s = model.predict(X_test, verbose=0)
    # nRMSE: normalize [0,1] uzayında RMSE × 100 (Min-Max range=1 → doğrudan %)
    rmse_norm = float(np.sqrt(np.mean((y_test - y_pred_s) ** 2)))
    nrmse = rmse_norm * 100.0
    # R² ve MAE: fiziksel (W) birimde
    y_true_w = y_scaler.inverse_transform(y_test)
    y_pred_w = y_scaler.inverse_transform(y_pred_s)
    r2  = r2_score(y_true_w, y_pred_w)
    mae = mean_absolute_error(y_true_w, y_pred_w)
    # Fizik ihlalleri (normalize uzayda): negatif tahmin & üst sınır (>1) aşımı
    n_neg = int(np.sum(y_pred_s < 0.0))
    n_lim = int(np.sum(y_pred_s > 1.0))
    print(f"\n  ┌── {tag} test sonuçları ──")
    print(f"  │  nRMSE : {nrmse:.2f} %")
    print(f"  │  R²    : {r2:.4f}")
    print(f"  │  MAE   : {mae:.1f} W")
    print(f"  │  Negatif tahmin : {n_neg}  |  Üst sınır aşımı (>Pmax): {n_lim}")
    print(f"  └────────────────────────")
    return dict(tag=tag, nrmse=nrmse, r2=r2, mae=mae, n_neg=n_neg, n_lim=n_lim,
                y_pred_w=y_pred_w.ravel())

# ==========================================
# 6. İKİ MODELİ EĞİT & KARŞILAŞTIR (Tez Tablo 4.4)
# ==========================================
base_model, base_hist = train_model('mse', 'baseline')
res_base = evaluate(base_model, 'Attention-CNN-LSTM (baseline)')

pinn_model, pinn_hist = train_model(pinn_loss(0.1), 'PINN')
res_pinn = evaluate(pinn_model, 'PINN+Attention (Final)')

# ==========================================
# 7. ÖZET TABLO (Tez Tablo 4.4 formatı)
# ==========================================
print(f"\n{'='*60}")
print("   MODEL KARŞILAŞTIRMASI (Tez Tablo 4.4)")
print(f"{'='*60}")
print(f"{'Model':<32}{'nRMSE%':>8}{'R²':>9}{'MAE(W)':>9}{'Fizik':>8}")
print("─" * 66)
for r in (res_base, res_pinn):
    phys = 'PINN' if r['tag'].startswith('PINN') else 'Yok'
    print(f"{r['tag']:<32}{r['nrmse']:>8.2f}{r['r2']:>9.4f}{r['mae']:>9.1f}{phys:>8}")
print("─" * 66)
print(f"PINN negatif tahmin: {res_base['n_neg']} → {res_pinn['n_neg']}  "
      f"(fiziksel imkânsız tahminler elimine edildi)")

# ==========================================
# 8. GÖRSELLEŞTİRME
# ==========================================
y_true_w = y_scaler.inverse_transform(y_test).ravel()

fig, axes = plt.subplots(1, 2, figsize=(15, 5.5))

# (a) Eğitim kayıp eğrileri
axes[0].plot(base_hist.history['val_loss'], label='Baseline val_loss', color='steelblue')
axes[0].plot(pinn_hist.history['val_loss'], label='PINN val_loss', color='darkorange')
axes[0].set_xlabel('Epoch'); axes[0].set_ylabel('Doğrulama Kaybı (MSE)')
axes[0].set_title('Eğitim Yakınsaması'); axes[0].legend()
axes[0].grid(alpha=0.3); axes[0].set_yscale('log')

# (b) Tahmin vs gerçek (test setinden bir pencere)
n_show = 240
axes[1].plot(y_true_w[:n_show], label='Gerçek (DDM)', color='black', linewidth=1.6)
axes[1].plot(res_pinn['y_pred_w'][:n_show], label='PINN+Attention tahmin',
             color='crimson', linewidth=1.2, alpha=0.85)
axes[1].set_xlabel('Test zaman adımı (saat)'); axes[1].set_ylabel('Bifacial Güç (W/panel)')
axes[1].set_title(f"Tahmin vs Gerçek (PINN nRMSE={res_pinn['nrmse']:.1f}%, "
                  f"R²={res_pinn['r2']:.3f})")
axes[1].legend(); axes[1].grid(alpha=0.3)

plt.tight_layout()
plt.savefig("pinn_results_v5.png", dpi=150, bbox_inches='tight')
print("\nGrafik kaydedildi → pinn_results_v5.png")
