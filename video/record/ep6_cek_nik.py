"""Periksa klip Ep. 6: tidak boleh ada NIK (atau deret angka panjang lain) yang terbaca (rancangan §3.4).

Cara yang sama dengan record/ep4_cek_nik.py: tiap STEP frame diperkecil ke ukuran viewport, diabukan, dikontraskan
(CLAHE), diperbesar 3x, di-threshold adaptif, lalu dibaca tesseract. Deretan >= 11 digit = gagal (yang tersamar
tinggal paling banyak 8 digit terbaca). Frame yang gagal disimpan ke tmp/ep6-nikocr/<klip>/.

Pakai (dari folder video/, butuh tesseract):
  ../backend/.venv/bin/python record/ep6_cek_nik.py [step]        # semua klip ep6-*
"""
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2

KLIP = ["ep6-masuk", "ep6-jadwal", "ep6-gabung", "ep6-dashboard"]
STEP = int(sys.argv[1]) if len(sys.argv) > 1 else 15  # 30 fps: 2 sampel per detik
TMP = "/media/zufar/SESASI/project/sidak/ckg-bot/video/tmp/ep6-nikocr"
DIGITS = re.compile(r"\d{11,}")
VW, VH = 1440, 810


def prep(frame):
    g = cv2.cvtColor(cv2.resize(frame, (VW, VH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    g = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(16, 16)).apply(g)
    g = cv2.resize(g, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    return cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)


def ocr(item):
    idx, path = item
    txt = subprocess.run(["tesseract", path, "-", "--psm", "11", "-c", "tessedit_char_whitelist=0123456789-:./ "],
                         capture_output=True, text=True).stdout
    # Pemisah tanggal/jam ikut di-whitelist: tanpa itu "2026-12-18 21:00" terbaca 202612182100 (positif palsu).
    hits = DIGITS.findall(txt.replace(" ", "")) + DIGITS.findall(txt)
    if not hits:
        os.remove(path)
    return idx, sorted(set(hits))


def periksa(klip):
    out = f"{TMP}/{klip}"
    os.makedirs(out, exist_ok=True)
    cap = cv2.VideoCapture(f"public/rekaman/{klip}.mp4")
    items, n = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if n % STEP == 0:
            p = f"{out}/{n:06d}.png"
            cv2.imwrite(p, prep(frame))
            items.append((n, p))
        n += 1
    if not items:
        print(f"{klip}: klip tidak ditemukan / kosong")
        return False
    with ThreadPoolExecutor(max_workers=4) as ex:
        bad = [(i, h) for i, h in ex.map(ocr, items) if h]
    print(f"{klip}: {len(items)} frame diperiksa, {len(bad)} frame dengan >= 11 digit")
    for i, h in bad:
        print(f"  frame {i} ({i / 30:.1f} dtk): {', '.join(x[:4] + '…' for x in h)}  -> {out}/{i:06d}.png")
    return not bad


if __name__ == "__main__":
    hasil = [periksa(k) for k in KLIP]
    sys.exit(0 if all(hasil) else 1)
