"""tz-Ligatur in der Gemini-Lesung 1865–1874 (scripts/basel_tz.py).

    .venv/bin/python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from basel_tz import fix_tz  # noqa: E402


def row(**kw):
    r = {"text": "", "surname": "", "alliance_name": "", "occupation": "", "civil_status": "", "street": "",
         "heading": "", "qa_flags": ""}
    r.update(kw)
    return r


class AmBildBelegt(unittest.TestCase):
    """28.11.2026 am Seitenbild geprüft: im Druck steht tz."""

    def test_platz(self):
        for got, want in (("Barfüßerplaß", "Barfüßerplatz"), ("Andreasplaß", "Andreasplatz"),
                          ("Centralbahnplaß", "Centralbahnplatz"), ("Marktplaz", "Marktplatz"),
                          ("Petersplätz", "Petersplatz")):
            r = fix_tz(row(text=f"Riggenbach Wilh., 33 {got}.", street=got))
            self.assertEqual((r["street"], r["text"]), (want, f"Riggenbach Wilh., 33 {want}."))
            self.assertIn("korr_tz", r["qa_flags"])

    def test_metzger(self):
        for got, want in (("Mezger", "Metzger"), ("Mezgermstr.", "Metzgermstr."), ("Meßgermeister", "Metzgermeister"),
                          ("Meßgermeiſter", "Metzgermeiſter"), ("Mezgerm.", "Metzgerm.")):
            self.assertEqual(fix_tz(row(occupation=got))["occupation"], want)

    def test_schuetzen_matratzen_neusaetzen(self):
        self.assertEqual(fix_tz(row(street="Schüzengraben"))["street"], "Schützengraben")
        self.assertEqual(fix_tz(row(street="Schüsengr."))["street"], "Schützengr.")
        self.assertEqual(fix_tz(row(street="Schüßengr."))["street"], "Schützengr.")
        self.assertEqual(fix_tz(row(occupation="Matrazenmacherin"))["occupation"], "Matratzenmacherin")
        self.assertEqual(fix_tz(row(text="— =Götz Heinr., Bauführer, 5 in den Neusäßen."))["text"],
                         "— =Götz Heinr., Bauführer, 5 in den Neusätzen.")


class NichtAnfassen(unittest.TestCase):
    def test_familien_und_allianznamen_bleiben(self):
        r = fix_tz(row(text="Nöthlin-Langmesser Ulrich, Weinhändler, 2 Gemsberg.", surname="Nöthlin-Langmesser"))
        self.assertEqual(r["text"], "Nöthlin-Langmesser Ulrich, Weinhändler, 2 Gemsberg.")
        r = fix_tz(row(text="Mezger Joh., Commis, 5 Barfüßerplaß.", surname="Mezger", street="Barfüßerplaß"))
        self.assertEqual(r["text"], "Mezger Joh., Commis, 5 Barfüßerplatz.")  # Name bleibt, Strasse wird korrigiert
        r = fix_tz(row(text="— =Meßger Anna, Part., 3 Rebg.", alliance_name="Meßger"))
        self.assertEqual((r["text"], r["qa_flags"]), ("— =Meßger Anna, Part., 3 Rebg.", ""))

    def test_echte_woerter_bleiben(self):
        for occ in ("Heizer", "Metzger", "Messerschmied", "Schüler"):
            self.assertEqual(fix_tz(row(occupation=occ)), row(occupation=occ))
        for street in ("Streitg.", "Platzgäßlein", "Schützenmattstr.", "Plaß"):
            self.assertEqual(fix_tz(row(street=street))["street"], street)

    def test_unveraendert_ohne_flag(self):
        self.assertEqual(fix_tz(row(text="Huber Paul, 11 Aeschenvorst.", qa_flags="street_rare"))["qa_flags"],
                         "street_rare")


if __name__ == "__main__":
    unittest.main()
