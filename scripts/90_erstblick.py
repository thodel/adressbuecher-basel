"""90_erstblick.py — Kontrollansicht der Welle-2-Daten als statische Seite (GitHub Pages).

    python scripts/90_erstblick.py --out web/index.html

Liest data/csv/04_entries.csv, 04_berufe.csv, 05_buildings.csv, 05_residents.csv,
05_buildings_geo.csv (was vorhanden ist) sowie data/review/flags.csv und bettet alles als JSON in eine Seite
mit Reitern, Volltextfilter, Bandfilter und **Flagging je Zeile** ein:

- Ein Flag (Grund + Notiz) wird im Browser gespeichert (localStorage) und als CSV
  exportiert (Download auf Pages; Zwischenablage, wo der Download gesperrt ist).
  `scripts/91_merge_flags.py` mischt den Export nach `data/review/flags.csv`; die Seite
  zeigt diese Flags beim nächsten Bau als «gemeldet».
- Je Zeile ein Link, der ein vorausgefülltes GitHub-Issue öffnet (Repo-URL unten).

Kein Server, keine externen Daten; die Seitenbilder (Staatsarchiv Basel-Stadt, gemeinfrei)
sind nicht eingebettet, dafür verweist jede Zeile auf die Seite im Digitalen Lesesaal; die
Verortung verweist auf das HGB-Dossier im Archivkatalog (ld.bs.ch).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
from collections import defaultdict
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import site_nav  # noqa: E402  gemeinsame Navigation und Feldsuche aller Adressbuch-Seiten
import site_fonts  # noqa: E402  Schriften lokal (fonts/)

CSV_DIR = Path("data/csv")
REVIEW = Path("data/review/flags.csv")
REPO_URL = "https://github.com/thodel/adressbuecher-basel"
DLS = {"1841": "https://dls.staatsarchiv.bs.ch/records/1225921", "1850": "https://dls.staatsarchiv.bs.ch/records/1225925",
       "1862": "https://dls.staatsarchiv.bs.ch/records/1225927"}
# 1841, 1850 und 1862 sind in die Seite eingebettet; die Bände ab 1865 (Fraktur: 04_fraktur.py, Antiqua: 04_antiqua.py)
# schreibt main() je Band und Reiter nach data/<Band>-<Reiter>.json.gz, die Seite lädt sie beim Wählen des Bandes.
with Path("data/qwen/queue.csv").open(encoding="utf-8") as _fh:
    DLS.update({_r["volume"]: _r["dls"] for _r in csv.DictReader(_fh)})


def later_files() -> dict[str, list[str]]:
    """Reiter → CSV der nachgeladenen Bände."""
    out = {}
    for key, name in (("einwohner", "entries"), ("berufe", "berufe")):
        fs = [p.name for p in CSV_DIR.glob(f"04_{name}_[0-9][0-9][0-9][0-9].csv")]
        out[key] = [f"04_{name}_fraktur.csv"] * (CSV_DIR / f"04_{name}_fraktur.csv").exists() + sorted(fs)
    return out

TABS = [
    ("einwohner", "Einwohner", ["04_entries.csv"], "entry_id",
     ["entry_id", "volume", "page", "owner_flag", "surname", "alliance_name", "maiden_name", "forename",
      "civil_status", "relation", "occupation_raw", "origin_raw", "street_raw", "building_no", "phone_flag",
      "building_no_system", "city_part", "address_role", "heading", "entry_type", "parse_confidence", "residual", "other_volume", "zeitreise", "text"]),
    ("gebaeude", "Gebäude", ["05_buildings.csv"], "building_id",
     ["building_id", "volume", "page", "building_nos", "marker", "house_no_old", "quarter", "house_name",
      "city_part", "street_raw", "owner_text", "building_type", "owner_same_as_prev", "parse_confidence", "note"]),
    ("bewohner", "Bewohner", ["05_residents.csv"], "entry_id",
     ["entry_id", "volume", "page", "building_no", "surname", "alliance_name", "maiden_name", "forename",
      "civil_status", "relation", "occupation_raw", "origin_raw", "parse_confidence", "residual", "text"]),
    ("berufe", "Berufe", ["04_berufe.csv"], "entry_id",
     ["entry_id", "volume", "page", "heading", "surname", "alliance_name", "forename", "occupation_raw",
      "street_raw", "building_no", "phone_flag", "entry_type", "parse_confidence", "residual", "other_volume", "zeitreise", "text"]),
    ("telefon", "Telefonbuch", ["20_phonebook_links.csv"], "pb_id",
     ["pb_id", "year", "batch", "surname", "alliance_name", "forename", "occupation_raw", "street_raw",
      "building_no", "entry_type", "match_level", "n_refs", "match_refs", "parse_confidence"]),
    ("normdaten", "Normdaten", ["10_authority_links.csv"], "entry_id",
     ["entry_id", "volume", "kind", "surname", "forename", "occupation", "tier", "label", "birth", "death", "evidence",
      "n_candidates", "hls_check", "wd_url", "hls_url", "gnd_url", "wd_description"]),
    ("geo", "Verortung", ["05_buildings_geo.csv"], "building_id",
     ["building_id", "volume", "street_raw", "building_no", "house_no_old", "space", "match_method",
      "n_candidates", "dossier_id", "dossier_title", "check_old_no", "geo_confidence", "lat", "lon"]),
]

LABELS = {"other_volume": "Andere Bände", "zeitreise": "Karte damals", "entry_id": "ID", "building_id": "ID", "volume": "Band", "page": "PDF-S.", "owner_flag": "*",
          "building_no_system": "Nr.-System", "city_part": "Stadtteil", "house_no_old": "alte Nr.", "quarter": "Quartier",
          "house_name": "Hausname", "space": "Nummernraum", "match_method": "Methode", "n_candidates": "Dossiers",
          "dossier_id": "HGB-Dossier", "dossier_title": "Adresse 1862 (HGB)", "check_old_no": "alte Nr. ✓",
          "geo_confidence": "Geo-Konf.", "lat": "Lat", "lon": "Lon", "pb_id": "ID", "year": "Jahr", "batch": "Batch",
          "match_level": "Treffer 1862", "n_refs": "Anz.", "match_refs": "Einträge 1862",
          "kind": "Art", "occupation": "Beruf/Amt", "tier": "Stufe", "label": "Person (Wikidata)", "birth": "geb.", "death": "gest.",
          "evidence": "Belege", "n_candidates": "Kand.", "hls_check": "HLS-Prüfung", "wd_url": "Wikidata", "hls_url": "HLS",
          "gnd_url": "GND", "wd_description": "Beschreibung",
          "surname": "Name", "alliance_name": "Allianz", "maiden_name": "geb.", "forename": "Vorname",
          "civil_status": "Stand", "relation": "Bezug", "occupation_raw": "Beruf", "origin_raw": "Heimatort",
          "origin_canton": "Kt.", "street_raw": "Strasse", "building_no": "Nr.", "address_role": "Adressrolle",
          "phone_flag": "Tel.", "entry_type": "Typ", "parse_confidence": "Konfidenz", "residual": "Rest/Notiz",
          "text": "ATR-Zeile", "building_nos": "Nr.", "marker": "Marke", "owner_text": "Eigentümer",
          "building_type": "Gebäudeart", "owner_same_as_prev": "Ditto", "note": "Notiz", "heading": "Rubrik"}

REASONS = ["ATR-Lesefehler", "Parser: Feld falsch", "Parser: Eintrag falsch getrennt", "Abschnitt/Rubrik falsch",
           "Quelle: Druckfehler", "Dublette", "Anderes"]


def lv95(lat: float, lon: float) -> tuple[int, int]:
    """WGS84 → LV95 (Näherung von swisstopo, auf ~1 m genau)."""
    p, l = (lat * 3600 - 169028.66) / 10000, (lon * 3600 - 26782.5) / 10000
    e = 2600072.37 + 211455.93 * l - 10938.51 * l * p - 0.36 * l * p * p - 44.54 * l ** 3
    n = 1200147.07 + 308807.95 * p + 3745.25 * l * l + 76.63 * p * p - 194.56 * l * l * p + 119.79 * p ** 3
    return round(e), round(n)


def load_links() -> dict:
    """web/telefon.csv (80_telefon.py) → je entry_id ein Zellwert. Die anderen Bände: other_rows() und write_other()."""
    phone = {}
    if Path("web/telefon.csv").exists():
        for r in csv.DictReader(Path("web/telefon.csv").open(encoding="utf-8")):
            phone[r["entry_id"]] = "|".join(r[k].replace("|", "/") for k in ("how", "ptt_year", "ptt_name", "ptt_street", "ptt_phone", "entity_id", "image"))
    return phone


PHONE = load_links()
BAENDE_CSV, BAENDE_DIR = Path("web/baende.csv"), Path("web/baende")  # aus scripts/81_baende.py


def pack_other() -> None:
    """web/baende.csv (nicht im Repo) → web/baende/<Band>.csv.gz, je Band des Eintrags (entry_id beginnt mit dem Band).

    Seit 18.12.2026 sind alle Bände verknüpft (17 Mio. Verweise); eine Datei wäre für GitHub zu gross. Gepackt wird nur,
    wenn die .csv neuer ist als alle Teile; Teile ohne Zeilen werden gelöscht. mtime=0: gleiche Daten, gleiche Bytes.
    Wie pack_other in adressbuecher-zuerich/scripts/90_seite.py."""
    parts = sorted(BAENDE_DIR.glob("*.csv.gz"))
    if not BAENDE_CSV.exists() or (parts and BAENDE_CSV.stat().st_mtime <= max(q.stat().st_mtime for q in parts)):
        return
    with BAENDE_CSV.open(encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        rows: dict[str, list[list[str]]] = defaultdict(list)
        for r in rd:
            rows[r[0][:4]].append(r)
    BAENDE_DIR.mkdir(parents=True, exist_ok=True)
    for q in parts:
        if q.name.split(".")[0] not in rows:
            q.unlink()
    for vol, rs in rows.items():
        with gzip.GzipFile(BAENDE_DIR / f"{vol}.csv.gz", "wb", mtime=0) as gz, \
                io.TextIOWrapper(gz, encoding="utf-8", newline="") as dst:
            w = csv.writer(dst)  # \r\n wie DictWriter in 81_baende.py
            w.writerow(head)
            w.writerows(rs)


def other_rows(gz: Path):
    """Eine Datei web/baende/<Band>.csv.gz → dict je Treffer."""
    with gzip.open(gz, "rt", encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh)


def write_other(ddir: Path) -> list[str]:
    """Andere Bände → data/<Band>-andere.json.gz ({entry_id: «Band|Stufe|ID|Text|Belege» durch «;;»}), Band für Band, damit
    nie alle Treffer zugleich im Speicher liegen; die Seite lädt die Datei mit dem Band. → die Bände mit Treffern."""
    pack_other()
    vols = []
    for gz in sorted(BAENDE_DIR.glob("*.csv.gz")):
        by: dict[str, list] = defaultdict(list)
        for x in other_rows(gz):
            by[x["entry_id"]].append(x)
        cell = {k: ";;".join("|".join(x[f].replace("|", "/").replace(";;", ";") for f in ("other_volume", "tier", "other_id", "other_text", "evidence"))
                             for x in sorted(rs, key=lambda x: x["other_volume"])) for k, rs in by.items()}
        v = gz.name.split(".")[0]
        (ddir / f"{v}-andere.json.gz").write_bytes(gzip.compress(json.dumps(cell, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
        vols.append(v)
    return vols


def load_geo() -> tuple[dict, dict]:
    """(Band, Strasse, Nr.) → (E, N) je Haus und (Band, Strasse) → Mittelpunkt aus 05_buildings_geo.csv (HGB)."""
    house, street = {}, {}
    p = CSV_DIR / "05_buildings_geo.csv"
    if p.exists():
        acc = {}
        for r in csv.DictReader(p.open(encoding="utf-8")):
            if r["e"] and r["n"]:
                e, n = round(float(r["e"])), round(float(r["n"]))
                house[(r["volume"], r["street_raw"], r["building_no"])] = (e, n)
                acc.setdefault((r["volume"], r["street_raw"]), []).append((e, n))
        street = {k: (round(sum(x[0] for x in v) / len(v)), round(sum(x[1] for x in v) / len(v))) for k, v in acc.items()}
    return house, street


HOUSE, STREET = load_geo()


def zeitreise(r: dict) -> str:
    g = HOUSE.get((r["volume"], r.get("street_raw", ""), r.get("building_no", "")))
    if g:
        return f"{g[0]},{g[1]},2"
    g = STREET.get((r["volume"], r.get("street_raw", "")))
    return f"{g[0]},{g[1]},1" if g else "2611350,1267450,0"  # sonst Marktplatz


def load(files: list[str], cols: list[str], more: bool = True) -> list[list[str]]:
    """Zeilen der CSV in der Folge von cols; more: weitere CSV-Spalten an cols anhängen."""
    rows = []
    extra = set()
    for f in files if more else []:  # weitere CSV-Spalten: nur für die Feldsuche, in der Tabelle verborgen
        p = CSV_DIR / f
        if p.exists():
            with p.open(encoding="utf-8") as fh:
                rd = csv.DictReader(fh)
                extra.update(site_nav.extra_columns(list(rd), rd.fieldnames, cols))
    cols += sorted(extra)
    for f in files:
        p = CSV_DIR / f
        if not p.exists():
            continue
        with p.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if f.startswith("20_") and r.get("match_level") not in ("name_addr", "name_street"):
                    continue                                   # Telefon-Reiter: nur Namenstreffer
                if f.startswith("10_authority"):
                    h = (r.get("hls_id") or "").zfill(6) if r.get("hls_id") else ""
                    r["wd_url"] = f"https://www.wikidata.org/wiki/{r['qid']}" if r.get("qid") else ""
                    r["hls_url"] = f"https://hls-dhs-dss.ch/de/articles/{h}/" if h else ""
                    r["gnd_url"] = f"https://d-nb.info/gnd/{r['gnd']}" if r.get("gnd") else ""
                if "zeitreise" in cols:
                    r["other_volume"] = ""  # nachgeladen: data/<Band>-andere.json.gz (write_other)
                    r["zeitreise"] = zeitreise(r)
                row = [r.get(c, "") for c in cols]
                if cols[0] == "entry_id" and r.get("address_seq") and r["address_seq"] not in ("", "1"):
                    row[0] = f"{row[0]}#{r['address_seq']}"
                rows.append(row)
    return rows


GEO_DIR = Path("data/geo")


def analyses(data: dict) -> dict:
    """Kennzahlen aus den CSV, reproduzierbar beim Bau der Seite."""
    from collections import Counter, defaultdict
    out = {"bands": sorted({r[1] for k in data for r in data[k]["rows"]})}
    counts = {k: Counter(r[1] for r in data[k]["rows"]) for k in data if k != "geo"}
    out["counts"] = {k: {b: counts[k].get(b, 0) for b in out["bands"]} for k in counts}
    # Berufe je Band: roh (keine Normalisierung vorhanden), Schlusspunkt weg, aus Einwohner + Bewohner
    occ = defaultdict(Counter)
    for k in ("einwohner", "bewohner"):
        if k not in data:
            continue
        ci = data[k]["cols"].index("occupation_raw")
        for r in data[k]["rows"]:
            o = (r[ci] or "").strip().rstrip(".")
            if o:
                occ[r[1]][o] += 1
    out["occupations"] = {b: occ[b].most_common(25) for b in out["bands"]}
    out["occupations_total"] = {b: sum(occ[b].values()) for b in out["bands"]}
    # Bewohner je Gebäude
    if "bewohner" in data and "gebaeude" in data:
        bi = data["bewohner"]["cols"].index("building_no"); per = defaultdict(Counter)
        res_by_b = defaultdict(int)
        for r in data["bewohner"]["rows"]:
            res_by_b[(r[1], r[0].rsplit("-", 2)[0], r[bi])] += 1
        # genauer über building_id der Bewohner-CSV
        res_ids = Counter()
        with (CSV_DIR / "05_residents.csv").open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                res_ids[r["building_id"]] += 1
        dist = defaultdict(Counter)
        for r in data["gebaeude"]["rows"]:
            n = res_ids.get(r[0], 0)
            dist[r[1]]["6+" if n >= 6 else str(n)] += 1
        out["residents_per_building"] = {b: {c: dist[b].get(c, 0) for c in ("0", "1", "2", "3", "4", "5", "6+")} for b in out["bands"]}
    # Strassen nach Einträgen (Register 1841/1862; 1850 aus dem Nummernbuch, das Register nennt keine Strasse)
    streets = defaultdict(Counter)
    si = data["einwohner"]["cols"].index("street_raw")
    for r in data["einwohner"]["rows"]:
        if r[si]:
            streets[r[1]][r[si].rstrip(".")] += 1
    if "gebaeude" in data:
        gi = data["gebaeude"]["cols"].index("street_raw")
        for r in data["gebaeude"]["rows"]:
            if r[1] == "1850" and r[gi]:
                streets["1850"][r[gi]] += 1
    out["streets"] = {b: streets[b].most_common(20) for b in out["bands"]}
    out["streets_source"] = {"1841": "Register", "1850": "Nummernbuch", "1862": "Einwohnerverzeichnis"}
    # Sternanteile je Band (der Stern bedeutet in Basel nicht Bürgerrecht)
    star = {}
    if "gebaeude" in data:
        mi = data["gebaeude"]["cols"].index("marker")
        for b in out["bands"]:
            rows = [r for r in data["gebaeude"]["rows"] if r[1] == b]
            star[b] = {"n": len(rows), "star": sum(1 for r in rows if "*" in (r[mi] or ""))}
    out["star"] = star
    kb = Counter()
    ci = data["einwohner"]["cols"].index("city_part")
    for r in data["einwohner"]["rows"]:
        if r[1] == "1850":
            kb["Kleinbasel" if r[ci] == "Kleinbasel" else "Grossbasel"] += 1
    out["kleinbasel_1850"] = dict(kb)
    try:
        out["geo"] = json.loads((GEO_DIR / "summary.json").read_text(encoding="utf-8"))
    except Exception:
        out["geo"] = {}
    out["authority"] = {}
    if (CSV_DIR / "10_authority_links.csv").exists():
        with (CSV_DIR / "10_authority_links.csv").open(encoding="utf-8") as fh:
            al = list(csv.DictReader(fh))
        wl = [x for x in al if x["tier"] == "wahrscheinlich"]
        out["authority"] = {
            "tiers": dict(Counter(x["tier"] for x in al)),
            "by_vol": {b: sum(1 for x in wl if x["volume"] == b) for b in out["bands"]},
            "persons": len({x["qid"] for x in wl}), "persons_hls": len({x["qid"] for x in wl if x["hls_id"]}),
            "checked": dict(Counter(x["hls_check"].split(":")[0] for x in al if x["hls_id"] and x["hls_check"] and x["hls_check"] != "ungeprüft")),
        }
    out["phone"] = []
    if (CSV_DIR / "20_phonebook_summary.csv").exists():
        with (CSV_DIR / "20_phonebook_summary.csv").open(encoding="utf-8") as fh:
            out["phone"] = [{k: (int(v) if v.isdigit() else v) for k, v in r.items()} for r in csv.DictReader(fh)]
    out["wohnorte"] = []  # scripts/61_wohnorte.py (Issue #1)
    if (CSV_DIR / "61_wohnorte_stats.csv").exists():
        with (CSV_DIR / "61_wohnorte_stats.csv").open(encoding="utf-8") as fh:
            out["wohnorte"] = list(csv.DictReader(fh))
    return out


def load_geo() -> dict:
    geo = {}
    for p in sorted(GEO_DIR.glob("buildings_*.geojson")):
        geo[p.stem.replace("buildings_", "")] = json.loads(p.read_text(encoding="utf-8"))
    return geo


def span() -> str:
    years = [int(y) for fs in later_files().values() for f in fs for y in [f[-8:-4]] if y.isdigit()]
    return f"1841–{max(years, default=1874)}"


def load_flags() -> list[dict]:
    if not REVIEW.exists():
        return []
    with REVIEW.open(encoding="utf-8") as fh:
        return [{"table": r["table"], "id": r["id"], "reason": r["reason"], "note": r["note"],
                 "by": r.get("by", ""), "date": r.get("date", "")}
                for r in csv.DictReader(fh) if r.get("status", "open") != "fixed"]


TEMPLATE = r"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Basel Adressdaten Kontrolle</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="fonts/fonts.css">

<style>
/* Layout: Werkzeug — Kopf mit Filtern und Flag-Leiste, darunter eine Tabelle, die den Rest füllt. */
:root {
  --bg: #f6f5f1; --paper: #ffffff; --fg: #1d2129; --muted: #5c6370; --line: #d9d7cf;
  --accent: #7a2e2e; --accent-soft: #f1e3e1; --ok: #2f6f4e; --warn: #9a6b11; --bad: #a33a2a; --flag: #fff3c4;
  --font-body: "Source Sans 3", "Segoe UI", system-ui, sans-serif;
  --font-data: "Source Code Pro", ui-monospace, Menlo, monospace;
}
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg: #15171b; --paper: #1d2026; --fg: #e8e6df; --muted: #a39f94; --line: #353942;
  --accent: #d08a84; --accent-soft: #3a2626; --ok: #7fc39d; --warn: #d9b35a; --bad: #e08a79; --flag: #3b3418; color-scheme: dark } }
:root[data-theme="dark"] {
  --bg: #15171b; --paper: #1d2026; --fg: #e8e6df; --muted: #a39f94; --line: #353942;
  --accent: #d08a84; --accent-soft: #3a2626; --ok: #7fc39d; --warn: #d9b35a; --bad: #e08a79; --flag: #3b3418; color-scheme: dark }
html, body { height: 100%; }
body { background: var(--bg); color: var(--fg); font-family: var(--font-body); font-size: 15px; line-height: 1.4;
  padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px));
  padding-block: 16px; display: flex; flex-direction: column; gap: 10px; box-sizing: border-box; margin: 0; }
header { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 20px; }
h1 { font-size: 1.3rem; margin: 0; font-weight: 700; letter-spacing: -0.01em; text-wrap: balance; }
.sub { color: var(--muted); font-size: 0.88rem; margin: 0; }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; }
.nav { font-size: 0.9rem; color: var(--muted); }
.nav a { color: var(--accent); font-weight: 600; text-decoration: none; }
.nav a:hover, .nav a:focus-visible { text-decoration: underline; }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
button { font: inherit; cursor: pointer; }
.tabs button { font-weight: 600; background: transparent; color: var(--muted); border: 1px solid var(--line); border-radius: 999px; padding: 4px 12px; }
.tabs button[aria-selected="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
input[type="search"], select, input[type="text"] { font: inherit; padding: 5px 9px; border: 1px solid var(--line); border-radius: 6px; background: var(--paper); color: var(--fg); min-width: 0; }
input[type="search"] { flex: 1 1 220px; }
.count { color: var(--muted); font-variant-numeric: tabular-nums; font-size: 0.9rem; }
.flagbar { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: center; padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--paper); font-size: 0.9rem; }
.flagbar .n { font-weight: 700; color: var(--accent); font-variant-numeric: tabular-nums; }
.btn { border: 1px solid var(--line); background: var(--paper); color: var(--fg); border-radius: 6px; padding: 4px 10px; }
.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.wrap { flex: 1 1 auto; min-height: 0; overflow: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--paper); }
table { border-collapse: collapse; width: max-content; min-width: 100%; font-size: 13.5px; }
th, td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--line); vertical-align: top; white-space: nowrap; max-width: 32ch; overflow: hidden; text-overflow: ellipsis; }
td.wide { white-space: normal; max-width: 48ch; }
th { position: sticky; top: 0; background: var(--paper); font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); z-index: 1; }
td.num, td.id { font-family: var(--font-data); font-variant-numeric: tabular-nums; font-size: 12.5px; }
tr.flagged td { background: var(--flag); }
tr.reported td:first-child::before { content: "✓ "; color: var(--ok); font-weight: 700; }
.pill { display: inline-block; border-radius: 999px; padding: 0 8px; font-size: 0.74rem; font-weight: 600; line-height: 1.5; }
.pill.high { background: color-mix(in srgb, var(--ok) 18%, transparent); color: var(--ok); }
.pill.medium { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }
.pill.review { background: color-mix(in srgb, var(--bad) 18%, transparent); color: var(--bad); }
a.ov { margin-right: 4px; color: var(--muted); }
a.ov.hi { color: var(--accent); font-weight: 600; }
.star { color: var(--accent); font-weight: 700; }
td.act { white-space: nowrap; }
td.act select, td.act input { font-size: 12.5px; padding: 2px 5px; }
td.act input[type="text"] { width: 14ch; }
td.act a { color: var(--muted); font-size: 12px; margin-left: 6px; }
.more { display: block; width: 100%; padding: 8px; background: var(--accent-soft); color: var(--fg); border: 0; }
.legend { color: var(--muted); font-size: 0.84rem; margin: 0; }
.legend b { color: var(--fg); }
#toast { position: fixed; bottom: calc(12px + env(safe-area-inset-bottom, 0px)); right: calc(12px + env(safe-area-inset-right, 0px)); background: var(--fg); color: var(--bg); padding: 8px 14px; border-radius: 8px; font-size: 0.9rem; }
.chip { display: inline-flex; gap: 6px; align-items: center; background: var(--accent-soft); border: 1px solid var(--accent); border-radius: 999px; padding: 2px 4px 2px 10px; font-size: 0.88rem; }
.chip button { border: 0; background: transparent; color: var(--accent); font-weight: 700; padding: 0 6px; cursor: pointer; }
.chip .tabhit { text-decoration: underline; font-weight: 600; }
.panel { flex: 1 1 auto; min-height: 0; overflow: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--paper); padding: 12px 16px; }
.panel h2 { font-size: 1.05rem; margin: 14px 0 6px; }
.panel h2:first-child { margin-top: 0; }
.panel p { margin: 4px 0 8px; color: var(--muted); font-size: 0.9rem; max-width: 80ch; }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px 24px; }
.chart h3 { font-size: 0.9rem; margin: 0 0 4px; color: var(--muted); font-weight: 600; }
.bars { display: grid; grid-template-columns: minmax(10ch, max-content) 1fr max-content; gap: 2px 8px; align-items: center; font-size: 13px; }
.bars .lbl { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 24ch; }
.bars .bar { height: 12px; background: var(--accent); border-radius: 2px; min-width: 1px; }
.bars .val { font-family: var(--font-data); font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
table.wo { border-collapse: collapse; font-size: 0.9rem; margin: 6px 0; } table.wo th, table.wo td { padding: 3px 8px; border-bottom: 1px solid var(--line); text-align: left; } table.wo td.n { text-align: right; font-variant-numeric: tabular-nums; }
.wobar { display: inline-flex; width: 160px; height: 11px; border: 1px solid var(--line); vertical-align: -1px; } .wobar span { background: var(--accent-2, #2f5f8f); } .wobar span.um { background: var(--accent, #7a2e2e); }
.kpi { display: flex; flex-wrap: wrap; gap: 10px 22px; margin: 6px 0 10px; }
.kpi div { font-size: 0.9rem; color: var(--muted); } .kpi b { display: block; font-size: 1.3rem; color: var(--fg); font-variant-numeric: tabular-nums; }
.panel[hidden], .wrap[hidden] { display: none; }
@media (max-width: 600px) { body { font-size: 14px; } th, td { max-width: 22ch; } td.act input[type="text"] { width: 9ch; } }
__NAVCSS__
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
</style>
__CITYBAR__
<header>
  __CITYNAV__
  <h1>Adressbücher Basel __SPAN__: Kontrolle der Datensätze</h1>
  <p class="sub">Stand __DATE__ · Rohdaten aus der ATR-Lesung (1841–1862 Gemini 3.8 Flash, 1865–1874 Gemini 3.5 Flash, ab 1877 qwen3.8), ohne Normalisierung; die Bände ab 1865 laden erst, wenn sie oben gewählt sind; Verortung über das Historische Grundbuch Basel (Lizenz der Standortpunkte offen, siehe Karte). Fehler hier markieren; die Flags gehen per CSV oder Issue ins Repo.</p>
</header>
<div class="toolbar">
  <div class="tabs" role="tablist" id="tabs"></div>
  <select id="vol" aria-label="Band"><option value="">alle geladenen Bände</option></select>
  <select id="conf" aria-label="Konfidenz"><option value="">alle Konfidenzen</option><option value="high">high</option><option value="medium">medium</option><option value="review">review</option></select>
  <label><input type="checkbox" id="onlyflag"> nur markierte</label>
  <span id="colfilter" class="chip" hidden></span>
  <input id="q" type="search" placeholder="Suchen: Name, Beruf, Strasse, Heimatort, ID …" aria-label="Suchen">
  <span class="count" id="count"></span>
</div>
__FSPANEL__
<div class="flagbar">
  <span><span class="n" id="nflags">0</span> Flags in diesem Browser · <span id="nreported">0</span> bereits im Repo gemeldet</span>
  <button class="btn primary" id="dl">Flags als CSV herunterladen</button>
  <button class="btn" id="copy">CSV in die Zwischenablage</button>
  <button class="btn" id="clear">Flags löschen</button>
  <span class="sub">Danach: <code>python scripts/91_merge_flags.py &lt;datei.csv&gt;</code> und committen.</span>
</div>
<p class="legend"><b>*</b> im Register 1841 (Nachtrag) = Häuserkauf während des Drucks · <b>Marke *</b> im Nummernbuch 1841 = Gebäude <i>nicht</i> vom Eigentümer bewohnt · <b>Stadtteil «Kleinbasel»</b> im Register 1850 = Stern vor der Nummer (Kleinbasel zählt ab 1) · <b>Nr.-System</b>: alt = stadtweite Hausnummer (1841/1850), neu = Nummer je Strasse (1862) · <b>Verortung</b> (Karte: <a href="karte.html">Gebäude und Strassen</a>): über die HGB-Dossiers (Adresse 1862 ↔ alte Nummer), Methode street_no/old_no = eindeutig, _multi = Schwerpunkt, _base = Hauptnummer ohne Buchstaben · <b>Konfidenz</b>: high = Zeile ging vollständig auf, medium = Hinweis in Rest/Notiz, review = nicht zuordenbar · <b>✓</b> = Flag schon im Repo · <b>Seite</b> öffnet den Band im Digitalen Lesesaal des Staatsarchivs · <b>Andere Bände</b>: dieselbe Person in den anderen Bänden (automatisch; fett = sicher) · <b>Karte damals</b>: historische Karte des Jahres bei swisstopo am Haus (HGB) oder an der Strasse.</p>
<div class="wrap" id="tablewrap"><table id="t"><thead></thead><tbody></tbody></table><button class="more" id="more" hidden>weitere Zeilen zeigen</button></div>
<div class="panel" id="analysen" hidden></div>
<div id="toast" hidden></div>
<script>
__FSJS__
const FSTX = __FSTX__;
const DATA = __DATA__;
const ANA = __ANA__;
const LABELS = __LABELS__;
const REASONS = __REASONS__;
const REPORTED = __REPORTED__;
const REPO = "__REPO__";
const PAGE = 300;
const KEY = 'basel.flags.v1';
const DLS = __DLS__;
const P = new URLSearchParams(location.search);
const hashTab = location.hash.replace('#','');
let tab = P.get('tab') && (DATA[P.get('tab')] || ['analysen','karte'].includes(P.get('tab'))) ? P.get('tab') : ((hashTab in DATA || ['analysen','karte'].includes(hashTab)) ? hashTab : Object.keys(DATA)[0]);
let colF = P.get('col') || '', valF = P.get('val') || '', labelF = P.get('label') || '';
let shown = PAGE;
let flags = {};
try { flags = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { flags = {}; }
const reported = {}; for (const f of REPORTED) reported[f.table + '|' + f.id] = f;
const $ = id => document.getElementById(id);
const tabsEl = $('tabs'), q = $('q'), vol = $('vol'), conf = $('conf'), onlyflag = $('onlyflag');
const thead = document.querySelector('#t thead'), tbody = document.querySelector('#t tbody'), more = $('more'), count = $('count');
const vols = new Set(); for (const k in DATA) if (k !== 'telefon') for (const r of DATA[k].rows) vols.add(r[1]);
const LATER = __LATER__, loaded = {}, ANDERE_VOLS = new Set(__ANDERE__), ANDERE = {};
for (const v in LATER) vols.add(v);
async function andere(v) {   // «Andere Bände» des Bandes nachladen
  if (!ANDERE_VOLS.has(v) || ANDERE[v]) return;
  ANDERE[v] = {};
  try {
    const res = await fetch(`data/${v}-andere.json.gz`); if (!res.ok) throw new Error(res.status);
    ANDERE[v] = await new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).json();
  } catch (e) { delete ANDERE[v]; toast(`Andere Bände zu ${v} konnten nicht geladen werden`); }
}
async function ensure(v) {   // Band und seine «Andere Bände» nachladen; ohne Band die der geladenen Bände
  await ensureRows(v);
  for (const w of (v ? [v] : [...vols].filter(x => !LATER[x] || loaded[x]))) await andere(w);
}
async function ensureRows(v) {   // Band nachladen: hängt seine Zeilen an die Reiter
  if (!LATER[v] || loaded[v]) return;
  loaded[v] = 1; count.textContent = `Band ${v} wird geladen …`;
  try {
    for (const k of LATER[v]) {
      const res = await fetch(`data/${v}-${k}.json.gz`); if (!res.ok) throw new Error(res.status);
      const rows = await new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).json();
      DATA[k].rows = DATA[k].rows.concat(rows);
      for (const b of tabsEl.children) if (b.dataset.k === k) b.textContent = `${DATA[k].label} (${DATA[k].rows.length.toLocaleString('de-CH')})`;
    }
  } catch (e) { loaded[v] = 0; toast(`Band ${v} konnte nicht geladen werden`); }
}
[...vols].sort().forEach(v => { const o = document.createElement('option'); o.value = v; o.textContent = v; vol.appendChild(o); });
for (const k in DATA) { const b = document.createElement('button'); b.setAttribute('role', 'tab'); b.textContent = `${DATA[k].label} (${DATA[k].rows.length.toLocaleString('de-CH')})`; b.dataset.k = k; b.onclick = () => { tab = k; shown = PAGE; render(); }; tabsEl.appendChild(b); }
for (const [k, label] of [['analysen', 'Analysen']]) { const b = document.createElement('button'); b.setAttribute('role', 'tab'); b.textContent = label; b.dataset.k = k; b.onclick = () => { tab = k; render(); }; tabsEl.appendChild(b); }

function esc(s) { return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function save() { try { localStorage.setItem(KEY, JSON.stringify(flags)); } catch (e) {} }
function toast(msg) { const t = $('toast'); t.textContent = msg; t.hidden = false; setTimeout(() => { t.hidden = true; }, 2500); }
function issueUrl(k, r) {
  const d = DATA[k], id = r[0];
  const body = `Tabelle: ${d.label}\nID: ${id}\nBand ${r[1]}${d.cols[2] === 'page' ? ', PDF-Seite ' + r[2] : ''}\n\nATR-Zeile:\n${r[d.cols.indexOf('text')] ?? r[d.cols.indexOf('owner_text')] ?? r[d.cols.indexOf('dossier_title')] ?? ''}\n\nProblem:\n`;
  return `${REPO}/issues/new?title=${encodeURIComponent('Flag ' + id)}&labels=${encodeURIComponent('review')}&body=${encodeURIComponent(body)}`;
}
function cell(k, col, v, r) {
  if (col === 'other_volume') {
    v = (ANDERE[r[1]] || {})[String(r[0]).split('#')[0]] || '';
    if (!v) return '<td></td>';
    return '<td>' + v.split(';;').map(x => { const [ov, tier, oid, otext, ev] = x.split('|');
      return `<a href="?tab=einwohner&vol=${esc(ov)}&q=${encodeURIComponent(oid.split('#')[0])}" title="${esc(otext + ' · ' + tier + ' · ' + ev)}" class="ov ${tier === 'sicher' ? 'hi' : ''}">${esc(ov)}</a>`; }).join(' ') + '</td>';
  }
  if (col === 'zeitreise') {
    if (!v) return '<td></td>';
    const [e, n, prec] = v.split(',');
    const what = prec === '2' ? 'Haus' : prec === '1' ? 'Strasse' : 'Stadt';
    return `<td><a href="https://map.geo.admin.ch/#/map?lang=de&center=${e},${n}&z=${prec === '0' ? 9 : 11}&crosshair=marker&bgLayer=void&layers=ch.swisstopo.zeitreihen@year=${esc(r[1])}" target="_blank" rel="noopener" title="${what} auf der historischen Karte um ${esc(r[1])} (swisstopo Zeitreise; vor 1870 Dufourkarte)">${what} ${esc(r[1])} ↗</a></td>`;
  }
  if (col === 'parse_confidence') return `<td><span class="pill ${esc(v)}">${esc(v)}</span></td>`;
  if (col === 'owner_flag' || col === 'phone_flag' || col === 'owner_same_as_prev') return `<td class="num">${v === '1' ? '<span class="star">' + (col === 'owner_flag' ? '*' : col === 'phone_flag' ? '☏' : '„') + '</span>' : (v ? esc(v) : '')}</td>`;
  if (col === 'tier') return `<td><span class="pill ${v === 'wahrscheinlich' ? 'high' : 'medium'}">${esc(v)}</span></td>`;
  if (col === 'hls_check') return `<td class="wide"><span class="pill ${v.startsWith('bestätigt') ? 'high' : v.startsWith('plausibel') ? 'medium' : v ? 'review' : ''}">${esc(v.split(':')[0])}</span> ${esc(v.split(':').slice(1).join(':'))}</td>`;
  if (['wd_url', 'hls_url', 'gnd_url'].includes(col)) return `<td>${v ? `<a href="${esc(v)}" target="_blank" rel="noopener">${esc(v.replace(/^https?:\/\/(www\.)?/, '').slice(0, 28))}</a>` : ''}</td>`;
  if (col === 'occupation' || col === 'wd_description' || col === 'evidence') return `<td class="wide">${esc(v)}</td>`;
  if (col === 'match_level') return `<td><span class="pill ${v === 'name_addr' ? 'high' : v === 'name_street' ? 'medium' : 'review'}">${esc(v)}</span></td>`;
  if (col === 'year' || col === 'n_refs') return `<td class="num">${esc(v)}</td>`;
  if (col === 'match_refs') return `<td class="wide id">${esc(v)}</td>`;
  if (col === 'page') return `<td class="num">${v ? `<a href="${esc(DLS[r[1]] || '#')}" target="_blank" rel="noopener" title="Band im Digitalen Lesesaal">${esc(v)}</a>` : ''}</td>`;
  if (col === 'dossier_id') return `<td class="id">${esc(v)}</td>`;
  if (col === 'lat' || col === 'lon') return `<td class="num">${esc(v)}</td>`;
  if (col === 'marker') return `<td class="num star">${esc(v)}</td>`;
  if (col === 'entry_id' || col === 'building_id') return `<td class="id">${esc(v)}</td>`;
  if (['page','building_no','building_nos','volume'].includes(col)) return `<td class="num">${esc(v)}</td>`;
  if (['residual','note','owner_text','occupation_raw','text'].includes(col)) return `<td class="wide">${esc(v)}</td>`;
  return `<td>${esc(v)}</td>`;
}
function actCell(k, r) {
  const key = k + '|' + r[0], f = flags[key] || {};
  const opts = ['<option value="">— Flag —</option>'].concat(REASONS.map(x => `<option value="${esc(x)}" ${f.reason === x ? 'selected' : ''}>${esc(x)}</option>`)).join('');
  return `<td class="act"><select data-key="${esc(key)}" data-f="reason" aria-label="Grund">${opts}</select> <input type="text" data-key="${esc(key)}" data-f="note" placeholder="Notiz" value="${esc(f.note || '')}" aria-label="Notiz"><a href="${issueUrl(k, r)}" target="_blank" rel="noopener">Issue</a></td>`;
}
let fsTab = '';
function fsUrl() { const p = new URLSearchParams(location.search); p.delete('f'); FS.toParams(p); const s = p.toString(); history.replaceState(null, '', location.pathname + (s ? '?' + s : '') + location.hash); }
function render() {
  for (const b of tabsEl.children) b.setAttribute('aria-selected', b.dataset.k === tab);
  if (tab !== fsTab) { fsTab = tab; FS.refresh(); }
  const special = tab === 'analysen' || tab === 'karte';
  if (tab === 'karte') { location.href = 'karte.html'; return; }
  $('tablewrap').hidden = special; $('analysen').hidden = tab !== 'analysen';
  if (special) $('colfilter').hidden = true;
  for (const el of [q, vol, conf, onlyflag, count]) el.closest('label') ? (el.closest('label').style.display = special ? 'none' : '') : (el.style.display = special ? 'none' : '');
  try { localStorage.setItem('basel.tab', tab); } catch (e) {}
  if (tab === 'analysen') { renderAnalysen(); return; }
  const d = DATA[tab], needle = q.value.trim().toLowerCase(), v = vol.value, ti = d.cols.indexOf('tier'), ci = ti >= 0 ? ti : d.cols.indexOf('parse_confidence');
  const c = ti >= 0 ? ({ high: 'wahrscheinlich', medium: 'möglich' }[conf.value] || (conf.value ? '—' : '')) : conf.value;
  const fi = colF ? d.cols.indexOf(colF) : -1;
  const chip = $('colfilter');
  if (colF && valF) {
    const hits = Object.keys(DATA).map(k => { const j = DATA[k].cols.indexOf(colF); return [k, j < 0 ? 0 : DATA[k].rows.filter(r => r[j] === valF && (!vol.value || k === 'telefon' || r[1] === vol.value)).length]; }).filter(([k, n]) => n > 0);
    const other = hits.filter(([k]) => k !== tab).map(([k, n]) => `<button type="button" class="tabhit" data-k="${k}">${esc(DATA[k].label)}: ${n}</button>`).join('');
    chip.hidden = false;
    chip.innerHTML = `${esc(LABELS[colF] || colF)} = <b>${esc(labelF || valF)}</b>${other ? ' · Treffer auch in ' + other : ''}<button type="button" id="clearcol" aria-label="Filter entfernen">✕</button>`;
    $('clearcol').onclick = () => { colF = valF = labelF = ''; history.replaceState(null, '', location.pathname + '#' + tab); shown = PAGE; render(); };
    for (const b of chip.querySelectorAll('.tabhit')) b.onclick = () => { tab = b.dataset.k; shown = PAGE; render(); };
  } else { chip.hidden = true; }
  const rows = d.rows.filter(r => (!v || tab === 'telefon' || r[1] === v) && (!c || r[ci] === c) && (!colF || !valF || fi < 0 || r[fi] === valF) && (!onlyflag.checked || flags[tab + '|' + r[0]] || reported[tab + '|' + r[0]]) && (!needle || r.filter((_, i) => d.cols[i] !== 'other_volume').join(' ').toLowerCase().includes(needle)) && FS.test(r, d.cols));
  thead.innerHTML = '<tr><th>Flag</th>' + d.cols.filter(cc => !(d.hide || []).includes(cc)).map(cc => `<th>${esc(LABELS[cc] || cc)}</th>`).join('') + '</tr>';
  tbody.innerHTML = rows.slice(0, shown).map(r => {
    const key = tab + '|' + r[0];
    const cls = (flags[key] && flags[key].reason ? 'flagged ' : '') + (reported[key] ? 'reported' : '');
    return `<tr class="${cls}" title="${reported[key] ? esc('gemeldet: ' + reported[key].reason + ' ' + reported[key].note) : ''}">${actCell(tab, r)}${r.map((vv, i) => (d.hide || []).includes(d.cols[i]) ? '' : cell(tab, d.cols[i], vv, r)).join('')}</tr>`;
  }).join('');
  more.hidden = rows.length <= shown;
  count.textContent = `${Math.min(shown, rows.length).toLocaleString('de-CH')} von ${rows.length.toLocaleString('de-CH')} Zeilen`;
  $('nflags').textContent = Object.values(flags).filter(f => f.reason).length;
  $('nreported').textContent = REPORTED.length;
  try { localStorage.setItem('basel.tab', tab); } catch (e) {}
}
tbody.addEventListener('change', e => {
  const el = e.target, key = el.dataset.key; if (!key) return;
  flags[key] = flags[key] || {}; flags[key][el.dataset.f] = el.value;
  if (!flags[key].reason && !flags[key].note) delete flags[key];
  save(); const tr = el.closest('tr'); tr.classList.toggle('flagged', !!(flags[key] && flags[key].reason)); $('nflags').textContent = Object.values(flags).filter(f => f.reason).length;
});
function flagsCsv() {
  const q2 = s => '"' + String(s ?? '').replace(/"/g, '""') + '"';
  const lines = ['table,id,reason,note,by,date'];
  const today = new Date().toISOString().slice(0, 10);
  for (const key in flags) { const f = flags[key]; if (!f.reason) continue; const [t, id] = key.split('|'); lines.push([t, id, f.reason, f.note || '', '', today].map(q2).join(',')); }
  return lines.join('\n') + '\n';
}
$('dl').onclick = () => {
  const blob = new Blob(['﻿' + flagsCsv()], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `flags_${new Date().toISOString().slice(0, 10)}.csv`; document.body.appendChild(a); a.click(); a.remove();
  toast('CSV wird heruntergeladen (falls gesperrt: Zwischenablage nutzen)');
};
$('copy').onclick = () => {
  const text = flagsCsv();
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(() => toast('CSV kopiert'), () => fallbackCopy(text)); else fallbackCopy(text);
};
function fallbackCopy(text) { const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); toast('CSV kopiert'); } catch (e) { toast('Kopieren nicht möglich: Text ist markiert'); } ta.remove(); }
$('clear').onclick = () => { if (!Object.keys(flags).length) return; flags = {}; save(); render(); toast('Flags gelöscht'); };
more.onclick = () => { shown += PAGE; render(); };
for (const el of [q, vol, conf, onlyflag]) el.addEventListener(el === q ? 'input' : 'change', async () => { shown = PAGE; if (el === vol) await ensure(vol.value); render(); });
// ---- Analysen: alles aus ANA (beim Bau aus den CSV berechnet)
function bars(title, pairs, total) {
  const max = Math.max(1, ...pairs.map(p => p[1]));
  return `<div class="chart"><h3>${esc(title)}</h3><div class="bars">` + pairs.map(([l, v]) => `<span class="lbl" title="${esc(l)}">${esc(l)}</span><span class="bar" style="width:${(100 * v / max).toFixed(1)}%"></span><span class="val">${v.toLocaleString('de-CH')}${total ? ' (' + (100 * v / total).toFixed(1) + ' %)' : ''}</span>`).join('') + '</div></div>';
}
function renderAnalysen() {
  const el = $('analysen'); if (el.dataset.done) return; el.dataset.done = 1;
  const B = ANA.bands; let h = '';
  h += '<h2>Einträge je Band</h2><p>Zeilen der Welle-2-Tabellen (ohne Normalisierung, ohne Identität über Bände). Personen in mehreren Bänden werden erst nach der Personenidentifikation (Welle 3) gezählt.</p><div class="kpi">';
  for (const k in ANA.counts) for (const b of B) if (ANA.counts[k][b]) h += `<div><b>${ANA.counts[k][b].toLocaleString('de-CH')}</b>${esc(DATA[k] ? DATA[k].label : k)} ${b}</div>`;
  h += '</div>';
  if (ANA.geo && Object.keys(ANA.geo).length) { h += '<h2>Verortung über das HGB</h2><p>Karte: <a href="karte.html">Gebäude und Strassen</a>.</p><div class="kpi">'; for (const b of B) if (ANA.geo[b]) h += `<div><b>${ANA.geo[b].located.toLocaleString('de-CH')} von ${ANA.geo[b].total.toLocaleString('de-CH')}</b>${b}: Gebäude verortet (${(100 * ANA.geo[b].located / ANA.geo[b].total).toFixed(0)} %, davon ${ANA.geo[b].high} eindeutig)</div>`; h += '</div>'; }
  h += '<h2>Die 25 häufigsten Berufe je Band</h2><p>Berufsangabe wie gedruckt (occupation_raw aus Einwohnerregister und Bewohnerzeilen, Schlusspunkt entfernt); Schreibvarianten und Abkürzungen («Kfm.», «Kaufmann») sind noch nicht zusammengeführt.</p><div class="charts">';
  for (const b of B) h += bars(`${b} (${ANA.occupations_total[b].toLocaleString('de-CH')} Angaben)`, ANA.occupations[b], ANA.occupations_total[b]);
  h += '</div>';
  if (ANA.residents_per_building) { h += '<h2>Bewohner je Gebäude</h2><p>Eingerückte Bewohnerzeilen unter einem Gebäude im Nummernbuch (1841, 1850) bzw. Häuserverzeichnis (1862); 0 = nur der Eigentümer genannt.</p><div class="charts">'; for (const b of B) h += bars(b, Object.entries(ANA.residents_per_building[b]), ANA.counts.gebaeude[b]); h += '</div>'; }
  h += '<h2>Strassen nach Zahl der Einträge</h2><p>1841 und 1862 aus dem Register (Adresse je Eintrag), 1850 aus dem Nummernbuch (das Register nennt nur die Hausnummer). Strassennamen wie gedruckt.</p><div class="charts">';
  for (const b of B) h += bars(`${b} (${esc(ANA.streets_source[b] || '')})`, ANA.streets[b]);
  h += '</div>';
  if (ANA.phone && ANA.phone.length) {
    h += '<h2>Abgleich mit den PTT-Telefonbüchern (historic.localsearch, DHBern/PTT_phonebook_data_tsv)</h2><p>Basler Netz: 1881–1910 nur als OCR-Seitentext (Batch A, hier grob segmentiert, meist ohne Adresse), 1911–1937 als segmentierte Einträge mit Strasse (Batch B). Abgleich über Familienname, normalisierte Strasse und Hausnummer gegen das Adressbuch 1862 (Einwohner, Eigentümer, Bewohner): <b>name_addr</b> = gleicher Name an derselben Adresse, <b>name_street</b> = gleicher Name in derselben Strasse, <b>addr</b> = dieselbe Adresse mit anderem Namen (Hauskontinuität). Abonnenten ohne Adresse können nicht abgeglichen werden.</p>';
    const ph = ANA.phone.filter(r => r.entries > 100);
    h += bars('Abonnenten je Jahr (davon mit Adresse)', ph.map(r => [`${r.year} (${r.with_address} m. Adr.)`, r.entries]));
    h += '<div class="charts">' + bars('Namenstreffer an derselben Adresse 1862 (name_addr)', ph.map(r => [String(r.year), r.name_addr])) + bars('Namenstreffer in derselben Strasse (name_street)', ph.map(r => [String(r.year), r.name_street])) + bars('Adresse 1862 belegt, anderer Name (addr)', ph.map(r => [String(r.year), r.addr])) + '</div>';
  }
  if (ANA.authority && ANA.authority.persons) {
    const A = ANA.authority;
    h += '<h2>Normdaten: Wikidata, HLS, GND, Metagrid</h2><p>Abgleich wie in Aarau (Kandidaten aus Wikidata mit Basel-Bezug oder HLS-Nummer, Name + Lebensdaten + Belege), für Basel verschärft: Allianzname als Beleg und Ausschluss, Amtsträger der Behördenverzeichnisse, Mindestalter 21/25, Namensvettern im Band. Bände 1841–1914: Jeder Eintrag mit HLS-Nummer hat ein eigenes Urteil nach dem HLS-Artikel (Beruf, Jahre, Ehefrau = Allianzname, Elternhaus; teils per Regel, Urteile von Claude, nicht von Fachleuten); «falsch» wird verworfen. Siehe Reiter «Normdaten».</p><div class="kpi">';
    h += `<div><b>${A.persons.toLocaleString('de-CH')}</b>Personen «wahrscheinlich» verknüpft</div><div><b>${A.persons_hls.toLocaleString('de-CH')}</b>davon mit HLS-Artikel</div>`;
    for (const b of B) h += `<div><b>${(A.by_vol[b] || 0).toLocaleString('de-CH')}</b>Einträge ${b}</div>`;
    h += '</div><div class="charts">' + bars('Stufen aller Treffer', Object.entries(A.tiers)) + bars('HLS-Prüfung über den MCP (Einträge)', Object.entries(A.checked)) + '</div>';
  }
  if (ANA.wohnorte && ANA.wohnorte.length) {
    h += '<h2>Wohnorte: wer bleibt im Haus, wer zieht um?</h2><p>Je Person eines Bands der nächste Band, in dem sie wieder vorkommt (Verknüpfung von <code>60_zuzuege.py</code>), verglichen über die alte Hausnummer im selben Nummernkreis (Gross-/Kleinbasel; 1862 über das Häuserverzeichnis). Die alten Nummern blieben 1841 → 1850 stabil: steht derselbe Eigentümer in beiden Bänden, dann zu 88 % unter derselben Nummer, ohne verschobene Abschnitte. Über die HGB-Dossiers verglichen stimmt der Befund in 98,7 % der Paare. <b>Im selben Haus</b> zählt nur Paare, die auch über Beruf oder Allianznamen verknüpft sind, denn die gleiche Nummer ist selbst ein Beleg der Verknüpfung. <b>Eigentümer</b>: der Familienname steht unter den Eigentümern des eigenen Hauses im Nummernbuch (auch Angehörige). «Verschwunden» heisst nicht Wegzug: 1850 nennt nur Haushaltsvorstände und keine Bänne; dazu Tod, Heirat, verpasste Verknüpfungen. Daten: <code>data/csv/61_wohnorte.csv</code>.</p>';
    h += '<table class="wo"><thead><tr><th>Bände</th><th>Gruppe</th><th>Personen</th><th>wieder gefunden</th><th>im Haus / Umzug</th><th>im selben Haus*</th></tr></thead><tbody>';
    for (const r of ANA.wohnorte) {
      const st = +r.stabil, um = +r.umzug, tot = Math.max(1, st + um);
      h += `<tr><td>${r.volume_from} → ${r.volume_to}</td><td>${esc(r.city_part)}</td><td class="n">${(+r.personen).toLocaleString('de-CH')}</td><td class="n">${(+r.wieder_gefunden).toLocaleString('de-CH')}</td>`
        + `<td><span class="wobar"><span style="width:${(100 * st / tot).toFixed(1)}%" title="im Haus ${st}"></span><span class="um" style="width:${(100 * um / tot).toFixed(1)}%" title="Umzug ${um}"></span></span> ${st} / ${um}</td>`
        + `<td class="n">${r.anteil_stabil ? Math.round(100 * r.anteil_stabil) + ' %' : '–'} <span class="muted">(${r.unabhaengig_belegt})</span></td></tr>`;
    }
    h += '</tbody></table><p class="muted">* Anteil unter den unabhängig belegten Paaren (Zahl in Klammern). Stichprobe am Seitenbild (12.12.2026): drei Paare, zwei echte Umzüge; der dritte («1058 u. 1059» → 1059) war keiner, die Regel ist seither berichtigt.</p>';
  }
  h += '<h2>Sterne und Stadtteile</h2><p>Der Stern bedeutet in Basel kein Bürgerrecht: im Nummernbuch 1841 markiert er Gebäude, die nicht vom Eigentümer bewohnt sind (Berichtigung im Band); im Register 1850 steht er vor Kleinbasler Hausnummern. Ein Bürgeranteil lässt sich aus diesen Bänden nicht ablesen.</p><div class="kpi">';
  for (const b of B) if (ANA.star[b] && ANA.star[b].n) h += `<div><b>${ANA.star[b].star.toLocaleString('de-CH')} von ${ANA.star[b].n.toLocaleString('de-CH')}</b>${b}: Gebäude mit Stern (${(100 * ANA.star[b].star / ANA.star[b].n).toFixed(1)} %)</div>`;
  if (ANA.kleinbasel_1850 && ANA.kleinbasel_1850.Kleinbasel) h += `<div><b>${ANA.kleinbasel_1850.Kleinbasel.toLocaleString('de-CH')} von ${(ANA.kleinbasel_1850.Kleinbasel + ANA.kleinbasel_1850.Grossbasel).toLocaleString('de-CH')}</b>1850: Registereinträge in Kleinbasel (${(100 * ANA.kleinbasel_1850.Kleinbasel / (ANA.kleinbasel_1850.Kleinbasel + ANA.kleinbasel_1850.Grossbasel)).toFixed(1)} %)</div>`;
  h += '</div>';
  el.innerHTML = h;
}
try { const t = localStorage.getItem('basel.tab'); if (!location.hash && !P.get('tab') && t && (DATA[t] || t === 'analysen')) tab = t; } catch (e) {}
if (P.get('vol')) vol.value = P.get('vol');
if (P.get('conf')) conf.value = P.get('conf');
if (P.get('q')) q.value = P.get('q');
FS.init({ cols: () => (DATA[tab] || { cols: [] }).cols, skip: ['telefon', 'other_volume', 'zeitreise', 'authority'], labels: LABELS, tx: FSTX, first: 'surname', onChange: () => { shown = PAGE; render(); fsUrl(); } });
ensure(vol.value).then(render);
</script>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    SHOWN = {t[0]: list(t[-1]) for t in TABS}  # vor load(): die gezeigten Spalten
    data = {}
    for key, label, files, _id, cols in TABS:
        rows = load(files, cols)
        if rows:
            data[key] = {"label": label, "cols": cols, "rows": rows, "hide": [c for c in cols if c not in SHOWN[key]]}
            print(f"{label}: {len(rows)} Zeilen")
    ana = analyses(data)
    later: dict[str, list[str]] = {}
    ddir = args.out.parent / "data"
    ddir.mkdir(parents=True, exist_ok=True)
    for key, files in later_files().items():
        for f in files:
            by: dict[str, list] = {}
            for r in load([f], data[key]["cols"], more=False):
                by.setdefault(r[1], []).append(r)
            for v, rows in by.items():
                later.setdefault(v, []).append(key)
                (ddir / f"{v}-{key}.json.gz").write_bytes(gzip.compress(
                    json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
    andere = write_other(ddir)
    print(f"{len(later)} nachgeladene Bände, andere Bände für {len(andere)}, {sum(p.stat().st_size for p in ddir.glob('*.gz')) / 1e6:.0f} MB")
    reported = load_flags()
    html = (TEMPLATE.replace("__CITYBAR__", site_nav.city_bar('basel')).replace("__CITYNAV__", site_nav.city_nav(f'Basel {span()}', REPO_URL, "entries", map_label='Karte: Gebäude und Strassen'))
            .replace("__NAVCSS__", site_nav.CSS).replace("__FSPANEL__", site_nav.search_panel())
            .replace("__FSJS__", site_nav.FIELD_SEARCH_JS).replace("__FSTX__", json.dumps(site_nav.fs_texts(), ensure_ascii=False))
            .replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
            .replace("__ANA__", json.dumps(ana, ensure_ascii=False, separators=(",", ":")))

            .replace("__LABELS__", json.dumps(LABELS, ensure_ascii=False))
            .replace("__REASONS__", json.dumps(REASONS, ensure_ascii=False))
            .replace("__REPORTED__", json.dumps(reported, ensure_ascii=False))
            .replace("__LATER__", json.dumps(later)).replace("__ANDERE__", json.dumps(andere)).replace("__SPAN__", span())
            .replace("__REPO__", REPO_URL)
            .replace("__DLS__", json.dumps(DLS))
            .replace("__DATE__", date.today().strftime("%d.%m.%Y")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    site_fonts.copy(args.out)
    print(f"{len(reported)} gemeldete Flags → {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
