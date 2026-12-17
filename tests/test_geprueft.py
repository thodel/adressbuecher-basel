"""83_geprueft.py: Urteil je Eintrag, dazu die Datei selbst (keine Person am falschen Eintrag, keine Altlasten)."""
import csv
import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
G = importlib.import_module("83_geprueft")

FIELDS = ["entry_id", "kind", "volume", "surname", "forename", "occupation", "origin", "qid", "label", "birth", "death",
          "hls_id", "gnd", "wd_description", "wd_occupations", "evidence", "score", "n_candidates", "tier", "hls_check", "metagrid"]


def row(eid, hls, tier="möglich", check="ungeprüft"):
    return {**dict.fromkeys(FIELDS, ""), "entry_id": eid, "volume": eid[:4], "hls_id": hls, "qid": "Q" + hls, "tier": tier, "hls_check": check}


def check(hls, verdict, ids, note="Grund"):
    return {"hls_id": hls, "qid": "Q" + hls, "gnd": "", "name": "N" + hls, "birth": "", "death": "", "verdict": verdict, "entry_ids": ids, "note": note}


class Geprueft(unittest.TestCase):
    def test_urteil_je_eintrag_ersetzt_die_falsche_person(self):
        # Merian-Bernoulli hing an Geigy-Merian (004500), gehört aber zu J. R. Merian (004604)
        rows = [row("1862-a", "4500", "wahrscheinlich", "bestätigt: Geigy-Merian"), row("1862-b", "4500")]
        out = {r["entry_id"]: r for r in G.apply(rows, [check("004604", "bestätigt", "1862-a"), check("004500", "falsch", "1862-a 1862-b")], {})}
        assert (out["1862-a"]["hls_id"], out["1862-a"]["tier"]) == ("004604", "wahrscheinlich")
        assert out["1862-b"]["tier"] == "verworfen"

    def test_neuer_eintrag_und_wiederholung(self):
        e = {"1900-x": {"section": "einwohner", "volume": "1900", "surname": "Wille", "alliance_name": "Seiler", "forename": "Ludw.", "occupation_raw": "Arzt"}}
        c = [check("014694", "bestätigt", "1900-x")]
        out = G.apply([row("1841-z", "")], c, e)
        assert [r["surname"] for r in out if r["entry_id"] == "1900-x"] == ["Wille-Seiler"]
        assert G.apply([dict(r) for r in out], c, e) == out
        with self.assertRaises(SystemExit):
            G.apply([row("1841-z", "")], c, {})

    def test_zwei_personen_an_einem_eintrag_brechen_ab(self):
        with self.assertRaises(SystemExit):
            G.apply([row("1862-a", "1")], [check("000001", "bestätigt", "1862-a"), check("000002", "plausibel", "1862-a")], {})

    def test_datei(self):
        with (ROOT / "data/csv/10_authority_links.csv").open(encoding="utf-8") as fh:
            rows = {r["entry_id"]: r for r in csv.DictReader(fh)}
        assert not [r for r in rows.values() if r["hls_check"] == "ungeprüft"]
        assert not [r for r in rows.values() if r["hls_check"].startswith("falsch") and r["tier"] != "verworfen"]
        with (ROOT / "data/csv/34_hls_entries.csv").open(encoding="utf-8") as fh:
            for c in csv.DictReader(fh):
                for eid in c["entry_ids"].split():
                    if c["verdict"] in G.BELEGT:
                        assert rows[eid]["hls_id"].zfill(6) == c["hls_id"] and rows[eid]["tier"] == "wahrscheinlich", eid
                    elif eid in rows and rows[eid]["hls_id"].zfill(6) == c["hls_id"]:
                        assert rows[eid]["tier"] != "wahrscheinlich", eid
        # Väter und Söhne gleichen Namens: Mangold-Stänz (Vater) ist nicht der Maler, Bachofen-Merian nicht der Altertumsforscher
        assert "1896-einwohner-245-E034" not in rows
        assert rows["1841-einwohner-085-L006"]["tier"] == "verworfen"
        assert rows["1841-einwohner-154-L021"]["tier"] == "wahrscheinlich"


if __name__ == "__main__":
    unittest.main()
