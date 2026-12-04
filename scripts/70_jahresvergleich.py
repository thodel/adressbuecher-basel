"""Lesefehler suchen: denselben Eintrag über die Jahrgänge vergleichen (Bände ab 1877).

    python3 scripts/70_jahresvergleich.py            # schreibt data/review/jahresvergleich.csv.gz und …_baende.csv
    python3 scripts/70_jahresvergleich.py --mass     # dazu: Messung an den am Seitenbild beurteilten Stichproben

Überlegung: Der Satz der Bände blieb stehen, von Jahr zu Jahr ändert sich ein Eintrag nicht oder nur wenig. Wer umzieht, heiratet
oder den Beruf wechselt, bleibt beim neuen Stand (A A B B). Ein Lesefehler steht nur in einem Band (A A B A A).

1. **Zuordnen.** Jeder Eintrag sucht in den zwei Bänden davor und danach (höchstens MAX_GAP Jahre) den Eintrag derselben Person oder
   Firma, dazu im anderen Verzeichnis desselben Bandes (Einwohner, Berufe). Verglichen werden Familien-, Allianz- und Vorname, Beruf,
   Strasse und Nummer; ein Feld darf verlesen sein. Der Name allein genügt nicht: Es braucht die Adresse, den Allianznamen oder einen
   im Band einmaligen Namen mit gleichem Beruf. Von Band zu Band entsteht eine Kette (je Seite höchstens CHAIN Bände).
2. **Vergleichen.** Verdächtig ist, was in der Kette nicht zusammenpasst (Feld `art`):
   - `buchstaben`: eine Form steht nur in diesem Band, davor und danach steht mindestens zweimal eine fast gleiche;
   - `wort`: ein Wort in Strasse oder Beruf, das sich über alle Ketten als verlesen erweist. qwen liest dasselbe Wort oft Jahr für Jahr
     gleich falsch («Ochseg.» für «Ochseng.»), darum zählt nicht nur die Mehrheit: Bei mehreren Personen steht im selben Haus ein
     anderes, in denselben Bänden viel häufigeres Wort;
   - `telefon`: Telefonzeichen fehlt, steht aber davor und danach und mindestens in einem der beiden Nachbarbände (ergänzt, siehe unten);
     sonst davor und danach, im anderen Verzeichnis oder davor an der gleichen Adresse (mittel);
   - `familienname`: gleiche Person an gleicher Adresse, aber ein anderer Familienname (falsch vererbt bei «— …» oder stark verlesen);
   - `fehlt`: Einträge, die davor und danach an derselben Adresse stehen, hier aber nicht. Ab 10 nach derselben Stelle fehlt eine Seite;
   - `nummer`: Hausnummer davor und danach gleich, hier anders;
   - `mehrheit`, `weggelassen`, `selten`: zwei Formen eines Namens in der Kette, diese ist die seltenere, die mit ausgelassenen
     Buchstaben («Rüfle» für «Rüffle») oder eine sonst kaum belegte.
   Abkürzungen («Kaufm.» = «Kaufmann») und Schreibweisen, die der Druck selbst wechselt (Klara-/Clara-, Thor/Tor), zählen als gleich.
3. **Stufe** nach der Trefferquote in einer Stichprobe am Seitenbild (data/review/jahresvergleich_stichprobe.csv, README):
   `stark` rund 9 von 10, `mittel` rund 7 von 10, `schwach` etwa jeder zweite.

4. **Telefonzeichen ergänzen** (Entscheid von Tobias, 03.12.2026): Die Fälle der Stufe `ergänzt` stehen in data/qwen/telefon_ergaenzt.csv.
   04_antiqua.py setzt dort `phone_flag` und vermerkt «Telefonzeichen ergänzt» in `residual`. Als Beleg zählen hier nur gelesene Zeichen,
   nie ergänzte. Im letzten Band (1914) gibt es kein «danach»: Dort muss das Zeichen im Band davor und in einem weiteren der drei Bände
   davor stehen, an der gleichen Adresse. Nach neuen oder nachgelesenen Bänden: 04_antiqua.py, 70_jahresvergleich.py, 04_antiqua.py. Am Bild 42 von 43 richtig.

Sonst ist das Ergebnis eine Verdachtsliste mit der Form der Nachbarn. Es wird nichts weiter berichtigt: Auch die Nachbarn können verlesen sein, und der
Druck hat eigene Fehler. Was in allen Bänden gleich verlesen ist, oder wer nur in einem Band steht, bleibt unentdeckt.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = ROOT / "data" / "csv"
REVIEW = ROOT / "data" / "review"
PHONES = ROOT / "data" / "qwen" / "telefon_ergaenzt.csv"      # für 04_antiqua.py
ADDED = "Telefonzeichen ergänzt"
MAX_GAP = 4            # Jahre zwischen Band und Nachbarband
REACH = 2              # Nachbarbände je Seite, direkt zugeordnet
CHAIN = 5              # Bände je Seite in der Kette
LEARN = 2              # Personen, bei denen ein Wort als verlesen belegt sein muss
SHARE = 1 / 3          # höchster Anteil einer verlesenen Form neben der richtigen im selben Band
STABLE = 0.2           # Personen mit der anderen Form, gemessen an denen, bei denen das Wort gleich bleibt
VARIANT = 0.1          # Form mindestens so häufig (Anteil an der Nachbarform): Schreibvariante
LAST = max((p.stem[-4:] for p in CSV_DIR.glob("04_entries_1[89][0-9][0-9].csv")), default="")     # letzter Band: kein Nachfolger als Beleg
FIELDS = ("surname", "alliance_name", "forename", "occupation", "street", "building_no", "phone", "eintrag")
SUFFIX = (("strasse", "str"), ("str", "str"), ("gasse", "g"), ("graben", "gr"), ("platz", "pl"), ("vorstadt", "vorst"),
          ("vorst", "vorst"), ("berg", "bg"), ("anlage", "anl"), ("anl", "anl"), ("weg", "w"), ("gässlein", "gässl"), ("gässl", "gässl"),
          ("rain", "rain"), ("wg", "w"), ("gr", "gr"), ("pl", "pl"), ("bg", "bg"), ("g", "g"), ("w", "w"), ("b", "bg"))


@lru_cache(maxsize=1 << 20)
def dist(a: str, b: str, limit: int = 2) -> int:
    """Editierabstand, höchstens limit + 1."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return min(prev[-1], limit + 1)


@lru_cache(maxsize=1 << 18)
def key(s: str) -> str:
    """Ohne Abstände, Punkte, Bindestriche und Grossschreibung."""
    return re.sub(r"[^a-z0-9äöüéèàçëïôœæ&/]", "", s.lower().replace("ß", "ss"))


@lru_cache(maxsize=1 << 18)
def street_parts(s: str) -> tuple[str, str]:
    """«Leonhardsgraben», «Leonhardsgr.» → (leonhards, gr); «Leonhardsg.» ist die Gasse."""
    k = re.sub(r"(?<=str)kh$|^st(?=jakob|johann|alban)", "", key(s)).replace("freiestr", "freistr")   # «(K.-H.)»: Kleinhüningen
    for a, b in SUFFIX:
        if k.endswith(a) and len(k) > len(a) + 2:
            return k[:-len(a)], b
    return k, ""


def street_key(s: str) -> str:
    return "".join(street_parts(s))


@lru_cache(maxsize=1 << 18)
def short(a: str, b: str) -> bool:
    """Ist eine Form die Abkürzung der anderen? Wort für Wort: «Kaufm.» = «Kaufmann», «J. J.» = «Joh. Jak.»."""
    wa, wb = re.split(r"[\s\-]+", a.strip()), re.split(r"[\s\-]+", b.strip())
    if len(wa) != len(wb):
        wa, wb = ["".join(wa)], ["".join(wb)]
    for x, y in zip(wa, wb):
        if key(x) == key(y):
            continue
        if x.endswith(".") and key(y).startswith(key(x)) or y.endswith(".") and key(x).startswith(key(y)):
            continue
        return False
    return True


def same(field: str, a: str, b: str) -> bool:
    if field == "street":
        (sa, xa), (sb, xb) = street_parts(a), street_parts(b)
        return xa == xb and sa == sb
    if field in ("surname", "alliance_name", "building_no"):
        return key(a) == key(b)
    return key(a) == key(b) or short(a, b)


def near(field: str, a: str, b: str) -> bool:
    """Höchstens ein Buchstabe anders, bei langen Wörtern zwei."""
    ka, kb = (street_key(a), street_key(b)) if field == "street" else (key(a), key(b))
    n = min(len(ka), len(kb))
    return n >= 3 and dist(ka, kb) <= (2 if n >= 7 else 1)


def load() -> dict[tuple[str, str], list[dict]]:
    """(Band, Teil) → Einträge; weitere Adressen eines Eintrags (address_seq > 1) zählen nicht."""
    out = defaultdict(list)
    for sec, name in (("einwohner", "entries"), ("berufe", "berufe")):
        for f in sorted(CSV_DIR.glob(f"04_{name}_1[89][0-9][0-9].csv")):
            with f.open(encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r["address_seq"] != "1" or "nachtrag" in r["residual"]:
                        continue
                    out[r["volume"], sec].append({
                        "id": r["entry_id"], "page": r["page"], "surname": r["surname"], "alliance_name": r["alliance_name"],
                        "forename": r["forename"], "occupation": r["heading"] if sec == "berufe" else r["occupation_raw"],
                        "street": r["street_raw"], "building_no": r["building_no"],
                        "phone": "" if ADDED in r["residual"] else r["phone_flag"],      # nur gelesene Zeichen zählen als Beleg
                        "firm": r["entry_type"] == "firma", "sec": sec, "text": r["text"]})
    return out


def blocks(e: dict) -> list[tuple]:
    s, a, f = key(e["surname"]), key(e["alliance_name"]), key(e["forename"])
    st, no = street_key(e["street"]), key(e["building_no"])
    out = [(1, s, a, f[:1]), (3, s, f)]
    if st and no:
        out += [(4, st[:4], no, f[:2], s[:1]), (2, s, st, no)]
    if a:
        out.append((5, a, f[:2], s[:1]))
    return out


def score(a: dict, b: dict, uniq: bool) -> float:
    if a["firm"] != b["firm"] and (a["forename"] or b["forename"]):
        return 0
    t = 0.0
    if same("surname", a["surname"], b["surname"]):
        t += 3
    elif near("surname", a["surname"], b["surname"]):
        t += 1.5
    else:
        return 0
    f = same("forename", a["forename"], b["forename"])
    if f:
        t += 2
    elif near("forename", a["forename"], b["forename"]):
        t += 1
    else:
        return 0
    x, y = a["alliance_name"], b["alliance_name"]
    ally = bool(x and y)
    if ally:
        if same("alliance_name", x, y):
            t += 3
        elif near("alliance_name", x, y):
            t += 1.5
        else:
            return 0
    elif x or y:
        t -= 1
    occ = bool(a["occupation"] and b["occupation"]) and (same("occupation", a["occupation"], b["occupation"])
                                                         or near("occupation", a["occupation"], b["occupation"]))
    t += 1.5 * occ
    st = bool(a["street"] and b["street"]) and (same("street", a["street"], b["street"]) or near("street", a["street"], b["street"]))
    no = bool(a["building_no"]) and key(a["building_no"]) == key(b["building_no"])
    t += 1.5 * st + (1.5 if st and no else 0)
    if not (st and no or ally and (f or st) or uniq and occ):
        return 0
    return t


def match(args) -> list[tuple[str, str]]:
    """Zuordnung zweier Bände, bestes Paar zuerst, jeder Eintrag höchstens einmal."""
    A, B = args
    ca, cb = (Counter((key(e["surname"]), key(e["forename"])) for e in X) for X in (A, B))
    idx = defaultdict(list)
    for j, e in enumerate(B):
        for k in blocks(e):
            idx[k].append(j)
    pairs = []
    for i, e in enumerate(A):
        u = ca[key(e["surname"]), key(e["forename"])] == 1
        for j in {j for k in blocks(e) if len(idx.get(k, ())) <= 60 for j in idx.get(k, ())}:
            s = score(e, B[j], u and cb[key(B[j]["surname"]), key(B[j]["forename"])] == 1)
            if s:
                pairs.append((-s, abs(i / len(A) - j / len(B)), i, j))
    pairs.sort()
    ua, ub, out = set(), set(), []
    for _, _, i, j in pairs:
        if i not in ua and j not in ub:
            ua.add(i); ub.add(j); out.append((A[i]["id"], B[j]["id"]))
    return out


def words(f: str, v: str) -> list[str]:
    return [street_key(v)] if f == "street" else [key(w) for w in re.split(r"[\s,]+", v) if key(w)]


def dropped(v: str, p: str) -> bool:
    """Fehlen in v nur Buchstaben von p? So verliest sich qwen am häufigsten («Rüfle» für «Rüffle»)."""
    it = iter(key(p))
    return len(key(v)) < len(key(p)) and all(c in it for c in key(v))


freq_names = ("surname", "alliance_name", "forename")


def ortho(w: str) -> str:
    """Schreibweisen, die der Druck selbst wechselt (Klara-/Clara-, Thor/Tor, Zentral-/Central-, y/i, Untere/U.)."""
    w = re.sub(r"^(unt|ob|[uo])(?=[rh])", "", w)
    w = re.sub(r"h(?:an)?dl(?:e?r|u?n?g|g?en)?$", "hdl", w).translate(str.maketrans("éèêëàâôï", "eeeeaaoi")).replace("wäsch", "wasch")
    w = re.sub(r"^fuhrkn", "fahrkn", w)
    return w.replace("th", "t").replace("ck", "k").replace("c", "k").replace("z", "k").replace("y", "i").replace("dt", "t")


def learn(chains: dict[str, list[dict]], entry: dict, freq: dict, per: dict) -> dict[str, dict[str, str]]:
    """Verlesene Wörter in Strasse und Beruf: Bei derselben Person (Strasse: im selben Haus) steht in anderen Bänden ein fast gleiches,
    Wort, das in denselben Bänden mindestens zweimal so häufig ist, und das bei mindestens zwei Personen (LEARN)."""
    @lru_cache(maxsize=None)
    def share(f: str, x: str, y: str) -> float:
        """Anteil von x an x + y in den Bänden, in denen x steht: Eine Schreibweise des Drucks füllt den Band, ein Lesefehler streut."""
        vs = per[f][x]
        return sum(vs.values()) / (sum(vs.values()) + sum(per[f][y][v] for v in vs))

    seen: dict[str, dict] = {"street": defaultdict(set), "occupation": defaultdict(set)}
    self_: dict[str, dict] = {f: defaultdict(set) for f in seen}
    for i, ch in chains.items():
        e = entry[i]
        for f in seen:
            if f == "occupation" and e["sec"] == "berufe":
                continue
            wv = words(f, e[f])
            for n in ch:
                if n["sec"] != e["sec"] or f == "street" and key(n["building_no"]) != key(e["building_no"]):
                    continue
                wn = words(f, n[f])
                if len(wv) != len(wn):
                    continue
                who = (key(e["surname"])[:3], key(e["forename"])[:2])
                for x, y in zip(wv, wn):
                    if x == y:
                        self_[f][x].add(who)
                    elif len(x) > 4 and share(f, x, y) < SHARE and ortho(x) != ortho(y) and (
                            dist(x, y) == 1 or f == "street" and len(x) >= 8 and dist(x, y) == 2 or sorted(x) == sorted(y)) \
                            and not (f == "occupation" and (y.startswith(x) or x.startswith(y) or {x[-3:], y[-3:]} == {"geh", "ges"})):
                        seen[f][x, y].add(who)
    out: dict[str, dict[str, str]] = {f: {} for f in seen}
    # Ein echtes Wort («Nauenstr.» neben «Blauenstr.») steht bei derselben Person meist Jahr für Jahr gleich da
    for f, pairs in seen.items():
        for (x, y), who in sorted(pairs.items(), key=lambda t: (len(t[1]), freq[f][t[0][1]], t[0])):
            if len(who) >= LEARN and len(who) >= STABLE * len(self_[f][x]):
                out[f][x] = y                                  # die am besten belegte Form zuletzt
    return out


def compare(e: dict, ch: list[dict], freq: dict, learned: dict) -> list[dict]:
    """Verdachtsfälle eines Eintrags; ch: derselbe Eintrag in den anderen Bänden und im anderen Verzeichnis desselben Bandes."""
    out = []

    def hit(f, art, stufe, v, p):
        out.append({"feld": f, "art": art, "stufe": stufe, "gelesen": v, "nachbarn": p})

    v0 = e["id"][:4]
    side = {"davor": [n for n in ch if n["id"][:4] < v0], "danach": [n for n in ch if n["id"][:4] > v0],
            "gleich": [n for n in ch if n["id"][:4] == v0]}
    if not e["phone"] and int(v0) >= 1885:
        near_b, near_a = any(n["phone"] for n in side["davor"][-3:]), any(n["phone"] for n in side["danach"][:3])
        home = [n for n in ch if same("street", n["street"], e["street"]) and key(n["building_no"]) == key(e["building_no"])]
        if near_b and near_a:
            next_to = side["davor"][-1]["phone"] or side["danach"][0]["phone"]
            hit("phone", "telefon", "ergänzt" if next_to else "mittel", "", "☎ davor und danach" if next_to else "☎ davor und danach, nicht in den Nachbarbänden")
        elif v0 == LAST and side["davor"] and side["davor"][-1] in home and side["davor"][-1]["phone"] \
                and sum(n in home and bool(n["phone"]) for n in side["davor"][-3:]) >= 2:
            hit("phone", "telefon", "ergänzt", "", "☎ im Band davor und noch einmal davor, gleiche Adresse (letzter Band)")
        elif any(n["phone"] for n in side["gleich"] if n in home):
            hit("phone", "telefon", "mittel", "", "☎ im anderen Verzeichnis")
        elif near_b and any(n["phone"] for n in side["davor"] if n in home):
            hit("phone", "telefon", "mittel", "", "☎ davor, gleiche Adresse")
    for f in ("surname", "alliance_name", "forename", "street", "occupation"):
        v = e[f]
        if not v or f == "occupation" and e["sec"] == "berufe":
            continue
        bad = [(w, learned[f][w]) for w in words(f, v) if w in learned[f]] if f in learned else []
        vals = [n for n in ch if n[f] and not (f == "occupation" and n["sec"] == "berufe")
                and not (f == "street" and key(n["building_no"]) != key(e["building_no"]))]
        own = 1 + sum(same(f, v, n[f]) for n in vals)
        other = [n for n in vals if not same(f, v, n[f]) and near(f, v, n[f])]
        if other:
            p = Counter(n[f] for n in other).most_common(1)[0][0]
            votes = [n for n in other if same(f, p, n[f])]
            both = any(n["id"][:4] <= v0 for n in votes) and any(n["id"][:4] >= v0 for n in votes)
            k = street_key if f == "street" else key
            variant = f in ("street", "occupation") and ortho(k(v)) == ortho(k(p)) or f in ("street", "occupation", "forename") and freq[f][k(v)] >= VARIANT * freq[f][k(p)]
            if f == "street" and street_parts(v)[1] != street_parts(p)[1]:
                variant = False                               # Gasse oder Graben: gleiche Nummer, gleiche Person
            if not variant:
                if own == 1 and len(votes) >= 2 and both:
                    hit(f, "buchstaben", "stark", v, p); continue
                if len(votes) >= 2 * own:
                    hit(f, "mehrheit", "schwach", v, p); continue
                if own == 1 and freq[f][k(v)] <= 3 and freq[f][k(p)] >= 10 * freq[f][k(v)]:
                    hit(f, "selten", "schwach", v, p); continue
                if dropped(v, p) and len(votes) >= own / 4 and (len(votes) > 1 or own == 1) \
                        and freq[f][k(v)] <= (5 if f in freq_names else 1) * freq[f][k(p)]:
                    hit(f, "weggelassen", "schwach", v, p); continue
        if bad:
            hit(f, "wort", "stark", v, "; ".join(f"{x} → {y}" for x, y in bad))
    no = e["building_no"]
    b, a = side["davor"][-1:], side["danach"][:1]
    if no and b and a and key(b[0]["building_no"]) == key(a[0]["building_no"]) != key(no) and b[0]["building_no"] \
            and all(same("street", e["street"], n["street"]) for n in b + a):
        hit("building_no", "nummer", "schwach", no, b[0]["building_no"])
    return out


def run() -> tuple[list[dict], dict[str, int], dict]:
    data = load()
    entry = {e["id"]: e for rows in data.values() for e in rows}
    freq = {f: Counter(key(e[f]) for e in entry.values() if e[f]) for f in ("surname", "alliance_name", "forename")}
    for f in ("street", "occupation"):
        freq[f] = Counter(w for e in entry.values() if f == "street" or e["sec"] != "berufe"
                          for w in {*words(f, e[f]), *([] if f == "street" else [key(e[f])])})
    vols = sorted({v for v, _ in data})
    jobs = [(v, vols[i + d], sec, sec) for i, v in enumerate(vols) for d in range(1, REACH + 1) for sec in ("einwohner", "berufe")
            if i + d < len(vols) and int(vols[i + d]) - int(v) <= MAX_GAP]
    jobs += [(v, v, "einwohner", "berufe") for v in vols]
    nb: dict[str, dict] = defaultdict(dict)                  # Eintrag → Band → Eintrag dort
    cross: dict[str, str] = {}                               # Eintrag → Eintrag im anderen Verzeichnis
    with Pool() as pool:
        for (v, w, s, t), pairs in zip(jobs, pool.imap(match, [(data[v, s], data[w, t]) for v, w, s, t in jobs])):
            for a, b in pairs:
                if v == w:
                    cross[a], cross[b] = b, a
                else:
                    nb[a][w], nb[b][v] = b, a
    chains = {i: chain(i, nb, cross, entry) for i in entry}
    per = {f: defaultdict(Counter) for f in ("street", "occupation")}
    for e in entry.values():
        for f in per:
            if f == "street" or e["sec"] != "berufe":
                for w in set(words(f, e[f])):
                    per[f][w][e["id"][:4]] += 1
    learned = learn(chains, entry, freq, per)
    hits = []
    for i, e in entry.items():
        ch = chains[i]
        before, after = [n for n in ch if n["id"][:4] < i[:4]], [n for n in ch if n["id"][:4] > i[:4]]
        for h in compare(e, ch, freq, learned):
            hits.append({"entry_id": i, "volume": i[:4], "bild": e["page"], **h, "text": e["text"],
                         "text_davor": before[-1]["text"] if before else "", "text_danach": after[0]["text"] if after else ""})
    hits += missing(data, nb, vols)
    return sorted(hits, key=lambda h: (h["entry_id"], h["feld"], h["nachbarn"])), {i: len(c) for i, c in chains.items()}, entry


def tail(e: dict) -> str:
    """Gelesene Zeile ohne Telefonzeichen, Strich und Familiennamen (der steht bei Folgezeilen nicht da)."""
    t = re.sub(r"^[^\wÄÖÜäöü]+", "", e["text"])
    return key(re.sub(r"^" + re.escape(e["surname"]) + r"\b", "", t))[:60]


def missing(data: dict, nb: dict, vols: list[str]) -> list[dict]:
    """Einträge, die im Band davor und danach an derselben Adresse stehen, im Band selbst aber nicht (Zeile beim Lesen ausgelassen)."""
    out = []
    for b, v, a in zip(vols, vols[1:], vols[2:]):
        if int(a) - int(b) > MAX_GAP:
            continue
        for sec in ("einwohner", "berufe"):
            nxt = {e["id"]: e for e in data[a, sec]}
            here = defaultdict(list)
            order = {e["id"]: i for i, e in enumerate(data[v, sec])}
            for e in data[v, sec]:
                if e["street"] and e["building_no"]:
                    here[street_key(e["street"]), key(e["building_no"])].append(e)
            at, jump = "", 0                                     # zuletzt im Band gefundener Nachbar der Liste: dort müsste er stehen
            for e in data[b, sec]:
                if v in nb[e["id"]]:
                    x = nb[e["id"]][v]
                    far = at and abs(order[x] - order[at]) > 400     # Treffer in den Nachträgen oder einer anderen Rubrik
                    jump = jump + 1 if far else 0
                    if not far or jump > 3:
                        at, jump = x, 0
                    continue
                n = nxt.get(nb[e["id"]].get(a, ""))
                if not n or v in nb[n["id"]] or not at or not e["building_no"] or key(e["building_no"]) != key(n["building_no"]) \
                        or not same("street", e["street"], n["street"]):
                    continue
                twin = [x for x in here[street_key(e["street"]), key(e["building_no"])] if not ({b, a} & set(nb[x["id"]]))
                        and same("forename", x["forename"], e["forename"]) and key(x["alliance_name"]) == key(e["alliance_name"])
                        and (x["forename"] or x["alliance_name"]) and not near("surname", x["surname"], e["surname"])]
                if len(twin) == 1:
                    x = twin[0]
                    out.append({"entry_id": x["id"], "volume": v, "bild": x["page"], "feld": "surname", "art": "familienname", "stufe": "mittel",
                                "gelesen": x["surname"], "nachbarn": e["surname"], "text": x["text"],
                                "text_davor": e["text"], "text_danach": n["text"]})
                    continue
                i = order[at]
                if any(near("surname", x["surname"], e["surname"]) and same("forename", x["forename"], e["forename"])
                       for x in here[street_key(e["street"]), key(e["building_no"])]) or any(SequenceMatcher(None, tail(x), tail(e)).ratio() > 0.75 for x in data[v, sec][max(0, i - 10):i + 25]):
                    continue                                     # Zeile ist da, nur in andere Felder zerlegt oder stärker verlesen
                out.append({"entry_id": at, "volume": v, "bild": at.split("-")[2].lstrip("0"), "feld": "eintrag", "art": "fehlt", "stufe": "mittel",
                            "gelesen": "", "nachbarn": f"{e['id']} {n['id']}", "text": "(nach diesem Eintrag)",
                            "text_davor": e["text"], "text_danach": n["text"]})
    heap = Counter(h["entry_id"] for h in out if h["art"] == "fehlt")
    for h in out:
        if h["art"] == "fehlt":
            h["stufe"] = "stark" if heap[h["entry_id"]] >= 10 else "mittel" if heap[h["entry_id"]] >= 5 else "schwach"
    return out


def chain(i: str, nb: dict, cross: dict, entry: dict) -> list[dict]:
    """Dieselbe Person in den anderen Bänden (je Seite höchstens CHAIN, von Band zu Band), nach Jahr, dazu das andere Verzeichnis."""
    out = []
    for step in (-1, 1):
        x, n = i, 0
        while n < CHAIN:
            nxt = [w for w in nb[x] if (w > x[:4]) == (step > 0)] if x in nb else []
            if not nxt:
                break
            x = nb[x][min(nxt) if step > 0 else max(nxt)]
            out.append(entry[x]); n += 1
    if i in cross:
        out.append(entry[cross[i]])
    return sorted(out, key=lambda e: e["id"])


def measure(hits: list[dict], links: dict[str, int]) -> None:
    """Gegen die am Seitenbild beurteilten Stichproben: Wie viele bekannte Fehler findet die Prüfung, wie viele Treffer sind falsch?"""
    by = defaultdict(list)
    for h in hits:
        if h["art"] != "fehlt":
            by[h["entry_id"]].append(h)
    with (REVIEW / "antiqua.csv").open(encoding="utf-8") as fh:
        rows = {r["entry_id"]: r for r in csv.DictReader(fh) if r["voll_korrekt"] in ("ja", "nein")}
    for kind in ("ja", "Lesung", "Telefon", "Feld"):
        sel = [r for r in rows.values() if (r["voll_korrekt"] if kind == "ja" else r["fehler"].split(";")[0]) == kind]
        cmpb = [r for r in sel if links.get(r["entry_id"], 0) >= 2]
        print(f"{'voll korrekt' if kind == 'ja' else kind:13} {len(sel):4} beurteilt, {len(cmpb):4} mit mindestens zwei Nachbarn, verdächtig "
              f"stark {sum(any(h['stufe'] == 'stark' for h in by[r['entry_id']]) for r in sel)}, "
              f"nur mittel oder schwach {sum(bool(by[r['entry_id']]) and all(h['stufe'] != 'stark' for h in by[r['entry_id']]) for r in sel)}")
        if VERBOSE and kind != "Telefon":
            for r in sel:
                for h in by[r["entry_id"]]:
                    print("   !", r["entry_id"], h["feld"], h["stufe"], h["art"], h["gelesen"], "|", h["nachbarn"], "|", r["bemerkung"][:60])
                if kind == "Lesung" and not by[r["entry_id"]]:
                    print("   –", r["entry_id"], links.get(r["entry_id"], 0), r["bemerkung"][:110])


VERBOSE = "-v" in sys.argv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mass", action="store_true")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    hits, links, entry = run()
    n, linked = Counter(i[:4] for i in entry), Counter(i[:4] for i in entry if links[i] >= 2)
    cols = ["entry_id", "volume", "bild", "feld", "art", "stufe", "gelesen", "nachbarn", "text", "text_davor", "text_danach"]
    with (REVIEW / "jahresvergleich.csv.gz").open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as gz, \
            io.TextIOWrapper(gz, encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(hits)
    with PHONES.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["entry_id", "text"])
        w.writerows([h["entry_id"], h["text"]] for h in hits if h["stufe"] == "ergänzt")
    with (REVIEW / "jahresvergleich_baende.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        kinds = list(dict.fromkeys((h["art"], h["stufe"]) for h in sorted(hits, key=lambda h: (("ergänzt", "stark", "mittel", "schwach").index(h["stufe"]), h["art"]))))
        w.writerow(["volume", "einträge", "vergleichbar", "verdächtig_stark", *(f"{f}_{k}" for f, k in kinds)])
        c = Counter((h["volume"], h["art"], h["stufe"]) for h in hits)
        st = Counter(i[:4] for i in {h["entry_id"] for h in hits if h["stufe"] == "stark" and h["art"] != "fehlt"})
        for v in sorted(n):
            w.writerow([v, n[v], linked[v], st[v], *(c[v, f, k] for f, k in kinds)])
    print(f"{len(entry)} Einträge, {sum(linked.values())} mit mindestens zwei Nachbarn, {len(hits)} Verdachtsfälle",
          dict(Counter((h["art"], h["stufe"]) for h in hits)))
    if a.mass:
        measure(hits, links)


if __name__ == "__main__":
    sys.exit(main())
