# -*- coding: utf-8 -*-
"""Konya GES — 1 sayfalık teknik özet (handout) üretici (python-docx)."""
import sys
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

NAVY  = RGBColor(0x0E, 0x2A, 0x47)
AMBER = RGBColor(0xB8, 0x7A, 0x00)
GREEN = RGBColor(0x2E, 0x7D, 0x32)
MUTED = RGBColor(0x55, 0x5F, 0x6B)

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)        # A4
sec.top_margin = sec.bottom_margin = Cm(1.3)
sec.left_margin = sec.right_margin = Cm(1.6)
doc.styles['Normal'].font.name = 'Calibri'
doc.styles['Normal'].font.size = Pt(10)

def para(runs, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=4, space_before=0):
    p = doc.add_paragraph(); p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.line_spacing = 1.0
    if isinstance(runs, str):
        runs = [(runs, {})]
    for text, o in runs:
        r = p.add_run(text)
        r.font.size = Pt(o.get('size', 10)); r.bold = o.get('bold', False)
        r.italic = o.get('italic', False); r.font.color.rgb = o.get('color', RGBColor(0x20,0x20,0x20))
        r.font.name = o.get('font', 'Calibri')
    return p

def heading(t):
    para([(t, {'size': 12, 'bold': True, 'color': NAVY})], space_after=2, space_before=6)

# --- Başlık ---
para([("Konya Karapınar 1 MWp Bifacial GES — Simülasyon Özeti",
       {'size': 17, 'bold': True, 'color': NAVY})], WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
para([("Çift Diyot Modeli (DDM) tabanlı · gölge kayıpları dahil · 5 yıllık fiziksel enerji simülasyonu",
       {'size': 10.5, 'italic': True, 'color': MUTED})], WD_ALIGN_PARAGRAPH.CENTER, space_after=6)

# --- Yönetici Özeti (CEO için, gölgeli kutu) ---
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
ebox = doc.add_table(rows=1, cols=1); ebox.alignment = WD_TABLE_ALIGNMENT.CENTER
cell = ebox.rows[0].cells[0]
# açık-lacivert arka plan
sh = OxmlElement('w:shd'); sh.set(qn('w:val'), 'clear'); sh.set(qn('w:fill'), 'EAF1F8')
cell._tc.get_or_add_tcPr().append(sh)
cp = cell.paragraphs[0]; cp.paragraph_format.space_after = Pt(2)
r = cp.add_run("YÖNETİCİ ÖZETİ"); r.bold = True; r.font.size = Pt(10); r.font.color.rgb = NAVY
for line in [
    "Konya Karapınar sahası için 1 MWp çift-yüzeyli güneş santralinin yıllık enerji üretimi, "
    "gölge kayıpları dahil, gerçek 5 yıllık meteoroloji verisiyle simüle edildi.",
    "→ Gerçekçi yıllık üretim: ≈ 1.790 MWh/yıl (P90 — %90 güvenle taahhüt edilebilir değer).",
    "→ Sistem verimlilik notu (PR): ≈ %84.",
    "→ Sonuç, bağımsız referans PVGIS tahminiyle %1,6 içinde örtüşerek doğrulandı.",
]:
    pp = cell.add_paragraph(); pp.paragraph_format.space_after = Pt(1); pp.paragraph_format.line_spacing = 1.0
    rr = pp.add_run(line); rr.font.size = Pt(9.5)
    if line.startswith("→"):
        rr.bold = True; rr.font.color.rgb = NAVY
doc.add_paragraph().paragraph_format.space_after = Pt(2)

# --- Amaç ---
para([("Amaç. ", {'bold': True}),
      ("Konya Karapınar'da 1 MWp çift-yüzeyli (bifacial) güneş santralinin, gerçek meteoroloji "
       "verisiyle ve gölge kayıpları dahil, fiziksel doğrulukla saatlik enerji üretimi simülasyonu.", {})])

# --- Yöntem ---
heading("Yöntem")
for b in ["5 yıllık (2018–2022) PVGIS-SARAH gerçek saatlik meteoroloji verisi",
          "Çift Diyot Modeli (DDM) — datasheet ile doğrulanmış elektrik modeli (DDM @ STC = 510 W)",
          "Bifacial optik: pvlib infinite_sheds + güneş-yüksekliğine bağlı dinamik albedo",
          "4-mekanizmalı gölge: beam + difüz/view-factor + elektriksel mismatch (Martinez) + ufuk; finite-array kenar düzeltmeli",
          "Ross hücre-sıcaklığı modeli + PVsyst-tarzı kayıp ağacı (GHI → AC)"]:
    p = doc.add_paragraph(style='List Bullet'); p.paragraph_format.space_after = Pt(1)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(b); r.font.size = Pt(9.5)

# --- Sistem ---
heading("Sistem")
para([("Sunpreme 510 W HJT bifacial · 2080 panel · 1.06 MWp · 2-up portre · 30° eğim / 180° azimut · "
       "GCR 0.40 · pitch 10 m.", {'size': 9.5})])

# --- Sonuçlar tablosu ---
heading("Sonuçlar")
rows = [("Metrik", "Mühendislik (P50)", "Bankable (P90)"),
        ("Yıllık üretim", "2006 MWh/yıl", "1791 MWh/yıl"),
        ("Performans Oranı (PR)", "%87.3", "%83.7"),
        ("Spesifik üretim", "1890 kWh/kWp", "1688 kWh/kWp")]
tbl = doc.add_table(rows=len(rows), cols=3); tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
tbl.style = 'Light Grid Accent 1'
for i, row in enumerate(rows):
    for j, val in enumerate(row):
        c = tbl.rows[i].cells[j]; c.paragraphs[0].text = ""
        rr = c.paragraphs[0].add_run(val)
        rr.font.size = Pt(9.5); rr.bold = (i == 0 or j == 0)
        if i == 0:
            rr.font.color.rgb = NAVY

# --- Gölge ---
heading("Gölge kaybı (near-shading)")
para([("Toplam %2.14", {'bold': True, 'color': AMBER}),
      ("  —  beam %0.05 · difüz/view-factor %2.03 · elektriksel mismatch %0.06 · ufuk %0.00. "
       "GCR-duyarlılık ve finite-array kenar etkisi ayrıca modellendi.", {'size': 9.5})])

# --- Bağımsız doğrulama ---
heading("Bağımsız doğrulama — PVGIS")
para([("Monofacial-eşdeğer bazda bankable P90 (1534 kWh/kWp), PVGIS'in kendi PV hesaplayıcısının "
       "bağımsız tahminiyle (1560 kWh/kWp) ", {'size': 9.5}),
      ("%1.6 içinde örtüşüyor", {'size': 9.5, 'bold': True, 'color': GREEN}),
      (" → sonuç savunulabilir. (Mühendislik P50 ~%10 daha iyimser.)", {'size': 9.5})])

doc.add_picture("pvgis_crossvalidation.png", width=Cm(11.5))
doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

# --- Sunulan rakam ---
para([("Sunulan gerçekçi rakam:  ", {'bold': True, 'size': 11.5, 'color': NAVY}),
      ("≈ 1790 MWh/yıl (P90), PR ≈ %84.", {'bold': True, 'size': 11.5, 'color': AMBER})],
     WD_ALIGN_PARAGRAPH.CENTER, space_before=4)

# --- Footer ---
para([("Araçlar: Python (pvlib, pandas, numpy, scipy, matplotlib) · tam yeniden-çalıştırılabilir (run_all.py).        "
       "Berke Bekçi · Haziran 2026", {'size': 8.5, 'italic': True, 'color': MUTED})],
     WD_ALIGN_PARAGRAPH.CENTER, space_before=6)

doc.save("Konya_GES_Ozet.docx")
print("Kaydedildi → Konya_GES_Ozet.docx")
