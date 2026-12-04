"""Antiqua-Bände ab 1877 (scripts/04_antiqua.py): Fälle aus der Durchsicht am Seitenbild, Dezember 2026.

    python3 -m unittest discover -s tests
"""
import csv
import gzip
import importlib.util
import re
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("antiqua", ROOT / "scripts" / "04_antiqua.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
BASE = dict.fromkeys(("surname", "alliance_name", "forename", "title", "civil_status", "occupation", "origin", "street",
                      "building_no", "district", "phone", "heading", "qa_flags"), "")


def row(text, page=20, seq=1, dash="0", **kw):
    return {**BASE, "page": str(page), "seq": str(seq), "text": text, "dash_prefix": dash, **kw}


def filler():
    """Wortschatz: häufige Strassen, Vornamen, Familiennamen."""
    out = []
    for st, n in (("Allschwylerstr.", 320), ("Leonhardsstr.", 320), ("Albanvorst.", 320), ("Gerberg.", 30), ("Riehenthorstr.", 40)):
        out += [row(f"Huber Jacob, Schreinerges., 5 {st}", page=12, surname="Huber", forename="Jacob", occupation="Schreinerges.",
                    street=st, building_no="5") for _ in range(n)]
    out += [row("Gürtler Emil, Commis, 5 Gerberg.", page=12, surname="Gürtler", forename="Emil", occupation="Commis",
                street="Gerberg.", building_no="5") for _ in range(30)]
    return out


class Antiqua(unittest.TestCase):
    def conv(self, *rows, vol="1896"):
        rows = list(rows)
        lex = A.Lexicon({vol: filler() + rows})
        chain = {"alle": defaultdict(set)}
        return [x for r in rows for x in A.convert(vol, r, lex, chain)]

    def test_telefonzeichen(self):
        r = dict(surname="Suter", forename="Emil", street="Gerberg.", building_no="3")
        for mark, want in (("☎", "1"), ("‡", "1"), ("†", "1"), ("§ ", "1"), ("*", ""), ("", "")):
            self.assertEqual(self.conv(row(f"{mark}Suter Emil, 3 Gerberg.", **r))[0]["phone_flag"], want, mark)
        self.assertEqual(self.conv(row("‡Suter Emil, 3 Gerberg.", **r), vol="1883")[0]["phone_flag"], "")

    def test_zerrissene_woerter(self):
        x = self.conv(row("Suter Emil, Schreiner ges., 3 Alban vorst.", surname="Suter", forename="Emil",
                          occupation="Schreiner ges.", street="Alban vorst.", building_no="3"))[0]
        self.assertEqual((x["occupation_raw"], x["street_raw"]), ("Schreinerges.", "Albanvorst."))
        self.assertIn("Schreiner ges.", x["text"])     # die gelesene Zeile bleibt

    def test_verlesene_strasse(self):
        x = self.conv(row("Suter Emil, 3 Allschwylestr.", surname="Suter", forename="Emil", street="Allschwylestr.", building_no="3"))[0]
        self.assertEqual(x["street_raw"], "Allschwylerstr.")
        self.assertIn("Allschwylestr.", x["residual"])

    def test_feld_gegen_die_zeile(self):
        x = self.conv(row("Suter Emil, 3 Leonhardsstr.", surname="Suter", forename="Emil", street="Leonehardsstr.", building_no="3"))[0]
        self.assertEqual(x["street_raw"], "Leonhardsstr.")

    def test_gerbergasse_behaelt_den_punkt(self):
        st = [self.conv(row(f"Suter Emil, 3 {s}", surname="Suter", forename="Emil", street=s, building_no="3"))[0]["street_raw"]
              for s in ("Gerberg.", "Spalenberg.")]
        self.assertEqual(st, ["Gerberg.", "Spalenberg"])

    def test_allianzname_ohne_bindestrich(self):
        x = self.conv(row("Herr Jacob, 3 Gerberg.", surname="Herr", forename="Jacob", street="Gerberg.", building_no="3"),
                      row("— Gürtler Jacob, Commis, 5 Gerberg.", seq=2, dash="1", surname="Herr", forename="Gürtler Jacob",
                          occupation="Commis", street="Gerberg.", building_no="5"))[1]
        self.assertEqual((x["surname"], x["alliance_name"], x["forename"]), ("Herr", "Gürtler", "Jacob"))

    def test_verlorener_gedankenstrich(self):
        x = self.conv(row("Herr Emil, 3 Gerberg.", surname="Herr", forename="Emil", street="Gerberg.", building_no="3"),
                      row("-Jacob, Commis, 5 Gerberg.", seq=2, dash="1", surname="Herr", alliance_name="Jacob",
                          occupation="Commis", street="Gerberg.", building_no="5"))[1]
        self.assertEqual((x["alliance_name"], x["forename"]), ("", "Jacob"))

    def test_vererbter_name_nicht_von_der_firma(self):
        person = row("Wicky Emil, 3 Gerberg.", surname="Wicky", forename="Emil", street="Gerberg.", building_no="3")
        firm = row("Wicky & Cie., Gerberg. 4, Bank. E. Emil Wicky.", seq=2, surname="Wicky", forename="& Cie.", occupation="Bank",
                   street="Gerberg.", building_no="4")
        dash = row("— -Huber Jacob, 5 Gerberg.", seq=3, dash="1", surname="Wicky & Cie.", alliance_name="Huber", forename="Jacob",
                   street="Gerberg.", building_no="5")
        x = self.conv(person, firm, dash)
        self.assertEqual((x[1]["surname"], x[1]["entry_type"]), ("Wicky & Cie.", "firma"))
        self.assertEqual((x[2]["surname"], x[2]["alliance_name"]), ("Wicky", "Huber"))

    def test_firma_mit_vornamen(self):
        x = self.conv(row("Aug. Engisch & Cie., Gerberg. 1, Seide.", surname="Engisch", forename="Aug.", occupation="Seide",
                          street="Gerberg.", building_no="1"))[0]
        self.assertEqual((x["surname"], x["forename"], x["entry_type"]), ("Engisch & Cie.", "Aug.", "firma"))

    def test_eigenthuemer_oder_initiale(self):
        w = self.conv(row("Suter Wwe. E. Karol., Part., 3 Gerberg.", surname="Suter", forename="E. Karol.", civil_status="Wwe.",
                          street="Gerberg.", building_no="3"))[0]
        f = self.conv(row("Adolf Abt, Gerberg. 11, Eisenhandlg. E. Adolf Abt.", surname="Abt", forename="Adolf",
                          occupation="Eisenhandlg.", street="Gerberg.", building_no="11"))[0]
        self.assertEqual((w["entry_type"], f["entry_type"]), ("person", "firma"))

    def test_allianzname_nicht_von_der_zeile_darueber(self):
        x = self.conv(row("Stofer-Gürtler Emil, 3 Gerberg.", surname="Stofer", alliance_name="Gürtler", forename="Emil",
                          street="Gerberg.", building_no="3"),
                      row("— Jacob, Commis, 5 Gerberg.", seq=2, dash="1", surname="Stofer", alliance_name="Gürtler",
                          forename="Jacob", occupation="Commis", street="Gerberg.", building_no="5"))[1]
        self.assertEqual((x["surname"], x["alliance_name"], x["forename"]), ("Stofer", "", "Jacob"))

    def test_allianzname_mit_partikel_oder_wie_ein_vorname(self):
        first = row("Herr Emil, 3 Gerberg.", surname="Herr", forename="Emil", street="Gerberg.", building_no="3")
        for t, al, fo in (("— -von Arx Jacob, Commis, 5 Gerberg.", "von Arx", "Jacob"), ("— -Emil Jacob, Commis, 5 Gerberg.", "Emil", "Jacob")):
            x = self.conv(first, row(t, seq=2, dash="1", surname="Herr", alliance_name=al, forename=fo, occupation="Commis",
                                     street="Gerberg.", building_no="5"))[1]
            self.assertEqual((x["alliance_name"], x["forename"]), (al, fo))

    def test_wortschatz_zeile_und_endung(self):
        st = lambda field, line: self.conv(row(f"Suter Emil, 3 {line}", surname="Suter", forename="Emil", street=field,  # noqa: E731
                                               building_no="3"))[0]["street_raw"]
        self.assertEqual(st("Albanvorsl.", "Albanvorsl."), "Albanvorst.")        # selten neben häufig
        self.assertEqual(st("Riehenthorstr.", "Albanvorst."), "Albanvorst.")     # Feld steht nicht in der Zeile
        x = self.conv(row("Suter Emil, Zinkograph geh., 3 Gerberg.", surname="Suter", forename="Emil",
                          occupation="Zinkograph geh.", street="Gerberg.", building_no="3"))[0]
        self.assertEqual(x["occupation_raw"], "Zinkographgeh.")                  # Endung, auch wenn das Wort sonst fehlt

    def test_zweiter_vorname_stand_im_zivilstand(self):
        x = self.conv(row("Suter Emil Jacob, Part., 3 Gerberg.", surname="Suter", forename="Emil", civil_status="Jacob",
                          occupation="Part.", street="Gerberg.", building_no="3"))[0]
        self.assertEqual((x["forename"], x["civil_status"], x["occupation_raw"]), ("Emil Jacob", "", "Part."))

    def test_systematische_verlesung(self):
        for bad, good in (("Mittlereistr.", "Mittlerestr."), ("Grenzachstr.", "Grenzacherstr."), ("Ochseug.", "Ochseng."),
                          ("Hardtstr.", "Hardtstr."), ("Freiestr.", "Freiestr."), ("Allschwylerstr.", "Allschwylerstr."),
                          ("Claramattweg.", "Claramattweg"), ("Sperrstr.", "Sperrstr.")):
            x = self.conv(row(f"Suter Emil, 3 {bad}", surname="Suter", forename="Emil", street=bad, building_no="3"))[0]
            self.assertEqual(x["street_raw"], good)

    def test_zusatz_vor_der_strasse(self):
        x = self.conv(row("Suter Emil, 8 unt. Rheing.", surname="Suter", forename="Emil", street="Rheing.", building_no="8"))[0]
        self.assertEqual((x["street_raw"], x["building_no"]), ("unt. Rheing.", "8"))

    def test_meister(self):
        x = self.conv(row("Suter Emil, Schuhmacherstr., 3 Gerberg.", surname="Suter", forename="Emil", occupation="Schuhmacherstr.",
                          street="Gerberg.", building_no="3"))[0]
        self.assertEqual(x["occupation_raw"], "Schuhmachermstr.")

    def test_mehrere_adressen(self):
        x = self.conv(row("Riggenbach Emil, 5 Gerberg., 30 Albanvorst.", surname="Riggenbach", forename="Emil",
                          street="Gerberg., 30 Albanvorst.", building_no="5"))
        self.assertEqual([(y["address_seq"], y["street_raw"], y["building_no"]) for y in x],
                         [("1", "Gerberg.", "5"), ("2", "Albanvorst.", "30")])

    def test_rubrik_ist_kein_beruf(self):
        x = self.conv(row("Suter Emil, 3 Gerberg.", page=450, surname="Suter", forename="Emil", occupation="Metzger",
                          street="Gerberg.", building_no="3", heading="Metzger."))[0]
        self.assertEqual((x["occupation_raw"], x["heading"], x["section"]), ("", "Metzger", "berufe"))


class Bereiche(unittest.TestCase):
    """Das Berufsregister beginnt mit «Advokaten und Notare», ab 1901 mit «Acetylengas-Apparate» (Titelseite, am Bild geprüft
    03.12.2026); state.json setzte die Grenze in 16 von 30 Bänden 1–8 Bilder zu spät."""

    def test_berufe_beginnen_auf_der_titelseite(self):
        for vol, secs in A.SECTIONS.items():
            with self.subTest(vol):
                first = {s: a for s, a, _ in secs}["berufe"]
                last = {s: b for s, _, b in secs}["einwohner"]
                heads = defaultdict(list)
                with gzip.open(A.SRC / vol / "entries.csv.gz", "rt", encoding="utf-8") as fh:
                    for r in csv.DictReader(fh):
                        heads[int(r["page"])].append(r["heading"])
                start = re.compile(r"Ad[vw]o[ck]at|cet[yi]len|Adressbureaux")
                self.assertTrue(any(start.search(h) for h in heads[first]), heads[first][:3])
                self.assertFalse([p for p in range(last - 12, last + 1) if any(start.search(h) for h in heads[p])])


class Nachtraege(unittest.TestCase):
    """Nachträge 1910 (Bild 22/23), am Seitenbild geprüft: nachtrag.csv ersetzt die Lesung dieser Seiten."""

    def test_nachtrag_ersetzt_die_lesung(self):
        rows = [r for r in A.read("1910") if r["page"] in ("22", "23")]
        self.assertEqual(len(rows), 103)
        self.assertTrue(all("nachtrag" in r["qa_flags"] for r in rows))
        texts = " ".join(r["text"] for r in rows)
        self.assertIn("Fleig-Läufer Alb.", texts)
        self.assertNotIn("erloschen", texts)
        self.assertNotIn("Bolliger", texts)                      # Bankrat der Kantonalbank, gleiche Seite
        self.assertEqual({A.section_of("1910", p) for p in (22, 23, 26)}, {"einwohner"})
        self.assertEqual({A.section_of("1910", p) for p in (24, 25)}, {""})


class Nachlese(unittest.TestCase):
    """Nachgelesene Seiten und Allianznamen vom 04.12.2026."""

    def test_meldung_ohne_adresse_ist_kein_eintrag(self):
        conv = lambda t, **kw: A.convert("1907", row(t, page=743, surname="Hug", **kw), A.Lexicon({}), {"alle": defaultdict(set)})
        for t in ("Alb. Hug & Cie. ist erloschen.", "Gebr. Hug erteilt P. an Rud. Gemuseus.", "Hug & Co. tritt in Liquidation.",
                  "C. Hug erteilt KP. an Albert Fehr und Jos. Baumgartner.", "Louis Hug erteilt Prokura an Frau Jeanne Hug-Lambert."):
            self.assertEqual(conv(t), [], t)
        self.assertFalse(A.NOTICE.search("Hug Karl, Naturarzt, Bahnhof."))
        self.assertFalse(A.NOTICE.search("A. Hug jetzt Haltingerstr. 64."))

    def test_nachtraege_zaehlen_zu_den_einwohnern(self):
        self.assertEqual({A.section_of("1907", p) for p in (741, 745)} | {A.section_of("1909", p) for p in (702, 703)}, {"einwohner"})
        self.assertEqual({A.section_of("1907", 746), A.section_of("1909", 701), A.section_of("1909", 704)}, {""})

    def test_linke_spalte_1901(self):
        """Bild 531: qwen las nur die rechte Spalte; die linke ist vom Bild abgeschrieben."""
        rows = [r for r in A.read("1901") if r["page"] == "531"]
        self.assertEqual((len(rows), rows[0]["surname"], rows[37]["alliance_name"], rows[38]["alliance_name"]), (75, "Wydler", "Diringer", "Eggenschwiler"))

    def test_kopfname_ohne_wortabstand(self):
        """1907 Bild 268: «Clemens» ist mit den Bänden ab 1911 öfter auch Familienname und muss trotzdem Vorname bleiben."""
        with (A.CSV_DIR / "04_entries_1907.csv").open(encoding="utf-8") as fh:
            self.assertEqual([(r["surname"], r["forename"]) for r in csv.DictReader(fh) if r["entry_id"] in ("1907-einwohner-268-E005", "1907-einwohner-268-E006")],
                             [("Jeck", "Clemens"), ("Jeck", "Karl")])

    def test_einzelner_name_vor_dem_beruf(self):
        """«-Leopold, Kaufm.» (1914 Bild 305): Vorname mit verlorenem Gedankenstrich."""
        with (A.CSV_DIR / "04_entries_1914.csv").open(encoding="utf-8") as fh:
            r = next(x for x in csv.DictReader(fh) if x["text"].startswith("-Leopold, Kaufm., 62 Leimenstr"))
        self.assertEqual((r["surname"], r["alliance_name"], r["forename"]), ("Marx", "", "Leopold"))

    def test_allianzname_in_klammern(self):
        with (A.CSV_DIR / "04_entries_1910.csv").open(encoding="utf-8") as fh:
            r = next(x for x in csv.DictReader(fh) if x["text"].startswith("— (Kohler) Adr."))
        self.assertEqual((r["surname"], r["alliance_name"], r["forename"]), ("Meury", "Kohler", "Adr."))


class Namensreste(unittest.TestCase):
    """Reste der Lesung in den Namensfeldern, gefunden mit scripts/70_jahresvergleich.py."""

    def names(self, r):
        lex = A.Lexicon({"1900": filler() + [r]})
        lex.first.update({"Clemens": 50, "Karl": 900})
        lex.last.update({"Jeck": 20, "Hug": 500, "Furrer": 90})
        x = A.convert("1900", r, lex, {"alle": defaultdict(set)})[0]
        return x["surname"], x["alliance_name"], x["forename"]

    def test_allianzname_im_vornamen(self):
        kw = dict(street="Austr.", building_no="2", surname="Furrer", alliance_name="Hug", dash="1")
        self.assertEqual(self.names(row("— -Hug Karl, Postkommis, 2 Austr.", forename="-Hug Karl", **kw))[1:], ("Hug", "Karl"))
        self.assertEqual(self.names(row("— -Hug Wwe. Karl, 2 Austr.", forename="-Hug", **kw))[1:], ("Hug", "Karl"))

    def test_klammer_im_familiennamen(self):
        r = row("Furrer(-Hug) Karl, 2 Austr.", surname="Furrer(-Hug)", forename="Karl", street="Austr.", building_no="2")
        self.assertEqual(self.names(r), ("Furrer", "Hug", "Karl"))

    def test_zusammengeklebt(self):
        r = row("JeckClemens, Kommis, 2 Austr.", surname="JeckClemens", street="Austr.", building_no="2")
        self.assertEqual(self.names(r), ("Jeck", "", "Clemens"))
        r = row("VonArx Karl, 2 Austr.", surname="VonArx", forename="Karl", street="Austr.", building_no="2")
        self.assertEqual(self.names(r)[0], "VonArx")


class VerleseneStrassen(unittest.TestCase):
    """Gefunden im Jahresvergleich, am Seitenbild belegt (03.12.2026)."""

    def test_strassen(self):
        lex = A.Lexicon({})
        for read, printed in (("Steinvorstr.", "Steinenvorst."), ("Albanvorstr.", "Albanvorst."), ("Ochseg.", "Ochseng."), ("Johanningweg", "Johannringweg"),
                              ("Birmanng.", "Birmannsg."), ("Grelingerstr.", "Grellingerstr."), ("Müllhauserstr.", "Mülhauserstr."),
                              ("Herreng Grabenweg", "Herrengrabenweg"), ("Halingenstr.", "Haltingerstr."), ("Birmanngsg.", "Birmannsg."), ("Alban-vorstr.", "Albanvorst."),
                              ("Schaurenburgerstr.", "Schauenburgerstr."), ("Thierwilerstr.", "Therwilerstr."),
                              ("Metzgerstr.", "Metzerstr."), ("Schlettsstadterstr.", "Schlettstadterstr."), ("Schletstaderstr.", "Schlettstadterstr."),
                              ("Kemptserweg", "Kembserweg"), ("Kemberw.", "Kembserw."), ("Hünigerstr.", "Hüningerstr."), ("Rüttimeyerpl.", "Rütimeyerpl."),
                              ("Rütineyerstr.", "Rütimeyerstr."), ("Ertenstr.", "Erlenstr."), ("Bärswilerstr.", "Bärschwilerstr."), ("Mülheimerstr.", "Müllheimerstr.")):
            self.assertEqual(lex.street_of(read)[0], printed)
        for ok in ("Hüningerstr.", "Kleinhüningerstr.", "Kembserweg", "Schlettstadterstr.", "Rütimeyerstr.", "Erlenstr.", "Mülhauserstr.", "Metzerstr.", "Steinenvorst.", "Vorstadtgasse", "Müllheimerstr.", "Johannsring", "Birmannsg.", "Ochseng."):
            self.assertEqual(lex.street_of(ok), (ok, ""))


class Johanns(unittest.TestCase):
    """Gedruckt bis 1898 «Johannvorst.», danach «Johannsvorst.» (16 Fälle am Bild, 04.12.2026)."""

    def test_strasse_beruf_und_kopfname(self):
        conv = lambda vol, st, **kw: A.convert(vol, row(f"{kw.get('surname', 'Hug')} Karl, {kw.get('occupation', 'Kommis')}, 7 {st}", page=30, forename="Karl", street=st,
                                                         building_no="7", **{"surname": "Hug", "more": [], **kw}), A.Lexicon({}), {"alle": defaultdict(set)})[0]
        self.assertEqual(conv("1890", "Johannisplatz")["street_raw"], "Johannplatz")
        self.assertEqual(conv("1912", "Johannisvorst.")["street_raw"], "Johannsvorst.")
        self.assertEqual(conv("1912", "Johanniterstr.")["street_raw"], "Johanniterstr.")
        self.assertIn("Johannisvorst.", conv("1912", "Johannisvorst.")["residual"])
        self.assertEqual(conv("1913", "Brantg.", occupation="Feger")["occupation_raw"], "Ferger")
        self.assertEqual(conv("1913", "Brantg.", occupation="Kaminfeger")["occupation_raw"], "Kaminfeger")
        self.assertEqual(conv("1912", "Inselstr.", surname="Bürin")["surname"], "Bürgin")


class VornameOderAllianz(unittest.TestCase):
    """«— Walter Emil» ist ein Vorname, obwohl Walter fünfmal häufiger Familienname ist (230 zu 1156 in den Bänden bis 1910)."""

    def test_grenze(self):
        lex = A.Lexicon({})
        lex.first.update({"Walter": 230, "Emil": 900, "Jacob": 900, "Gürtler": 3})
        lex.last.update({"Walter": 1156, "Gürtler": 943})
        self.assertFalse(lex.is_alliance("Walter", "Emil"))
        self.assertTrue(lex.is_alliance("Gürtler", "Jacob"))

if __name__ == "__main__":
    unittest.main()
