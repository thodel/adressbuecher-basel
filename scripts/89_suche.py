"""89_suche.py — Startseite mit Suche über alle Bände und Eintragsseiten (scripts/site_search.py).

    python scripts/89_suche.py --out _site

Nimmt die Tabellen der Kontrollseite (scripts/90_erstblick.py: TABS und load(), «Andere Bände» aus web/baende/<Band>.csv.gz)
ohne die Reiter Telefonbuch, Normdaten und Verortung; diese drei hängen hier am Eintrag:

- Normdaten (10_authority_links.csv, ohne «verworfen») → Wikidata, HLS, GND, Metagrid je entry_id.
- Telefonbuch (20_phonebook_links.csv, nur Namenstreffer wie im Reiter) → die 1862er Einträge in match_refs.
- Verortung (05_buildings_geo.csv, HGB): Haus über building_id, sonst (Band, Strasse, Nr.) wie «Karte damals», 1841/1850
  über die alte, stadtweite Nummer (eindeutig in Gross- bzw. Kleinbasel). Der Punkt der Suche ist der Mittelpunkt der
  Strasse (site_search kennt nur Strassen), das Haus steht als Link auf die swisstopo-Zeitreise und als HGB-Dossier.
  1850 nennt das Register keine Strasse: sie kommt aus dem Nummernbuch 1850, wenn die Nummer eindeutig ist.
- Zuzüge (60_zuzuege.csv): dieselbe Person im Vor- und Folgeband über die alte Hausnummer, als «related».

Die Kontrollseite selbst liegt unter korrektur/.
"""
from __future__ import annotations

import argparse
import csv
import importlib
import itertools
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import site_nav  # noqa: E402
import site_search  # noqa: E402

K = importlib.import_module("90_erstblick")

CSV = K.CSV_DIR
CITY = {
    "key": "basel", "name": "Basel", "span": K.span(), "lang": "de",
    "title": f"Adressbücher der Stadt Basel {K.span()}",
    "lead": f"Einwohner, Firmen und Berufe aus den Adressbüchern der Stadt Basel {K.span()}, maschinell gelesen und in "
            "Felder zerlegt; 1841, 1850 und 1862 dazu Häuser und Bewohner, über das Historische Grundbuch verortet. "
            "Gesucht wird über alle Bände.",
    "tagline": "Adressbücher · Einwohner · Häuser · Berufe",
    "repo": K.REPO_URL, "center": [47.5585, 7.5885],
    "korr": "korrektur/?tab={part}&vol={vol}&q={id}",
    "nav": [["karte.html", "Karte: Gebäude und Strassen"]],
    "note": f"Quellen: Adressbücher der Stadt Basel {K.span()} (Staatsarchiv Basel-Stadt, STA H 43, gemeinfrei). Gelesen "
            "mit gemini-3.8-flash (1841–1862), gemini-3.5-flash (1865–1874) und qwen3.8-27b (ab 1877), ungeprüft bis auf "
            "20 Einträge je Band; 1841–1862: Verortung über das Historische Grundbuch "
            "Basel (HGB); Normdaten mit HLS-Nummer je Eintrag am HLS-Artikel geprüft; übrige Normdaten, Telefonbuch 1881 ff. und andere "
            "Bände automatisch verknüpft, ungeprüft.",
    "page_note": "Seitenbilder im Digitalen Lesesaal des Staatsarchivs Basel-Stadt; der Link öffnet den Band, "
                 "«PDF-S.» ist die Seite darin.",
    "parts": {"einwohner": "Einwohner", "gebaeude": "Gebäude", "bewohner": "Bewohner nach Häusern", "berufe": "Berufe"},
}
SKIP_TABS = {"telefon", "normdaten", "geo"}  # keine Adressbuch-Einträge; hängen am Eintrag (links, Verortung)
CORE = {"entry_id", "building_id", "volume", "page", "surname", "forename", "alliance_name", "maiden_name",
        "occupation_raw", "origin_raw", "street_raw", "building_no", "building_nos", "text", "other_volume",
        "zeitreise", "owner_text", "owner_entry", "owner_surname", "city_part", "heading", "title"}
AREA = {"Klein-Basel": "Kleinbasel", "Kleinbasel": "Kleinbasel", "Kleine Stadt": "Kleinbasel", "Große Stadt": "Grossbasel"}
EXTRA_LABELS = {"street_source": "Strasse aus", "zuzug": "Zuzug (60_zuzuege)", "dossier_id": "HGB-Dossier",
                "dossier_title": "Adresse 1862 (HGB)", "geo_confidence": "Verortung"}


def house_no(s: str) -> str:
    """«998 a» → «998A», «*224» → «224»; nur die erste Nummer (wie house_no() in 60_zuzuege.py; nicht importiert,
    damit der Pages-Bau nicht von 60_zuzuege, 21_phonebook_match, 81_baende und 10_geo_hgb abhängt)."""
    m = re.match(r"\D*?(\d+)\s*([A-Za-z](?![a-z]))?", s or "")
    return (m.group(1) + (m.group(2) or "").upper()) if m else ""


def geo_tables():
    """05_buildings_geo.csv → (je building_id, je (Band, Strasse, Nr.), je (Band, gb/kb, alte Nr.) eindeutig,
    Strassenmittelpunkt WGS84 je Strassenschlüssel)."""
    by_id, by_addr, by_old, acc = {}, {}, defaultdict(list), defaultdict(list)
    p = CSV / "05_buildings_geo.csv"
    if p.exists():
        with p.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if not (r["lat"] and r["lon"] and r["e"] and r["n"]):
                    continue
                by_id.setdefault(r["building_id"], r)
                by_addr.setdefault((r["volume"], r["street_raw"], r["building_no"]), r)
                if r["volume"] in ("1841", "1850"):
                    by_old[(r["volume"], r["space"], house_no(r["building_no"]))].append(r)
                acc[site_search.occ_key(r["street_raw"])].append((float(r["lat"]), float(r["lon"])))
    old = {k: v[0] for k, v in by_old.items() if len({x["building_id"].split("#")[0] for x in v}) == 1}
    street = {k: (sum(x[0] for x in v) / len(v), sum(x[1] for x in v) / len(v)) for k, v in acc.items() if k}
    return by_id, by_addr, old, street


def authority() -> dict[str, list]:
    out = defaultdict(list)
    p = CSV / "10_authority_links.csv"
    if not p.exists():
        return out
    with p.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["tier"] == "verworfen" or not r["qid"]:
                continue
            life = "–".join(x for x in (r["birth"], r["death"]) if x)
            chk = r.get("hls_check", "")
            state = "am HLS-Artikel geprüft" if chk.startswith(("bestätigt", "plausibel")) else f"{r['tier']}, ungeprüft"
            note = " · ".join(x for x in (life, r["wd_description"], state) if x)
            ls = [["wd", r["label"] or r["qid"], f"https://www.wikidata.org/wiki/{r['qid']}", note]]
            if r["hls_id"]:
                h = r["hls_id"].zfill(6)
                ls.append(["hls", f"HLS {h}", f"https://hls-dhs-dss.ch/de/articles/{h}/",
                           "Historisches Lexikon der Schweiz" + (f" · Prüfung: {chk}" if chk else "")])
            if r["gnd"]:
                ls.append(["ext", f"GND {r['gnd']}", f"https://d-nb.info/gnd/{r['gnd']}", "Gemeinsame Normdatei"])
            try:
                mg = json.loads(r["metagrid"]) if r.get("metagrid") else {}
            except json.JSONDecodeError:
                mg = {}
            for k, u in list(mg.items())[:8]:
                if k not in ("HLS", "Wikidata", "GND", "DHS", "DSS"):
                    ls.append(["mg", k, u, "über Metagrid"])
            out[r["entry_id"]] += ls
    return out


def phone() -> dict[str, list]:
    """Telefonbuch-Treffer (nur Namenstreffer, wie der Reiter Telefonbuch) → je 1862er entry_id ein Link."""
    out = defaultdict(list)
    p = CSV / "20_phonebook_links.csv"
    if not p.exists():
        return out
    with p.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["match_level"] not in ("name_addr", "name_street"):
                continue
            name = ", ".join(x for x in ("-".join(y for y in (r["surname"], r["alliance_name"]) if y), r["forename"],
                                         r["occupation_raw"]) if x)
            addr = " ".join(x for x in (r["street_raw"], r["building_no"]) if x)
            how = "Name und Adresse" if r["match_level"] == "name_addr" else "Name und Strasse"
            for ref in filter(None, r["match_refs"].split(";")):
                out[ref].append(["tel", f"Telefonbuch {r['year']}", "",
                                 f"{name}{', ' + addr if addr else ''} · Zuordnung: {how} · {r['pb_id']}"])
    return out


def load_related() -> dict[str, list]:
    """web/baende/<Band>.csv.gz (81_baende.py) → entry_id → [(Band, Stufe, entry_id), …], nach Band.

    Nur diese drei Spalten (17 Mio. Verweise seit 18.12.2026); den Text des anderen Eintrags zeigt dessen eigene Seite."""
    K.pack_other()
    out = defaultdict(list)
    for gz in sorted(K.BAENDE_DIR.glob("*.csv.gz")):
        for x in K.other_rows(gz):
            out[sys.intern(x["entry_id"])].append((sys.intern(x["other_volume"]), sys.intern(x["tier"]),
                                                   sys.intern(x["other_id"].split("#")[0])))
    for v in out.values():
        v.sort(key=lambda x: x[0])
    return out


def zuzuege() -> tuple[dict[str, list], dict[str, str]]:
    """60_zuzuege.csv → related in beide Richtungen und der Status je Eintrag."""
    rel, status = defaultdict(list), {}
    p = CSV / "60_zuzuege.csv"
    if not p.exists():
        return rel, status
    with p.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    vol = {r["entry_id"]: r["volume"] for r in rows}
    for r in rows:
        status[r["entry_id"]] = r["status"].replace("_", " ")
        if r["linked_from"]:
            prev = r["linked_from"]
            rel[r["entry_id"]].append([r["prev_volume"] or vol.get(prev, prev[:4]), "über Hausnr.", prev])
            rel[prev].append([r["volume"], "über Hausnr.", r["entry_id"]])
    return rel, status


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    by_id, by_addr, by_old, street_pt = geo_tables()
    auth, tel = authority(), phone()
    zrel, zstat = zuzuege()
    rel = load_related()
    labels = {**site_nav.LABELS["de"], **K.LABELS, **EXTRA_LABELS}
    recs = []
    for key, _label, files, _id, cols in K.TABS:
        if key in SKIP_TABS:
            continue
        cols = list(cols)
        for row in itertools.chain(K.load(files, cols), *(K.load([f], cols, more=False) for f in K.later_files().get(key, []))):
            r = dict(zip(cols, row))
            vol = r.get("volume", "")
            if not vol[:4].isdigit():
                continue
            rid = r[cols[0]]  # eindeutig; zweite Adresse eines Eintrags «#2» (aus 90_erstblick.load)
            eid = rid.split("#")[0]
            no = r.get("building_no") or r.get("building_nos", "")
            st = r.get("street_raw", "")
            # Haus: building_id, sonst (Band, Strasse, Nr.), sonst alte stadtweite Nummer (1841/1850)
            g = by_id.get(r.get("building_id", "")) or by_addr.get((vol, st, r.get("building_no", "")))
            cp = r.get("city_part", "")
            if not g and vol in ("1841", "1850") and r.get("building_no") and not any(
                    x in cp for x in ("Bann", "O.B.", "U.B.")):
                g = by_old.get((vol, "kb" if AREA.get(cp) == "Kleinbasel" else "gb", house_no(r["building_no"])))
            fields = []
            if not st and g:  # 1850: das Register nennt nur die Nummer
                st = g["street_raw"]
                fields.append(("street_source", f"Nummernbuch {vol} über die Nr. {r.get('building_no', '')}"))
            area = AREA.get(cp, cp) or ({"gb": "Grossbasel", "kb": "Kleinbasel"}.get(g["space"], "") if g else "")
            pt = street_pt.get(site_search.occ_key(st)) or ((float(g["lat"]), float(g["lon"])) if g else None)
            name, forename, occ = r.get("surname", ""), r.get("forename", ""), r.get("occupation_raw", "")
            if key == "gebaeude":
                try:
                    own = json.loads(r.get("owner_entry") or "{}")
                except json.JSONDecodeError:
                    own = {}
                name = r.get("owner_surname") or own.get("surname", "") or r.get("owner_text", "")
                forename, occ = own.get("forename", ""), own.get("occupation_raw", "")
            links, related = site_search.std_links(r)
            links += tel.get(eid, []) + auth.get(eid, [])
            related += rel.get(eid, [])  # auch die zweite Adresse («#2») eines Eintrags
            have = {x[2] for x in related}
            related += [x for x in zrel.get(eid, []) if x[2] not in have]
            if g:
                links.append(["ext", f"Haus auf der Karte {vol[:4]} (swisstopo Zeitreise)",
                              f"https://map.geo.admin.ch/#/map?lang=de&center={round(float(g['e']))},{round(float(g['n']))}"
                              f"&z=11&crosshair=marker&bgLayer=void&layers=ch.swisstopo.zeitreihen@year={vol[:4]}",
                              f"{g['street_raw']} {g['building_no']} · verortet über das HGB ({g['match_method']}, "
                              f"{g['geo_confidence'] or 'ohne Angabe'})"])
                fields += [("dossier_id", g["dossier_id"]), ("dossier_title", g["dossier_title"]),
                           ("geo_confidence", g["geo_confidence"])]
            if zstat.get(eid):
                fields.append(("zuzug", zstat[eid]))
            fields = [(c, r.get(c, "")) for c in cols if c not in CORE] + fields
            recs.append({
                "id": rid, "vol": vol, "year": int(vol[:4]), "part": key,
                "name": name, "forename": forename, "alliance": r.get("alliance_name", ""),
                "maiden": r.get("maiden_name", ""), "occupation": occ, "street": st, "no": no, "area": area,
                "origin": r.get("origin_raw", ""), "title": r.get("title", ""), "heading": r.get("heading", ""),
                "text": r.get("text") or r.get("owner_text", ""), "page": r.get("page", ""),
                "page_url": K.DLS.get(vol, ""), "lat": pt[0] if pt else None, "lon": pt[1] if pt else None,
                "point": (float(g["lat"]), float(g["lon"])) if g else None,
                "fields": fields, "links": links, "related": related,
            })
    site_search.build(args.out, city=CITY, records=recs, labels=labels)


if __name__ == "__main__":
    main()
