"""bs_weekly.py — Basler Adressbücher 1877–1914 (Antiqua) auf tei mit qwen3.8 lesen (thodel/adressbuecher-basel#4).

    python3 bs_weekly.py            # vom cron stündlich gestartet
    python3 bs_weekly.py --status   # Stand ausgeben
    python3 bs_weekly.py --only 1877   # nur diesen Band (Probe), auch wenn sonst etwas liest

Liegt auf tei in /home/dh/adressbuch_qwen/weekly_basel/ neben queue.csv; run_qwen.py und collect.py liegen eine
Ebene höher. Nach dem Muster von weekly_bern/be_weekly.py, aber die Seiten kommen nicht über IIIF, sondern aus den
Dateien des Staatsarchivs Basel-Stadt auf dem Forschungsspeicher (/mnt/wbkolleg_dh_1/tei/adressbuch_basel/src/):
PDF (bis 1898; PDF-Seite 1 ist das Deckblatt des Staatsarchivs) oder ZIP mit JPG je Seite (ab 1900;
STA_H_43_<n>_<NNNN>.jpg). Seitennummer = PDF-Seite bzw. JPG-Nummer.

Strom A (Antiqua, ab 1877) liest dieser Lauf. Strom B (Fraktur 1865–1874) liest Gemini, nicht dieser Lauf.

Er beginnt erst, wenn sonst nichts liest (kein run_qwen.py, zh_weekly.py, be_weekly.py). Je Band:
1. Seitentabelle aus der Datei (<Band>/pages.csv).
2. Jede Seite zuordnen (Bild 600 px breit, qwen3.8 nennt den Teil). Der grösste Block ergibt Einwohner und Berufe.
3. Diese Seiten in 1100–1200 px Breite erzeugen, mit run_qwen.py lesen (2× vergrössert, zwei Durchgänge),
   mit collect.py sammeln.
4. Ergebnis auf den Forschungsspeicher (/mnt/wbkolleg_dh_1/tei/adressbuch_qwen/full/basel<Band>/), Bilder löschen.
Kein Schlüssel wird ausgegeben.
"""
from __future__ import annotations

import base64
import csv
import datetime as dt
import fcntl
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf
from PIL import Image

HERE = Path(__file__).resolve().parent          # /home/dh/adressbuch_qwen/weekly_basel
WORK = HERE.parent                              # /home/dh/adressbuch_qwen (run_qwen.py, collect.py)
SRC = Path("/mnt/wbkolleg_dh_1/tei/adressbuch_basel/src")
SHARE = Path("/mnt/wbkolleg_dh_1/tei/adressbuch_qwen")
STATE = HERE / "state.json"
LOG = HERE / "weekly.log"
STREAM = "A"
TZ = dt.timezone(dt.timedelta(hours=1))         # MEZ
OTHERS = "run_qwen.py|zh_weekly.py|be_weekly.py"
PARTS = ("einwohner", "berufe", "haeuser", "strassen", "behoerden", "inserate", "andere")
PROMPT = """Du siehst eine Seite aus einem Adressbuch der Stadt Basel (1877–1914). Antworte NUR mit einem
JSON-Objekt, ohne Markdown: {"teil": "..."}.
teil, genau eines von:
- "einwohner": alphabetisches Verzeichnis der Einwohner und Firmen (Familienname, Vorname, Beruf, Adresse)
- "berufe": Verzeichnis nach Berufen, Gewerben oder Branchen (Zwischentitel sind Berufe, darunter Namen mit Adresse)
- "haeuser": Verzeichnis nach Strassen und Hausnummern (Eigentümer, Bewohner je Haus)
- "strassen": Strassenverzeichnis (nur Strassennamen, Quartiere, Lage)
- "behoerden": Behörden, Ämter, Vereine, Institutionen, Kirchen, Schulen, Tarife, Kalender
- "inserate": ganzseitige Anzeigen oder Reklame
- "andere": Titelblatt, Inhaltsverzeichnis, leere Seite, Karte, Vorwort"""


def log(msg: str) -> None:
    line = f"{dt.datetime.now(TZ):%d.%m %H:%M} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(st: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    tmp.rename(STATE)
    subprocess.run(["rsync", "-t", str(STATE), str(SHARE / "weekly_basel_state.json")], check=False)


def busy() -> bool:
    r = subprocess.run(["pgrep", "-f", OTHERS], capture_output=True, text=True)
    return bool(r.stdout.strip())


class Source:
    """Seiten eines Bandes aus PDF oder ZIP; image(p, width) gibt JPEG-Bytes in der gewünschten Breite."""

    def __init__(self, path: Path):
        self.path = path
        if path.suffix == ".pdf":
            self.pdf = pymupdf.open(path)
            self.n = self.pdf.page_count
        else:
            self.zip = zipfile.ZipFile(path)
            names = [x for x in self.zip.namelist() if x.lower().endswith(".jpg")]
            self.jpg = {int(re.search(r"_(\d+)\.jpg$", x, re.I).group(1)): x for x in names}
            self.n = max(self.jpg)

    def pages(self) -> list[int]:
        return list(range(1, self.n + 1)) if hasattr(self, "pdf") else sorted(self.jpg)

    def width(self, p: int) -> int:
        if hasattr(self, "pdf"):
            return round(self.pdf[p - 1].rect.width / 72 * 300)   # Annahme 300 dpi, nur für die Lesebreite
        with Image.open(io.BytesIO(self.zip.read(self.jpg[p]))) as im:
            return im.width

    def image(self, p: int, width: int) -> bytes:
        if hasattr(self, "pdf"):
            page = self.pdf[p - 1]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(width / page.rect.width, width / page.rect.width))
            im = Image.open(io.BytesIO(pix.tobytes("png")))
        else:
            im = Image.open(io.BytesIO(self.zip.read(self.jpg[p])))
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=88)
        return buf.getvalue()


def sections(rows: list[dict]) -> dict:
    """Wie be_weekly.py: grösster Block je Teil (Lücken bis 8 Seiten), mindestens 5 Seiten; Berufe nach Einwohnern."""
    out = {}
    for part in ("einwohner", "berufe"):
        ps = sorted(int(r["page"]) for r in rows if r["part"] == part)
        blocks, cur = [], []
        for p in ps:
            if cur and p - cur[-1] > 8:
                blocks.append(cur); cur = []
            cur.append(p)
        if cur:
            blocks.append(cur)
        best = max(blocks, key=len, default=[])
        if len(best) >= 5:
            out[part] = [best[0], best[-1]]
    if "einwohner" in out and "berufe" in out and out["berufe"][0] <= out["einwohner"][1]:
        out["berufe"][0] = out["einwohner"][1] + 1
        if out["berufe"][0] > out["berufe"][1]:
            del out["berufe"]
    return out


def ask(b64: str) -> str:
    base = os.environ["GPUSTACK_BASE_URL"].rstrip("/")
    body = {"model": os.environ.get("BS_MODEL", "qwen3.8-27b"), "temperature": 0, "max_tokens": 40,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": PROMPT}]}]}
    req = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {os.environ['GPUSTACK_API_KEY']}",
                                          "Content-Type": "application/json"})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                text = json.loads(r.read())["choices"][0]["message"].get("content") or ""
            m = re.search(r"\{.*\}", text, re.S)
            part = (json.loads(m.group()) if m else {}).get("teil", "")
            return part if part in PARTS else "andere"
        except (OSError, ValueError):
            if i == 3:
                return ""
            time.sleep(30 * (i + 1))
    return ""


def classify(src: Source, out: Path) -> list[dict]:
    """Jede Seite einem Teil zuordnen; fortsetzbar. Bilder werden nacheinander erzeugt (tei hat 1 CPU, 3 GB)."""
    done = {}
    if out.exists():
        done = {int(r["page"]): r for r in csv.DictReader(open(out, encoding="utf-8")) if r["part"]}
    todo = [p for p in src.pages() if p not in done]

    def imgs():
        for p in todo:
            yield p, base64.b64encode(src.image(p, 600)).decode()

    with ThreadPoolExecutor(4) as ex:
        futs = []
        for p, b64 in imgs():
            futs.append((p, ex.submit(ask, b64)))
            if len(futs) >= 8:
                q, f = futs.pop(0); done[q] = {"page": q, "part": f.result()}
        for q, f in futs:
            done[q] = {"page": q, "part": f.result()}
    res = sorted(done.values(), key=lambda r: int(r["page"]))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["page", "part"])
        w.writeheader(); w.writerows(res)
    return res


def run(cmd: list[str], logfile: Path) -> int:
    with open(logfile, "a") as f:
        return subprocess.run(cmd, cwd=WORK, stdout=f, stderr=subprocess.STDOUT).returncode


def process(q: dict, st: dict) -> None:
    v = q["volume"]
    vol = f"basel{v}"
    d = HERE / v
    d.mkdir(exist_ok=True)
    s = st.setdefault(v, {"stream": q["stream"]})
    s.update(status="läuft", started=f"{dt.datetime.now(TZ):%Y-%m-%d %H:%M}", src=q["src"])
    save_state(st)
    src = Source(SRC / q["src"])
    log(f"{v}: {q['src']}, {len(src.pages())} Seiten; ordne Seiten zu")
    secs = sections(classify(src, d / "classify.csv"))
    s.update(sections=secs, pages=len(src.pages()))
    if "einwohner" not in secs:
        s["status"] = "fehler: kein Einwohnerteil erkannt"; save_state(st); log(f"{v}: {s['status']}"); return
    mid = secs["einwohner"][0]
    width = max(1100, min(1200, round(src.width(mid) / 2)))
    out = WORK / "full" / vol
    (out / "results").mkdir(parents=True, exist_ok=True)
    (out / "pages").mkdir(parents=True, exist_ok=True)
    log(f"{v}: Teile {secs}, erzeuge Bilder ({width} px)")
    for lo, hi in secs.values():
        for p in range(lo, hi + 1):
            f = out / "pages" / f"{vol}_p{p:04d}.jpeg"
            if not (f.exists() and f.stat().st_size > 10000):
                tmp = f.with_suffix(".part"); tmp.write_bytes(src.image(p, width)); tmp.rename(f)
    for n in (1, 2):
        todo = [str(f) for f in sorted((out / "pages").glob("*.jpeg"))
                if '"ended": true' not in ((out / "results" / f"{f.stem}_x2.json").read_text()
                                            if (out / "results" / f"{f.stem}_x2.json").exists() else "")]
        log(f"{v}: Durchgang {n}, {len(todo)} Seiten")
        if todo:
            run([sys.executable, "run_qwen.py", "--workers", "4", "--upscale", "2", "--out", str(out / "results"), *todo],
                out / "run.log")
    run([sys.executable, "collect.py", str(out / "results"), "--volume", vol, "--out", str(out / "entries.csv"), "--fix-allianz"], d / "run.log")
    n = sum(1 for _ in open(out / "entries.csv", encoding="utf-8")) - 1 if (out / "entries.csv").exists() else 0
    subprocess.run(["rsync", "-rt", "--exclude", "pages/", f"{out}/", str(SHARE / "full" / vol) + "/"], check=False)
    subprocess.run(["rsync", "-rt", f"{d}/", str(SHARE / "weekly_basel" / v) + "/"], check=False)
    subprocess.run(["rm", "-rf", str(out / "pages")], check=False)
    s.update(status="gelesen", entries=n, finished=f"{dt.datetime.now(TZ):%Y-%m-%d %H:%M}", width=width)
    save_state(st)
    log(f"{v}: gelesen, {n} Einträge; Bilder gelöscht")


def load_env() -> None:
    f = Path("/home/dh/agentic_historian/.env.gpustack")
    if "GPUSTACK_API_KEY" in os.environ or not f.exists():
        return
    for line in f.read_text().splitlines():
        k, sep, val = line.partition("=")
        if sep and k.startswith("GPUSTACK_"):
            os.environ[k] = val.strip().strip('"').strip("'")


def transient(e: BaseException) -> bool:
    import socket
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500 or e.code == 429
    return isinstance(e, (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError))


def main() -> None:
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    st = load_state()
    if "--status" in sys.argv:
        for v, s in st.items():
            print(v, s.get("stream"), s.get("status"), s.get("entries", ""), s.get("sections", ""))
        return
    load_env()
    lock = open(HERE / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    queue = [q for q in csv.DictReader(open(HERE / "queue.csv", encoding="utf-8")) if q["src"]]
    for v in [v for v, s in st.items() if s.get("status") == "läuft"]:
        log(f"{v}: abgebrochener Lauf, nehme den Band wieder auf")
        del st[v]
    while True:
        if not only and busy():
            log("anderer Lesedurchgang aktiv, warte"); return
        free = os.statvfs("/").f_bavail * os.statvfs("/").f_frsize / 1e9
        if free < 3:
            log(f"nur {free:.1f} GB frei auf /, warte"); return
        queue = [q for q in csv.DictReader(open(HERE / "queue.csv", encoding="utf-8")) if q["src"]]  # je Band neu
        nxt = next((q for q in queue if q["stream"] == STREAM and q["volume"] not in st
                    and (not only or q["volume"] == only) and (SRC / q["src"]).exists()), None)
        if not nxt:
            return
        try:
            process(nxt, st)
        except Exception as e:
            if transient(e):
                st.pop(nxt["volume"], None); save_state(st)
                log(f"{nxt['volume']}: {e!r}; Server nicht erreichbar, nächster Versuch mit dem nächsten Lauf"); return
            st.setdefault(nxt["volume"], {})["status"] = f"fehler: {type(e).__name__}"
            save_state(st); log(f"{nxt['volume']}: {e!r}")
        if only:
            return


if __name__ == "__main__":
    main()
