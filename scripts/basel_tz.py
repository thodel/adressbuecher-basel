"""tz-Ligatur in der Gemini-Lesung der Basler Fraktur-Bände 1865–1874 (Prompt v2) nachträglich korrigieren.

Vorbild: adressbuecher-bern scripts/convert.py fix_tz. In Basel verliest Gemini die Ligatur meist als ß, seltener
als z oder s, oder setzt einen Umlaut. Gemessen in den vier v2-Bänden (entries.csv, 28.11.2026), am Seitenbild
bestätigt, dass im Druck tz steht:
- «Barfüßerplaß», «Andreasplaß», «Centralbahnplaß», «Marktplaz», «Petersplätz» (5 von 5 am Bild; 1874 allein
  rund 230 Zeilen auf «-plaß»);
- «Mezger», «Mezgermstr.», «Meßgermeister» (4 von 4, dazu Bern 18 von 18);
- «Schüzengraben», «Schüsengr.» (2 von 2);
- «Matrazenmacherin» (1 von 1, 3 Zeilen); «in den Neusäßen» (1 von 1, 1874 8 Zeilen).
Nicht angefasst: «Heizer» (steht so im Druck), «Streitg.», Familien- und Allianznamen (Loß, Friß, Mazinger,
Nöthlin): im Lesetext bleibt ein Wort unverändert, wenn es der Familien- oder Allianzname des Eintrags ist.

Eine Kopie liegt auf tei neben collect.py (adressbuch_qwen/basel_tz.py) und wird mit `collect.py --fix-tz`
angewandt; Änderungen hier dorthin kopieren.
"""
import re

TZ = [
    (re.compile(r"(?<=\w)pl(?:aß|az|ätz|äß)\b"), "platz"),        # Barfüßerplaß, Marktplaz, Petersplätz
    (re.compile(r"\b([Mm])e[zß](?=g)"), r"\1etz"),                 # Mezger, Meßgermeister, Mezgermstr.
    (re.compile(r"\b(Schü)[zßs](?=en)"), r"\1tz"),                 # Schüzengraben, Schüßengr., Schüsengr.
    (re.compile(r"\b([Mm])atrazen"), r"\1atratzen"),               # Matrazenmacherin
    (re.compile(r"\b(Neu[sſ])äßen\b"), r"\1ätzen"),                # in den Neusäßen
]
TZ_FIELDS = ("text", "occupation", "civil_status", "street", "heading")
WORD = re.compile(r"[\wſ]+")


def _sub(s: str, keep: set[str]) -> str:
    def word(m: re.Match) -> str:
        w = m.group(0)
        if w in keep:
            return w
        for pat, rep in TZ:
            w = pat.sub(rep, w)
        return w
    return WORD.sub(word, s)


def fix_tz(r: dict) -> dict:
    """Gibt eine Kopie zurück; geänderte Einträge tragen «korr_tz» in qa_flags."""
    keep = {w for k in ("surname", "alliance_name") for w in WORD.findall(r.get(k) or "")}
    new = dict(r)
    for k in TZ_FIELDS:
        if r.get(k):
            new[k] = _sub(r[k], keep)
    if any(new.get(k) != r.get(k) for k in TZ_FIELDS):
        new["qa_flags"] = " ".join(f for f in ((r.get("qa_flags") or ""), "korr_tz") if f)
    return new
