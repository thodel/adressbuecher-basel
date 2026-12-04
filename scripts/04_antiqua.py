"""Antiqua-Bände ab 1877 (qwen3.8-27b) ins Schema von 04_entries / 04_berufe.

    python scripts/04_antiqua.py            # alle Bände in SECTIONS, für die data/qwen/<Jahr>/ vorliegt

Quelle: data/qwen/<Jahr>/entries.csv.gz, wie auf tei gelesen (scripts/fraktur/bs_weekly.py, run_qwen.py). Schreibt je Band
data/csv/04_entries_<Jahr>.csv (Einwohner und Handelsfirmen) und 04_berufe_<Jahr>.csv (Berufsregister). Ein
Häuserverzeichnis wird nicht gelesen, deshalb kein 05_residents.

Was gegenüber der Lesung geändert wird (die gelesene Zeile bleibt unverändert in `text`, Änderungen stehen in `residual`):

- Telefon: «Die Telephonabonnenten sind mit ⌇ bezeichnet» (Fusszeile der ersten Seite). qwen liest das Zeichen als ☎, ‡,
  †, § oder ‽ und setzt nur bei ☎ das Feld. Ab PHONE_FROM zählt jedes dieser Zeichen am Zeilenanfang.
  Was qwen gar nicht las, in den Bänden davor und danach aber steht, kommt aus data/qwen/telefon_ergaenzt.csv dazu
  (`residual`: «Telefonzeichen ergänzt»; am Bild 42 von 43 richtig).
- Zerrissene Wörter in Beruf und Strasse («Schreiner ges.», «Alban vorst.»): zusammen, wenn die Endung nie allein steht oder
  die zusammengeschriebene Form in den Bänden belegt ist (WORDS, STREETS über alle Bände).
- Strassen: eine in allen Bänden höchstens dreimal belegte Form wird zur einzigen Nachbarform (ein Buchstabe
  Unterschied), die mindestens hundertmal häufiger ist («Allschwylestr.» → «Allschwylerstr.»).
- Felder gegen die eigene Zeile: steht Strasse oder Beruf so nicht in der gelesenen Zeile («Leonehardsstr.» bei gelesenem
  «Leonhardsstr.»), gilt die Zeile. Hausnummern im Strassenfeld («12 Hutg.») gehen in building_no, weitere Adressen
  («5 Marktpl., 30 Klarastr.») in eigene Zeilen (address_seq 2 …).
- Folgezeilen («— …»): der Familienname ist der des letzten ausgeschriebenen Personeneintrags der Seite, nicht der einer Firma
  oder eines Doppelnamens dazwischen. Der Allianzname kommt aus «— -Meyer»; fehlt der Bindestrich («— Gürtler Jacob»), gilt
  ein Wort, das in den Bänden als Familien-, nicht als Vorname vorkommt und vor einem Vornamen steht, als Allianzname.
- Rubriken im Berufsregister gelten über den Seitenwechsel weiter.
- Im Berufsregister steht die Rubrik nur in `heading`; die Lesung kopierte sie teils in den Beruf.
- Firmen («Aug. Engisch & Cie.»): ganzer Firmenname als Familienname, Vorname davor; «E. …» (Eigenthümer) macht den Eintrag
  zur Firma. «Sohn», «Vater», «Wwe.» im Vornamen kommen in relation bzw. civil_status.
- Nachträge («Nachträge und Aenderungen während des Druckes», 1910 Bild 22/23): data/qwen/<Jahr>/nachtrag.csv, jede Zeile am
  Seitenbild geprüft und wo nötig berichtigt; `residual` nennt «nachtrag». Meldungen ohne Adresse (Firma erloschen, Prokura) fehlen.
- Reste der Lesung in den Namensfeldern (gefunden mit 70_jahresvergleich.py): «-Hug» im Vornamen neben dem Allianznamen Hug,
  «Guhl(-Bienz)» im Familiennamen, zusammengeklebte Namen («JeckClemens»).
- Querverweise («siehe …»), Meldungen ohne Adresse in den Nachträgen («ist erloschen», «erteilt P. an …») und Zeilen ohne Namen fallen weg.
"""
from __future__ import annotations

import csv
import gzip
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "qwen"
CSV_DIR = ROOT / "data" / "csv"
METHOD = "qwen3.8-27b"

FIELDS = ["entry_id", "volume", "page", "section", "line_from", "line_to", "entry_type", "owner_flag", "dash_prefix",
          "surname", "surname_inherited", "alliance_name", "maiden_name", "forename", "title", "civil_status",
          "relation", "occupation_raw", "origin_raw", "origin_canton", "address_seq", "address_role", "street_raw",
          "building_no", "building_no_system", "city_part", "phone_flag", "heading", "parse_method",
          "parse_confidence", "residual", "text"]

# Bild = Seite im PDF bzw. ZIP des Staatsarchivs; (Teil, erstes Bild, letztes Bild)
SECTIONS: dict[str, list[tuple[str, int, int]]] = {}
with (SRC / "sections.csv").open(encoding="utf-8") as _fh:
    for _r in csv.DictReader(_fh):
        SECTIONS.setdefault(_r["volume"], []).append((_r["section"], int(_r["first"]), int(_r["last"])))

# Gelesen, aber nicht übernommen: Stichprobe unter 80 % voll korrekt (data/review/antiqua.csv). Die Lesung zählt im Wortschatz mit.
# 1900 (31/40 = 78 %) ist auf Entscheid von Tobias vom 02.12.2026 trotzdem übernommen.
# 1911: Ziehung 1 29/37, Ziehung 2 nach den Strassenregeln 29/40 (73 %); 9 der 19 Fehler sind allein fehlende Telefonzeichen.
HOLD: set[str] = set()
PHONE_FROM = 1885   # 1877–1884 steht kein Zeichen vor den Namen
PHONE_MARK = re.compile(r"^\s*[*()]*\s*[☎‡†§‽]")
LEAD = re.compile(r"^[\s*☎‡†§‽•}()]+")
SEE = re.compile(r"\b(siehe|s\.)\s+[A-ZÄÖÜ]", re.I)
# Meldungen in den Nachträgen; ohne Adresse ist es kein Eintrag («Alb. Hug & Cie. ist erloschen.»)
NOTICE = re.compile(r"\berloschen\b|\bzu streichen\b|\berteilte?n?\b.*\b(?:K?P\b|[A-Za-z]*[Pp]rokura)|\bLiquidation\.?$|\bin die Natur\b|\bNatur des Gesch|\bdie Natur\b.*\b(?:ab|in)\b")
FIRM_HEAD = re.compile(r"&|\bCie\b|\bComp\.|\bSöhne\b|\bGebr(?:\.|üder)|\bfils\b|\bErben\b|Gesellschaft|Genossenschaft|"
                       r"\bVerein\b|\bA\.-?G\b|Aktien", re.I)
OWNER = re.compile(r"\d.*[.)]\s+E\.\s+\(?[A-ZÄÖÜ]")   # hinter der Adresse; sonst Initiale («Wwe. E. K., Part.»)
RELATION = re.compile(r"(?:^|[\s,])(Sohn|Vater|jun\.?|sen\.?|jgr\.?)$")
WIDOW = re.compile(r"(?:^|\s)(Wwe\.?|Witwe|Wittwe)(?=\s|$)")
# Zweiter Wortteil nach einem Zeilenumbruch, der allein nie ein Beruf ist
TAIL = r"(?:ges|mstr|mstrs|arb|geh|gehilfe|gehülfe|hdlr|hdlrin|hdlg|handlg|handlung|händler|händlerin|macher|macherin" \
       r"|meister|arbeiter|arbeiterin|geselle|lehrer|lehrerin|waren|waaren|fabrikant|fabrikation|geschäft|gesch|kn|bmtr)"
TORN = re.compile(rf"(?<=[a-zäöüß]) (?={TAIL}(?:['’]?s)?(?:\.|,|\s|$))")
SPACE = re.compile(r"([A-ZÄÖÜ][a-zäöüß]{1,}) ([a-zäöüß]{2,}\.?)")
SMALL = set("und u d der des die das den dem in im am an bei beim für fur mit von vom zu zum zur en et au aux de du la le les "
            "gros détail detail ob auf aus als nach etc dgl oder ohne über unter per alt ehem gew pens bad eidg kant städt "
            "par sur pour ou".split())


ADJ = re.compile(r"(?:isch|lich|ig|al|ell)(?:e|er|en|es|em)?$|^(?:einer|eines|einem|aller|sowie|nach)$")
NOT_TAIL = {"fils", "frères", "père", "jun", "sen", "jgr", "u", "und", "et", "de", "von"}


def join_name(s: str) -> str:
    """«Kiebig er» → «Kiebiger», «Hügl in» → «Hüglin»: ein klein geschriebener Rest ist nie ein eigener Name. Nur bei
    genau zwei Teilen; Körperschaften («Bank in Basel») bleiben."""
    m = re.fullmatch(r"([A-ZÄÖÜ][\wäöüé]+) ([a-zäöüßé]+)", s)
    return m.group(1) + m.group(2) if m and m.group(2) not in NOT_TAIL else s


def skey(s: str) -> str:
    return re.sub(r"[\s\u00ad]+", "", s).strip(" .,-").lower()


def neighbours(s: str):
    """Alle Zeichenketten mit einer gelöschten Stelle (für Abstand 1)."""
    yield s
    for i in range(len(s)):
        yield s[:i] + s[i + 1:]


def distance1(a: str, b: str) -> bool:
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    s, t = (a, b) if len(a) < len(b) else (b, a)
    return any(t[:i] + t[i + 1:] == s for i in range(len(t)))


FULL = re.compile(r"(?:weg|(?<!^Ger)(?<!^We)(?<!^Im)berg|platz|strasse|gasse|graben|rain|thal|tal|anlage|vorstadt|hof|allee|ring|sprung|markt|tanz|schanze"
                  r"|lände|gässlein|breite)\.$")
ADDR = re.compile(r"(?<![\w/])(\d{1,3}(?:\s?[a-c](?![\wäöü]))?(?:[/-]\d{1,3})*)\.?\s+((?:(?:[Uu]nt|[Oo]b|[Hh]int|[Vv]ord|[äÄ]uss|[Ii]nn|St|[Uu]|[Oo]|Kl|Gr)\.\s?"
                  r"|[Aa]m |[Ii]m |[Aa]n der |[Ii]n der |[Ee]cke |[Uu]ntere[rs]? |[Oo]bere[rs]? )*[A-ZÄÖÜ][\wäöüß. -]*?)"
                  r"(?=\s*(?:,|;|\(|\bu\.|\bund\b|[☎‡†§‽]|$|\.\s*$|\.\s+[A-Z(]))")
DASH = re.compile(r"^[^\w(]*[—–-]\s*")
DASH_ALLIANCE = re.compile(r"^[^\w(]*[—–]?\s*\(?\s*[-–]\s*((?:(?:[Vv]on der|[Vv]on|v\.|de|[Vv]an|La|Le|Im|[Zz]ur|[Zz]um|Di|à)\s)?[A-ZÄÖÜa-z][\w'’äöüéèß]*(?:[- ](?:de|von|v\.)\s?[A-ZÄÖÜ][\w'’äöüéèß]*)?)")
PHONES: dict[str, str] = {}                              # entry_id → gelesene Zeile; Telefonzeichen aus den Nachbarbänden (70_jahresvergleich.py)
if (SRC / "telefon_ergaenzt.csv").exists():
    with (SRC / "telefon_ergaenzt.csv").open(encoding="utf-8") as _fh:
        PHONES = {_r["entry_id"]: _r["text"] for _r in csv.DictReader(_fh)}
GLUED = re.compile(r"([A-ZÄÖÜ][a-zäöüéèß]{2,})([A-ZÄÖÜ][a-zäöüéèß]+\.?)")
PREFIX = re.compile(r"(?i)von|van|zum|zur|del|della|de|di|la|le|im|am")
TITLES = re.compile(r"^(?:(?:Dr|Prof|Pfr|Lic|Med|Phil|Jur|Theol|Frl|Frau|Ing|med|phil|jur|theol|Lie|J\. ?U\. ?D)\b[.,]?\s*)+$")


# Systematische Verlesungen von qwen, die zu häufig sind für die 1:100-Regel des Lexikons (Durchsicht der häufigen Nachbarformen
# am 02.12.2026; belegt am Seitenbild u. a. Mittlerestr., Grenzacherstr., Mörsbergerstr., Allschwylerstr., Ochseng.). Varianten des
# Drucks (Hardtstr./Hardstr., Claragr./Klaragr., Riehenthorstr./Riehentorstr., -wg.) bleiben.
MISREAD = [(re.compile(a), b) for a, b in (
    (r"^Allschwycl?erst", "Allschwylerst"), (r"^Allschwylest", "Allschwylerst"), (r"^Allschwylst", "Allschwylerst"),
    (r"^Leonehard", "Leonhard"), (r"^Birmanm", "Birmann"), (r"^Herrengaben", "Herrengraben"),
    (r"^Kleinhünig", "Kleinhüning"), (r"^Mittlereistr", "Mittlerestr"), (r"^Grenz?ach(?:e|en|her)?str", "Grenzacherstr"),
    (r"^M[üo]rsberger", "Mörsberger"), (r"^Pfef(?:f?er)?f?ingerstr|^Peffingerstr|^Pfefferfingerstr", "Pfeffingerstr"),
    (r"^Ochse(?:ug|nz)\b", "Ochseng"), (r"^Steinvorst", "Steinenvorst"), (r"^Markgräff?erstr", "Markgräflerstr"),
    (r"^Baumleing", "Bäumleing"), (r"^Bäumleng", "Bäumleing"), (r"^Oetligerstr", "Oetlingerstr"),
    (r"^Scha(?:en|un|uren|unen)burger", "Schauenburger"), (r"^Thierwilerstr", "Therwilerstr"), (r"^Farnsburgstr", "Farnsburgerstr"), (r"^Istein(?:en)?str", "Isteinerstr"),
    (r"^Angensteinstr", "Angensteinerstr"), (r"^Offenburgstr", "Offenburgerstr"), (r"^Sperm?str\b", "Sperrstr"),
    (r"^Ha(?:lin|ultin|ldin)gerstr", "Haltingerstr"), (r"^Rütistr", "Rütlistr"), (r"^Spalenthornw", "Spalenthorw"),
    (r"^Riehenth[öo]rn?str", "Riehenthorstr"), (r"^C(?:l?l|)aramatt", "Claramatt"), (r"^Sempachestr", "Sempacherstr"),
    (r"^Erleuw", "Erlenw"), (r"^Ertenw", "Erlenw"), (r"^Schneideng", "Schneiderg"), (r"^Rapoltsh", "Rappoltsh"),
    (r"^Frei?i?str", "Freiestr"), (r"^Klingenbergstr", "Klingelbergstr"), (r"^Alemaneng", "Alemanneng"),
    (r"^Riechenteich", "Riehenteich"), (r"^Landes?kronstr", "Landskronstr"), (r"^Reinachstr", "Reinacherstr"),
    (r"^Kanonenfeldstr", "Kannenfeldstr"), (r"^Eng[oa]lg", "Engelg"), (r"^Driehenstr", "Riehenstr"),
    (r"^(Steinen|Aeschen)y\b", r"\1v"),
    # 03.12.2026, aus dem Jahresvergleich (70_jahresvergleich.py: gleiche Person, gleiches Haus, andere Bände), am Seitenbild belegt bis auf
    # Hating-, Bining-, Steiningr. («-vorstr.» für «-vorst.»: VORSTR, unten)
    (r"^Ochseg\b", "Ochseng"), (r"^Johanning(?=[wr])", "Johannring"), (r"^Birmanngsg|^Birmanng", "Birmannsg"), (r"^Herreng\s?G(?=raben)|^Herrengg(?=raben)", "Herreng"),
    (r"^Hagenheimer", "Hägenheimer"), (r"^Ha(?:t|l)ing(?:er|en)str", "Haltingerstr"), (r"^Grelingerstr", "Grellingerstr"),
    (r"^M(?:ühl|üll)hauserstr", "Mülhauserstr"), (r"^Thanerstr", "Thannerstr"), (r"^Biningerstr", "Binningerstr"), (r"^Steini?ngr", "Steinengr"),
    # 04.12.2026, wie oben gefunden, je 1–6 Fälle am Seitenbild, alle sichtbaren bestätigt
    (r"^Metzgerstr", "Metzerstr"), (r"^Schlett?s?stad?t?erstr", "Schlettstadterstr"), (r"^Kem(?:p?t?s|pt|b|bt)er(?=w)", "Kembser"), (r"^Hünigerstr", "Hüningerstr"),
    (r"^Ochsegasse", "Ochsengasse"), (r"^Thiersteinallee", "Thiersteinerallee"), (r"^Mülheimerstr", "Müllheimerstr"), (r"^Rheindänder", "Rheinländer"),
    (r"^Rütt?i[nm]eyer", "Rütimeyer"), (r"^Er(?:ler|ten|leu|le)str", "Erlenstr"), (r"^Bär(?:tsch|s)wilerstr", "Bärschwilerstr"),
    (r"^Belingerw", "Bellingerw"), (r"^Leonhardsstapelb", "Leonhardsstapfelb"))]
JOHANNIS = re.compile(r"^Johannis(?=[- ]?[rvpRVP])")     # gedruckt steht bis 1898 «Johannvorst.», danach «Johannsvorst.», nie «Johannis…»
OCC_MISREAD = [(re.compile(a), b) for a, b in (
    (r"(?<![A-Za-zäöüß-])Feger\b", "Ferger"), (r"\b(Schreiner|Schlosser|Schneider|Maler|Maurer|Zimmer|Bäcker|Metzger)es(?=\.|$)", r"\1ges"),
    (r"^Färberiarb", "Färbereiarb"), (r"^Hafnrges", "Hafnerges"), (r"Wirtshaftsbetrieb", "Wirtschaftsbetrieb"))]
SURNAME_MISREAD = {"Bürin": "Bürgin", "Wycler": "Wyler"}      # Kopfname einer Seite verlesen und an alle Folgezeilen vererbt (1912 Bild 90, 1913 Bild 512)
VORSTR = re.compile(r"(?<=vorst)r(?=\b)", re.I)


class Lexicon:
    """Strassen und Wörter aller Bände: daran hängt, was als verlesen oder zerrissen gilt."""

    RARE, FACTOR, MIN_LEN = 3, 100, 7

    def __init__(self, volumes: dict[str, list[dict]]):
        self.street, self.form, self.word = Counter(), defaultdict(Counter), Counter()
        self.first, self.last = Counter(), Counter()   # Vornamen und Familiennamen
        printed = Counter(skey(b) for rows in volumes.values() for r in rows for _, b in ADDR.findall(r["text"]))
        for rows in volumes.values():
            for r in rows:
                clean_fields(r, printed)
                if r["dash_prefix"] != "1":
                    self.last[r["surname"].strip()] += 1
                    self.first[(r["forename"].split() or [""])[0]] += 1
                self.last[r["alliance_name"].strip()] += 1
                k = skey(r["street"])
                if k:
                    self.street[k] += 1
                    self.form[k][r["street"].strip(" ,")] += 1
                for w in re.findall(r"[A-ZÄÖÜa-zäöüß]{4,}", r["occupation"]):
                    self.word[w] += 1
        idx = defaultdict(set)
        for k, n in self.street.items():
            if n > self.RARE * self.FACTOR // 3:
                for x in neighbours(k):
                    idx[x].add(k)
        self.fix: dict[str, str] = {}
        self.hyphen: dict[str, str] = {}   # Trennstrich vom Zeilenende («riehen-thorstr» → «riehenthorstr»)
        for k, n in self.street.items():
            j = re.sub(r"(?<=[a-zäöüß])-(?=[a-zäöüß])", "", k)
            if j != k and self.street[j] >= 20 * n:
                self.hyphen[k] = j
        for k, n in self.street.items():
            if n > self.RARE or len(k) < self.MIN_LEN or re.search(r"\d", k):
                continue
            near = {c for x in neighbours(k) for c in idx.get(x, ()) if distance1(k, c) and self.street[c] >= self.FACTOR * n}
            near = {self.hyphen.get(c, c) for c in near}
            if len(near) == 1 and k not in self.hyphen:
                self.fix[k] = near.pop()

    def printed(self, key: str) -> str:
        """Häufigste Schreibung einer Strasse ohne Leerzeichen mitten im Wort."""
        forms = self.form.get(key)
        return key if not forms else max(forms, key=lambda f: (not SPACE.search(f), forms[f]))

    def street_of(self, raw: str) -> tuple[str, str]:
        """(Strasse, Hinweis)."""
        s = raw.strip(" ,")
        s = re.sub(r"(?<=[a-zäöüß])[-\u00ad](?=[a-zäöüß]{2})", "", s)        # Trennstrich vom Zeilenende: «Alban-vorst.»
        fixed = VORSTR.sub("", s)
        for rx, good in MISREAD:
            new = rx.sub(good, fixed, count=1)
            if new != fixed:
                return (new[:-1] if FULL.search(new) else new), f"Strasse gelesen «{s}»"
        if fixed != s:
            return self.street_of(fixed)[0], f"Strasse gelesen «{s}»"
        if FULL.search(s):
            s = s[:-1]
        k = skey(s)
        if not s.endswith(".") and not FULL.search(s + ".") and self.form.get(k, {}).get(s + ".", 0) > self.form.get(k, {}).get(s, 0):
            s += "."
        if k in self.fix:
            return self.printed(self.fix[k]), f"Strasse gelesen «{s}»"
        if k in self.hyphen:
            return self.printed(self.hyphen[k]), ""
        if k not in self.form:
            return s, ""
        if SPACE.search(s) or re.search(r"[a-zäöü] [a-zäöü]\.?$", s):
            p = self.printed(k)
            if not SPACE.search(p):
                return p, ""
        return s, ""

    def occupation_of(self, raw: str) -> str:
        for rx, good in OCC_MISREAD:
            raw = rx.sub(good, raw)
        raw = re.sub(r"(?<=[a-z]er)(?:e|m?r)?m?str(?=s?\b)", "mstr", raw)   # «Schuhmacherstr.», «Glaseremstr.» → -mstr.
        raw = re.sub(r"(?<=[a-z]er)(?:gs|oges|sges|gcs|emges)(?=\.|$|,)", "ges", raw)
        o = TORN.sub("", re.sub(r"(?<=[a-zäöüß])-\s+(?=[a-zäöüß]{3})(?!und\b|oder\b|bis\b)", "", raw.strip()))

        def join(m: re.Match) -> str:
            a, b = m.group(1), m.group(2)
            if b.rstrip(".") in SMALL or ADJ.search(b.rstrip(".")) or self.word[a + b.rstrip(".")] < 3:
                return m.group(0)
            return a + b
        o = SPACE.sub(join, o)
        return re.sub(rf"(?<=[a-zäöüß])-(?={TAIL}(?:\.|,|\s|$))", "", o)

    def is_forename(self, word: str) -> bool:
        w = word.rstrip(".")
        return self.first[w] + self.first[w + "."] > 5 * (self.last[w] + self.last[w + "."])

    def is_alliance(self, word: str, nxt: str) -> bool:
        """«Gürtler» in «— Gürtler Jacob»: in den Bänden Familienname, nicht Vorname, und vor einem Vornamen."""
        return ("." not in word and self.last[word] >= 5 and self.last[word] > 8 * self.first[word]
                and (self.first[nxt] > 20 or nxt in ("Wwe.", "Frau", "Frl.", "Dr.")))


def clean_fields(r: dict, printed: Counter) -> None:
    """Strasse, Hausnummer und Beruf an der gelesenen Zeile prüfen (siehe Kopf der Datei)."""
    text = r["text"]
    st, no = r["street"].strip(" ,"), r["building_no"].strip(" ,.")
    m = re.match(r"(\d{1,3}[a-c]?(?:[/-]\d{1,3})*)\.?\s+(?=\D)", st)
    if m:
        no, st = no or m.group(1), st[m.end():]
    flat = re.sub(r"[\s\u00ad-]", "", text).lower()
    pairs = [(a.replace(" ", ""), b.strip(" ,")) for a, b in ADDR.findall(text)]
    if st and re.sub(r"[\s.\u00ad-]", "", st).lower() not in flat.replace(".", ""):
        hit = [b for a, b in pairs if a == no]
        firm = re.search(rf",\s*[☎‡†§‽]?\s*([^,]+?)\s+{re.escape(no)}\b", text) if no else None
        cand = hit[0] if len(hit) == 1 else firm.group(1).strip() if firm and not hit else ""
        if cand and printed[skey(cand)] >= printed[skey(st)]:
            st = cand      # sonst war es die Zeile, die verlesen ist («14 Ochsenz.»), und das Feld schon berichtigt
    full = [b for a, b in pairs if a == no and st and skey(b).endswith(skey(st)) and len(skey(b)) > len(skey(st))
            and b[:len(b) - len(st)].rstrip(" .").lower() in ("unt", "ob", "hint", "vord", "äuss", "inn", "ecke", "u", "o", "st")]
    if len(full) == 1:
        st = full[0] + ("." if st.endswith(".") and not full[0].endswith(".") else "")               # «8 unt. Rheing.», «15 Ecke Rosshofgasse»: Zusatz vor der Strasse fehlte im Feld
    m = re.match(r"(.*[a-z]\.?)\s+(\d{1,3}[a-c]?)\.?$", st)
    if m and (not no or no == m.group(2)):
        st, no = m.group(1), m.group(2)
    r["more"] = []
    if re.search(r",| und | u\. ", st) and len(pairs) >= 2:
        (no, st), r["more"] = pairs[0], pairs[1:]
    r["street"], r["building_no"] = st, no
    if not r["more"] and len(pairs) >= 2 and st and pairs[0][0] == no and skey(pairs[0][1]) == skey(st) and re.search(
            rf"\b{re.escape(no)}\s+{re.escape(pairs[0][1])}\.?\s*(?:,|u\.|und)\s*[☎‡†§‽]?\s*{re.escape(pairs[1][0])}\b", text):
        r["more"] = pairs[1:]      # «2 Klaragr. u. 10 Sperrstr.», im Feld nur die erste
    occ = r["occupation"].strip()
    if occ and not r["heading"] and re.sub(r"[\s\u00ad-]", "", occ).lower() not in flat:
        parts = [p.strip() for p in re.split(r",|;|\sE\.\s", text)]
        best = max(parts, key=lambda p: SequenceMatcher(None, p.rstrip("."), occ.rstrip(".")).ratio())
        if SequenceMatcher(None, best.rstrip("."), occ.rstrip(".")).ratio() >= 0.8:
            r["occupation"] = best
    if occ and r["heading"] and (skey(occ) == skey(r["heading"]) or skey(occ) not in skey(text)):
        r["occupation"] = ""      # Berufsregister: Rubrik statt Beruf


def firm_name(head: str, forename: str) -> tuple[str, str]:
    """Firmenkopf → (Firma, Vorname): «Aug. Engisch & Cie.» → («Engisch & Cie.», «Aug.»)."""
    f = forename.strip(" .,")
    if f and not re.search(r"&|Cie|Söhne|Gebr|fils|Erben", f) and re.match(re.escape(f) + r"\.?\s+[A-ZÄÖÜdv]", head):
        rest = re.sub(r"^" + re.escape(f) + r"\.?\s+", "", head)
        return rest.strip(), head[:len(head) - len(rest)].strip()
    m = re.match(r"((?:[A-ZÄÖÜ][a-zäöü]{0,6}\.\s?)+)(?=[A-ZÄÖÜ][a-zäöüé]{2}|de|von|La)", head)
    return (head[m.end():].strip(), m.group(1).strip()) if m else (head.strip(), "")


def section_of(vol: str, page: int) -> str:
    return next((s for s, a, b in SECTIONS[vol] if a <= page <= b), "")


def convert(vol: str, r: dict, lex: Lexicon, chain: dict) -> list[dict]:
    """Zeilen eines Eintrags (eine je Adresse); chain: Seite → ausgeschriebene Familiennamen der Personen, in Folge."""
    sec = section_of(vol, int(r["page"]))
    text = r["text"].strip()
    surname = join_name(LEAD.sub("", r["surname"]).strip(" ,"))
    if not sec or not surname or (not r["street"].strip() and (SEE.search(text) or NOTICE.search(text) or re.match(r"[EP]\.\s", text))):
        return []
    notes = []
    forename, alliance, civil, relation = (r[k].strip() for k in ("forename", "alliance_name", "civil_status", "civil_status"))
    alliance = join_name(alliance.strip(" -–()"))
    relation = relation if relation.rstrip(".") in ("Sohn", "Vater") else ""
    civil = "" if relation else civil
    head = re.split(r",|\sjetzt\s", LEAD.sub("", text), maxsplit=1)[0].strip()
    dash = r["dash_prefix"] == "1"
    firm = bool(OWNER.search(text))
    if FIRM_HEAD.search(head):
        firm = True
        if not dash and "&" not in surname and re.search(r"&|\bCie\b|\bComp\.|\bfils\b", head) and len(head) < 60:
            surname, forename = firm_name(head, forename)
            alliance = ""
            m = re.search(r",\s*((?:[A-ZÄÖÜ][a-zäöüéè]{0,8}\.\s?)+|[A-ZÄÖÜ][a-zäöüéè]+),\s*\d", text)
            if not forename and m:
                forename = m.group(1).strip()     # Berufsregister: «Grote & Cie., Emil, 20 Spitalstr.»
    elif alliance and " - " in surname:
        surname = surname.split(" - ")[0].strip()
    m = RELATION.search(forename)
    if m:
        relation = relation or m.group(1)
        forename = forename[:m.start()].strip(" ,")
    m = WIDOW.search(forename)
    if m:
        civil = civil or m.group(1)
        forename = WIDOW.sub("", forename).strip(" ,")
    title = r["title"].strip()
    if not dash and not firm and not alliance:
        m = re.fullmatch(r"([A-ZÄÖÜ][a-zäöüéß]{2,})\s?-\s?([A-ZÄÖÜ][\wäöüéèß ]+)", surname)
        if m and (forename or civil):
            surname, alliance = m.group(1), re.sub(r" (?=[a-zäöü])", "", m.group(2))   # «Frey-See ger» ohne Trennung
    if not firm:
        m = re.fullmatch(r"([A-ZÄÖÜ][a-zäöüéèß]+)\(\s*-\s*([^()]+)\)", surname)
        if m:
            surname, alliance = m.group(1), alliance or m.group(2).strip()               # «Guhl(-Bienz)»
        m = GLUED.fullmatch(surname)
        if m and not PREFIX.match(surname) and lex.last[m.group(1)] and lex.first[m.group(2)] > 3 * lex.last[m.group(2)] and not forename.startswith(m.group(2)):
            surname = m.group(1)                                                          # «JeckClemens» ohne Wortabstand
            if not dash:
                forename = f"{m.group(2)} {forename}".strip()
    if not dash:
        chain["alle"][r["page"]].add(surname)
        # Im Einwohnerverzeichnis sind Firmen eingerückt und unterbrechen die Reihe nicht, im Berufsregister stehen sie in ihr
        # («Burckhardt & Cie.» | «— Senn & Cie.»)
        base = re.split(r"\s*&|\s+(?:Cie|Söhne|Comp)\b|-|\s+[A-ZÄÖÜ](?:[a-zäöü]{0,6}\.|\b(?![a-zäöü]))", surname)[0].strip()
        if sec == "berufe" or (not FIRM_HEAD.search(head) and not firm and "'sche" not in surname
                               and (forename or civil or title)):
            chain.setdefault(r["page"], []).append(base)
    if dash:
        seen = chain.setdefault(r["page"], [])
        if seen and surname not in seen and (surname not in chain["alle"][r["page"]] or re.search(r"[&. ]|Gebr|-", surname)):
            base = surname.split("-")[0]
            surname = base if base in seen else seen[-1]
        m = DASH_ALLIANCE.match(text)
        body = DASH.sub("", text)
        w = re.split(r"[\s,]+", body)
        sure = re.match(r"^[^\w(]*[—–]\s*\(?\s*[-–]", text) and len(body.split(",")[0].split()) > 1
        if m and not sure and lex.is_forename(m.group(1)):
            m = None       # «-Emil Rud.»: verlorener Gedankenstrich vor dem Vornamen
            if alliance and lex.is_forename(alliance):
                alliance, forename = "", forename or alliance
        # «-Leopold, Kaufm.», «— -Fritz, Maler»: Auf einen Allianznamen folgt immer ein Vorname; steht das Wort allein, ist es selbst einer
        lone = not forename and not firm and bool(alliance) and "," in body and body.split(",")[0].strip(" -") == alliance \
            and lex.first[alliance] >= 3 and 8 * lex.first[alliance] > lex.last[alliance]
        m = None if lone else m
        rest = skey(text[m.start(1):]) if m else ""
        if m and alliance and rest.startswith(skey(alliance)):
            pass
        elif m and not firm:
            alliance = join_name(m.group(1))
            if forename.startswith(alliance + " "):
                forename = forename[len(alliance):].strip()
        elif re.match(r"gesch\. [A-ZÄÖÜ]", body) and len(w) > 2:
            civil, alliance, forename = "gesch.", w[1], w[2]
        elif len(w) > 1 and lex.is_alliance(w[0], w[1]):
            if alliance != w[0]:
                alliance, forename = w[0], " ".join(x for x in re.split(r",", body)[0].split()[1:]
                                                    if not WIDOW.fullmatch(x) and not TITLES.match(x))
                notes.append("Allianzname ohne Bindestrich")
        elif alliance and lex.is_forename(w[0]) and not m:
            # «— Friedr., Kfm.» unter «Stofer-Eisele»: die Lesung trug den Allianznamen des Haupteintrags weiter
            if lex.is_forename(alliance) and not forename:
                forename = alliance
            alliance = ""
        elif alliance and not forename and (lex.is_forename(alliance) or lone):
            alliance, forename = "", alliance                    # «-Leopold, Kaufm.»: nach dem Namen kommt kein Vorname mehr
        if not alliance and not firm and not civil and not title and forename:
            h = body.split(",")[0].strip()
            g = re.match(r"[-(]*(gesch\.|geb\.)\s+([A-ZÄÖÜ][\wäöüé-]+)\)?\s+(.+)", h)
            p = re.match(r"-?((?:von der|von|de|van)\s[A-ZÄÖÜ][\wäöüé]+)\s+(.+)", h)
            if g:
                civil, alliance, h = g.group(1), g.group(2), g.group(3)
                forename = h
            elif p:
                alliance, h = p.group(1), p.group(2)
                forename = h
            elif h.startswith("Sohn "):
                relation, h = "Sohn", forename
            if h.endswith(" " + forename) and lex.is_forename(h.split()[0]):
                forename = h          # «— M. Elis.»: die Lesung liess den ersten Vornamen weg
    elif firm:
        if not forename:
            m = re.match(r"((?:[A-ZÄÖÜ][\wäöüé]{0,6}\.\s?)+|[A-ZÄÖÜ][a-zäöüé]+)\s+(?=[A-ZÄÖÜ][a-zäöüé])", head)
            if m and "&" not in head and (m.group(1).rstrip().endswith(".") or lex.first[m.group(1)] > 5 * lex.last[m.group(1)]):
                forename = m.group(1).strip()
                if surname == head:
                    surname = head[m.end():]
    if dash and alliance and forename.startswith("-"):
        rest = forename[1:].strip()
        rest = rest[len(alliance):].strip(" ,") if rest.startswith(alliance) else rest     # «-Hug Karl» neben Allianzname Hug
        if not rest:
            rest = DASH_ALLIANCE.sub("", text).split(",")[0].strip()
            rest = re.sub(r"^(?:(?:Dr|Prof|Pfr|Frau|Frl|jur|med|phil|theol)\.?\s+)+", "", WIDOW.sub("", rest).strip())
            rest = "" if re.search(r"\d", rest) else rest
        forename = rest
    m = re.match(r"((?:Dr|Prof|Pfr)\.\s+)+", forename)
    if m:
        title, forename = title or m.group(0).strip(), forename[m.end():]
    occupation = r["occupation"]
    if civil and not re.search(r"W[iw]|gesch|geb|Frau|Frl|led|Vve|Veuve|Mme|pens|sel", civil):
        c = civil.strip(" ()")
        if c.startswith("-"):                                    # «Steib(-Gsell) Mich.»
            alliance = alliance or c.strip("-")
        elif re.search(re.escape(forename) + r",?\s+" + re.escape(c), text) and lex.is_forename(c):
            forename = f"{forename} {c}"                         # «Barb. Magd., Fabrikarb.»
        elif not lex.is_forename(c):
            occupation = occupation.strip() or c                 # «Lister-Turner John, Part.»
        civil = ""
    if title and not TITLES.match(title) and firm:
        forename, title = forename or title, ""
    if alliance and forename.startswith(alliance + " "):
        forename = forename[len(alliance):].strip()      # «Schäfer Anna Kath.» neben Allianzname Schäfer
    surname, alliance = (re.sub(r"äe(?=[a-z])", "ä", x.replace("Häelfinger", "Häfelfinger")) for x in (surname, alliance))      # Ligatur æ («Spænhauer»)
    surname = SURNAME_MISREAD.get(surname, surname)
    johann = lambda st: JOHANNIS.sub("Johann" if int(vol) < 1899 else "Johanns", st.strip(" ,"))
    street, note = lex.street_of(johann(r["street"]))
    note = note or (f"Strasse gelesen «{r['street'].strip(' ,')}»" if JOHANNIS.match(r["street"].strip(" ,")) else "")
    if note:
        notes.append(note)
    phone = int(vol) >= PHONE_FROM and bool(r["phone"].strip() or PHONE_MARK.match(text) or "☎" in text[:4])
    if not phone and PHONES.get(f"{vol}-{sec}-{int(r['page']):03d}-E{int(r['seq']):03d}") == text:
        phone = True
        notes.append("Telefonzeichen ergänzt")
    flags = [f for f in re.split(r"[ ;]+", r["qa_flags"]) if f]
    doubt = bool({"unreadable", "triple", "hyphen"} & set(flags)) or ("street_rare" in flags and not note)
    rec = {
        "entry_id": f"{vol}-{sec}-{int(r['page']):03d}-E{int(r['seq']):03d}", "volume": vol, "page": int(r["page"]),
        "section": sec, "line_from": "", "line_to": "", "entry_type": "firma" if firm else "person", "owner_flag": "",
        "dash_prefix": "1" if dash else "", "surname": surname, "surname_inherited": "1" if dash else "",
        "alliance_name": alliance, "maiden_name": "", "forename": forename, "title": title,
        "civil_status": civil, "relation": relation, "occupation_raw": lex.occupation_of(occupation),
        "origin_raw": r["origin"].strip(), "origin_canton": "", "address_seq": "1", "address_role": "",
        "street_raw": street, "building_no": r["building_no"].strip(" ,."), "building_no_system": "neu", "city_part": "",
        "phone_flag": "1" if phone else "", "heading": r["heading"].strip(" .") if sec == "berufe" else "",
        "parse_method": METHOD, "parse_confidence": "medium" if doubt else "high",
        "residual": "; ".join(notes + ([" ".join(flags)] if flags else [])), "text": text,
    }
    return [rec] + [{**rec, "address_seq": str(i), "street_raw": lex.street_of(johann(st))[0], "building_no": no}
                    for i, (no, st) in enumerate(r["more"], 2)]


def read(vol: str) -> list[dict]:
    """Zeilen eines Bandes; im Berufsregister gilt die letzte Rubrik einer Seite weiter, bis die nächste Seite eine nennt."""
    with gzip.open(SRC / vol / "entries.csv.gz", "rt", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    extra = SRC / vol / "nachtrag.csv"           # am Bild geprüfte Nachträge; ersetzen die Lesung dieser Seiten
    if extra.exists():
        with extra.open(encoding="utf-8") as fh:
            new = list(csv.DictReader(fh))
        pages = {r["page"] for r in new}
        rows = sorted(new + [r for r in rows if r["page"] not in pages], key=lambda r: int(r["page"]))
    last = ""
    for r in rows:
        if section_of(vol, int(r["page"])) == "berufe":
            if r["heading"].strip():
                last = r["heading"]
            r["heading"] = r["heading"].strip() or last
    return rows


def main() -> None:
    vols = {v: read(v) for v in sorted(SECTIONS) if (SRC / v / "entries.csv.gz").exists()}
    lex = Lexicon(vols)
    print(f"{len(vols)} Bände, {len(lex.street)} Strassenformen, davon {len(lex.fix)} als verlesen erkannt")
    for vol, rows in vols.items():
        if vol in HOLD:
            continue
        chain: dict = {"alle": defaultdict(set)}
        out = [x for r in rows for x in convert(vol, r, lex, chain)]
        for name, sec in (("entries", "einwohner"), ("berufe", "berufe")):
            part = [x for x in out if x["section"] == sec]
            with (CSV_DIR / f"04_{name}_{vol}.csv").open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, FIELDS, lineterminator="\n")
                w.writeheader()
                w.writerows(part)
        c = Counter(x["section"] for x in out)
        print(vol, f"Einwohner {c['einwohner']}, Berufe {c['berufe']}, weggelassen {len(rows) - len({x['entry_id'] for x in out})}, "
                   f"Telefon {sum(x['phone_flag'] == '1' for x in out)}, Firmen {sum(x['entry_type'] == 'firma' for x in out)}")


if __name__ == "__main__":
    sys.exit(main())
