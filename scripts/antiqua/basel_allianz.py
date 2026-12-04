"""Basel, Antiqua-Bände: fehlende Allianznamen in Folgeeinträgen («— -Dubois Gottl.») aus dem Lesetext ergänzen.

Nur Einträge mit dash_prefix; der Lesetext bleibt unverändert. Ergänzt wird, wenn alliance_name leer ist («alliance_dash»
in qa_flags). Ersetzt wird, wenn dort der Allianzname des Haupteintrags oder der Familienname steht, den das Modell
fälschlich mitgeerbt hat («alliance_korr»). Steht der Allianzname im Feld forename («-Studer H.»), wird er dort entfernt.

  klammer    «— (-Wildi) Hch.», «— (Baumann) Rud.»: der Druck setzt den Namen in Klammern
  bindestr   «— -Walter Herm.»: Gedankenstrich und Bindestrich beide gelesen
  nackt      «- Dubois Gottl.», «-Gönsch Ad.», «— Graf Wwe. L.»: nur ein Strich gelesen. Dann muss der Name im Band als
             Familien- oder Allianzname belegt und kein Vorname sein («- Hans Rud.» bleibt).
Geleert wird alliance_name («alliance_leer»), wenn dort der Allianzname des Haupteintrags steht und der Eintrag selbst
keinen ähnlichen Namen nennt («— Eml., Kfm.» unter «Albrecht-Egli»: nicht Egli).

Nicht angefasst: gesch./geb. und alle anderen gefüllten Allianzfelder.
"""
import collections
import difflib
import re

NAME = r"(?:(?:von|de|Von|De|Im|Am|Zur|zur)\s?)?[A-ZÄÖÜÉ][a-zäöüßéèàçôêëïA-Z']+(?:-[A-ZÄÖÜÉ][a-zäöüßéèàçôêëï]+)?"
HEAD = re.compile(r"^[^\w(\-–—]*(?P<d>[-–—]+(?:\s*-)?)?\s*"
                  r"(?:(?P<k>\(\s*-?\s*(?P<kn>" + NAME + r")\s*\))|(?P<n>" + NAME + r")(?=\s))\s*(?P<rest>.*)$", re.S)
TWO = re.compile(r"^[^\w(\-–—]*[–—]\s*-\s*(?=\S)")
NOT = {"Söhne", "Sohn", "Geschwister", "Geschw", "Gebrüder", "Gebr", "Erben", "Wwe", "Ww", "Witwe", "Frau", "Fräulein", "Frl",
       "Cie", "Comp", "Dr", "Prof", "Kinder", "Vater", "Mutter", "Tochter", "Töchter", "Schwestern", "Familie", "Firma"}
TITLE = re.compile(r"^(?:Wwe\.?|Ww\.?|Dr\.|Prof\.|Frau|jur\.|phil\.|med\.|theol\.|a\.|alt|Pfr\.|Oberst|gesch\.)\s*")

DITTO = re.compile(r"^[^\w(\-–—]*[-–—]\s*[-–—]\s+[-–—]?\s*(?=[A-ZÄÖÜ])")       # «— — Karl»: Allianz mit Strich wiederholt?
WWE = re.compile(r"^(?:Wwe|Ww)\.?\s*")
FORE = re.compile(r"^((?:[A-ZÄÖÜ][\wäöüéè]*\.?\s?){1,3}?)\s*(?=,)")


def stats(rows: list[dict]) -> tuple[collections.Counter, collections.Counter]:
    """(Familien- und Allianznamen, Vornamen) des Bandes, nur aus Haupteinträgen und gefüllten Feldern."""
    fam, first = collections.Counter(), collections.Counter()
    for r in rows:
        if r["alliance_name"]:
            fam[r["alliance_name"].strip("()- ")] += 1
        if str(r["dash_prefix"]) != "1" and r["surname"]:
            fam[r["surname"]] += 1
            for w in re.findall(r"[\w]+(?![\w.])", r["forename"]):
                first[w] += 1
    return fam, first


def alliance(r: dict, fam, first) -> tuple[str, str, str, str] | None:
    """(Allianzname, bereinigter Vorname, Zivilstand, Regel) oder None; liest das Feld alliance_name nicht."""
    if str(r["dash_prefix"]) != "1":
        return None
    m = HEAD.match(r["text"])
    if not m:
        return None
    x = m["kn"] or m["n"]
    if x in NOT or not m["rest"].strip() or m["rest"].lstrip()[0] in ",;&)" or re.match(r"(u\.|und|&)\s", m["rest"]):
        return None
    fore = r["forename"].strip()
    bare = fore.lstrip("(-– ")
    inside = bare == x or re.match(re.escape(x) + r"[\s)]", bare) is not None
    clean, civil = (bare[len(x):].lstrip(") ,").strip() if inside else fore), r["civil_status"]
    w = WWE.match(clean) if inside else None
    if w:
        clean, civil = clean[w.end():], civil or w.group(0).strip()
    rest = m["rest"]
    while TITLE.match(rest):
        rest = TITLE.sub("", rest, count=1)
    if inside and not clean and FORE.match(rest):                 # forename enthielt nur den Allianznamen
        clean = FORE.match(rest)[1]
        civil = civil or (WWE.match(m["rest"]) or [""])[0].strip()
    if m["k"]:
        return (x, clean, civil, "klammer")
    if not m["d"] or not clean:
        return None
    if not rest.startswith(clean.split()[0][:2]) and not m["rest"].startswith(clean.split()[0]):
        return None                                               # nach dem Namen muss der Vorname folgen
    if TWO.match(r["text"]):
        if first[x] >= 3 and first[x] > fam[x] and not fore.startswith("-"):
            return None                                           # «— -Karl Emil»: Vorname, Strich doppelt gelesen
        return (x, clean, civil, "bindestr")
    if x == r["surname"] or fam[x] < 1 or first[x] * 5 > fam[x]:
        return None
    return (x, clean, civil, "nackt")


def named(name: str, text: str) -> bool:
    """Steht der Name (auch verlesen oder getrennt) im Lesetext? Im Zweifel ja."""
    n = re.sub(r"[\W_]", "", name).lower()
    t = re.sub(r"[\W_]", "", text).lower()
    if n[:4] in t:
        return True
    words = re.findall(r"\w+", text.split(",")[0].lower())
    words += [a + b for a, b in zip(words, words[1:])]
    return any(difflib.SequenceMatcher(None, n, w).ratio() >= 0.6 for w in words)


def fix_alliance(rows: list[dict]) -> list[dict]:
    """rows eines Bandes in Druckreihenfolge; gibt Kopien der geänderten Zeilen zurück."""
    fam, first = stats(rows)
    out, main = [], ""
    for r in rows:
        if str(r["dash_prefix"]) != "1":
            main = r["alliance_name"]
        a = alliance(r, fam, first)
        old = r["alliance_name"]
        if a and old.strip("()- ") != a[0] and (not old or old == main or old == r["surname"]):
            r = {**r, "alliance_name": a[0], "forename": a[1], "civil_status": a[2],
                 "qa_flags": " ".join(f for f in (r["qa_flags"], "alliance_korr" if old else "alliance_dash") if f)}
        elif (str(r["dash_prefix"]) == "1" and old and old == main and (not a or old.strip("()- ") != a[0])
              and not DITTO.match(r["text"]) and not named(old, r["text"])):
            r = {**r, "alliance_name": "", "qa_flags": " ".join(f for f in (r["qa_flags"], "alliance_leer") if f)}
        out.append(r)
    return out
