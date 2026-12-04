# Antiqua-Bände 1877–1914: Lesung und Korrekturen auf tei

Kopie der Skripte, die auf tei (`~/adressbuch_qwen/`) laufen. Stand 4.12.2026. Pfade und Schlüssel liegen dort; hier
stehen sie, damit nachvollziehbar ist, wie `data/qwen/<Jahr>/entries.csv.gz` entstanden ist. `bs_weekly.py` und
`collect.py` liegen in `scripts/fraktur/`.

1. `bs_weekly.py`: ordnet die Seiten den Teilen zu und liest jeden Band mit qwen3.8, höchstens zweimal je Seite.
2. `bs_nachlese.py`: liest Seiten nach, die ohne Schlusszeile blieben (`collect.py` verwirft sie), mit anderer Bildbreite,
   dazu Nachträge zwischen und nach den Teilen. Bleibt die Schlusszeile wieder aus, gilt die vollständigste Lesung; ihre
   Einträge tragen `no_end` in `qa_flags`. 4.12.2026: 145 Seiten, 35 davon mit `no_end`.
3. `collect.py --fix-allianz` (`basel_allianz.py`, Tests in `tests/test_basel_allianz.py`): Allianznamen in Folgeeinträgen
   ergänzt (`alliance_dash`, 30 775), falsche ersetzt (`alliance_korr`, 7117) oder geleert (`alliance_leer`, 9305).
4. `bereinigen.py`: einmalig, 4.12.2026. 629 Zeilen entfernt, die keine Einträge sind (Anzeigen, Behörden und Strassen von
   Riehen, Rand der Nachbarseite, Hinweise). Die Seiten stehen im Skript. `data/qwen/` (Commit ad331cc) ist älter als dieser
   Schritt: 1908 Bild 360 und 1910 Bild 280 enthalten dort noch Zeilen vom Rand der Nachbarseite.

Die Lesungen vor jeder Änderung liegen auf tei und auf dem Forschungsspeicher in `full/basel<Jahr>/korrektur/`.

`TASK.md`, `ziehen.py` und `bogen.py` gehören zur Übernahme ins Repo und zur Stichprobe am Seitenbild.
