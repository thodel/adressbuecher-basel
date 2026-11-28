"""Fraktur-Bände 1865, 1868, 1870, 1874 (Gemini-Lesung, Prompt v2) in das Schema von 04_entries / 04_berufe.

Quelle: data/atr/basel-fraktur-v2/basel<Band>_entries.csv, erzeugt auf tei mit scripts/fraktur/ (bs_gemini.py liest
die Seiten, collect.py sammelt mit --alliance-eq --fix-tz und für 1874 --carry-heading 189-224, fix_1874.py enthält
die Einzelkorrekturen nach den Stichproben). Gemini liest Einträge, keine Zeilen: line_from/line_to bleiben leer,
die entry_id zählt die Einträge je Seite (…-E007).

Teile je Band (am Seitenbild bestimmt, 28.11.2026): Einwohner, am Ende das Firmenverzeichnis («Verzeichniß der
Handlungsfirmen»), 1874 zusätzlich das Berufsverzeichnis ab Bild 189. Ein Häuserverzeichnis gibt es in diesen Bänden
nicht, deshalb kein 05_residents.

Schreibt data/csv/04_entries_fraktur.csv (Einwohner und Firmen) und data/csv/04_berufe_fraktur.csv (1874).
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "atr" / "basel-fraktur-v2"
CSV_DIR = ROOT / "data" / "csv"

FIELDS = ["entry_id", "volume", "page", "section", "line_from", "line_to", "entry_type", "owner_flag", "dash_prefix",
          "surname", "surname_inherited", "alliance_name", "maiden_name", "forename", "title", "civil_status",
          "relation", "occupation_raw", "origin_raw", "origin_canton", "address_seq", "address_role", "street_raw",
          "building_no", "building_no_system", "city_part", "phone_flag", "heading", "parse_method",
          "parse_confidence", "residual", "text"]

# (erste Seite, Teil); der Teil gilt bis zur nächsten Grenze
SECTIONS = {
    "1865": [(11, "einwohner"), (415, "firmen")],
    "1868": [(9, "einwohner"), (222, "firmen")],
    "1870": [(9, "einwohner"), (213, "firmen")],
    "1874": [(15, "einwohner"), (174, "firmen"), (189, "berufe")],
}
RELATION = {"Sohn": "Sohn", "Sohn.": "Sohn", "Vater": "Vater", "Vater.": "Vater"}
REVIEW_FLAGS = {"no_surname", "unreadable", "hyphen", "triple"}
ORIGIN = re.compile(r"^(?:von|v\.)\s*")


def section_of(vol: str, page: int) -> str:
    sec = ""
    for first, name in SECTIONS[vol]:
        if page >= first:
            sec = name
    return sec


def convert(vol: str, r: dict) -> dict:
    page = int(r["page"])
    sec = section_of(vol, page)
    dash = r["dash_prefix"] == "1"
    civil = r["civil_status"].strip()
    relation = RELATION.get(civil, "")
    alliance, maiden = r["alliance_name"], ""
    if civil.startswith("geb"):
        alliance, maiden = "", r["alliance_name"]
    flags = set(r["qa_flags"].split())
    return {
        "entry_id": f"{vol}-{sec}-{page:03d}-E{int(r['seq']):03d}", "volume": vol, "page": page, "section": sec,
        "line_from": "", "line_to": "", "entry_type": "firma" if sec == "firmen" else "person", "owner_flag": "",
        "dash_prefix": "1" if dash else "", "surname": r["surname"], "surname_inherited": "1" if dash else "",
        "alliance_name": alliance, "maiden_name": maiden, "forename": r["forename"], "title": r["title"],
        "civil_status": "" if relation else civil, "relation": relation, "occupation_raw": r["occupation"],
        "origin_raw": ORIGIN.sub("", r["origin"]).strip(), "origin_canton": "", "address_seq": "1",
        "address_role": "", "street_raw": r["street"], "building_no": r["building_no"], "building_no_system": "neu",
        "city_part": "", "phone_flag": "", "heading": r["heading"], "parse_method": "gemini-v2",
        "parse_confidence": "review" if flags & REVIEW_FLAGS else ("medium" if flags else "high"),
        "residual": r["qa_flags"], "text": r["text"],
    }


def main() -> None:
    entries, berufe = [], []
    for vol in SECTIONS:
        with (SRC / f"basel{vol}_entries.csv").open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if int(r["page"]) < SECTIONS[vol][0][0]:
                    continue
                row = convert(vol, r)
                (berufe if row["section"] == "berufe" else entries).append(row)
    for name, rows in (("04_entries_fraktur.csv", entries), ("04_berufe_fraktur.csv", berufe)):
        with (CSV_DIR / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, FIELDS)
            w.writeheader()
            w.writerows(rows)
        print(name, len(rows))


if __name__ == "__main__":
    main()
