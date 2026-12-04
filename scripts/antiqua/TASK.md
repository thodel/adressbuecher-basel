# Auftrag: gelesene Basler Antiqua-Bände übernehmen

**Erledigt am 4.12.2026:** Alle Bände 1877–1914 sind übernommen. Die Anleitung bleibt für spätere Nachlesungen.

Anleitung für den geplanten Claude-Auftrag (1908–1914). Auf tei liest `bs_weekly.py` (cron in
`/home/dh/adressbuch_qwen/weekly_basel`) einen Band nach dem anderen mit qwen3.8, rund 6 Stunden je Band. Zeiten in MEZ.

## Regeln

- Nur mit Pfad committen, nie `git add -A`. Vor jedem Push den Stand in einem sauberen Klon prüfen (Tests, `04_antiqua.py`
  erzeugt dieselben CSV, Seite baut). Commits enden mit `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Keine Seitenbilder ins Repo. Keine Schlüssel ausgeben. Auf tei nichts ändern ausser eigenen Dateien in `/tmp`.
- Ein Band unter 80 % voll korrekt wird nicht übernommen: in `HOLD` (`scripts/04_antiqua.py`) eintragen und melden.
  Ausnahmen entscheidet nur Tobias (bisher 1900 mit 78 %).
- `data/csv/04_*_<Jahr>.csv` nur über `scripts/04_antiqua.py` ändern. Der Wortschatz kommt aus allen Bänden, darum ändern
  sich mit einem neuen Band auch in älteren einzelne Strassen und Berufe; das ist gewollt.

## Schritte

1. **Stand:** `ssh dh@tei.dh.unibe.ch 'cat ~/adressbuch_qwen/weekly_basel/state.json'`. Zu übernehmen: Bände mit Status
   `gelesen`, die nicht in `data/qwen/sections.csv` stehen. Nichts da: kurz melden und enden.
2. **Holen:** `~/adressbuch_qwen/full/basel<Jahr>/{entries.csv,pages.csv}` nach `data/qwen/<Jahr>/`, `entries.csv` mit
   `gzip -9n` packen. Bereiche (`sections` aus `state.json`) als zwei Zeilen in `sections.csv`. Die Ränder am Bild prüfen:
   erste und letzte Seite von Einwohnern und Berufen (Titel, letzter Name mit Z).
   `state.json` setzt den Anfang der Berufe oft einige Bilder zu spät: Er ist dort, wo «Verzeichnis der Einwohner nach ihren
   Geschäften und Gewerben» gedruckt steht (Acetylengas-Apparate, Advokaten), nicht erst bei den Agenturen. Nachträge, Behörden und
   Anzeigen vor «Alphabetisches Verzeichnis» gehören nicht zu den Einwohnern.
3. `python3 scripts/04_antiqua.py`; `python3 -m unittest discover -s tests`. Einwohner, Berufe, Telefon und Firmen müssen zum
   Vorjahr passen (README-Tabelle); sonst zuerst die Ursache suchen.
4. **Stichprobe:** `scripts/antiqua/ziehen.py` (`--n 40`), `ziehung.json` nach tei, dort `bogen.py`, Bögen holen, jeden Eintrag
   Buchstabe für Buchstabe am Bild beurteilen. Voll korrekt: Familienname, Allianzname, Vorname, Titel/Stand, Beruf, Strasse,
   Nummer und Telefonzeichen (⌇ vor dem Namen) wie gedruckt. Kein Fehler: Schlusspunkt, Leerzeichen, aufgelöste Trennung,
   Ligatur æ/ä, leerer Beruf bei gefüllter Rubrik. Nicht im Ausschnitt: «nicht sichtbar», zählt nicht. Ergebnisse an
   `data/review/antiqua.csv` anhängen.
   Systematische Fehler als Regel mit Test beheben (Gegentest: ohne Regel scheitert er). Danach zählt nur eine frische Ziehung
   (`--zug 2`, 40 Einträge), und nur eine; keine dritte, um die Schwelle doch noch zu erreichen.
5. README-Tabelle und Jahreszahlen nachführen (Kopf, `scripts/site_nav.py` «Basel 1841–…»), Commit, sauberer Klon, Push, Pages
   abwarten, Seite im neuen Band prüfen (Suche und Kontrollseite).
6. **Vernetzte Schweiz** (einmal, nach allen Bänden des Laufs): in `config/sources.toml` beim Eintrag `basel` Commit, `volume_urls`
   (aus `data/qwen/queue.csv`) und je Band zwei Dateien ergänzen, ganze Kette, Zahlen in `docs/einheiten.md`, Tests, sauberer
   Klon, Push. Dateien über 90 MB in `data/norm/` oder `links/` melden, bevor gepusht wird (Grenze GitHub 100 MB).
