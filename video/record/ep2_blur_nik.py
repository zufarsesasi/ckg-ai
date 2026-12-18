"""Samarkan NIK di klip SIMPUS Ep. 2: tulis event "region" nik-N (+ salinan nik-Nx, dua lapis blur) dan mark
nik-N-akhir ke public/rekaman/<klip>.json; ClipScene / montase di src/episodes/ep2.tsx (nikBlur, nikAt) memakainya.

Kunjungan 2026-12-17 tidak bisa direkam ulang, jadi NIK disamarkan saat render, bukan di halaman.

1. Deteksi: OCR (tesseract) tiap 5 frame (6 fps) pada frame yang dikontraskan (abu-abu + CLAHE), sehingga teks di
   bawah lapisan gelap modal ("Nomor RM Anda") tetap terbaca. Kata dengan >= 10 digit dihitung NIK.
2. Rentang: halaman Pendaftaran dan Data Antrian tidak digulir, jadi setiap kotak yang terdeteksi di halaman itu
   disamarkan SELAMA halaman itu tampil (dari mark penuh-daftar-* / penuh-antrian-* sampai halaman berikutnya),
   termasuk saat OCR tidak menemukannya. Halaman lain (bisa digulir): rentang deteksi, celah <= 3 dtk disambung.

Pakai (dari folder video/, butuh tesseract):  ../backend/.venv/bin/python record/ep2_blur_nik.py
Bisa dijalankan ulang: event nik-* lama dihapus dulu; hasil OCR disimpan di tmp/nikocr2/<klip>/.
"""
import csv
import glob
import json
import os
import re
import subprocess

import cv2

KLIP = ["ep2-simpus", "ep2-simpus-cepat"]
STEP = 5          # frame (30 fps) per sampel
PAD_MS = 600
GAP_MS = 3000
GRID = 16         # px viewport: kotak antar-sampel dianggap sama
DIGITS = re.compile(r"\d{10,}")
STATIC_PAGES = ("penuh-daftar-", "penuh-antrian-")  # halaman tanpa gulir


def frames(klip: str, d: str) -> None:
    os.makedirs(d, exist_ok=True)
    if glob.glob(f"{d}/*.tsv"):
        return
    cap = cv2.VideoCapture(f"public/rekaman/{klip}.mp4")
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(16, 16))
    n = 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if n % STEP == 0:
            g = clahe.apply(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
            cv2.imwrite(f"{d}/f{n:06d}.png", g)
        n += 1
    subprocess.run(f"ls {d}/*.png | xargs -P 10 -I{{}} sh -c "
                   "'OMP_THREAD_LIMIT=1 tesseract {} {}.ocr --psm 11 tsv >/dev/null 2>&1'", shell=True, check=True)
    for f in glob.glob(f"{d}/*.png"):
        os.remove(f)


def hits(d: str):
    out = []
    for f in sorted(glob.glob(f"{d}/*.tsv")):
        t = int(re.search(r"f(\d+)\.png", f).group(1)) * 1000 / 30
        for row in csv.DictReader(open(f), delimiter="\t", quoting=csv.QUOTE_NONE):
            if DIGITS.search(re.sub(r"[^\d]", "", row.get("text") or "")):
                # Video 2x viewport.
                out.append((t, int(row["left"]) / 2, int(row["top"]) / 2, int(row["width"]) / 2, int(row["height"]) / 2))
    return out


def pages(events, dur):
    """[(t0, t1, static)] per halaman, dari mark penuh-*."""
    ms = sorted((e["t"], e["name"]) for e in events if e["type"] == "mark" and e["name"].startswith("penuh-"))
    out = []
    for i, (t, name) in enumerate(ms):
        t1 = ms[i + 1][0] if i + 1 < len(ms) else dur
        out.append((t, t1, name.startswith(STATIC_PAGES)))
    return out


def spans(hs, pg):
    groups: dict = {}
    for h in hs:
        groups.setdefault((round(h[1] / GRID), round(h[2] / GRID)), []).append(h)
    out = []
    for g in groups.values():
        g.sort()
        cur = None
        for t, x, y, w, h in g:
            if cur and t - cur["t1"] <= GAP_MS:
                cur["t1"] = t
                cur["x0"], cur["y0"] = min(cur["x0"], x), min(cur["y0"], y)
                cur["x1"], cur["y1"] = max(cur["x1"], x + w), max(cur["y1"], y + h)
            else:
                cur = {"t0": t, "t1": t, "x0": x, "y0": y, "x1": x + w, "y1": y + h}
                out.append(cur)
    for s in out:
        s["t0"] -= PAD_MS
        s["t1"] += 1000 * STEP / 30 + PAD_MS
        for p0, p1, static in pg:
            if static and p0 <= (s["t0"] + s["t1"]) / 2 < p1:
                s["t0"], s["t1"] = min(s["t0"], p0), max(s["t1"], p1)
    return sorted(out, key=lambda s: s["t0"])


def main():
    for klip in KLIP:
        path = f"public/rekaman/{klip}.json"
        data = json.load(open(path))
        ev = [e for e in data["events"]
              if not (e.get("type") == "region" and str(e.get("label", "")).startswith("nik-"))
              and not (e.get("type") == "mark" and str(e.get("name", "")).startswith("nik-"))]
        d = f"tmp/nikocr2/{klip}"
        frames(klip, d)
        sp = spans(hits(d), pages(ev, data["durationMs"]))
        for i, s in enumerate(sp):
            for suf in ("", "x"):  # dua lapis blur
                ev.append({"t": max(0.0, s["t0"]), "type": "region", "label": f"nik-{i}{suf}", "x": s["x0"] - 5,
                           "y": s["y0"] - 4, "w": s["x1"] - s["x0"] + 10, "h": s["y1"] - s["y0"] + 8})
            ev.append({"t": s["t1"], "type": "mark", "name": f"nik-{i}-akhir"})
        ev.sort(key=lambda e: e["t"])
        data["events"] = ev
        json.dump(data, open(path, "w"))
        print(f"{klip}: {len(sp)} rentang NIK")


if __name__ == "__main__":
    main()
