"""Zuzüge Basel 1841 → 1850 → 1862: wer steht in einem Band zum ersten Mal?

Personen des Einwohnerregisters (`04_entries.csv`) werden von Band zu Band verknüpft, nach dem Vorbild von
`scripts/zuzuege.py` in thodel/vernetzte-schweiz (Aarau, Zürich, Bern), aber auf die Basler Bände zugeschnitten:

- Die Hausnummer ist der Schlüssel. 1841 und 1850 nummerieren die Häuser je Stadtteil («965 Sternengäßlein»;
  Grossbasel bis rund 1600, Kleinbasel 1–439, 1841 jeder Bann für sich), 1862 je Strasse; das Häuserverzeichnis 1862
  nennt zu den meisten neuen Nummern die alte und den Stadtteil (`05_buildings.csv`, `house_no_old`, `city_part`).
  Verglichen wird die alte Nummer im selben Nummernkreis (`part()`, «K:46»; bis 11.12.2026 ohne Nummernkreis).
- 1850 nennt im Register keine Strasse, nur die Nummer. Die Strasse zählt darum nur zwischen 1841 und 1862.
  Strassenschlüssel wie im Telefonabgleich (`21_phonebook_match.street_key`), dazu die von Hand durchgesehenen
  Kürzungen in `ABK` (27.11.2026).
- Punkte: Vorname wie in `81_baende.forename_score` (gleich 3, Abkürzung 2, Initiale 1, jeder Vorname in beiden muss
  passen); Allianzname gleich 2; Beruf 2; gleiche alte Hausnummer 2;
  gleiche Strasse 1. Nötig sind 3 Punkte und ausser dem Vornamen mindestens ein Beleg (Allianzname, Beruf, Haus oder
  Strasse): Vorname und Familienname allein verknüpften in der Stichprobe meist verschiedene Personen
  («Burckhardt-Dürand, Joh. Conrad, Hauptmann» 1841 → «Burckhardt, Joh., Metzger» 1850). Ein anderer
  Anfangsbuchstabe des Vornamens oder ein anderer Allianzname («Burckhardt-Roth» → «Burckhardt-Keller») schliesst aus. 1:1 nach Punkten, bei Gleichstand
  der jüngere Band; 1862 darf auf 1841 zurückgreifen, wenn die Person 1850 fehlt.
- Status im späteren Band: bleibt, haushalt (gleicher Familienname im selben Haus), witwe, neu_familie (Familien-,
  Allianz- oder Geburtsname schon im Vorband), neu. Zuzüge = neu + neu_familie.

    .venv/bin/python scripts/60_zuzuege.py   # data/csv/60_zuzuege.csv, data/csv/60_zuzuege_stats.csv
"""

from __future__ import annotations

import csv
import re
import sys
from collections import Counter, defaultdict
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
street_key = import_module("21_phonebook_match").street_key
forename_score = import_module("81_baende").forename_score  # dieselbe Vornamenregel wie die Spalte «Andere Bände»

CSV_DIR = Path("data/csv")
VOLUMES = ["1841", "1850", "1862"]
LOOKBACK = 2

# Kürzungen, die street_key nicht ausschreibt; aus den Schlüsseln 1841 und 1862 vorgeschlagen (kürzere Form als
# Buchstabenfolge einer mindestens 20 Mal belegten längeren) und einzeln durchgesehen. Nicht aufgenommen, weil
# mehrdeutig oder ein eigener Ort: «Kloster» (Klosterberg?), «St. Albang.» (Albantorgasse?), «Gerberg.» (Gasse
# oder Gässlein), «Rebg.», «Aesch.», «Spahl.», «Elisab.», «Kohlberg».
ABK = {
    "albvst": "albanvorstadt", "aeschenvst": "aeschenvorstadt", "spahlenvst": "spahlenvorstadt",
    "aschengraben": "aeschengraben", "adelb": "adelberg", "schluesselb": "schluesselberg", "fischm": "fischmarkt",
    "eiseng": "eisengasse", "greifeng": "greifengasse", "schneiderg": "schneidergasse", "schwaneng": "schwanengasse",
    "sporreng": "sporrengasse", "spieshofg": "spieshofgasse", "baeumlein": "baeumleingasse",
    "mittlstr": "mittlerestr", "allschwilstr": "allschwilerstr", "schuezenmattstr": "schuetzenmattstr",
    "hegenheimerstr": "haegenheimerstr", "hgenheimerstr": "haegenheimerstr", "klingelberg": "klingelbergstr",
    "mostaker": "mostakerstr", "gellert": "gellertstr", "horburg": "horburgstr",
    "dschool": "derschool", "druemlinsmuehle": "derruemlinsmuehle", "dstoeklein": "demstoeklein",
    "demstoeklin": "demstoeklein", "drheinbrueke": "derrheinbrueke", "derrheinbr": "derrheinbrueke",
    "rspahlenb": "rspahlenberg",
}
WIDOW = re.compile(r"\b(Wittwe|Wwe|Witwe)\b", re.I)


def fold(s: str) -> str:
    s = (s or "").lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z]", "", s.replace("é", "e").replace("è", "e"))


def skey(street: str) -> str:
    k = street_key(street or "") if street else ""
    return ABK.get(k, k)


def house_no(s: str) -> str:
    """«998 a» → «998A», «*224» → «224» (Stern = Vermerk im Druck); nur die erste Nummer."""
    m = re.match(r"\D*?(\d+)\s*([A-Za-z](?![a-z]))?", s or "")
    return (m.group(1) + (m.group(2) or "").upper()) if m else ""


def stems(occ: str) -> set[str]:
    return {fold(w)[:5] for w in re.split(r"[\s,;/]+|\bu\.\s", occ or "") if len(fold(w)) >= 4}


def part(raw: str) -> str:
    """Nummernkreis der alten Hausnummer: Gross- und Kleinbasel zählen je ab 1, die Bänne 1841 ebenfalls.

    Ohne ihn wäre «46 Rheingasse» (Kleinbasel) dasselbe Haus wie «46» in Grossbasel.
    """
    r = re.sub(r"[^a-zäöüß]", "", (raw or "").lower())
    if not r or r.startswith(("gross", "groß", "agross", "agroß")):
        return "G"
    if r.startswith(("klein", "kleine")):
        return "K"
    return "B" + r[:12]


def old_numbers(buildings: list[dict]) -> dict[tuple[str, str], str]:
    """(Strasse, neue Nummer) 1862 → Nummernkreis und alte Nummer aus dem Häuserverzeichnis («K:46»)."""
    out = {}
    for b in buildings:
        if b["volume"] != "1862" or not b["house_no_old"]:
            continue
        for n in re.findall(r"\d+\s*[A-Za-z]?(?![a-z])", b["building_nos"] or b["house_no_new"] or ""):
            out.setdefault((skey(b["street_raw"]), house_no(n)), f'{part(b.get("city_part", ""))}:{house_no(b["house_no_old"])}')
    return out


def prepare(x: dict, old: dict[tuple[str, str], str]) -> dict:
    street = skey(x["street_raw"])
    no = house_no(x["building_no"])
    return {"id": x["entry_id"], "vol": x["volume"], "sk": fold(x["surname"]), "fn": x["forename"],
            "stems": stems(x["occupation_raw"]), "street": street,
            "house": old.get((street, no), "") if x["volume"] == "1862" else (f'{part(x.get("city_part", ""))}:{no}' if no else ""),
            "widow": bool(WIDOW.search(" ".join([x["forename"], x["civil_status"], x["text"]]))),
            "maiden": fold(x["maiden_name"]), "alliance": fold(x["alliance_name"]), "row": x}


def score(a: dict, b: dict) -> tuple[int, list[str]] | None:
    f = forename_score(a["fn"], b["fn"])
    if f is None:
        return None
    if a["alliance"] and b["alliance"] and a["alliance"] != b["alliance"]:
        return None
    pts = f
    ev = [f"vorname+{f}"]
    if a["alliance"] and a["alliance"] == b["alliance"]:
        pts += 2
        ev.append("allianz")
    if a["stems"] & b["stems"]:
        pts += 2
        ev.append("beruf")
    if a["house"] and a["house"] == b["house"]:
        pts += 2
        ev.append("haus")
    if a["street"] and a["street"] == b["street"]:
        pts += 1
        ev.append("strasse")
    return pts, ev


def link(earlier: list[dict], later: list[dict]) -> dict[str, tuple[str, int, list[str]]]:
    by_name = defaultdict(list)
    for a in earlier:
        by_name[a["sk"]].append(a)
    cands = []
    for b in later:
        for a in by_name[b["sk"]]:
            s = score(a, b)
            if s and s[0] >= 3 and len(s[1]) > 1:
                cands.append((s[0], a["vol"], a["id"], b["id"], s[1]))
    cands.sort(key=lambda c: (-c[0], -int(c[1]), c[2], c[3]))
    links, used = {}, set()
    for pts, _, aid, bid, ev in cands:
        if aid in used or bid in links:
            continue
        used.add(aid)
        links[bid] = (aid, pts, ev)
    return links


def status(b: dict, prev_by_name: dict[str, list[dict]], linked: bool) -> str:
    if linked:
        return "bleibt"
    same = prev_by_name.get(b["sk"], [])
    if b["house"] and any(a["house"] == b["house"] for a in same):
        return "haushalt"
    if b["widow"] and same:
        return "witwe"
    if same or (b["maiden"] and b["maiden"] in prev_by_name) or (b["alliance"] and b["alliance"] in prev_by_name):
        return "neu_familie"
    return "neu"


def main() -> None:
    with open(CSV_DIR / "04_entries.csv", encoding="utf-8") as f:
        entries = [x for x in csv.DictReader(f) if x["entry_type"] == "person" and x["surname"]]
    with open(CSV_DIR / "05_buildings.csv", encoding="utf-8") as f:
        old = old_numbers(list(csv.DictReader(f)))
    R = {v: [prepare(x, old) for x in entries if x["volume"] == v] for v in VOLUMES}
    out, stats = [], []
    for i, v in enumerate(VOLUMES):
        links = link([r for w in VOLUMES[max(0, i - LOOKBACK):i] for r in R[w]], R[v]) if i else {}
        prev = defaultdict(list)
        for a in R[VOLUMES[i - 1]] if i else []:
            prev[a["sk"]].append(a)
        c = Counter()
        for b in R[v]:
            s = status(b, prev, b["id"] in links) if i else "erster_band"
            c[s] += 1
            lk = links.get(b["id"])
            x = b["row"]
            out.append({"entry_id": b["id"], "volume": v, "prev_volume": VOLUMES[i - 1] if i else "", "status": s,
                        "linked_from": lk[0] if lk else "", "points": lk[1] if lk else "",
                        "evidence": " ".join(lk[2]) if lk else "", "surname": x["surname"], "forename": x["forename"],
                        "occupation_raw": x["occupation_raw"], "street_raw": x["street_raw"],
                        "building_no": x["building_no"], "house_old": b["house"]})
        z = c["neu"] + c["neu_familie"]
        stats.append({"volume": v, "prev_volume": VOLUMES[i - 1] if i else "", "personen": len(R[v]),
                      "mit_alter_nummer": sum(1 for b in R[v] if b["house"]), "zuzuege": z if i else "",
                      "neu": c["neu"], "neu_familie": c["neu_familie"], "bleibt": c["bleibt"], "witwe": c["witwe"],
                      "haushalt": c["haushalt"]})
        print(f"{v}: {len(R[v])} Personen, {z if i else '–'} Zuzüge, bleibt {c['bleibt']}")
    for name, rows in (("60_zuzuege.csv", out), ("60_zuzuege_stats.csv", stats)):
        with open(CSV_DIR / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
