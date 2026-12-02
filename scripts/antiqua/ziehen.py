"""Stichprobe für Antiqua-Bände ziehen (im Wurzelverzeichnis des Repos, nach scripts/04_antiqua.py).

    python3 scripts/antiqua/ziehen.py --out /pfad/arbeit --n 20 --zug 1 1908 1909

Schreibt nach --out: ziehung.json (für bogen.py auf tei), stichprobe_<Jahr>.json und felder_<Jahr>.txt (Felder je Eintrag zum
Beurteilen am Bild). Seed «basel-<Jahr>-z<Zug>»; ein zweiter Zug lässt die Einträge der früheren in --out liegenden weg.
Bände in HOLD (04_antiqua.py) haben keine CSV: erst herausnehmen, dann ziehen.
"""
import argparse
import csv
import gzip
import json
import random
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("years", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--zug", type=int, default=1)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    draw = {}
    for y in a.years:
        rows = [r for n in ("entries", "berufe") for r in csv.DictReader(open(f"data/csv/04_{n}_{y}.csv", encoding="utf-8"))]
        f = a.out / f"stichprobe_{y}.json"
        seen = {r["entry_id"] for p in a.out.glob(f"stichprobe_{y}*.json") for r in json.loads(p.read_text())} if a.zug > 1 else set()
        if a.zug > 1:
            f = a.out / f"stichprobe_{y}_z{a.zug}.json"
        sample = random.Random(f"basel-{y}-z{a.zug}").sample([r for r in rows if r["entry_id"] not in seen], a.n)
        f.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
        pages: dict[int, list] = {}
        with gzip.open(f"data/qwen/{y}/entries.csv.gz", "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                pages.setdefault(int(r["page"]), []).append(r)
        draw[y] = []
        for r in sample:      # Lage auf der Seite: Zeilen geschätzt, 37 Zeichen je Zeile, zwei gleich lange Spalten
            seq, total, at, head = int(r["entry_id"].rsplit("E", 1)[1]), 0, 0.0, ""
            for q in pages[int(r["page"])]:
                if q["heading"] and q["heading"] != head:
                    total, head = total + 2, q["heading"]
                n = 1 + max(0, (len(q["text"]) - 1) // 37)
                if int(q["seq"]) == seq:
                    at = total + n / 2
                total += n
            draw[y].append({"id": r["entry_id"], "page": int(r["page"]), "pos": at / max(total, 1)})
        with (a.out / f"felder_{f.stem.split('_', 1)[1]}.txt").open("w", encoding="utf-8") as o:
            for i, r in enumerate(sample, 1):
                o.write(f"{i}. Bild {r['page']} | Familienname={r['surname']} | Allianzname={r['alliance_name']} | Vorname={r['forename']}"
                        f" | Titel={r['title']} | Stand={r['civil_status']} | Bezug={r['relation']} | Beruf={r['occupation_raw']}"
                        f" | Strasse={r['street_raw']} | Nr={r['building_no']} | Telefon={'ja' if r['phone_flag'] else 'nein'}"
                        f" | Rubrik={r['heading']} | Firma={'ja' if r['entry_type'] == 'firma' else 'nein'}\n   gelesene Zeile: {r['text']}\n")
    (a.out / "ziehung.json").write_text(json.dumps(draw), encoding="utf-8")
    print({y: len(v) for y, v in draw.items()})


if __name__ == "__main__":
    main()
