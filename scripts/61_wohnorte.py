"""Wohnortstabilität Basel 1841 → 1850 → 1862: wer bleibt im Haus, wer zieht um, wer verschwindet? (Issue #1)

Baut auf der Verknüpfung von `60_zuzuege.py` auf (`data/csv/60_zuzuege.csv`), verknüpft also nichts neu. Je Person
eines Bands wird der nächste Band betrachtet, in dem sie wieder vorkommt:

- `stabil`: gleiche alte Hausnummer im selben Nummernkreis (1862 über das Häuserverzeichnis, `house_old`, «K:46»).
  Ein anderer Buchstabe am selben Haus («971» → «971A», Teilhaus) zählt als stabil.
- `umzug`: andere alte Hausnummer. Zwischen 1841 und 1862 zusätzlich `umzug_strasse` (gleiche Strasse) oder
  `umzug_andere_strasse`; 1850 nennt keine Strasse.
- `haus_unbekannt`: eine der beiden Nummern fehlt.
- `fehlt_1850`: 1841 da, 1850 nicht, 1862 wieder (die Verknüpfung darf von 1862 auf 1841 zurückgreifen).
- `verschwunden`: in keinem späteren Band gefunden. Das heisst nicht Wegzug: auch Tod, Nichtaufnahme, ein
  Namenswechsel (Heirat) oder eine verpasste Verknüpfung.

**Verzerrung.** Die gleiche Hausnummer zählt bei der Verknüpfung als Beleg (2 Punkte). Wer im Haus bleibt, wird darum
auch ohne Beruf oder Allianznamen gefunden; wer umzieht, nur mit Beruf, Allianznamen oder (1841 → 1862) gleicher
Strasse. Die Anteile über alle Verknüpfungen überschätzen das Bleiben. Unverzerrt ist nur die Teilmenge, die
unabhängig vom Haus belegt ist (`beleg_unabhaengig`: Allianzname oder Beruf gleich); die Kennzahl `anteil_stabil`
in den Stats rechnet darum nur mit ihr. Auch sie gilt nur für Personen, deren Beruf oder Allianzname gleich blieb.

Stadtteil nach dem früheren Band: Grossbasel (leer), Kleinbasel, Bänne (1841 «Riehen-Bann», «Bläsi-Bann» u. a.).
1862 nennt keinen Stadtteil.

    python3 scripts/61_wohnorte.py   # data/csv/61_wohnorte.csv, data/csv/61_wohnorte_stats.csv
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

CSV_DIR = Path("data/csv")
VOLUMES = ["1841", "1850", "1862"]
INDEPENDENT = {"allianz", "beruf"}


def city_part(raw: str) -> str:
    if not raw:
        return "Grossbasel"
    if raw.replace("-", "").lower().startswith("kleinbasel"):
        return "Kleinbasel"
    return "Bänne"


def base(house: str) -> str:
    """«G:971A» → «G:971»: Teilhäuser gehören zum Haus."""
    return house.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def houses(e: dict) -> list[str]:
    """Alle alten Hausnummern eines Eintrags im Nummernkreis: «1058 u. 1059 Tiefe» → [«G:1058», «G:1059»].
    1841/1850 aus der gedruckten Nummer (house_old macht aus «u.» einen Buchstaben «1058U»), 1862 aus house_old."""
    if not e.get("house_old"):
        return []
    space = e["house_old"][:1]
    raw = e.get("building_no") if e.get("volume") in ("1841", "1850") and e.get("building_no") else e["house_old"][2:]
    return house_keys(raw, space)


def move_status(a: dict, b: dict) -> str:
    """Status zwischen dem früheren Eintrag a und dem verknüpften späteren b."""
    if not a["house_old"] or not b["house_old"]:
        return "haus_unbekannt"
    if base(a["house_old"]) == base(b["house_old"]) or set(houses(a)) & set(houses(b)):
        return "stabil"
    if a["volume"] == "1850" or b["volume"] == "1850":
        return "umzug"  # 1850 nennt keine Strasse
    if a.get("street_key") and a.get("street_key") == b.get("street_key"):
        return "umzug_strasse"
    return "umzug_andere_strasse"


def house_keys(raw: str, space: str) -> list[str]:
    """«998 a» → [«G:998»]; «343 und 344» → [«G:343», «G:344»]; ohne Buchstaben (Teilhäuser gehören zum Haus)."""
    return [f"{space}:{m}" for m in re.findall(r"\d+", raw or "")]


def dossier_index(geo_rows: list[dict]) -> dict[tuple[str, str], set[str]]:
    """(Band, «G:965») → HGB-Dossiers der Gebäude mit dieser alten Nummer (05_buildings_geo.csv). 1862 über die alte
    Nummer des Häuserverzeichnisses; Gebäude mit mehreren Dossiers (Zusammenlegung) bringen alle mit."""
    out: dict[tuple[str, str], set[str]] = defaultdict(set)
    for g in geo_rows:
        ids = {d for d in (g.get("dossier_id") or "").split(";") if d}
        if not ids:
            continue
        space = "K" if g.get("space") == "kb" else "G"
        for k in house_keys(g.get("house_no_old") or g.get("building_no"), space):
            out[(g["volume"], k)] |= ids
    return out


def dossier_status(a: dict, b: dict, doss: dict) -> str:
    """Gleiches Haus über die HGB-Dossiers: beide Nummern verortet und mindestens ein Dossier gemeinsam."""
    da = set().union(set(), *[doss.get((a["volume"], k), set()) for k in houses(a)])
    db = set().union(set(), *[doss.get((b["volume"], k), set()) for k in houses(b)])
    if not da or not db:
        return "unbekannt"
    return "gleiches_dossier" if da & db else "anderes_dossier"


def nkey(name: str) -> str:
    return re.sub(r"[^a-zäöü]", "", (name or "").lower().replace("ß", "ss"))


def owner_index(buildings: list[dict]) -> dict[tuple[str, str], set[str]]:
    """(Band, «G:965») → Familiennamen der Eigentümer im Nummernbuch (05_buildings.csv, nur 1841 und 1850)."""
    out: dict[tuple[str, str], set[str]] = defaultdict(set)
    for b in buildings:
        if b["volume"] not in ("1841", "1850") or not nkey(b["owner_surname"]):
            continue
        space = "K" if b["city_part"] == "Kleine Stadt" else "G"
        for k in house_keys(b["house_no_old"] or b["building_no"], space):
            out[(b["volume"], k)].add(nkey(b["owner_surname"]))
    return out


def is_owner(a: dict, owners: dict) -> str:
    """«ja», wenn der Familienname unter den Eigentümern des eigenen Hauses steht; «» ohne Nummernbuch-Eintrag."""
    if not a["house_old"] or a["volume"] not in ("1841", "1850"):
        return ""
    names = set().union(set(), *[owners.get((a["volume"], k), set()) for k in houses(a)])
    if not names:
        return ""
    return "ja" if nkey(a["surname"]) in names else "nein"


def classify(zrows: list[dict], parts: dict[str, str], street_keys: dict[str, str] | None = None,
             doss: dict | None = None, owners: dict | None = None) -> list[dict]:
    street_keys = street_keys or {}
    doss = doss or {}
    owners = owners or {}
    by_id = {r["entry_id"]: dict(r, street_key=street_keys.get(r["entry_id"], "")) for r in zrows}
    later_of = defaultdict(list)  # früherer Eintrag -> verknüpfte spätere
    for r in zrows:
        if r["linked_from"]:
            later_of[r["linked_from"]].append(by_id[r["entry_id"]])
    out = []
    for r in zrows:
        if r["volume"] == VOLUMES[-1]:
            continue
        a = by_id[r["entry_id"]]
        nxt = sorted(later_of.get(a["entry_id"], []), key=lambda x: x["volume"])
        base = {"entry_id": a["entry_id"], "volume_from": a["volume"], "city_part": parts.get(a["entry_id"], ""),
                "surname": a["surname"], "forename": a["forename"], "occupation_from": a["occupation_raw"],
                "house_from": a["house_old"], "street_from": a["street_raw"], "eigentuemer": is_owner(a, owners)}
        if not nxt:
            out.append(base | {"volume_to": "", "entry_id_to": "", "status": "verschwunden", "evidence": "",
                               "beleg_unabhaengig": "", "occupation_to": "", "house_to": "", "street_to": "",
                               "dossier": ""})
            continue
        b = nxt[0]
        st = move_status(a, b)
        if a["volume"] == "1841" and b["volume"] == "1862":
            st = "fehlt_1850" if st == "haus_unbekannt" else f"fehlt_1850:{st}"
        ev = set(b["evidence"].split())
        out.append(base | {"volume_to": b["volume"], "entry_id_to": b["entry_id"], "status": st,
                           "evidence": b["evidence"], "beleg_unabhaengig": "ja" if ev & INDEPENDENT else "nein",
                           "occupation_to": b["occupation_raw"], "house_to": b["house_old"],
                           "street_to": b["street_raw"], "dossier": dossier_status(a, b, doss)})
    return out


def stats(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for r in rows:
        for part in ("alle", r["city_part"]) + ({"ja": ("Eigentümer",), "nein": ("Nicht-Eigentümer",)}.get(r["eigentuemer"], ())):
            groups[(r["volume_from"], part)].append(r)
    out = []
    for (vol, part), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] != "alle", kv[0][1])):
        c = Counter(r["status"].split(":")[0] if r["status"].startswith("fehlt_1850") else r["status"] for r in rs)
        ind = [r for r in rs if r["beleg_unabhaengig"] == "ja" and r["status"] in {
            "stabil", "umzug", "umzug_strasse", "umzug_andere_strasse"}]
        st = sum(1 for r in ind if r["status"] == "stabil")
        out.append({"volume_from": vol, "volume_to": VOLUMES[VOLUMES.index(vol) + 1], "city_part": part,
                    "personen": len(rs), "wieder_gefunden": len(rs) - c["verschwunden"],
                    "verschwunden": c["verschwunden"], "fehlt_1850": c["fehlt_1850"],
                    "stabil": c["stabil"], "umzug": c["umzug"] + c["umzug_strasse"] + c["umzug_andere_strasse"],
                    "umzug_strasse": c["umzug_strasse"], "haus_unbekannt": c["haus_unbekannt"],
                    "unabhaengig_belegt": len(ind), "unabhaengig_stabil": st,
                    "anteil_stabil": f"{st / len(ind):.3f}" if ind else ""})
    return out


def main() -> None:
    import sys
    from importlib import import_module
    sys.path.insert(0, str(Path(__file__).parent))
    skey = import_module("60_zuzuege").skey
    with open(CSV_DIR / "60_zuzuege.csv", encoding="utf-8") as f:
        zrows = list(csv.DictReader(f))
    with open(CSV_DIR / "04_entries.csv", encoding="utf-8") as f:
        ent = {x["entry_id"]: x for x in csv.DictReader(f)}
    parts = {k: city_part(ent[k]["city_part"]) for k in (r["entry_id"] for r in zrows) if k in ent}
    keys = {r["entry_id"]: skey(r["street_raw"]) for r in zrows if r["street_raw"]}
    with open(CSV_DIR / "05_buildings_geo.csv", encoding="utf-8") as f:
        doss = dossier_index(list(csv.DictReader(f)))
    with open(CSV_DIR / "05_buildings.csv", encoding="utf-8") as f:
        owners = owner_index(list(csv.DictReader(f)))
    rows = classify(zrows, parts, keys, doss, owners)
    st = stats(rows)
    for name, data in (("61_wohnorte.csv", rows), ("61_wohnorte_stats.csv", st)):
        with open(CSV_DIR / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    for s in st:
        if s["city_part"] == "alle":
            print(f"{s['volume_from']} → {s['volume_to']}: {s['personen']} Personen, {s['verschwunden']} verschwunden, "
                  f"{s['stabil']} stabil, {s['umzug']} Umzug; unabhängig belegt {s['unabhaengig_belegt']}, "
                  f"davon stabil {s['anteil_stabil']}")


if __name__ == "__main__":
    main()
