"""Basel, Antiqua-Bände: Seiten nachlesen, die ohne Schlusszeile {"type":"end"} blieben (collect.py verwirft sie).

bs_weekly.py liest jede Seite bis zu zweimal mit demselben Bild und Temperatur 0, der zweite Versuch endet meist gleich.
Hier wird das Bild deshalb in anderer Breite erzeugt (WIDTHS). Bleibt die Schlusszeile wieder aus, gilt die
vollständigste vorhandene Lesung, mit dem Prüfvermerk «no_end» in qa_flags (Seiten-.json: page_flag).
Dazu die Nachträge zum Einwohnerverzeichnis, die ausserhalb der gelesenen Teile liegen (1907 Bild 741–745, 1909 Bild
702/703, am Bild geprüft 02.12.2026): als «einwohner» eingestufte Seiten zwischen den Teilen oder höchstens 20 Bilder
nach dem letzten. Weiter hinten ist es das Häuserverzeichnis, das hier nicht gelesen wird.
Die ersetzten Lesungen bleiben in full/basel<Band>/korrektur/.

    python3 bs_nachlese.py --probe 1905:199 1901:363   # nur lesen, nichts ersetzen
    python3 bs_nachlese.py --wait                      # wartet, bis bs_weekly.py alle Bände gelesen hat, dann alles
"""
import argparse, csv, json, os, shutil, subprocess, sys, time
from pathlib import Path
import bs_weekly as bw

WIDTHS = (1300, 1400)
FULL = bw.WORK / "full"


def state() -> dict:
    return json.loads((bw.HERE / "state.json").read_text(encoding="utf-8"))


def rows(f: Path) -> list[str]:
    """Verschiedene Einträge einer Lesung (Wiederholungen aus einer Schleife zählen nicht)."""
    if not f.exists():
        return []
    return list(dict.fromkeys(l for l in f.read_text(encoding="utf-8").splitlines()
                              if l.strip() and json.loads(l).get("type") in ("entry", "row")))


def ended(f: Path) -> bool:
    return f.exists() and bool(json.loads(f.read_text(encoding="utf-8")).get("ended"))


def nachtraege(v: str, s: dict) -> list[int]:
    secs = s["sections"].values()
    lo, hi = min(a for a, _ in secs), max(b for _, b in secs)
    with open(bw.HERE / v / "classify.csv", encoding="utf-8") as fh:
        part = {int(r[0]): r[1] for r in csv.reader(fh) if r and r[0].isdigit()}
    return [p for p, k in sorted(part.items()) if k == "einwohner" and lo < p <= hi + 20
            and not any(a <= p <= b for a, b in secs)]


def open_pages(v: str, s: dict) -> list[int]:
    res = FULL / f"basel{v}" / "results"
    want = [p for a, b in s["sections"].values() for p in range(a, b + 1)] + nachtraege(v, s)
    out = []
    for p in want:
        f = res / f"basel{v}_p{p:04d}_x2.json"
        if not ended(f):
            out.append(p)
    return out


def read(v: str, s: dict, pages: list[int], work: Path) -> dict[int, list[Path]]:
    """Liest die Seiten in anderen Breiten; je Seite die .json der Versuche."""
    src = bw.Source(bw.SRC / s["src"])
    tries: dict[int, list[Path]] = {p: [] for p in pages}
    todo = list(pages)
    for w in WIDTHS:
        if not todo:
            break
        d = work / f"w{w}"
        (d / "pages").mkdir(parents=True, exist_ok=True)
        imgs = []
        for p in todo:
            f = d / "pages" / f"basel{v}_p{p:04d}.jpeg"
            f.write_bytes(src.image(p, w)); imgs.append(str(f))
        bw.run([sys.executable, "run_qwen.py", "--workers", "4", "--upscale", "2", "--out", str(d / "results"), *imgs],
               work / "run.log")
        for p in todo:
            f = d / "results" / f"basel{v}_p{p:04d}_x2.json"
            if f.exists():
                tries[p].append(f)
        shutil.rmtree(d / "pages")
        todo = [p for p in todo if not any(ended(f) for f in tries[p])]
    return tries


def choose(old: Path, new: list[Path]) -> tuple[Path | None, bool]:
    """Beste Lesung und ob sie die Schlusszeile hat. Eine beendete Lesung zählt nur, wenn sie nicht deutlich kürzer
    ist als die längste vorhandene."""
    cand = [f for f in [old, *new] if f.exists() and rows(f.with_suffix(".jsonl"))]
    if not cand:
        return None, False
    n = {f: len(rows(f.with_suffix(".jsonl"))) for f in cand}
    best = max(cand, key=lambda f: n[f])
    fin = [f for f in cand if ended(f) and n[f] >= 0.9 * n[best]]
    return (max(fin, key=lambda f: n[f]), True) if fin else (best, False)


def apply(v: str, p: int, f: Path, fin: bool) -> None:
    vol = FULL / f"basel{v}"
    dst = vol / "results" / f"basel{v}_p{p:04d}_x2.json"
    bak = vol / "korrektur"; bak.mkdir(exist_ok=True)
    meta = json.loads(f.read_text(encoding="utf-8"))
    body = f.with_suffix(".jsonl").read_text(encoding="utf-8")
    if not fin:                                           # Wiederholungen entfernen, Seite als beendet führen
        body = "".join(l + "\n" for l in dict.fromkeys(x for x in body.splitlines() if x.strip()))
        meta["page_flag"] = "no_end"
        meta["ended"] = True
    meta["korrektur"] = "Nachlese " + ("mit Schlusszeile" if fin else "ohne Schlusszeile, Lesung übernommen") + f" ({f.parent.parent.name})"
    for ext in (".json", ".jsonl"):
        o = dst.with_suffix(ext)
        b = bak / f"{o.stem}.vor_nachlese{ext}"
        if o.exists() and not b.exists():
            shutil.copy(o, b)
    dst.with_suffix(".jsonl").write_text(body, encoding="utf-8")
    dst.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def volume(v: str, s: dict) -> None:
    pages = open_pages(v, s)
    if not pages:
        return
    vol = FULL / f"basel{v}"
    tries = read(v, s, pages, vol / "nachlese")
    stat = {"nachtraege": nachtraege(v, s), "mit Schlusszeile": 0, "no_end": 0, "offen": 0}
    for p in pages:
        f, fin = choose(vol / "results" / f"basel{v}_p{p:04d}_x2.json", tries[p])
        if f is None:
            stat["offen"] += 1; bw.log(f"{v}: Nachlese Bild {p}: keine Lesung"); continue
        apply(v, p, f, fin); stat["mit Schlusszeile" if fin else "no_end"] += 1
    subprocess.run([sys.executable, "collect.py", str(vol / "results"), "--volume", f"basel{v}", "--out",
                    str(vol / "entries.csv"), "--fix-allianz"], cwd=bw.WORK, check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["rsync", "-rt", "--exclude", "pages/", f"{vol}/", str(bw.SHARE / "full" / f"basel{v}") + "/"], check=False)
    with open(vol / "entries.csv", encoding="utf-8") as fh:
        n = sum(1 for _ in csv.DictReader(fh))
    st = state(); old = st[v].get("entries"); st[v].update(entries=n, nachlese=stat); bw.save_state(st)
    bw.log(f"{v}: Nachlese {len(pages)} Seiten {stat}, Einträge {old} -> {n}")


def waiting() -> bool:
    st = state()
    q = [r["volume"] for r in csv.DictReader(open(bw.HERE / "queue.csv", encoding="utf-8")) if r["stream"] == bw.STREAM and r["src"]]
    left = [v for v in q if v not in st or st[v].get("status") == "läuft"]
    return bool(left)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", nargs="+", metavar="BAND:BILD")
    ap.add_argument("--wait", action="store_true")
    a = ap.parse_args()
    bw.load_env()
    if a.probe:
        st = state()
        for x in a.probe:
            v, p = x.split(":"); p = int(p)
            old = FULL / f"basel{v}" / "results" / f"basel{v}_p{p:04d}_x2.json"
            t = read(v, st[v], [p], Path("/tmp/bs_nachlese_probe") / v)[p]
            f, fin = choose(old, t)
            print(x, "alt", len(rows(old.with_suffix(".jsonl"))),
                  [(g.parent.parent.name, len(rows(g.with_suffix(".jsonl"))), ended(g)) for g in t], "->", f and f.parent.parent.name, fin, flush=True)
        return
    while a.wait and waiting():
        time.sleep(300)
    for v, s in sorted(state().items()):
        if s.get("status") == "gelesen" and s.get("stream") == bw.STREAM:
            try:
                volume(v, s)
            except Exception as e:                        # ein Band darf die übrigen nicht aufhalten
                bw.log(f"{v}: Nachlese {e!r}")
    bw.log("Nachlese fertig")


if __name__ == "__main__":
    main()
