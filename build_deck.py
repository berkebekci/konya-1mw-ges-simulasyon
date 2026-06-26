# -*- coding: utf-8 -*-
"""Konya Karapınar 1 MWp Bifacial GES — sunum destesi (python-pptx)."""
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image

# --- Palet (solar/tech) ---
NAVY  = RGBColor(0x0E, 0x2A, 0x47)
AMBER = RGBColor(0xF4, 0xA8, 0x2C)
TEAL  = RGBColor(0x1B, 0x99, 0x8B)
RED   = RGBColor(0xC0, 0x39, 0x2B)
GREEN = RGBColor(0x2E, 0x7D, 0x32)
TEXT  = RGBColor(0x1F, 0x2A, 0x37)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT = RGBColor(0xF7, 0xF9, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CARD  = RGBColor(0xEE, 0xF3, 0xF9)
NAVY2 = RGBColor(0x16, 0x39, 0x5E)

HEAD = "Cambria"
BODY = "Calibri"

prs = Presentation()
prs.slide_width  = Inches(13.333)
prs.slide_height = Inches(7.5)
SW, SH = 13.333, 7.5
BLANK = prs.slide_layouts[6]


def slide(bg=WHITE):
    s = prs.slides.add_slide(BLANK)
    r = s.background.fill; r.solid(); r.fore_color.rgb = bg
    return s

def tb(s, x, y, w, h, runs, size=16, color=TEXT, bold=False, italic=False,
       align=PP_ALIGN.LEFT, font=BODY, anchor=MSO_ANCHOR.TOP, line=1.0, space=4):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    if isinstance(runs, str):
        runs = [(runs, {})]
    first = True
    for text, opt in runs:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = opt.get('align', align)
        p.line_spacing = opt.get('line', line)
        p.space_after = Pt(opt.get('space', space))
        r = p.add_run(); r.text = text
        f = r.font
        f.size = Pt(opt.get('size', size)); f.name = opt.get('font', font)
        f.bold = opt.get('bold', bold); f.italic = opt.get('italic', italic)
        f.color.rgb = opt.get('color', color)
    return box

def rrect(s, x, y, w, h, fill=CARD, lncolor=None, lnw=0.75, rad=0.08):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb = fill
    if lncolor is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = lncolor; sh.line.width = Pt(lnw)
    sh.shadow.inherit = False
    try:
        sh.adjustments[0] = rad
    except Exception:
        pass
    return sh

def circle(s, x, y, d, fill, txt=None, tcolor=WHITE, tsize=16):
    sh = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    sh.fill.solid(); sh.fill.fore_color.rgb = fill; sh.line.fill.background()
    sh.shadow.inherit = False
    if txt is not None:
        tf = sh.text_frame; tf.margin_left=0; tf.margin_right=0; tf.margin_top=0; tf.margin_bottom=0
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = txt; r.font.size = Pt(tsize); r.font.bold=True
        r.font.color.rgb = tcolor; r.font.name = BODY
    return sh

def img_fit(s, path, x, y, w, h):
    iw, ih = Image.open(path).size
    ar = iw/ih; bar = w/h
    if ar > bar:
        nw = w; nh = w/ar
    else:
        nh = h; nw = h*ar
    s.shapes.add_picture(path, Inches(x+(w-nw)/2), Inches(y+(h-nh)/2), Inches(nw), Inches(nh))

def section_num(s, n):
    circle(s, 0.55, 0.5, 0.62, AMBER, str(n), NAVY, 22)

def title(s, t, color=NAVY, x=1.35):
    tb(s, x, 0.5, SW-x-0.6, 0.85, t, size=30, color=color, bold=True, font=HEAD,
       anchor=MSO_ANCHOR.MIDDLE)

def stat(s, x, y, w, value, label, vcolor=NAVY):
    tb(s, x, y, w, 0.9, value, size=46, color=vcolor, bold=True, font=HEAD,
       align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    tb(s, x, y+0.92, w, 0.5, label, size=13, color=MUTED, align=PP_ALIGN.CENTER, line=1.0)

# =========================================================
# SLAYT 1 — Başlık
# =========================================================
s = slide(NAVY)
circle(s, 10.7, -1.3, 3.4, NAVY2)
circle(s, 11.6, 0.2, 1.5, AMBER)
tb(s, 1.0, 2.25, 9.6, 1.7,
   [("Konya Karapınar 1 MWp", {'size':40,'bold':True,'color':WHITE,'font':HEAD,'space':2}),
    ("Bifacial Güneş Santrali", {'size':40,'bold':True,'color':AMBER,'font':HEAD})],
   font=HEAD)
tb(s, 1.0, 4.15, 10.5, 0.6, "Çift Diyot Modeli (DDM) Tabanlı Fiziksel Enerji Simülasyonu",
   size=20, color=RGBColor(0xCA,0xDC,0xFC))
tb(s, 1.0, 4.8, 10.5, 0.5, "Gölge kayıpları dahil · bankable analizli · 5 yıllık PVGIS verisi",
   size=14, color=RGBColor(0x9F,0xB3,0xD1), italic=True)
tb(s, 1.0, 6.4, 8, 0.5, [("Berke Bekçi", {'size':15,'bold':True,'color':WHITE}),
                          ("   |   Haziran 2026", {'size':15,'color':RGBColor(0x9F,0xB3,0xD1)})])
s.notes_slide.notes_text_frame.text = ("Açılış: 1 MWp bifacial santralin fizik-doğru simülasyonu. "
    "Vurgu: DDM fizik motoru, gölge kayıpları dahil, ve bankable analiz.")

# =========================================================
# SLAYT 2 — Proje Özeti (stat callouts)
# =========================================================
s = slide(LIGHT)
section_num(s, 1); title(s, "Proje Özeti")
tb(s, 1.35, 1.45, 10.8, 0.6,
   "1 MWp çift-yüzeyli santralin, çift diyot modeliyle saatlik enerji üretimi — "
   "5 yıllık (2018–2022) PVGIS verisi üzerinde.", size=15, color=TEXT)
cards = [("2006", "MWh/yıl — P50 üretim", NAVY),
         ("%87.3", "Performans Oranı (PR)", TEAL),
         ("1.06", "MWp DC kapasite", NAVY),
         ("+%10", "Bifacial arka yüz kazancı", AMBER)]
cw = 2.78; gap = 0.32; x0 = (SW - (4*cw + 3*gap))/2
for i,(v,l,c) in enumerate(cards):
    x = x0 + i*(cw+gap)
    rrect(s, x, 2.45, cw, 2.4, WHITE, lncolor=RGBColor(0xDD,0xE5,0xEF))
    stat(s, x, 2.95, cw, v, l, c)
tb(s, 1.35, 5.4, 10.8, 1.2,
   [("Seçilen modül: ", {'bold':True,'size':14}),
    ("Sunpreme SNPM-GxB-510 (510 W HJT bifacial, 96 hücre).  ", {'size':14}),
    ("Dizilim: ", {'bold':True,'size':14}),
    ("2-up portre, 30° eğim, GCR 0.40.", {'size':14})], color=TEXT)
s.notes_slide.notes_text_frame.text = ("Dört ana sayı: P50 2006 MWh, PR %87.3, 1.06 MWp, bifacial +%10. "
    "PR bandı (%82-90) içinde — fiziksel olarak gerçekçi.")

# =========================================================
# SLAYT 3 — Saha & Sistem
# =========================================================
s = slide(WHITE)
section_num(s, 2); title(s, "Saha ve Sistem Tasarımı")
rrect(s, 1.0, 1.6, 5.7, 5.1, CARD)
tb(s, 1.4, 1.85, 5.0, 0.5, "Saha", size=20, color=NAVY, bold=True, font=HEAD)
site = [("Konum", "Konya / Karapınar"),
        ("Koordinat", "38.15° N, 33.72° E"),
        ("Zaman dilimi", "Etc/GMT-3"),
        ("Veri kaynağı", "PVGIS-SARAH, 2018–2022"),
        ("Yıllık GHI", "1835 kWh/m²"),
        ("Arazi", "Düz ova (ufuk gölgesi ~0)")]
y = 2.5
for k,v in site:
    tb(s, 1.4, y, 2.2, 0.4, k, size=13.5, color=MUTED, bold=True)
    tb(s, 3.5, y, 3.0, 0.4, v, size=13.5, color=TEXT)
    y += 0.66
rrect(s, 6.95, 1.6, 5.4, 5.1, NAVY)
tb(s, 7.35, 1.85, 4.6, 0.5, "Sistem", size=20, color=AMBER, bold=True, font=HEAD)
sys = [("Modül", "Sunpreme 510 W HJT bifacial"),
       ("Panel sayısı", "2080  (26 × 80 string)"),
       ("DC kapasite", "1.061 MWp"),
       ("Dizilim", "2-up portre, kolektör 3.96 m"),
       ("Eğim / Azimut", "30° / 180° (güney)"),
       ("GCR / Pitch", "0.40 / 10 m")]
y = 2.5
for k,v in sys:
    tb(s, 7.35, y, 2.2, 0.4, k, size=13.5, color=RGBColor(0x9F,0xB3,0xD1), bold=True)
    tb(s, 9.45, y, 2.9, 0.4, v, size=13.5, color=WHITE)
    y += 0.66
s.notes_slide.notes_text_frame.text = ("Saha: Konya Karapınar, yüksek ışınımlı düz ova — bifacial için ideal. "
    "Sistem: 2080 modül, geometri modülden TÜRETİLDİ (GCR varsayılmadı).")

# =========================================================
# SLAYT 4 — Metodoloji (akış)
# =========================================================
s = slide(LIGHT)
section_num(s, 3); title(s, "Metodoloji — Fizik Motoru Akışı")
steps = [("1","PVGIS Verisi","5 yıllık saatlik\nDNI/GHI/DHI"),
         ("2","DDM Çıkarımı","7-param Bootstrap\nL-BFGS-B"),
         ("3","Bifacial Optik","infinite_sheds +\ndinamik albedo"),
         ("4","Gölge Ayrıştırma","beam+difüz+\nelektriksel"),
         ("5","DDM Güç","I-V çözüm +\nLUT interpolasyon"),
         ("6","Kayıp Ağacı","GHI → AC,\nP50/P90")]
bw, bh, gx, gy = 3.6, 1.95, 0.45, 0.5
x0 = (SW - (3*bw + 2*gx))/2
for i,(n,t,d) in enumerate(steps):
    col = i % 3; row = i // 3
    x = x0 + col*(bw+gx); yy = 1.75 + row*(bh+gy)
    rrect(s, x, yy, bw, bh, WHITE, lncolor=RGBColor(0xDD,0xE5,0xEF))
    circle(s, x+0.25, yy+0.28, 0.55, AMBER if row==0 else TEAL, n, WHITE, 18)
    tb(s, x+0.95, yy+0.32, bw-1.1, 0.5, t, size=16, color=NAVY, bold=True, font=HEAD)
    tb(s, x+0.95, yy+0.92, bw-1.1, 0.9,
       [(d.split('\n')[0], {'size':12,'color':MUTED,'space':0}),
        (d.split('\n')[1], {'size':12,'color':MUTED})])
s.notes_slide.notes_text_frame.text = ("Altı adımlı boru hattı. 1-2 elektriksel model (DDM), 3-4 optik+gölge, "
    "5-6 güç ve kayıp ağacı. Her adım bir öncekinin üzerine inşa.")

# =========================================================
# SLAYT 5 — DDM
# =========================================================
s = slide(WHITE)
section_num(s, 4); title(s, "Çift Diyot Modeli (DDM) — Çekirdek")
tb(s, 1.0, 1.55, 5.7, 4.6,
   [("Neden DDM?", {'size':17,'bold':True,'color':NAVY,'font':HEAD,'space':6}),
    ("SDM tek idealite faktörüyle difüzyon ve rekombinasyonu birleştirir; "
     "düşük ışınımda hata yapar. DDM bu iki mekanizmayı AYIRIR.", {'size':14,'space':10}),
    ("Çıkarım yöntemi (Tifidat 2024):", {'size':17,'bold':True,'color':NAVY,'font':HEAD,'space':6}),
    ("• 7 parametre serbest, SDM'den bootstrap başlangıç", {'size':13.5,'space':3}),
    ("• Io₁/Io₂ log₁₀ uzayında (Jacobian koşullandırma)", {'size':13.5,'space':3}),
    ("• 5 ışınım × 10 I-V = 50 referans nokta", {'size':13.5,'space':3}),
    ("• minimize (L-BFGS-B), termal kalibrasyon (Eg)", {'size':13.5})], color=TEXT)
rrect(s, 7.0, 1.55, 5.35, 4.65, CARD)
tb(s, 7.35, 1.75, 4.6, 0.45, "Çözülen DDM parametreleri", size=16, color=NAVY, bold=True, font=HEAD)
rows = [("Iph","9.40 A"),("Io₁","3.24 × 10⁻¹³ A"),("Io₂","3.24 × 10⁻¹² A"),
        ("Io₂/Io₁","10  (HJT pasivasyonu ✓)"),("n₁ / n₂","0.98 / 2.00"),
        ("Rs / Rsh","1.14 Ω / 1193 Ω"),("Fit RMSE","1.70 × 10⁻⁵ A")]
y = 2.35
for k,v in rows:
    tb(s, 7.35, y, 1.7, 0.38, k, size=13.5, color=MUTED, bold=True)
    tb(s, 9.05, y, 3.3, 0.38, v, size=13.5, color=TEXT)
    y += 0.5
rrect(s, 7.35, 5.85, 4.65, 0.62, NAVY)
tb(s, 7.35, 5.85, 4.65, 0.62, "DDM @ STC = 510.0 W  =  isim plakası ✓",
   size=15, color=AMBER, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
s.notes_slide.notes_text_frame.text = ("DDM projenin kalbi. Io2/Io1=10 HJT modülünün düşük rekombinasyonunu doğru yansıtır. "
    "DDM@STC tam 510 W — datasheet ile eşleşme, modelin doğruluğunun kanıtı.")

# =========================================================
# SLAYT 6 — Bifacial
# =========================================================
s = slide(LIGHT)
section_num(s, 5); title(s, "Bifacial Optik ve Dinamik Albedo")
tb(s, 1.35, 1.5, 10.8, 0.9,
   [("pvlib ", {'size':14,'bold':True}),
    ("infinite_sheds modeliyle ön+arka yüz ışınımı; arka yüz, zeminden yansıyan "
     "ışınımı dinamik albedo ile yakalar.", {'size':14})], color=TEXT)
cards = [("ρ(α)=0.25·(1+0.3e^−α/30)", "Dinamik albedo (Su 2024)\ndüşük güneşte artar", TEAL),
         ("2167", "kWh/m²/yıl POA\n(ön + arka, finite)", NAVY),
         ("+%10.3", "Bifacial arka yüz kazancı\n(φ = 0.70)", AMBER)]
cw=3.6; gap=0.45; x0=(SW-(3*cw+2*gap))/2
for i,(v,l,c) in enumerate(cards):
    x=x0+i*(cw+gap)
    rrect(s, x, 2.7, cw, 2.6, WHITE, lncolor=RGBColor(0xDD,0xE5,0xEF))
    sz = 20 if i==0 else 40
    tb(s, x+0.15, 3.05, cw-0.3, 1.0, v, size=sz, color=c, bold=True, font=HEAD,
       align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    parts=l.split('\n')
    tb(s, x+0.15, 4.15, cw-0.3, 0.9,
       [(parts[0],{'size':13,'color':MUTED,'align':PP_ALIGN.CENTER,'space':0}),
        (parts[1],{'size':13,'color':MUTED,'align':PP_ALIGN.CENTER})])
tb(s, 1.35, 5.7, 10.8, 0.8,
   "Hücre sıcaklığı Ross modeliyle; DDM güç, kalibre edilmiş sıcaklık katsayısıyla "
   "(γ = −0.30 %/°C, datasheet) hesaplanır.", size=13.5, color=MUTED, italic=True)
s.notes_slide.notes_text_frame.text = ("Bifacial kazanç Konya kuru toprağı için +%10. Dinamik albedo düşük güneşte "
    "artar (Fresnel). Arka yüz toplam enerjinin ~%9'u.")

# =========================================================
# SLAYT 7 — Gölge (GCR figürü)
# =========================================================
s = slide(WHITE)
section_num(s, 6); title(s, "Gölge Kayıpları — 4 Mekanizmalı Ayrıştırma")
mechs = [("A","Beam (direkt) sıra-arası","%0.05", MUTED),
         ("B","Difüz + view-factor masking","%2.03", NAVY),
         ("C","Elektriksel mismatch (Martinez)","%0.06", RED),
         ("D","Ufuk / uzak gölge (düz ova)","%0.00", MUTED)]
y=1.65
for n,t,v,c in mechs:
    circle(s, 1.0, y, 0.42, TEAL, n, WHITE, 14)
    tb(s, 1.55, y-0.02, 3.9, 0.5, t, size=13, color=TEXT, anchor=MSO_ANCHOR.MIDDLE)
    tb(s, 5.0, y-0.02, 0.9, 0.5, v, size=14, color=c, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    y += 0.62
rrect(s, 1.0, 4.25, 4.9, 0.7, NAVY)
tb(s, 1.0, 4.25, 4.9, 0.7, "TOPLAM near-shading: %2.14",
   size=15, color=AMBER, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
tb(s, 1.0, 5.15, 4.9, 1.7,
   [("+ Finite-array düzeltmesi:", {'size':13,'bold':True,'color':NAVY,'space':3}),
    ("İlk sıra ön yüzü gölgesiz, son sıra arka yüzü açık (N=12 sıra).", {'size':12.5,'color':MUTED,'space':6}),
    ("Kilit bulgu: GCR 0.70'te elektriksel mismatch (%2.84) beam'i (%2.58) AŞAR.",
     {'size':12.5,'color':RED,'italic':True})])
img_fit(s, "shading_gcr_sensitivity_v4.png", 6.1, 1.55, 6.6, 5.3)
s.notes_slide.notes_text_frame.text = ("Gölge AYRI kalem olarak ayrıştırıldı. Martinez elektriksel modeli kritik: "
    "sıkı GCR'da en büyük bileşen olur. Tasarım GCR 0.40'ta gölge minimal (%2.1).")

# =========================================================
# SLAYT 8 — Enerji şelalesi
# =========================================================
s = slide(LIGHT)
section_num(s, 7); title(s, "Enerji Şelalesi — GHI'dan AC'ye")
img_fit(s, "loss_waterfall_v4.png", 0.7, 1.5, 12.0, 5.2)
tb(s, 0.7, 6.75, 12.0, 0.5,
   "Optik+bifacial kazanç +%18.1 (yeşil) · sıra-arası gölge, soiling, termal, inverter kayıpları (kırmızı) → P50 2006 MWh",
   size=12, color=MUTED, align=PP_ALIGN.CENTER, italic=True)
s.notes_slide.notes_text_frame.text = ("Enerji cascade: GHI'dan AC'ye her kazanç ve kayıp ayrı bar. "
    "Gölge artık görünür ayrı kalem — bu projenin çekirdek hedefiydi.")

# =========================================================
# SLAYT 9 — Sonuçlar
# =========================================================
s = slide(WHITE)
section_num(s, 8); title(s, "Sonuçlar — Üretim ve Performans")
prows = [("P50","2006 MWh/yıl", NAVY),("P75","1972 MWh/yıl", NAVY),
         ("P90","1950 MWh/yıl", NAVY),("PR","%87.3", TEAL),
         ("Spesifik üretim","~1890 kWh/kWp", AMBER)]
y=1.7
for k,v,c in prows:
    rrect(s, 1.0, y, 4.7, 0.72, CARD)
    tb(s, 1.3, y, 2.6, 0.72, k, size=14, color=MUTED, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    tb(s, 3.7, y, 1.85, 0.72, v, size=17, color=c, bold=True, font=HEAD,
       align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    y += 0.86
img_fit(s, "monthly_profile_v4.png", 6.0, 1.9, 6.8, 4.4)
tb(s, 6.0, 6.35, 6.8, 0.5, "Aylık ortalama üretim profili (5 yıl) — yaz tepe, kış taban",
   size=12, color=MUTED, align=PP_ALIGN.CENTER, italic=True)
s.notes_slide.notes_text_frame.text = ("P50/P75/P90 ve PR %87.3. Yıllar-arası değişkenlik düşük (~%1.8). "
    "Aylık profil mevsimselliği gösterir.")

# =========================================================
# SLAYT 10 — Bankable
# =========================================================
s = slide(NAVY)
circle(s, 0.55, 0.5, 0.62, AMBER, "9", NAVY, 22)
tb(s, 1.35, 0.5, 11, 0.85, "Bankability Analizi", size=30, color=WHITE, bold=True,
   font=HEAD, anchor=MSO_ANCHOR.MIDDLE)
tb(s, 1.35, 1.45, 11, 0.6,
   "Mühendislik tahmininin banka/yatırımcı-kabul edilebilir, konservatif sürümü.",
   size=15, color=RGBColor(0xCA,0xDC,0xFC))
img_fit(s, "bankable_analysis.png", 0.7, 2.15, 7.4, 4.9)
items = [("İnverter kırpma", "DC/AC 1.15 → −%0.71"),
         ("Karapınar tozu", "ek soiling −%1.5"),
         ("Trafo + yardımcı", "−%2.0"),
         ("Degradasyon", "%0.5/yıl, 25 yıl"),
         ("P90 belirsizlik", "σ = %5.3 (karede)")]
y=2.4
for k,v in items:
    tb(s, 8.4, y, 2.4, 0.5, k, size=13.5, color=AMBER, bold=True)
    tb(s, 10.7, y, 2.5, 0.5, v, size=13.5, color=WHITE)
    y += 0.62
rrect(s, 8.4, 5.7, 4.5, 1.3, NAVY2)
tb(s, 8.55, 5.85, 4.2, 1.1,
   [("Bankable P50: 1922 MWh", {'size':15,'bold':True,'color':WHITE,'space':3}),
    ("Bankable P90: 1791 MWh", {'size':15,'bold':True,'color':AMBER,'space':3}),
    ("PR ~%83.7  ·  1688 kWh/kWp (P90)", {'size':12.5,'color':RGBColor(0xCA,0xDC,0xFC)})])
s.notes_slide.notes_text_frame.text = ("Mühendislik 2006 → bankable P50 1922 → P90 1791. ~%11 fark normaldir ve savunulabilir. "
    "PR %83.7 fixed-tilt bifacial için gerçekçi. İnverter kırpması sezgisel-olmayan: 1.15'te neredeyse bedava.")

# =========================================================
# SLAYT 11 — AI uzantısı
# =========================================================
s = slide(LIGHT)
section_num(s, 10); title(s, "Uzantı — Yapay Zeka Tahmin Katmanı")
tb(s, 1.35, 1.5, 10.8, 0.9,
   [("İkincil katman: ", {'size':14,'bold':True}),
    ("DDM fizik çıktısı ground-truth alınarak PINN-kısıtlı Attention-CNN-LSTM ile "
     "saatlik güç tahmini (Tez Bölüm 3.4).", {'size':14})], color=TEXT)
cards=[("%9.86","nRMSE (test 2022)", NAVY),
       ("0.87","R² determinasyon", TEAL),
       ("0","negatif tahmin\n(PINN garantisi)", AMBER)]
cw=3.6; gap=0.45; x0=(SW-(3*cw+2*gap))/2
for i,(v,l,c) in enumerate(cards):
    x=x0+i*(cw+gap)
    rrect(s, x, 2.6, cw, 2.0, WHITE, lncolor=RGBColor(0xDD,0xE5,0xEF))
    tb(s, x, 2.95, cw, 0.9, v, size=40, color=c, bold=True, font=HEAD,
       align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    parts=l.split('\n')
    tb(s, x, 3.95, cw, 0.6,
       [(parts[0],{'size':13,'color':MUTED,'align':PP_ALIGN.CENTER,'space':0})] +
       ([(parts[1],{'size':13,'color':MUTED,'align':PP_ALIGN.CENTER})] if len(parts)>1 else []))
tb(s, 1.35, 5.0, 10.8, 1.4,
   [("Ablasyon bulgusu: ", {'size':13.5,'bold':True,'color':NAVY,'space':4}),
    ("Veri miktarı (+0.81 pp), mimari karmaşıklığından (−0.51 pp) daha baskın. "
     "PINN doğruluğu marjinal artırır ama fiziksel garanti sağlar. "
     "Güneş-takip (PPO) de keşfedildi; tracking tavanı +%4.89.", {'size':13.5,'color':TEXT})])
s.notes_slide.notes_text_frame.text = ("Bu katman ikincil — fizik motoru ana üründür. PINN forecasting ve PPO tracking "
    "projenin derinliğini gösterir ama çekirdek değil.")

# =========================================================
# SLAYT 12 — Sonuç
# =========================================================
s = slide(NAVY)
circle(s, 10.9, 5.4, 3.0, NAVY2)
circle(s, 11.7, 6.4, 1.3, AMBER)
tb(s, 1.0, 0.8, 11, 0.9, "Sonuç ve Katkılar", size=34, color=WHITE, bold=True, font=HEAD)
points = [("DDM fizik motoru","Datasheet-doğrulanmış (DDM@STC 510 W), 7-param log-uzay çıkarım"),
          ("Eksiksiz gölge modeli","4 mekanizma + Martinez elektriksel + finite-array kenar etkisi"),
          ("Bankable olgunluk","P90 1791 MWh, tam belirsizlik bütçesi, 25-yıl degradasyon"),
          ("Doğrulanmış sonuç","PR %87.3 (mühendislik) / %83.7 (bankable) — hedef bantta")]
y=2.0
for t,d in points:
    circle(s, 1.0, y+0.05, 0.42, AMBER, "✓", NAVY, 16)
    tb(s, 1.6, y-0.05, 10.5, 0.5, t, size=18, color=WHITE, bold=True, font=HEAD)
    tb(s, 1.6, y+0.42, 10.3, 0.5, d, size=13.5, color=RGBColor(0xCA,0xDC,0xFC))
    y += 1.12
tb(s, 1.0, 6.7, 10.5, 0.5,
   "Konya Karapınar 1 MWp · fizik-doğru, gölge-dahil, bankable bifacial PV simülasyonu",
   size=13, color=AMBER, italic=True)
s.notes_slide.notes_text_frame.text = ("Kapanış: dört ana katkı. Fizik motoru datasheet-doğrulanmış, gölge eksiksiz, "
    "bankable olgun. Sunulabilir, savunulabilir bir mühendislik projesi.")

prs.save("Konya_GES_Sunum.pptx")
print("Kaydedildi → Konya_GES_Sunum.pptx  |  slayt:", len(prs.slides._sldIdLst))
