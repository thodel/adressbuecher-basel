"""collect.py — qwen-JSONL eines Bandes zu einer Eintrags-CSV (Schema angelehnt an adressbuecher-aarau 04_entries.csv).

    python collect.py pilot_baden1900/results --volume baden1900 --out pilot_baden1900/entries.csv

Zusätzlich je Eintrag `qa_flags` (Hinweise für die Prüfung, keine Korrektur):
  street_rare   Strassenname kommt im Band nur 1× vor (Verdacht auf Verlesung/Normalisierung)
  hyphen        Trennstrich-Artefakt mitten im Wort ("Rabben-thalstrasse")
  unreadable    [?] im Text
  no_surname    Eintrag ohne Familienname
  dehyphen      Zeilenend-Trennung "Kirchen- feld" zu "Kirchenfeld" zusammengezogen (Modell liess sie stehen;
                nicht bei "Cigarren- u. Tabak", d. h. vor u./und/oder/bis …)
  triple        dreifacher Buchstabe ("Bruggger", "Wytttenbach") auf zwei gekürzt (Leseartefakt; 1900 gibt es keine)
  alliance_from_forename  "— Fischer, Paul": Bindestrich vor dem Allianznamen verloren, Name stand in forename
                (nicht bei häufigen Vornamen "— Karl, Emil", nicht bei Söhne/fils/sen. …)
  surname_split Familienname enthielt den Allianznamen ("Müller-Arnitz" + Allianz "Arnitz" -> "Müller");
                Gedankenstrich-Folgeeinträge erben den gekürzten Namen
und je Seite eine Zeile in pages.csv (Laufzeit, Abbruch, Anzahl Einträge).
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
from pathlib import Path

FIELDS = ["entry_id", "volume", "page", "seq", "heading", "text", "dash_prefix", "surname",
          "alliance_name", "forename", "title", "civil_status", "occupation", "origin",
          "street", "building_no", "district", "phone", "old_no", "new_no", "qa_flags"]
HYPHEN = re.compile(r"[a-zäöü]-[a-zäöü]")
# "— -Weber, Aug." / "-Weber, Aug.": Allianzname nach Gedankenstrich, vom Modell teils nicht ins Feld gesetzt
DASH_ALLIANCE = re.compile(r"^[—–-]*\s*-\s*([A-ZÄÖÜ][\wäöüßé]+(?:-[A-ZÄÖÜ][\wäöüßé]+)?)\s*,")


SPLIT = re.compile(r"([a-zäöüéèà])- ([a-zäöüéèà]+)")
KEEP = {"u", "und", "oder", "od", "bez", "resp", "bis", "sowie", "et", "ou"}


def dehyphen(v: str) -> str:
    return SPLIT.sub(lambda m: m.group(0) if m.group(2) in KEEP else m.group(1) + m.group(2), v)


NOT_ALLIANCE = {"Söhne", "Sohn", "Geschwister", "Gebrüder", "Gebr", "Erben", "Wwe", "Witwe", "Frau", "Fräulein",
                "Cie", "Comp", "Fils", "Veuve", "Vve", "Mme", "Mlle", "Demoiselles", "Sœurs", "Soeurs", "Frères"}
NOT_FORENAME = {"fils", "père", "sen", "jun", "junior", "senior", "sohn", "söhne", "&", "dit", "dite", "vve", "veuve", "wwe"}
TRIPLE = re.compile(r"([a-vx-zäöüß])\1\1")  # w ausgenommen (www.e-rara.ch)


def norm_street(s: str) -> str:
    s = (s or "").strip().rstrip(".").split(",")[-1].strip().lower()
    return s.replace("strasse", "straße")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", type=Path)
    ap.add_argument("--volume", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--carry-heading", metavar="A-B",
                    help="Berufsverzeichnis auf den Seiten A bis B: Einträge vor dem ersten Zwischentitel einer "
                         "Seite erben die letzte Rubrik der Vorseite (statt der Kurzform aus dem Kolumnentitel)")
    ap.add_argument("--alliance-eq", action="store_true",
                    help="Basel: «=» vor dem Allianznamen im Lesetext ergänzen, wenn die Felder eine Allianz zeigen")
    ap.add_argument("--fix-tz", action="store_true", help="Basel: tz-Ligatur korrigieren (basel_tz.py)")
    ap.add_argument("--fix-allianz", action="store_true",
                    help="Basel Antiqua: fehlende Allianznamen aus dem Lesetext ergänzen (basel_allianz.py)")
    a = ap.parse_args()

    rows, pages = [], []
    for js in sorted(a.results.glob("*.json")):
        meta = json.loads(js.read_text(encoding="utf-8"))
        page = int(re.search(r"_p(\d+)", js.stem).group(1))
        raw = [json.loads(l) for l in js.with_suffix(".jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        first = next((k for k, e in enumerate(raw) if e.get("type") in ("entry", "row")), len(raw))
        top = next((k for k, e in enumerate(raw) if e.get("type") == "heading"  # Kolumnentitel ohne Punkt vor dem
                    and (k > first or str(e.get("text", "")).rstrip().endswith("."))), len(raw))  # ersten Eintrag zählt nicht
        top = sum(1 for e in raw[:top] if e.get("type") in ("entry", "row"))  # Einträge vor dem ersten Zwischentitel
        ents = [e for e in raw if e.get("type") in ("entry", "row")]
        pages.append({"volume": a.volume, "page": page, "seconds": meta["seconds"],
                      "finish_reason": meta["finish_reason"], "ended": int(meta["ended"]),
                      "entries": len(ents)})
        if not meta["ended"]:  # abgebrochen oder Schleife: Zeilen nicht übernehmen, Seite bleibt in pages.csv sichtbar
            continue
        for i, e in enumerate(ents, 1):
            rows.append({"entry_id": f"{a.volume}-{page:03d}-{i:03d}", "volume": a.volume, "page": page,
                         "seq": i, "dash_prefix": int(bool(e.get("dash_prefix"))), "_top": i <= top,
                         **({"qa_flags_pg": meta["page_flag"]} if meta.get("page_flag") else {}),  # z. B. no_end (Nachlese)
                         **{k: (e.get(k) or "") for k in FIELDS if k not in
                            ("entry_id", "volume", "page", "seq", "dash_prefix", "qa_flags")}})

    if a.carry_heading:  # die Rubrik läuft über Spalten und Seiten weiter; der Kolumnentitel ist kein Zwischentitel
        lo, hi = (int(x) for x in a.carry_heading.split("-"))
        last, cur, carry = None, None, None
        for r in rows:
            if not lo <= r["page"] <= hi:
                continue
            if r["page"] != cur:  # neue Seite: nur von der unmittelbar vorangehenden Seite erben
                carry, cur = (last if cur == r["page"] - 1 else None), r["page"]
            if r["_top"] and carry and r["heading"] != carry:
                r["heading"] = carry
                r["qa_flags_hc"] = "heading_carried"
            last = r["heading"] or last
    for r in rows:
        r.pop("_top", None)

    for r in rows:
        new = {k: dehyphen(r[k]) for k in FIELDS if isinstance(r.get(k), str) and k not in ("entry_id", "volume")}
        if new["text"] != r["text"]:
            r["qa_flags_dh"] = "dehyphen"
        r.update(new)
    for r in rows:
        new = {k: TRIPLE.sub(r"\1\1", r[k]) for k in FIELDS if isinstance(r.get(k), str) and k not in ("entry_id", "volume")}
        if new["text"] != r["text"]:
            r["qa_flags_tr"] = "triple"
        r.update(new)
    # Vornamen, die im Band oft als erster Vorname stehen: "— Karl, Emil" ist keine Allianz (Zürich, Lausanne)
    first_names = collections.Counter(r["forename"].split()[0].rstrip(",") for r in rows if r["forename"].strip())
    for r in rows:  # "— -Fischer, Paul" ohne Bindestrich gelesen: Allianzname steckt in forename
        if r["dash_prefix"] and not r["alliance_name"] and "," in r["forename"]:
            a_, f_ = (x.strip() for x in r["forename"].split(",", 1))
            if a_ in NOT_ALLIANCE or first_names[a_] >= 3 or f_.split()[0].lower().rstrip(".") in NOT_FORENAME:
                continue
            if re.fullmatch(r"[A-ZÄÖÜ][\wäöüéè]+(?:-[A-ZÄÖÜ][\wäöüéè]+)?", a_) and f_:
                r["alliance_name"], r["forename"] = a_, f_
                r["text"] = re.sub(r"^([—–-]+\s*)" + re.escape(a_), r"\1-" + a_, r["text"], count=1)
                r["qa_flags_af"] = "alliance_from_forename"
    fix = {}  # Haupteintrag "Müller-Arnitz" mit Allianz "Arnitz" -> Familienname "Müller"
    for r in rows:
        sn, al = r["surname"], r["alliance_name"]
        if not r["dash_prefix"] and al and sn.endswith("-" + al) and len(sn) > len(al) + 1:
            fix[sn] = sn[: -len(al) - 1]
        if sn in fix and (not r["dash_prefix"] or True):
            r["surname"] = fix[sn]
            r["qa_flags_ss"] = "surname_split"
        elif not r["dash_prefix"]:
            fix.pop(sn, None)
    for r in rows:  # Zürich 1875/1885: Stockwerk (römische Zahl) hinter der Hausnummer gehört nicht in building_no
        r["building_no"] = re.sub(r"^(\S+)\s+[IVX]+\.?$", r"\1", r["building_no"])
    for r in rows:
        m = DASH_ALLIANCE.match(r["text"])
        if r["dash_prefix"] and m and not r["alliance_name"] and m.group(1) != r["forename"]:
            r["alliance_name"] = m.group(1)
            r["qa_flags_pre"] = "alliance_from_text"
    if a.alliance_eq:  # Basel: «— =Huber Rud.» gedruckt, im Text fehlt «=» oder steht «-»; die Felder sind richtig
        for r in rows:
            al = r["alliance_name"]
            if not (r["dash_prefix"] and al and r["forename"].strip()) or al in NOT_ALLIANCE or first_names[al] >= 3:
                continue  # «— Salome, Rentière» (1865): Vorname ohne «=», das Allianzfeld ist dort falsch
            new = re.sub(r"^(\d+\s+)?([—–]+|-)\s*-?\s*(?=" + re.escape(al) + r")", r"\1\2 =", r["text"], count=1)
            if new != r["text"]:
                r["text"] = new
                r["qa_flags_eq"] = "alliance_eq"
    streets = collections.Counter(norm_street(r["street"]) for r in rows if r["street"])
    for r in rows:
        f = []
        if r["street"] and streets[norm_street(r["street"])] == 1:
            f.append("street_rare")
        if HYPHEN.search(r["text"]):
            f.append("hyphen")
        if "[?]" in r["text"]:
            f.append("unreadable")
        if not r["surname"]:
            f.append("no_surname")
        f.append(r.pop("qa_flags_pre", ""))
        f.append(r.pop("qa_flags_dh", ""))
        for k in ("qa_flags_tr", "qa_flags_af", "qa_flags_ss", "qa_flags_hc", "qa_flags_eq", "qa_flags_pg"):
            f.append(r.pop(k, ""))
        r["qa_flags"] = " ".join(x for x in f if x)

    if a.fix_tz:  # Basel: tz-Ligatur (basel_tz.py, Quelle und Tests in adressbuecher-basel)
        from basel_tz import fix_tz
        rows = [fix_tz(r) for r in rows]

    if a.fix_allianz:  # Basel Antiqua: «- Dubois Gottl.» statt «— -Dubois Gottl.» gelesen
        from basel_allianz import fix_alliance
        rows = fix_alliance(rows)

    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS); w.writeheader(); w.writerows(rows)
    with (a.out.parent / "pages.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, list(pages[0])); w.writeheader(); w.writerows(pages)
    flagged = collections.Counter(fl for r in rows for fl in r["qa_flags"].split())
    print(f"{len(rows)} entries, {len(pages)} pages, not ended: "
          f"{[p['page'] for p in pages if not p['ended']]}, flags: {dict(flagged)}")


if __name__ == "__main__":
    main()
