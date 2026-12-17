"""83_geprueft.py — je Eintrag am HLS-Artikel geprüfte Personen → data/csv/10_authority_links.csv.

    python scripts/83_geprueft.py        # nach «11_authorities.py link»; beliebig oft wiederholbar

Quelle ist data/csv/34_hls_entries.csv: je HLS-Person und Urteil die Einträge (entry_ids, mit Leerschlag getrennt) und der
Grund. 32_hls_check.csv urteilt je Artikel («diese Person war in Basel»); das sagt nicht, welcher von mehreren Einträgen
gleichen Namens sie ist. Das Urteil je Eintrag geht darum vor.

- bestätigt, plausibel → Stufe «wahrscheinlich». Hängt der Eintrag bisher an einer anderen Person, wird diese ersetzt
  (eine Zeile je Eintrag, wie in 11_authorities.py); fehlt er, kommt er dazu.
- zweifelhaft → «möglich», falsch → «verworfen», beides nur, wo 11_authorities.py die Person vorschlägt.
  Auch ein «falsch» aus 32_hls_check.csv führt immer zu «verworfen».

Alle übrigen Zeilen (Wikidata ohne HLS, EOS-Abgleich) bleiben, wie 11_authorities.py sie schreibt.
"""
from __future__ import annotations

import csv
import glob
from collections import Counter
from pathlib import Path

CSV_DIR = Path("data/csv")
OUT = CSV_DIR / "10_authority_links.csv"
TIER = {"bestätigt": "wahrscheinlich", "plausibel": "wahrscheinlich", "zweifelhaft": "möglich", "falsch": "verworfen"}
BELEGT = ("bestätigt", "plausibel")


def apply(rows: list[dict], checks: list[dict], entries: dict[str, dict]) -> list[dict]:
    """rows: 10_authority_links.csv · checks: 34_hls_entries.csv · entries: entry_id → Adressbucheintrag."""
    by_id = {r["entry_id"]: r for r in rows}
    if len(by_id) != len(rows):
        raise SystemExit("10_authority_links.csv: eine entry_id steht mehrfach")
    fields = list(rows[0])
    grid = {r["hls_id"].zfill(6): r["metagrid"] for r in rows if r["hls_id"] and r["metagrid"]}
    info = {r["qid"]: r for r in rows}
    owner: dict[str, str] = {}
    for c in checks:
        if c["verdict"] in BELEGT:
            for eid in c["entry_ids"].split():
                if owner.setdefault(eid, c["hls_id"]) != c["hls_id"]:
                    raise SystemExit(f"{eid}: zwei Personen (HLS {owner[eid]}, {c['hls_id']})")
    for c in checks:
        tier, check = TIER[c["verdict"]], f"{c['verdict']}: {c['note']}"
        for eid in c["entry_ids"].split():
            r = by_id.get(eid)
            if r and r["hls_id"] and r["hls_id"].zfill(6) == c["hls_id"]:
                if not (c["verdict"] == "bestätigt" and r["hls_check"].startswith("bestätigt (EOS-Abgleich)")):
                    r["hls_check"] = check
                r["tier"] = tier
            elif c["verdict"] in BELEGT:
                e = entries.get(eid)
                if e is None and r is None:  # abbrechen, nicht stillschweigend auslassen
                    raise SystemExit(f"{eid}: kein solcher Eintrag")
                known = info.get(c["qid"], {})
                new = dict.fromkeys(fields, "")
                if r:
                    new.update({k: r[k] for k in ("entry_id", "kind", "volume", "surname", "forename", "occupation", "origin")})
                else:
                    new.update({"entry_id": eid, "kind": "bewohner" if e["section"] == "gebaeude" else e["section"], "volume": e["volume"],
                                "surname": "-".join(x for x in (e["surname"], e["alliance_name"]) if x),
                                "forename": e["forename"], "occupation": e["occupation_raw"] or e.get("heading", ""),
                                "origin": e.get("origin_raw", "")})
                new.update({"qid": c["qid"], "label": c["name"], "birth": c["birth"], "death": c["death"],
                            "hls_id": c["hls_id"], "gnd": c["gnd"], "wd_description": known.get("wd_description", ""),
                            "wd_occupations": known.get("wd_occupations", ""), "evidence": "am HLS-Artikel geprüft",
                            "n_candidates": "1", "tier": tier, "hls_check": check, "metagrid": grid.get(c["hls_id"], "")})
                by_id[eid] = new
    for r in by_id.values():  # falsch je Artikel (32) oder je Eintrag (34): nie verlinken
        if r["hls_check"].startswith("falsch"):
            r["tier"] = "verworfen"
    return sorted(by_id.values(), key=lambda r: (r["volume"], r["entry_id"]))


def main() -> None:
    with OUT.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    with (CSV_DIR / "34_hls_entries.csv").open(encoding="utf-8") as fh:
        checks = list(csv.DictReader(fh))
    wanted = {e for c in checks if c["verdict"] in BELEGT for e in c["entry_ids"].split()}
    entries: dict[str, dict] = {}
    for f in (*sorted(glob.glob(str(CSV_DIR / "04_entries*.csv"))), *sorted(glob.glob(str(CSV_DIR / "04_berufe*.csv"))),
              str(CSV_DIR / "05_residents.csv")):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["entry_id"] in wanted:  # mehrere Adressen je Eintrag: die erste Zeile zählt
                    entries.setdefault(r["entry_id"], {"section": "bewohner", **r})
    out = apply(rows, checks, entries)
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(out)
    ok = [r for r in out if r["hls_check"].startswith(BELEGT)]
    print(f"{len(out)} Einträge: {dict(Counter(r['tier'] for r in out))} · am HLS-Artikel belegt {len(ok)} Einträge, "
          f"{len({r['hls_id'].zfill(6) for r in ok})} Personen, davon in Bänden ab 1865 "
          f"{len({r['hls_id'].zfill(6) for r in ok if r['volume'] >= '1865'})}")


if __name__ == "__main__":
    main()
