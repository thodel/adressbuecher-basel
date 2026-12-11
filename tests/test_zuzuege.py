"""Zuzüge 1841 → 1850 → 1862 (scripts/60_zuzuege.py).

    .venv/bin/python -m unittest discover -s tests -v
"""
import sys
import unittest
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
z = import_module("60_zuzuege")


def entry(vol, surname, forename, occ="", street="", no="", alliance="", text="", part=""):
    return {"entry_id": f"{vol}-{surname}-{forename}-{no}", "volume": vol, "surname": surname, "forename": forename,
            "occupation_raw": occ, "street_raw": street, "building_no": no, "alliance_name": alliance,
            "maiden_name": "", "civil_status": "", "text": text or f"{surname}, {forename}", "city_part": part}


OLD = z.old_numbers([{"volume": "1862", "street_raw": "Greifengasse", "building_nos": "5", "house_no_new": "5",
                      "house_no_old": "224", "city_part": "Kleine Stadt"}])


class Zuzuege(unittest.TestCase):
    def test_1862_uses_the_old_number_from_the_house_list(self):
        b = z.prepare(entry("1862", "Kellermann", "Joh. Chr.", street="Greifeng.", no="5"), OLD)
        self.assertEqual(b["house"], "K:224")
        a = z.prepare(entry("1850", "Kellermann", "Joh. Chr.", no="*224", part="Kleinbasel"), OLD)
        self.assertEqual(z.score(a, b), (5, ["vorname+3", "haus"]))
        self.assertIn(b["id"], z.link([a], [b]))

    def test_number_spaces_of_city_parts_differ(self):
        """Kleinbasel zählt 1841/1850 eigene Nummern: «46 Rheingasse» ist nicht Grossbasel 46."""
        a = z.prepare(entry("1841", "Siber", "Kaspar", street="Rheingasse", no="46", part="Klein-Basel"), OLD)
        b = z.prepare(entry("1850", "Siber", "Kaspar", no="46"), OLD)
        self.assertEqual((a["house"], b["house"]), ("K:46", "G:46"))
        self.assertIsNone(z.score(a, b)[1].count("haus") or None)
        self.assertEqual(z.part("Kleinbasel"), z.part("Klein-Basel"))
        self.assertEqual(z.part(""), z.part("A. Groß-Basel"))
        self.assertNotEqual(z.part("C. Riehen-Bann"), z.part("B.  Bläsi-Bann"))

    def test_forename_alone_does_not_link(self):
        # «Burckhardt-Dürand, Joh. Conrad, Hauptmann» 1841 und «Burckhardt, Joh., Metzger» 1850: verschiedene Personen
        a = z.prepare(entry("1841", "Burckhardt", "Johann", "Hauptmann", "Untere Freie Strasse", "1628"), OLD)
        b = z.prepare(entry("1850", "Burckhardt", "Johann", "Metzger", no="591"), OLD)
        self.assertEqual(z.score(a, b), (3, ["vorname+3"]))
        self.assertEqual(z.link([a], [b]), {})

    def test_different_alliance_name_contradicts(self):
        a = z.prepare(entry("1841", "Burckhardt", "Joh.", "Kaufmann", alliance="Roth"), OLD)
        b = z.prepare(entry("1862", "Burckhardt", "Joh.", "Kaufmann", alliance="Keller"), OLD)
        self.assertIsNone(z.score(a, b))

    def test_street_abbreviation_from_the_list(self):
        self.assertEqual(z.skey("Albvst."), z.skey("St. Alban-Vorstadt"))
        self.assertEqual(z.skey("Fischm."), z.skey("Fischmarkt"))

    def test_status(self):
        prev = {z.fold("Day"): [z.prepare(entry("1841", "Day", "Joh.", "Schreiner", no="559"), OLD)]}
        widow = z.prepare(entry("1850", "Day", "M. M.", no="559", text="Day, Wwe. M. M. 559"), OLD)
        self.assertEqual(z.status(widow, prev, False), "haushalt")
        self.assertEqual(z.status(z.prepare(entry("1850", "Day", "Anna", no="12"), OLD), prev, False), "neu_familie")
        self.assertEqual(z.status(z.prepare(entry("1850", "Merian", "Anna", no="12"), OLD), prev, False), "neu")


if __name__ == "__main__":
    unittest.main()
