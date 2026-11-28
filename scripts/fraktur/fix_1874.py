"""Basel 1874, Korrekturen nach der Stichprobe (adressbuecher-basel, data/review/weekly_1874.csv).

1. Bild 201 neu lesen: Gemini liess die Fuhrhalter am Kopf der linken Spalte aus.
2. Bild 208: Die Fortsetzung der Malermeister oben rechts trug die Rubrik aus dem
   Kolumnentitel «Manufaktur, Nouveautés»; zurück auf «Malermeister.».
Originale bleiben in full/basel1874/korrektur/. Danach collect.py und rsync wie in bs_gemini.
"""
import json, shutil, subprocess, sys
from pathlib import Path
import bs_gemini as bg
import bs_weekly as bw

vol = "basel1874"
out = bg.WORK / "full" / vol / "results"
bak = out.parent / "korrektur"
bak.mkdir(exist_ok=True)
step = sys.argv[1]

if step == "201":
    for ext in ("json", "jsonl"):
        f = out / f"{vol}_p201.{ext}"
        if f.exists():
            shutil.move(f, bak / f"{vol}_p201.erstlesung.{ext}")
    src = bw.Source(bw.SRC / "1225931-606116.pdf")
    usd = bg.read_page({"page": 201}, vol, out, bg.load_key(), src)
    print("201 neu gelesen", usd, "$")

elif step == "201kopf":
    # Gemini liest die ganze Seite zweimal ohne den Fuhrhalter-Block oben links (Fortsetzung ohne
    # Rubrikkopf). Diesen Block als Ausschnitt lesen und vor die Erstlesung setzen.
    import io
    from PIL import Image
    src = bw.Source(bw.SRC / "1225931-606116.pdf")
    im = Image.open(io.BytesIO(src.image(201, 2200)))
    W, H = im.size
    y0, y1 = float(sys.argv[2]), float(sys.argv[3])
    box = im.crop((0, int(H * y0), W // 2 + 40, int(H * y1)))
    buf = io.BytesIO(); box.save(buf, "JPEG", quality=90); box.save(bak / "p201_kopf.jpg", quality=90)
    resp = bg.gemini(buf.getvalue(), bg.load_key())
    cand = (resp.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []) if not p.get("thought"))
    rows, bad = bg.parse(text)
    usd = bg.cost(resp.get("usageMetadata", {}))
    (bak / "p201_kopf.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    for r in rows:
        if r.get("type") == "entry":
            print(r.get("heading"), "|", r.get("text"))
    print("Ausschnitt", y0, y1, "gelesen", usd, "$", "bad", bad)

elif step == "201merge":
    head = [json.loads(l) for l in open(bak / "p201_kopf.jsonl") if l.strip()]
    head = [dict(r, heading="Fuhrhalter.") for r in head if r.get("type") == "entry" and str(r.get("heading", "")).startswith("Fuhrhalter")]
    f = out / f"{vol}_p201.jsonl"
    rows = [json.loads(l) for l in open(f) if l.strip()]
    i = next(k for k, r in enumerate(rows) if r.get("type") != "pageheader")
    rows = rows[:i] + head + rows[i:]
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    meta = json.loads((out / f"{vol}_p201.json").read_text())
    meta["korrektur"] = f"{len(head)} Fuhrhalter oben links aus Ausschnittlesung (korrektur/p201_kopf.jsonl) eingefügt"
    (out / f"{vol}_p201.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("201: eingefügt", len(head))

elif step == "208":
    f = out / f"{vol}_p208.jsonl"
    shutil.copy(f, bak / f"{vol}_p208.original.jsonl")
    rows = [json.loads(l) for l in open(f) if l.strip()]
    wrong, new, n = "Manufaktur, Nouveautés", [], 0
    for r in rows:
        if r.get("type") == "heading" and r.get("text") == wrong:
            continue                                  # Kolumnentitel, keine Rubrik im Druck
        if r.get("type") == "entry" and r.get("heading") == wrong:
            r["heading"] = "Malermeister."; n += 1
        new.append(r)
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new), encoding="utf-8")
    print("208: Rubrik korrigiert bei", n, "Einträgen")

elif step == "220":
    # Neulesung v2 (Stichprobe weekly_1874_v2.csv): oben rechts laufen die Uhrenmacher weiter
    # (Picard bis Wenger-Ramseyer), Gemini gab ihnen den Kolumnentitel «Viktualienhändler».
    f = out / f"{vol}_p220.jsonl"
    shutil.copy(f, bak / f"{vol}_p220.original.jsonl")
    rows = [json.loads(l) for l in open(f) if l.strip()]
    wrong, new, n = "Viktualienhändler", [], 0
    for r in rows:
        if r.get("type") == "heading" and r.get("text") == wrong:
            continue                                  # Kolumnentitel, keine Rubrik im Druck
        if r.get("type") == "entry" and r.get("heading") == wrong:
            r["heading"] = "Uhrenmacher."; n += 1
        new.append(r)
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new), encoding="utf-8")
    meta = json.loads((out / f"{vol}_p220.json").read_text())
    meta["korrektur"] = f"Rubrik bei {n} Einträgen oben rechts von «Viktualienhändler» (Kolumnentitel) auf «Uhrenmacher.»"
    (out / f"{vol}_p220.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("220: Rubrik korrigiert bei", n, "Einträgen")

elif step == "191":
    # Oben links steht der Zwischentitel «Agentur und Commission in roher Baumwolle.» (am Bild geprüft
    # 28.11.2026); Gemini liess ihn aus, die 8 Einträge (Frei-Wehrli bis Kölla) hingen am Kolumnentitel.
    f = out / f"{vol}_p191.jsonl"
    shutil.copy(f, bak / f"{vol}_p191.original.jsonl")
    rows = [json.loads(l) for l in open(f) if l.strip()]
    title = "Agentur und Commission in roher Baumwolle."
    if any(r.get("type") == "heading" and r.get("text") == title for r in rows):
        sys.exit("191: schon korrigiert")
    first = next(k for k, r in enumerate(rows) if r.get("type") == "entry")
    stop = next(k for k, r in enumerate(rows) if r.get("type") == "heading")
    n = 0
    for r in rows[first:stop]:
        if r.get("type") == "entry":
            r["heading"] = title; n += 1
    rows.insert(first, {"type": "heading", "text": title})
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    meta = json.loads((out / f"{vol}_p191.json").read_text())
    meta["korrektur"] = f"Zwischentitel «{title}» oben links eingefügt, {n} Einträge"
    (out / f"{vol}_p191.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print("191: Zwischentitel eingefügt,", n, "Einträge")

elif step == "teile":
    # Das Berufsverzeichnis beginnt mit seinem Titel auf Bild 189, nicht 195 (Seitenzuordnung qwen3.8).
    stf = Path(__file__).with_name("gemini_state.json")
    st = json.loads(stf.read_text())
    alt = st["1874"]["sections"]
    st["1874"]["sections"] = {"einwohner": [15, 188], "berufe": [189, 224]}
    st["1874"]["sections_korrektur"] = f"vorher {alt}; Berufsverzeichnis ab Titelblatt Bild 189 (am Bild geprüft 28.11.2026)"
    stf.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    print("Teile:", alt, "->", st["1874"]["sections"])

elif step == "collect":
    subprocess.run([sys.executable, "collect.py", str(out), "--volume", vol, "--out", str(out.parent / "entries.csv"),
                    "--carry-heading", "189-224", "--alliance-eq", "--fix-tz"], cwd=bg.WORK, check=True)
    subprocess.run(["rsync", "-rt", f"{out.parent}/", str(bg.SHARE / "full" / vol) + "/"], check=False)
    print("entries:", sum(1 for _ in open(out.parent / "entries.csv")) - 1)
