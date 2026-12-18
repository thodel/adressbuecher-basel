# adressbuecher-basel

Auswertung der Adressbücher der Stadt Basel 1841–1914 (Staatsarchiv Basel-Stadt, STA H 43, gemeinfrei).

Nebengeleis zu [adressbuecher-aarau](https://github.com/thodel/adressbuecher-aarau) mit
derselben Methode und demselben CSV-Schema (`docs/schema.md`), damit beide Korpora
später in einen Graphen (CIDOC-CRM 7.1.3 + SDHSS) zusammengeführt werden können. Das
Tooling (ATR, Vokabular-Register, Graph-Bauer) kommt aus
[agentic_historian](https://github.com/thodel/agentic_historian).

Der Plan mit Befund, Pipeline und Abnahmekriterien steht in [PLAN.md](PLAN.md).

Suche über alle Bände (Liste, Karte, Facetten, Zeitstrahl) mit Seite je Eintrag: https://thodel.github.io/adressbuecher-basel/
(`scripts/89_suche.py` mit dem gemeinsamen `scripts/site_search.py`; `make suche` baut alles nach `_site/`) ·
Korrekturmodus (Kontrollseite der Datensätze: Flagging, Analysen, Telefonbuch): https://thodel.github.io/adressbuecher-basel/korrektur/ ·
Karte (Gebäude und Strassen): https://thodel.github.io/adressbuecher-basel/karte.html

Schwesterprojekt Aarau: Kontrollseite https://thodel.github.io/adressbuecher-aarau/ ·
Karte https://thodel.github.io/adressbuecher-aarau/karte.html ·
Repo https://github.com/thodel/adressbuecher-aarau

## Normdaten und Prüfung am HLS-Artikel

`data/csv/10_authority_links.csv` verknüpft Einträge mit Wikidata, HLS, GND und Metagrid. `11_authorities.py` schlägt für 1841, 1850 und 1862 vor;
seit 17.12.2026 hat jeder Eintrag mit HLS-Nummer ein eigenes Urteil nach dem HLS-Artikel, und die Bände 1865–1914 sind dazugekommen (`data/csv/34_hls_entries.csv`, `scripts/83_geprueft.py`).

- **Ergebnis:** 6516 Einträge von 599 Personen belegt (6411 «bestätigt», 105 «plausibel»), davon 527 Personen in Bänden ab 1865. Alle belegten Einträge
  tragen die Stufe «wahrscheinlich»; das Urteil mit Grund steht in `hls_check`. 1137 Einträge sind «verworfen»: Namensvettern, zum grossen Teil per Regel erkannt (der Artikel nennt Basel nicht, anderer Vorname, andere Ehefrau).
- **Weg:** Kandidaten aus HLS-Personen und Wikidata nach Name, Lebensdaten und Allianzname; die Einträge aller Bände sind vorher nach Name, Beruf und Adresse
  gruppiert. 287 Personen (3979 Einträge) hat eine Regel am Artikeltext zugeordnet (Ehefrau = Allianzname, dazu Vorname und Beruf; diese Artikel sind nicht einzeln gelesen), 341 sind am Artikel einzeln beurteilt, 89 mit abweichender
  Schreibung des Allianznamens oder vielen Gruppen in einem Nachtrag.
- **Urteil je Eintrag statt je Person:** `32_hls_check.csv` (1841–1862) sagte nur, dass jemand in Basel lebte. Dadurch trugen auch Namensvettern «bestätigt», etwa der
  Tuchscherer Bachofen den Altertumsforscher. Über 100 solche Verknüpfungen sind jetzt «verworfen».
- **Gegenprobe:** 40 zufällig gezogene Zuordnungen, alle 40 richtig. Die Stichprobe findet seltene Fehler aber nicht: Eine gezielte Suche nach Vater und Sohn mit gleichem Namen
  (Sprung in Beruf, Adresse oder Allianzname) fand danach bei vier Personen Einträge des Vaters oder Sohns (Mangold, Paravicini, Clavel, Kurz); sie sind verworfen, ein fünfter Fall (Reber) ist nur noch «plausibel».
- **Grenzen:** Die Urteile stammen von Claude, nicht von Fachleuten. Fehlen können Personen, deren HLS-Artikel keine Ehefrau nennt und deren Name häufig ist. Verknüpfungen
  mit Wikidata ohne HLS-Nummer sind weiterhin ungeprüft und stehen nur in den Bänden 1841–1862. In Basel trägt ein Verheirateter fast immer den Allianznamen; ein Eintrag gleichen Namens ohne
  Allianznamen an derselben Adresse ist meist ein lediger Sohn.

## Bände ab 1865

Die Startseite zeigt seit 02.12.2026 alle übernommenen Bände. 1841, 1850 und 1862 haben dazu Häuser und Bewohner; ab 1865
gibt es nur das Einwohner- und Firmenverzeichnis und (1874, ab 1877) das Berufsregister.

- **1865, 1868, 1870, 1874** (Fraktur, gemini-3.5-flash): `scripts/04_fraktur.py`, `data/csv/04_*_fraktur.csv`.
- **Ab 1877** (Antiqua, qwen3.8-27b, gelesen auf tei, Issue #4): `data/qwen/<Jahr>/entries.csv.gz` ist die Lesung,
  `data/qwen/sections.csv` die Bildbereiche je Teil. `scripts/04_antiqua.py` schreibt `data/csv/04_entries_<Jahr>.csv` und
  `04_berufe_<Jahr>.csv`. Es berichtigt nur, was aus der gelesenen Zeile, dem Satz oder dem Wortschatz aller Bände folgt
  (Telefonzeichen, zerrissene Wörter, verlesene Strassen, vererbte Familien- und Allianznamen, Firmen, mehrere Adressen,
  Rubriken über den Seitenwechsel; Liste im Kopf des Skripts). Die gelesene Zeile bleibt in `text`.
- **Stichproben am Seitenbild** (`data/review/antiqua.csv`; voll korrekt heisst alle Felder Buchstabe für Buchstabe, dazu das
  Telefonzeichen; beurteilt von Claude an Bildausschnitten, Einträge ausserhalb des Ausschnitts nicht gezählt). Ziehung 1: je
  20 Einträge vor den letzten Regeln. Ziehung 2: je 40 frische Einträge der Bände, die in Ziehung 1 unter 80 % lagen, nach den
  letzten Regeln. Ab 1908 gleich 40 je Band in Ziehung 1, nach den letzten Regeln. Schwelle zur Übernahme: 80 %.
- **1900 liegt unter der Schwelle** (Ziehung 2: 31 von 40, 78 %) und ist auf Entscheid von Tobias vom 02.12.2026 trotzdem
  übernommen: Etwa jeder fünfte Eintrag hat einen Fehler in mindestens einem Feld.
- **Bekannte Lücke:** Rund 3 % der Einträge (1908–1910 in der Stichprobe 6 von 119) tragen im Druck ein Telefonzeichen, das qwen gar nicht gelesen hat; `phone_flag` ist
  also nicht vollständig (18 386 Zeichen sind aus den Nachbarbänden ergänzt, unten). Strassen der Bände ab 1865 sind nur auf der Karte, wenn ihre Schreibung 1841–1862 vorkommt.
- **Grenze zum Berufsregister:** In 15 Bänden (1880, 1883, 1888, 1889, 1891–1893, 1897–1899, 1903–1907) zählten bis 03.12.2026 die
  ersten 1–8 Seiten des Berufsregisters (Advokaten, Aerzte, Agenturen …) zu den Einwohnern, rund 4500 Einträge ohne Rubrik. Berichtigt;
  die Titelseite ist in allen Bänden am Bild geprüft (`tests/test_antiqua.py`). Die `entry_id` dieser Einträge heisst jetzt `…-berufe-…`.
- **Nachlese (04.12.2026):** 99 Seiten der Bände 1897–1910, deren Lesung ohne Schlusszeile geendet hatte und die deshalb ganz fehlten, und die Nachträge
  1907 (Bild 741–745) und 1909 (Bild 702/703), zusammen 106 Seiten, sind nachgelesen: rund 7650 Einträge. 26 Seiten endeten auch beim zweiten Mal ohne Schlusszeile; sie reichen
  trotzdem bis zum Anschluss an die nächste Seite (`residual`: «no_end»). Stichprobe am Seitenbild 37 von 39 voll korrekt, davon 14 von 15 auf Seiten ohne
  Schlusszeile (`data/review/antiqua.csv`, Ziehung «Nachlese»). 1901 Bild 531: die linke Spalte, die qwen auch beim zweiten Mal ausliess, ist vom Bild
  abgeschrieben (`data/qwen/1901/nachtrag.csv`, 38 Einträge).
- **Allianznamen (04.12.2026):** In Folgezeilen («— -Meyer Karl», «— (Wildi) Hch.») fehlte der Allianzname in der Lesung oft im Feld, oder es stand dort der
  des Haupteintrags. `scripts/antiqua/basel_allianz.py` (auf tei als `collect.py --fix-allianz`) setzt ihn aus der gelesenen Zeile. `04_antiqua.py` tat das für
  die meisten schon selbst; in den fertigen Daten sind dadurch 589 Allianznamen ergänzt, 76 ersetzt und 590 falsch geerbte geleert, dazu 930 Vornamen bereinigt. `residual`
  nennt «alliance_dash», «alliance_korr» oder «alliance_leer» für alles, was in der Lesung geändert wurde.
- **Meldungen in den Nachträgen** ohne Adresse («ist erloschen», «erteilt P. an …») sind keine Einträge und fallen seit 04.12.2026 in allen Bänden weg (205 Zeilen).
- **Nachträge 1910:** Die Nachträge 1910 (Bild 22/23, «Nachträge und Aenderungen während
  des Druckes») stehen seit 03.12.2026 in `data/qwen/1910/nachtrag.csv`: 103 Einträge, jede Zeile am Seitenbild geprüft und wo nötig
  berichtigt (`residual` nennt «nachtrag»). Wer umgezogen ist, steht darum 1910 zweimal, mit alter und neuer Adresse. Meldungen ohne
  Adresse («ist erloschen», Prokura) und der Bankrat der Kantonalbank auf Bild 23 fehlen.

- **1911–1914** sind seit 04.12.2026 übernommen. 1911 war zurückgestellt (29 von 37, dann 29 von 40; 9 der 19 Fehler waren allein fehlende Telefonzeichen).
  Mit dem Band 1912 als Nachbar liessen sich die Zeichen ergänzen, und auf Entscheid von Tobias gab es eine dritte Ziehung: 32 von 37. 1914 bestand in der zweiten
  Ziehung (33 von 39). Nach dem Z der Stadt folgen eigene Verzeichnisse der Gemeinden Riehen und Bettingen; sie sind gelesen (in `data/qwen/`), aber nicht umgewandelt.
  Die Nachträge vor dem Verzeichnis gehören dazu (1911 Bild 22/23, 1912 Bild 24/25, 1913 Bild 26, 1914 Bild 24/25); jene von 1911 sind am Bild geprüft, die übrigen nur gelesen.
- **Systematische Verlesungen** (04.12.2026, gefunden im Jahresvergleich, am Seitenbild bestätigt, berichtigt in allen Bänden): «Johannisring», «Johannisvorst.» sind immer
  «Johannsring», «Johannsvorst.» (bis 1898 «Johannvorst.»); «Hünigerstr.» → «Hüningerstr.», «Bärswilerstr.» → «Bärschwilerstr.», «Rüttimeyerstr.» → «Rütimeyerstr.»,
  «Metzgerstr.» → «Metzerstr.», «Kemptserweg» → «Kembserweg» und weitere (`MISREAD`); im Beruf «Feger» → «Ferger». «— Leopold, Kaufm.» ist ein Vorname, kein Allianzname.
- **Letzte Seite des Berufsregisters:** 1895 (Bild 505) und 1909 (Bild 811) fehlte sie, zusammen 5 Einträge; am Bild gelesen in
  `data/qwen/<Jahr>/nachtrag.csv`.
- **Prüfung auf Lesefehler** (`scripts/70_jahresvergleich.py`, rund 1 Minute): Die Einträge ändern sich von Jahr zu Jahr kaum. Das Skript
  verkettet dieselbe Person über die Bände und meldet, was nicht dazu passt; die Regeln stehen im Kopf. Ergebnis (04.12.2026, Bände
  1877–1914): `data/review/jahresvergleich.csv.gz` (je Verdacht eine Zeile mit der Form der Nachbarbände) und
  `jahresvergleich_baende.csv` (Zahlen je Band). Es wird nichts berichtigt.
  - 1 192 327 von 1 343 322 Einträgen (88 %) haben mindestens zwei Vergleichsstellen; 21 980 (2 %) sind stark verdächtig. Vor den Berichtigungen vom 03.12. waren es
    44 800, darunter 14 000 fehlende Telefonzeichen (nächster Punkt): Die häufigsten so gefundenen Strassen («Steinenvorstr.» → «Steinenvorst.», «Ochseg.» → «Ochseng.», «Johanningweg» →
    «Johannringweg») berichtigt `04_antiqua.py` jetzt (`MISREAD`, `VORSTR`), dazu Trennstriche im Strassennamen («Alban-vorst.»).
  - **Telefonzeichen ergänzt** (Entscheid von Tobias, 03.12.2026): 18 386 Einträge haben im Band davor und danach ein Telefonzeichen und in
    mindestens einem der beiden Nachbarbände, hier aber las qwen keines. `phone_flag` ist dort gesetzt, `residual` nennt «Telefonzeichen
    ergänzt»; die Liste steht in `data/qwen/telefon_ergaenzt.csv`. Am Seitenbild 42 von 43 richtig. Als Beleg zählen nur gelesene Zeichen. Im
    letzten Band (1914) muss das Zeichen im Band davor und in einem weiteren der drei Bände davor stehen, an der gleichen Adresse: 809 Einträge, am Bild 26 von 29 richtig. Nach neuen oder nachgelesenen Bänden: `04_antiqua.py`,
    `70_jahresvergleich.py`, `04_antiqua.py`.
  - **Trefferquote am Seitenbild** (`jahresvergleich_stichprobe.csv`, 146 Fälle, beurteilt von Claude; ohne die nicht sichtbaren):
    Stufe stark: einzelne Form 10 von 11, verlesenes Wort 11 von 11. Stufe mittel: Telefonzeichen 5 von 7,
    Familienname 5 von 7. Stufe schwach: Mehrheit 4 von 8, weggelassene Buchstaben 5 von 10, Nummer 4 von 8. Der Fehler stimmt dann, die
    Form der Nachbarn nicht immer («Scharner» → «Scharer», Druck «Scharrer»).
  - **Wie viel sie findet:** von den am Bild beurteilten Einträgen (`antiqua.csv`, daran sind die Regeln eingestellt) 35 von 79
    Lesefehlern und 17 von 27 fehlenden Telefonzeichen (vor diesen Berichtigungen); 12 von 749 voll korrekten schlagen falsch an. Unentdeckt bleibt, was alle Bände
    gleich verlesen haben.
  - **Fehlende Seiten:** Vor der Nachlese gab es 96 Stellen, nach denen mindestens 10 Einträge fehlen, jetzt noch drei: Im Band 1904 fehlen im Scan die
    gedruckten Seiten 76/77 (Bürgin bis Burckhardt, zwischen Bild 84 und 85; nicht nachlesbar), und zweimal ist es Fehlalarm (1906 Bild 175 und 1909 Bild 199,
    «Gesellschaft …», verschieden zerlegt). Einzelne fehlende Einträge (Stufe schwach)
    sind meist echt weg.

| Band | Einwohner und Firmen | Berufsregister | Ziehung 1 | Ziehung 2 |
|---|---|---|---|---|
| 1877 | 14228 | 3621 | 15/18 |  |
| 1880 | 16542 | 4551 | 16/18 |  |
| 1883 | 18183 | 5009 | 16/19 |  |
| 1884 | 19270 | 5075 | 16/20 |  |
| 1885 | 20117 | 5231 | 15/20 | 37/39 |
| 1886 | 22104 | 5313 | 18/19 |  |
| 1887 | 22977 | 5265 | 19/20 |  |
| 1888 | 22442 | 5220 | 16/19 |  |
| 1889 | 23094 | 5293 | 18/19 |  |
| 1890 | 24087 | 5508 | 16/20 |  |
| 1891 | 24772 | 5566 | 17/20 |  |
| 1892 | 25814 | 5595 | 16/19 |  |
| 1893 | 27090 | 5766 | 15/20 | 32/39 |
| 1894 | 27996 | 5992 | 19/20 |  |
| 1895 | 28766 | 6176 | 15/20 | 36/39 |
| 1896 | 29843 | 6286 | 14/18 | 36/38 |
| 1897 | 31025 | 6445 | 17/19 |  |
| 1898 | 32523 | 6723 | 17/20 |  |
| 1899 | 34061 | 6775 | 13/19 | 35/38 |
| 1900 | 36115 | 7024 | 11/18 | 31/40 |
| 1901 | 37380 | 7134 | 20/20 |  |
| 1902 | 38766 | 7221 | 18/20 |  |
| 1903 | 39738 | 7365 | 18/19 |  |
| 1904 | 40740 | 7650 | 18/20 |  |
| 1905 | 41421 | 7800 | 15/18 |  |
| 1906 | 42208 | 7873 | 17/19 |  |
| 1907 | 43458 | 7988 | 18/20 |  |
| 1908 | 44709 | 8130 | 33/40 |  |
| 1909 | 45839 | 8411 | 32/39 |  |
| 1910 | 46525 | 8562 | 34/40 |  |
| 1911 | 47751 | 8684 | 29/37 | 29/40, dritte 32/37 |
| 1912 | 48841 | 8980 | 35/40 |  |
| 1913 | 49980 | 9478 | 31/36 |  |
| 1914 | 51392 | 9625 | 29/39 | 33/39 |

Neuen Band übernehmen: Lesung nach `data/qwen/<Jahr>/`, Bereiche in `sections.csv`, `python3 scripts/04_antiqua.py`, Stichprobe,
Zeile in dieser Tabelle. Die Kontrollseite bettet 1841–1862 ein und lädt die übrigen Bände (`korrektur/data/*.json.gz`) beim Wählen.

## Betrieb

- ATR läuft über den Server `tei` (SSH-Alias in `~/.ssh/config`, oder `TEI_SSH=user@host`); die
  Läufe werden über den MCP-ATR-Server von agentic_historian gestartet (siehe PLAN.md, Welle 1).
- `make fullrun-fetch fullrun-lines fullrun-parse geo geojson erstblick karte` holt fertige Läufe, parst alle
  Abschnitte, verortet die Gebäude über das HGB und baut die Kontrollseite `web/index.html`;
  GitHub Pages baut sie bei jedem Push, der `data/csv/` oder `data/review/` berührt, unter `korrektur/`; die Startseite ist die Suche.
- Flags von der Kontrollseite: CSV exportieren, `make flags-merge FILE=…`, committen.
- Abnahme des Parsers: `make abnahme` vergleicht die Parser-Ausgabe der GT-Seiten mit den
  handgeprüften Gold-Tabellen in `data/gt/entries_*.csv`, `buildings_*.csv`, `residents_*.csv`.
- `make zuzuege` (`scripts/60_zuzuege.py`): Personen 1841 → 1850 → 1862 über die alte Hausnummer verknüpfen, Zuzüge
  je Band → `data/csv/60_zuzuege.csv`, `60_zuzuege_stats.csv` (PLAN.md, Abschnitt 7). Gross- und Kleinbasel haben
  1841/1850 je eigene Nummern (Kleinbasel 1–439); verglichen wird darum im selben Nummernkreis («K:46»).
- `make wohnorte` (`scripts/61_wohnorte.py`, Issue #1): je Person, ob sie im nächsten Band im selben Haus steht, umgezogen
  ist oder fehlt → `data/csv/61_wohnorte.csv`, `61_wohnorte_stats.csv`. Stand 12.12.2026:

  | | Personen | wieder gefunden | im selben Haus | umgezogen | davon unabhängig belegt | Anteil im Haus |
  |---|---|---|---|---|---|---|
  | 1841 → 1850 | 3 470 | 910 | 588 | 128 | 484 | 74 % |
  | 1850 → 1862 | 2 826 | 436 | 269 | 160 | 325 | 51 % |

  Eigentümer (Familienname unter den Eigentümern des eigenen Hauses im Nummernbuch, auch Angehörige) bleiben zu 87 %
  (1841 → 1850) und 59 % (1850 → 1862), Nicht-Eigentümer zu 47 % und 22 %. Die alten Nummern blieben 1841 → 1850 stabil:
  derselbe Eigentümer steht in 828 von 941 Fällen unter derselben Nummer, kein Abschnitt verschoben. Über die
  HGB-Dossiers (Spalte `dossier`) stimmt der Befund in 98,7 % der Paare; die 16 Abweichungen sind Nachbarhäuser in einem
  Dossier, ein Zahlendreher und Teilhäuser. «1058 u. 1059» zählt beide Nummern. Darstellung im Reiter Analysen.

  «Anteil im Haus» rechnet nur mit Paaren, die auch ohne die Hausnummer verknüpft wären (gleicher Allianzname oder
  Beruf); die Hausnummer ist selbst ein Beleg der Verknüpfung und bevorzugt sonst die Bleibenden. «Nicht wieder
  gefunden» ist kein Wegzug: 1850 nennt nur Haushaltsvorstände und keine Bänne, dazu kommen Tod, Heirat und
  verpasste Verknüpfungen (Vornamen oft nur als Initiale, Beruf gewechselt). Die Stichprobe der Umzüge ist am Text
  durchgesehen, nicht am Bild; Lesefehler in der Hausnummer («343 und 344» → «313-44») erscheinen als Umzug.
- `web/baende/<Band>.csv.gz` (`scripts/81_baende.py` schreibt `web/baende.csv`, nicht im Repo; `90_erstblick.py` packt sie je Band,
  wenn die .csv neuer ist): dieselbe Person in den anderen Bänden (Spalte «Andere Bände», auf der Eintragsseite «In anderen Bänden»).
  Seit 18.12.2026 alle 41 Bände 1841–1914 (vorher nur 1841–1862), geprüft mit `scripts/baende_netz.py` wie in Zürich (braucht numpy und
  rund 7 GB Speicher; auf idhefix `--prozesse 24`, 3 Min.): 16,7 Mio. Verweise. Widersprechende Allianznamen 5,4 % → 2,7 %, 98,4 % der
  richtigen bleiben (`81_baende.py --blind`); an HLS-geprüften Personen 545 von 88 404 falsch (0,6 %). Bekannt: Ehefrau oder Witwe unter
  dem Namen des Mannes («A. M., Hebamme») hängt mit der Initiale als «möglich» am Mann. Die Kontrollseite lädt die Verweise mit dem Band
  (`data/<Band>-andere.json.gz`).
- Spalte «Karte damals»: historische Karte des Jahres bei swisstopo (Zeitreise; vor 1870 die Dufourkarte) am Haus nach
  `05_buildings_geo.csv` (HGB), sonst am Mittelpunkt der Strasse.
