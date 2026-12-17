"""Buat narasi dengan Pocket TTS per frasa pendek (rancangan §4).

Kalimat panjang sering rusak bila dibacakan sekaligus, jadi tiap narasi dipotong per kalimat/frasa
(maks. MAX_WORDS kata), dibacakan terpisah, lalu digabung dengan jeda pendek.
Pakai: python3 record/buat_narasi.py <episode> [id ...]   (mis. ep0; tanpa id = semua blok episode itu)
Teks dari narasi/<episode>.json, hasil ke public/narasi/<episode>/<id>.wav (+ durasi.json).
File sementara dan cache model ditulis ke drive SESASI: disk root nyaris penuh.
"""
import json, os, re, subprocess, sys, tempfile

TTS = "/home/zufar/apps/pocket-tts/narasi.sh"
VOICE = "/home/zufar/apps/pocket-tts/suara-citra-14s.wav"
SCRATCH = "/media/zufar/SESASI/project/sidak/ckg-bot/video/tmp"
HF_HOME = "/media/zufar/SESASI/project/sidak/ckg-bot/video/hf"  # bobot model Pocket TTS (±420 MB)
MAX_WORDS = 10
# Satu blok = satu aksi di layar, pendek seperti sidahub (rata-rata ±12 kata).
# Blok yang lebih panjang ditolak: pecah jadi beberapa blok.
MAX_BLOCK_WORDS = 25
PAUSE_COMMA, PAUSE_SENTENCE = 0.2, 0.38
ENV = {**os.environ, "TMPDIR": SCRATCH, "HF_HOME": HF_HOME}

def chunks(text):
    out = []
    for sent in re.findall(r"[^.!?:]+[.!?:]?", text):
        sent = sent.strip()
        if not sent:
            continue
        cur = ""
        for p in re.split(r"(?<=,)\s+", sent):
            cand = f"{cur} {p}".strip()
            if cur and len(cand.split()) > MAX_WORDS:
                out.append((cur, PAUSE_COMMA))
                cur = p
            else:
                cur = cand
        out.append((cur, PAUSE_SENTENCE))
    out[-1] = (out[-1][0], 0)
    return out

def load_lafal():
    path = "narasi/lafal.json"
    if not os.path.exists(path):
        return {}
    return {k: v for k, v in json.load(open(path)).items() if not k.startswith("_")}

LAFAL = {}

def pronounce(t):
    """Ganti kata sesuai kamus pelafalan (mis. CKG -> Ce Ka Ge), khusus untuk teks yang dibacakan TTS."""
    for word, say in LAFAL.items():
        t = re.sub(rf"(?<![\w-]){re.escape(word)}(?!\w)", say, t)
    return t

def speakable(t):
    # frasa yang terpotong di koma tetap diakhiri koma agar intonasinya menggantung, tidak seperti akhir kalimat
    t = t.strip()
    if t.endswith(":"):
        t = t[:-1] + "."
    return t if t[-1] in ".!?," else t + "."

def run(*cmd):
    subprocess.run(cmd, check=True, capture_output=True, env=ENV)

def gen(text, path):
    run(TTS, text, path, VOICE)
    tmp = path + ".trim.wav"  # buang hening awal/akhir agar jeda antarfrasa terkendali
    run("ffmpeg", "-y", "-i", path, "-af",
        "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,afade=t=in:d=0.02",
        "-ar", "24000", "-ac", "1", tmp)
    os.replace(tmp, path)

def build(item, wd, outdir):
    lst = os.path.join(wd, f"{item['id']}.txt")
    with open(lst, "w") as f:
        for i, (text, pause) in enumerate(chunks(item["text"])):
            p = os.path.join(wd, f"{item['id']}_{i}.wav")
            said = pronounce(speakable(text))
            gen(said, p)
            print(f"  [{item['id']}.{i}] {said}", flush=True)
            f.write(f"file '{p}'\n")
            if pause:
                sil = os.path.join(wd, f"{item['id']}_{i}_jeda.wav")
                run("ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(pause), sil)
                f.write(f"file '{sil}'\n")
    out = f"{outdir}/{item['id']}.wav"
    run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-ar", "24000", "-ac", "1", out)
    return out

def duration(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True, check=True).stdout)

if __name__ == "__main__":
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    if len(sys.argv) < 2:
        sys.exit("pakai: python3 record/buat_narasi.py <episode> [id ...]")
    LAFAL.update(load_lafal())
    episode = sys.argv[1]
    items = json.load(open(f"narasi/{episode}.json"))
    too_long = [f"{it['id']} ({len(it['text'].split())} kata)" for it in items
                if len(it["text"].split()) > MAX_BLOCK_WORDS]
    if too_long:
        sys.exit(f"blok narasi lebih dari {MAX_BLOCK_WORDS} kata, pecah dulu: " + ", ".join(too_long))
    only = set(sys.argv[2:])
    unknown = only - {it["id"] for it in items}
    if unknown:
        sys.exit(f"id tidak ada di narasi/{episode}.json: {', '.join(sorted(unknown))}")
    outdir = f"public/narasi/{episode}"
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(SCRATCH, exist_ok=True)
    dpath = f"{outdir}/durasi.json"
    dur = json.load(open(dpath)) if os.path.exists(dpath) else {}
    with tempfile.TemporaryDirectory(dir=SCRATCH, prefix="narasi-") as wd:
        for it in items:
            if only and it["id"] not in only:
                continue
            dur[it["id"]] = round(duration(build(it, wd, outdir)), 3)
            print(f"{it['id']}: {dur[it['id']]} dtk", flush=True)
            json.dump(dur, open(dpath, "w"), indent=2)  # simpan tiap blok: proses panjang bisa dilanjutkan
