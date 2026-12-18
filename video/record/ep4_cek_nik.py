"""Periksa klip Ep. 4: tidak boleh ada NIK yang terbaca (rancangan §3.4).

ep4.mjs menyamarkan 8 digit terakhir setiap NIK di halaman saat merekam. Skrip ini membuktikannya: tiap STEP frame
diambil, diperkecil ke ukuran viewport, diabukan, dikontraskan (CLAHE), diperbesar 3x, di-threshold adaptif, lalu
dibaca tesseract. Deretan >= 11 digit = gagal (NIK yang tersamar tinggal 8 digit terbaca).
Frame yang gagal disimpan ke tmp/ep4-nikocr/ untuk dilihat.

Pakai (dari folder video/, butuh tesseract):  ../backend/.venv/bin/python record/ep4_cek_nik.py [klip] [step]
"""
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import cv2

KLIP = sys.argv[1] if len(sys.argv) > 1 else "ep4-pemantau"
STEP = int(sys.argv[2]) if len(sys.argv) > 2 else 15  # 30 fps: 2 sampel per detik
OUT = f"/media/zufar/SESASI/project/sidak/ckg-bot/video/tmp/ep4-nikocr/{KLIP}"
DIGITS = re.compile(r"\d{11,}")
VW, VH = 1440, 810


def prep(frame):
    g = cv2.cvtColor(cv2.resize(frame, (VW, VH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    g = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(16, 16)).apply(g)
    g = cv2.resize(g, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    return cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)


def ocr(item):
    idx, path = item
    txt = subprocess.run(["tesseract", path, "-", "--psm", "11", "-c", "tessedit_char_whitelist=0123456789 "],
                         capture_output=True, text=True).stdout
    hits = DIGITS.findall(txt.replace(" ", "")) + DIGITS.findall(txt)
    if not hits:
        os.remove(path)
    return idx, sorted(set(hits))


def main():
    os.makedirs(OUT, exist_ok=True)
    cap = cv2.VideoCapture(f"public/rekaman/{KLIP}.mp4")
    items, n = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if n % STEP == 0:
            p = f"{OUT}/{n:06d}.png"
            cv2.imwrite(p, prep(frame))
            items.append((n, p))
        n += 1
    with ThreadPoolExecutor(max_workers=4) as ex:
        bad = [(i, h) for i, h in ex.map(ocr, items) if h]
    print(f"{KLIP}: {len(items)} frame diperiksa, {len(bad)} frame dengan >= 11 digit")
    for i, h in bad:
        print(f"  frame {i} ({i / 30:.1f} dtk): {', '.join(x[:4] + '…' for x in h)}  -> {OUT}/{i:06d}.png")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
