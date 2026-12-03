"""Prüfung auf Lesefehler über die Jahrgänge (scripts/70_jahresvergleich.py).

    python3 -m unittest discover -s tests
"""
import csv
import importlib.util
import random
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("jahresvergleich", ROOT / "scripts" / "70_jahresvergleich.py")
J = importlib.util.module_from_spec(spec)
sys.modules["jahresvergleich"] = J
spec.loader.exec_module(J)
NONE = {"street": {}, "occupation": {}}


def e(year, surname="Schwegler", alliance="Spinnler", forename="David", occupation="Posam.", street="Rebg.", no="12", phone="", sec="einwohner", n=1):
    return {"id": f"{year}-{sec}-020-E{n:03d}", "page": "20", "surname": surname, "alliance_name": alliance, "forename": forename,
            "occupation": occupation, "street": street, "building_no": no, "phone": phone, "firm": False, "sec": sec,
            "text": f"{surname}-{alliance} {forename}, {occupation}, {no} {street}"}


def freq(*rows):
    out = {f: Counter(J.key(r[f]) for r in rows) for f in ("surname", "alliance_name", "forename")}
    for f in ("street", "occupation"):
        out[f] = Counter(w for r in rows for w in J.words(f, r[f]))
    return out


def arts(x, *chain, learned=NONE, fr=None):
    return {(h["feld"], h["art"], h["stufe"]) for h in J.compare(x, list(chain), fr or freq(x, *chain), learned)}


class Vergleich(unittest.TestCase):
    def test_einzelne_form_zwischen_gleichen_nachbarn(self):
        x = e(1895, alliance="Spinler")
        self.assertEqual(arts(x, e(1894), e(1896)), {("alliance_name", "buchstaben", "stark")})

    def test_echte_aenderung_bleibt_unverdaechtig(self):
        """Umzug, neuer Beruf, Abkürzung: kein Lesefehler."""
        x = e(1895, street="Austr.", no="4", occupation="Kfm.")
        self.assertEqual(arts(x, e(1894), e(1896, street="Austr.", no="4", occupation="Kaufmann")), set())
        self.assertEqual(arts(e(1895, street="Rebgasse"), e(1894), e(1896)), set())

    def test_gasse_ist_nicht_graben(self):
        self.assertFalse(J.same("street", "Leonhardsg.", "Leonhardsgr."))
        self.assertTrue(J.same("street", "Leonhardsgraben", "Leonhardsgr."))
        self.assertTrue(J.same("street", "Spalenb.", "Spalenberg"))

    def test_weggelassene_buchstaben_auch_gegen_die_mehrheit(self):
        """qwen las «Rüfle» in drei Bänden, «Rüffle» in zweien."""
        x = e(1885, alliance="Rüfle")
        ch = [e(1883, alliance="Rüffle"), e(1884, alliance="Rüfle"), e(1886, alliance="Rüfle"), e(1887, alliance="Rüffle")]
        self.assertEqual(arts(x, *ch), {("alliance_name", "weggelassen", "schwach")})
        self.assertEqual(arts(ch[0], x, *ch[1:]), set())

    def test_telefon(self):
        self.assertEqual(arts(e(1900), e(1899, phone="1"), e(1901, phone="1")), {("phone", "telefon", "ergänzt")})
        far = [e(1897, phone="1"), e(1899), e(1901), e(1903, phone="1")]             # beide Nachbarbände ohne Zeichen: nicht ergänzen
        self.assertEqual(arts(e(1900), *far), {("phone", "telefon", "mittel")})
        self.assertEqual(arts(e(1900), e(1900, phone="1", sec="berufe")), {("phone", "telefon", "mittel")})
        self.assertEqual(arts(e(1900), e(1899), e(1901, phone="1")), set())          # neu angeschlossen

    def test_nummer(self):
        self.assertEqual(arts(e(1900, no="72"), e(1899), e(1901)), {("building_no", "nummer", "schwach")})
        self.assertEqual(arts(e(1900, no="72"), e(1899), e(1901, no="72")), set())


class Telefonzeichen(unittest.TestCase):
    """04_antiqua.py übernimmt data/qwen/telefon_ergaenzt.csv; ergänzte Zeichen sind gekennzeichnet und kein Beleg für weitere."""

    def test_ergaenzt_und_gekennzeichnet(self):
        with J.PHONES.open(encoding="utf-8") as fh:
            want = {r["entry_id"] for r in csv.DictReader(fh)}
        self.assertGreater(len(want), 10000)
        got, read = set(), set()
        for f in J.CSV_DIR.glob("04_*_1[89][0-9][0-9].csv"):
            with f.open(encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if J.ADDED in r["residual"]:
                        got.add(r["entry_id"])
                        self.assertEqual(r["phone_flag"], "1")
        self.assertEqual(got, want)
        data = J.load()
        self.assertFalse([x["id"] for rows in data.values() for x in rows if x["id"] in want and x["phone"]])


class Lernen(unittest.TestCase):
    def learn(self, rows):
        entry = {r["id"]: r for r in rows}
        chains = {r["id"]: [x for x in rows if x is not r and x["surname"] == r["surname"]] for r in rows}
        per = {f: defaultdict(Counter) for f in ("street", "occupation")}
        for r in rows:
            for f in per:
                for w in J.words(f, r[f]):
                    per[f][w][r["id"][:4]] += 1
        return J.learn(chains, entry, freq(*rows), per)["street"]

    def test_verlesenes_wort(self):
        """«Ochseg.» steht bei zwei Personen im selben Haus, in dem sonst «Ochseng.» steht: gilt überall als verlesen."""
        rows = [e(y, surname=s, street="Ochseg." if (s, y) in (("Wüst", 1888), ("Kern", 1889)) else "Ochseng.", n=i)
                for i, s in enumerate(("Wüst", "Kern", "Abt", "Beck")) for y in (1887, 1888, 1889)]
        self.assertEqual(self.learn(rows), {"ochseg": "ochseng"})

    def test_zwei_echte_strassen(self):
        """«Nauenstr.» und «Blauenstr.»: bei den meisten Personen steht das Wort Jahr für Jahr gleich da."""
        rows = [e(y, surname=f"{c}uber", street="Blauenstr." if c in "AB" and y == 1888 or c in "MNOPQRSTUVWXYZ" else "Nauenstr.", n=ord(c))
                for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for y in (1887, 1888, 1889)]
        self.assertEqual(self.learn(rows), {})


class Fehlt(unittest.TestCase):
    def test_ausgefallene_seite(self):
        """Zwölf Einträge stehen davor und danach am selben Ort, im Band dazwischen nicht: eine Seite fehlt."""
        vols, rnd = {}, random.Random(1)
        names = ["".join(rnd.choices("abcdefghiklmnoprstuwz", k=24)) for _ in range(20)]
        for y in (1899, 1900, 1901):
            vols[str(y), "einwohner"] = [e(y, surname=w[:6], alliance="", forename=w[6:12], occupation=w[12:18],
                                           street=w[18:] + "str.", no=str(i + 1), n=i)
                                         for i, w in enumerate(names) if y != 1900 or not 5 <= i < 17]
            vols[str(y), "berufe"] = []
        nb = defaultdict(dict)
        for a, b in ((1899, 1900), (1900, 1901), (1899, 1901)):
            for x in vols[str(a), "einwohner"]:
                for z in vols[str(b), "einwohner"]:
                    if x["surname"] == z["surname"]:
                        nb[x["id"]][str(b)], nb[z["id"]][str(a)] = z["id"], x["id"]
        out = J.missing(vols, nb, ["1899", "1900", "1901"])
        self.assertEqual((len(out), {h["stufe"] for h in out}, {h["entry_id"] for h in out}), (12, {"stark"}, {"1900-einwohner-020-E004"}))


if __name__ == "__main__":
    unittest.main()
