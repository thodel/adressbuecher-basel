"""Fraktur-Bände 1865–1874 im Schema von 04_entries (scripts/04_fraktur.py).

    .venv/bin/python -m unittest discover -s tests -v
"""
import csv
import sys
import unittest
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
fr = import_module("04_fraktur")


def src(**kw):
    r = {"page": "50", "seq": "7", "dash_prefix": "0", "surname": "Huber", "alliance_name": "", "forename": "Paul",
         "title": "", "civil_status": "", "occupation": "Commis", "origin": "", "street": "Aeschenvorst.",
         "building_no": "11", "heading": "Huber", "qa_flags": "", "text": "Huber Paul, Commis, 11 Aeschenvorst."}
    r.update(kw)
    return r


class Teile(unittest.TestCase):
    def test_grenzen(self):
        self.assertEqual(fr.section_of("1874", 173), "einwohner")
        self.assertEqual(fr.section_of("1874", 174), "firmen")
        self.assertEqual(fr.section_of("1874", 188), "firmen")
        self.assertEqual(fr.section_of("1874", 189), "berufe")
        self.assertEqual(fr.section_of("1865", 414), "einwohner")
        self.assertEqual(fr.section_of("1865", 415), "firmen")


class Felder(unittest.TestCase):
    def test_familienmitglied(self):
        r = fr.convert("1874", src(dash_prefix="1", alliance_name="Gubler", forename="Mart.",
                                   text="— =Gubler Mart., Rent., 99 Engelg."))
        self.assertEqual((r["dash_prefix"], r["surname_inherited"], r["alliance_name"]), ("1", "1", "Gubler"))
        self.assertEqual(r["entry_id"], "1874-einwohner-050-E007")

    def test_geborene_und_sohn(self):
        r = fr.convert("1865", src(civil_status="geb.", alliance_name="Merian"))
        self.assertEqual((r["maiden_name"], r["alliance_name"], r["civil_status"]), ("Merian", "", "geb."))
        r = fr.convert("1865", src(civil_status="Sohn"))
        self.assertEqual((r["relation"], r["civil_status"]), ("Sohn", ""))

    def test_herkunft_und_firma(self):
        self.assertEqual(fr.convert("1865", src(origin="v. Bargen, Baden"))["origin_raw"], "Bargen, Baden")
        self.assertEqual(fr.convert("1868", src(page="222"))["entry_type"], "firma")

    def test_pruefstufe(self):
        self.assertEqual(fr.convert("1870", src(qa_flags="no_surname"))["parse_confidence"], "review")
        self.assertEqual(fr.convert("1870", src(qa_flags="street_rare"))["parse_confidence"], "medium")
        self.assertEqual(fr.convert("1870", src())["parse_confidence"], "high")


class Dateien(unittest.TestCase):
    """Die geschriebenen Dateien: gleicher Kopf wie 04_entries, alle Einträge der Quelle, eindeutige IDs."""

    def test_kopf_wie_04_entries(self):
        head = (ROOT / "data/csv/04_entries.csv").open(encoding="utf-8").readline()
        for name in ("04_entries_fraktur.csv", "04_berufe_fraktur.csv"):
            self.assertEqual((ROOT / "data/csv" / name).open(encoding="utf-8").readline(), head)

    def test_vollstaendig_und_eindeutig(self):
        out = []
        for name in ("04_entries_fraktur.csv", "04_berufe_fraktur.csv"):
            out += list(csv.DictReader((ROOT / "data/csv" / name).open(encoding="utf-8")))
        self.assertEqual(len(out), len({r["entry_id"] for r in out}))
        for vol in fr.SECTIONS:
            n = sum(1 for _ in csv.DictReader((fr.SRC / f"basel{vol}_entries.csv").open(encoding="utf-8")))
            self.assertEqual(sum(r["volume"] == vol for r in out), n, vol)


if __name__ == "__main__":
    unittest.main()
