"""Andere Bände: web/baende.csv → web/baende/<Band>.csv.gz → data/<Band>-andere.json.gz (90_erstblick.py) und related (89_suche.py)."""
import gzip
import importlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

KOPF = "entry_id,other_volume,other_id,tier,score,evidence,other_text\r\n"
ZEILEN = ["1862-einwohner-327-L103,1877,1877-einwohner-010-L001,sicher,7,vorname+3;beruf;strasse,\"Borst-Ott, Aug., Schneider\"\r\n",
          "1862-einwohner-327-L103,1850,1850-einwohner-111-L084,wahrscheinlich,5,vorname+3;beruf,Borst | Aug.\r\n",
          "1877-einwohner-010-L001,1862,1862-einwohner-327-L103,sicher,7,vorname+3;beruf;strasse,Borst-Ott\r\n"]


class AndereBaende(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        os.chdir(ROOT)  # 90_erstblick liest beim Import data/qwen/queue.csv
        self.K = importlib.import_module("90_erstblick")
        self.tmp = Path(tempfile.mkdtemp())
        self.alt = self.K.BAENDE_CSV, self.K.BAENDE_DIR
        self.K.BAENDE_CSV, self.K.BAENDE_DIR = self.tmp / "baende.csv", self.tmp / "baende"
        self.K.BAENDE_CSV.write_text(KOPF + "".join(ZEILEN), encoding="utf-8")

    def tearDown(self):
        self.K.BAENDE_CSV, self.K.BAENDE_DIR = self.alt
        os.chdir(self.cwd)

    def test_je_band_gepackt_und_als_zelle(self):
        ddir = self.tmp / "data"
        ddir.mkdir()
        self.assertEqual(self.K.write_other(ddir), ["1862", "1877"])
        self.assertEqual(sorted(p.name for p in self.K.BAENDE_DIR.iterdir()), ["1862.csv.gz", "1877.csv.gz"])
        d = json.loads(gzip.decompress((ddir / "1862-andere.json.gz").read_bytes()))
        # nach Band sortiert, «|» im Text ersetzt
        self.assertEqual(d["1862-einwohner-327-L103"],
                         "1850|wahrscheinlich|1850-einwohner-111-L084|Borst / Aug.|vorname+3;beruf;;"
                         "1877|sicher|1877-einwohner-010-L001|Borst-Ott, Aug., Schneider|vorname+3;beruf;strasse")

    def test_related_der_suche(self):
        S = importlib.import_module("89_suche")
        rel = S.load_related()
        self.assertEqual(rel["1862-einwohner-327-L103"], [("1850", "wahrscheinlich", "1850-einwohner-111-L084"),
                                                          ("1877", "sicher", "1877-einwohner-010-L001")])


if __name__ == "__main__":
    unittest.main()
