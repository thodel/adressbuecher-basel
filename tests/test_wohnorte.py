"""Wohnortstabilität 1841 → 1850 → 1862 (scripts/61_wohnorte.py, Issue #1).

    python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
w = import_module("61_wohnorte")


def z(eid, vol, house, linked_from="", evidence="", street=""):
    return {"entry_id": eid, "volume": vol, "house_old": house, "linked_from": linked_from, "evidence": evidence,
            "surname": "X", "forename": "Y", "occupation_raw": "", "street_raw": street}


class Wohnorte(unittest.TestCase):
    def test_statuses(self):
        rows = [z("a", "1841", "G:971"), z("b", "1841", "G:10"), z("c", "1841", "K:5"), z("d", "1841", "G:7"),
                z("A", "1850", "G:971A", "a", "vorname+3 beruf"), z("B", "1850", "G:12", "b", "vorname+3 allianz"),
                z("D", "1862", "G:7", "d", "vorname+3 haus")]
        out = {r["entry_id"]: r for r in w.classify(rows, {})}
        self.assertEqual(out["a"]["status"], "stabil")          # Teilhaus
        self.assertEqual(out["b"]["status"], "umzug")           # 1850 ohne Strasse
        self.assertEqual(out["c"]["status"], "verschwunden")
        self.assertEqual(out["d"]["status"], "fehlt_1850:stabil")
        self.assertEqual(out["d"]["beleg_unabhaengig"], "nein")  # nur über das Haus gefunden

    def test_share_counts_only_independent_links(self):
        rows = [z("a", "1841", "G:1"), z("b", "1841", "G:2"), z("c", "1841", "G:3"),
                z("A", "1850", "G:1", "a", "vorname+3 haus"), z("B", "1850", "G:1", "b", "vorname+3 beruf"),
                z("C", "1850", "G:3", "c", "vorname+3 beruf haus")]
        s = [x for x in w.stats(w.classify(rows, {"a": "Grossbasel", "b": "Grossbasel", "c": "Grossbasel"}))
             if x["city_part"] == "alle"][0]
        self.assertEqual((s["stabil"], s["umzug"], s["unabhaengig_belegt"], s["anteil_stabil"]), (2, 1, 2, "0.500"))

    def test_street_moves_between_1841_and_1862(self):
        rows = [z("a", "1841", "G:1"), z("A", "1862", "G:2", "a", "vorname+3 strasse")]
        out = w.classify(rows, {}, {"a": "rheingasse", "A": "rheingasse"})
        self.assertEqual(out[0]["status"], "fehlt_1850:umzug_strasse")

    def test_city_part(self):
        self.assertEqual([w.city_part(x) for x in ("", "Kleinbasel", "Klein-Basel", "C. Riehen-Bann")],
                         ["Grossbasel", "Kleinbasel", "Kleinbasel", "Bänne"])


if __name__ == "__main__":
    unittest.main()
