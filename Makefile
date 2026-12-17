PY ?= .venv/bin/python
SRC_DIR ?= $(HOME)/Documents/Adressbuecher_Basel

.PHONY: venv pages
venv:
	uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt

pages:  ## Seitenbilder byteidentisch übernehmen und 00_volumes.csv / 01_pages.csv anlegen
	$(PY) scripts/01_render_pages.py --src-dir "$(SRC_DIR)" --out data/pages --csv data/csv

RUN ?= basel-probe-gemini-v1
.PHONY: atr-fetch atr-lines
atr-fetch:  ## Ergebnisse eines ATR-Laufs von tei holen (RUN=...)
	$(PY) scripts/02_atr_batch.py fetch --run $(RUN)

atr-lines:  ## 02_lines.csv aus den geholten Läufen bauen (RUN=...)
	$(PY) scripts/02_atr_batch.py lines --run $(RUN)

PROBERUNS = basel-probe-gemini-v1 basel-probe-gpustack-v1
.PHONY: probe-fetch probe-compare
probe-fetch:  ## alle Probe-Läufe holen
	for r in $(PROBERUNS); do $(PY) scripts/02_atr_batch.py fetch --run $$r; done

probe-compare:  ## Abweichung je Leserpaar und CER gegen data/gt
	$(PY) scripts/03_compare_readers.py $(foreach r,$(PROBERUNS),--run $(r)) --gt data/gt

FULLRUNS = basel-gemini-v1 basel-qwen3vl30b-v1
.PHONY: fullrun-fetch fullrun-lines fullrun-parse probe-parse
fullrun-fetch:  ## alle Volllauf-Ergebnisse von tei holen
	for r in $(FULLRUNS); do $(PY) scripts/02_atr_batch.py fetch --run $$r; done

fullrun-lines:  ## 02_lines.csv aus allen Volllauf-Lesungen
	$(PY) scripts/02_atr_batch.py lines $(foreach r,$(FULLRUNS),--run $(r))

fullrun-parse:  ## Welle 2: Einträge und Gebäude aus dem Hauptleser → 04_entries.csv, 05_buildings.csv, 05_residents.csv
	$(PY) scripts/04_parse.py --run basel-gemini-v1 --reader gemini-3.8-flash --section einwohner --out data/csv/04_entries.csv
	$(PY) scripts/04_parse.py --run basel-gemini-v1 --reader gemini-3.8-flash --section berufe --out data/csv/04_berufe.csv
	$(PY) scripts/05_buildings.py --run basel-gemini-v1 --reader gemini-3.8-flash --out-buildings data/csv/05_buildings.csv --out-residents data/csv/05_residents.csv

probe-parse:  ## Welle 2 auf den Probeseiten
	$(PY) scripts/04_parse.py --run basel-probe-gemini-v1 --reader gemini-3.8-flash --section einwohner --out data/csv/04_entries_probe.csv
	$(PY) scripts/05_buildings.py --run basel-probe-gemini-v1 --reader gemini-3.8-flash --out-buildings data/csv/05_buildings_probe.csv --out-residents data/csv/05_residents_probe.csv

.PHONY: zuzuege
zuzuege:  ## Personen 1841 → 1850 → 1862 verknüpfen, Zuzüge zählen → 60_zuzuege.csv, 60_zuzuege_stats.csv
	$(PY) scripts/60_zuzuege.py

.PHONY: wohnorte
wohnorte: zuzuege  ## Wer bleibt im Haus, wer zieht um, wer verschwindet (1841 → 1850 → 1862) → 61_wohnorte*.csv
	$(PY) scripts/61_wohnorte.py

.PHONY: geo
geo:  ## Gebäude über das HGB verorten → 05_buildings_geo.csv
	$(PY) scripts/10_geo_hgb.py --buildings data/csv/05_buildings.csv --out data/csv/05_buildings_geo.csv

.PHONY: erstblick flags-merge abnahme
erstblick:  ## Kontrollseite aus den Welle-2-CSV (OUT=...)
	$(PY) scripts/90_erstblick.py --out $(or $(OUT),web/index.html)

.PHONY: suche
suche:  ## Startseite mit Suche über alle Bände + Eintragsseiten + Korrekturmodus nach _site/ (wie Pages)
	$(PY) scripts/90_erstblick.py --out _site/korrektur/index.html
	$(PY) scripts/92_karte.py --out _site/karte.html
	$(PY) scripts/89_suche.py --out _site

flags-merge:  ## exportierte Flags einmischen (FILE=...)
	$(PY) scripts/91_merge_flags.py $(FILE)

ABNAHME = /tmp/abnahme
abnahme:  ## Parser auf GT-Text und Gemini-Lesung der GT-Seiten gegen die Gold-Tabellen
	mkdir -p $(ABNAHME)
	for k in 1841_p110 1850_p120 1862_p355; do v=$${k%_p*}; p=$$((10#$${k#*_p})); \
	  $(PY) scripts/04_parse.py --text data/gt/$$k.txt --volume $$v --page $$p --out $(ABNAHME)/parse_gt_$$k.csv >/dev/null; \
	  $(PY) scripts/04_parse.py --text data/atr/basel-gemini-v1/gemini-3.8-flash/$$k.txt --volume $$v --page $$p --out $(ABNAHME)/parse_gemini_$$k.csv >/dev/null; done
	$(PY) scripts/05_buildings.py --text data/gt/1862_p139.txt --volume 1862 --page 139 --out-buildings $(ABNAHME)/parse_gt_1862_p139_buildings.csv --out-residents $(ABNAHME)/parse_gt_1862_p139_residents.csv >/dev/null
	$(PY) scripts/05_buildings.py --text data/atr/basel-gemini-v1/gemini-3.8-flash/1862_p139.txt --volume 1862 --page 139 --out-buildings $(ABNAHME)/parse_gemini_1862_p139_buildings.csv --out-residents $(ABNAHME)/parse_gemini_1862_p139_residents.csv >/dev/null
	$(PY) scripts/gt_entries_check.py --parsed-dir $(ABNAHME)

.PHONY: geojson
geojson:  ## GeoJSON je Band für die Karte
	$(PY) scripts/11_geojson.py

PTT_SRC ?= $(HOME)/Repos/PTT_phonebook_data_tsv/tsv
.PHONY: phonebook
phonebook:  ## PTT-Telefonbücher (Basel) extrahieren und gegen 1862 abgleichen → 20_phonebook_links.csv, 20_phonebook_summary.csv
	$(PY) scripts/20_phonebook.py --src "$(PTT_SRC)"
	$(PY) scripts/21_phonebook_match.py

.PHONY: karte
karte:  ## Kartenseite (Gebäude und Strassen) aus data/geo/ (OUT=...)
	$(PY) scripts/92_karte.py --out $(or $(OUT),web/karte.html)

.PHONY: authorities
authorities:  ## Normdaten: Kandidaten (Behörden, Titel), Wikidata-Abgleich wie Aarau, Metagrid-Konkordanz und -Gegenprobe
	$(PY) scripts/30_authority_candidates.py
	$(PY) scripts/11_authorities.py fetch
	$(PY) scripts/11_authorities.py link
	$(PY) scripts/83_geprueft.py
	$(PY) scripts/11_authorities.py metagrid
	$(PY) scripts/31_metagrid_match.py
