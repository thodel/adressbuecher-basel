"""scripts/antiqua/basel_allianz.py (Option --fix-allianz von collect.py auf tei), 04.12.2026."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "antiqua"))
from basel_allianz import fix_alliance
def e(text, sn="Lippe", al="", fn="", d=1, cs=""):
    return dict(text=text, dash_prefix=d, surname=sn, alliance_name=al, forename=fn, civil_status=cs, qa_flags="")
BASE = [e("Dubois Hans", "Dubois", fn="Hans", d=0), e("Graf K.", "Graf", fn="K.", d=0), e("Kunz-Meier Oskar", "Kunz", "Meier", "Oskar", 0),
        e("Abt Karl", "Abt", fn="Karl", d=0), e("Abt Karl", "Abt", fn="Karl", d=0), e("Abt Karl", "Abt", fn="Karl", d=0), e("Lippe-Aebi Anna", "Lippe", "Aebi", "Anna", 0)]
class T(unittest.TestCase):
    def one(self, *a, **k):
        r = fix_alliance(BASE + [e(*a, **k)])[-1]; return r["alliance_name"], r["forename"], r["civil_status"], r["qa_flags"]
    def test_ergaenzt(self):
        self.assertEqual(self.one("- Dubois Gottl., Buchhalt.", fn="Gottl."), ("Dubois", "Gottl.", "", "alliance_dash"))
        self.assertEqual(self.one("— Graf Wwe. L., Part.", fn="Graf Wwe. L."), ("Graf", "L.", "Wwe.", "alliance_dash"))
        self.assertEqual(self.one("— (-Wildi) Hch., Pf.", fn="(-Wildi) Hch."), ("Wildi", "Hch.", "", "alliance_dash"))
        self.assertEqual(self.one("— -Oberer Wwe. Marg., 121 B.", fn="-Oberer"), ("Oberer", "Marg.", "Wwe.", "alliance_dash"))
        self.assertEqual(self.one("— -Möcklin Dr. phil. Max, Lehrer", fn="-Möcklin Max")[:2], ("Möcklin", "Max"))
    def test_geerbt_ersetzt(self):
        self.assertEqual(self.one("— Graf Aug., Monteur", al="Aebi", fn="Graf Aug."), ("Graf", "Aug.", "", "alliance_korr"))
        self.assertEqual(self.one("— Graf Aug., Monteur", al="Humbel", fn="Aug.")[0], "Humbel")
    def test_geleert(self):
        self.assertEqual(self.one("— Eml., Kfm., 16 Austr.", al="Aebi", fn="Eml."), ("", "Eml.", "", "alliance_leer"))
        self.assertEqual(self.one("— Eml., Kfm., 16 Austr.", al="Huber", fn="Eml.")[0], "Huber")     # nicht geerbt
        self.assertEqual(self.one("— Ae bi Eml., Kfm.", al="Aebi", fn="Eml.")[0], "Aebi")           # im Text getrennt
        self.assertEqual(self.one("— — Eml., Kfm.", al="Aebi", fn="Eml.")[0], "Aebi")               # Strich wiederholt
    def test_unveraendert(self):
        for t, f in (("- Oskar, Modelleur", "Oskar"), ("- Karl Emil, Tagl.", "Karl Emil"), ("— -Karl Emil, Tagl.", "Karl Emil"),
                     ("— gesch. Graf Anna, P.", "Anna"), ("— & Cie., Bank", ""), ("— Wwe. Anna, P.", "Anna")):
            self.assertEqual(self.one(t, fn=f), ("", f, "", ""), t)


if __name__ == "__main__":
    unittest.main()
