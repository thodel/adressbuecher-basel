# Fraktur-Bände 1865, 1868, 1870, 1874: Gemini-Lesung

Kopie der Pipeline, die auf tei (`~/adressbuch_qwen/`) läuft. Stand 28.11.2026
(`bs_weekly.py` und `collect.py`: 4.12.2026; die neuen Optionen betreffen nur die Antiqua-Bände, siehe `scripts/antiqua/`). Die Skripte setzen die Pfade dort
voraus: die Quell-PDFs auf dem Forschungsspeicher und den Schlüssel in einer Umgebungsdatei auf tei. Hier liegen
sie, damit nachvollziehbar ist, wie die Daten entstanden sind.

- `bs_weekly.py`: Seitenquelle (PDF → JPEG), Seitenzuordnung mit qwen3.8. Der Antiqua-Lauf 1877–1914 nutzt es ebenfalls.
- `bs_gemini.py`: liest jede Seite mit Gemini 3.5 Flash (Prompt v2, 1600 px), mit Kostengrenze. Danach
  `collect.py --alliance-eq --fix-tz` (bei einem Berufsteil zusätzlich `--carry-heading`).
- `collect.py`: Seiten-JSONL → `entries.csv`. `basel_tz.py` (in `scripts/`) muss daneben liegen.
- `fix_1874.py`: Einzelkorrekturen nach den Stichproben (Bild 191, 201, 208, 220, Teilgrenze).
- `probe_prompt.py`: liest einzelne Seiten zur Probe, ohne die Ergebnisse zu überschreiben.

Ergebnisse: `data/atr/basel-fraktur-v2/basel<Band>_entries.csv`. Ins Schema von 04_entries bringt sie
`scripts/04_fraktur.py`. Stichproben am Seitenbild: `data/review/weekly_1874*.csv`, `data/review/fraktur_1865_1870.csv`.
Kosten Prompt v2: 48,46 $ für alle vier Bände.
