"""Auf tei: Bildausschnitte der gezogenen Einträge auf Bögen zu je zehn (liest die PDF/ZIP über bs_weekly.py, ändert nichts).

    nice python3 bogen.py /tmp/bs_ziehung.json /tmp/bs_bogen      # danach beide Pfade löschen

Je Band <Jahr>_1.jpg, <Jahr>_2.jpg …; die rote Zahl ist die Nummer aus felder_<Jahr>.txt. Rund 20 Sekunden je Band und Bogen.
"""
import io
import json
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
sys.argv = ["bogen"]
HERE = Path("/home/dh/adressbuch_qwen/weekly_basel")
sys.path.insert(0, str(HERE))
import bs_weekly as B  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

state = json.loads((HERE / "state.json").read_text())
Source = next(getattr(B, n) for n in dir(B) if isinstance(getattr(B, n), type) and hasattr(getattr(B, n), "image"))
font = ImageFont.load_default(26)
out.mkdir(parents=True, exist_ok=True)
W, H = 760, 470
for year, items in json.loads(src.read_text()).items():
    s = Source(B.SRC / state[year]["src"])
    for sheet in range((len(items) + 9) // 10):
        img = Image.new("RGB", (W * 2, H * 5), "white")
        d = ImageDraw.Draw(img)
        for k, e in enumerate(items[sheet * 10:sheet * 10 + 10]):
            im = Image.open(io.BytesIO(s.image(e["page"], 1500))).convert("RGB")
            w, h = im.size
            col = 0 if e["pos"] < .5 else 1
            x0, x1 = (0.03, 0.56) if col == 0 else (0.42, 0.95)
            y = 0.125 + (e["pos"] * 2 - col) * 0.755
            c = im.crop((int(x0 * w), int(max(0, y - 0.1) * h), int(x1 * w), int(min(1, y + 0.1) * h)))
            c.thumbnail((W - 6, H - 34))
            img.paste(c, ((k % 2) * W, (k // 2) * H + 30))
            d.text(((k % 2) * W + 4, (k // 2) * H), f"{sheet * 10 + k + 1}  Bild {e['page']}", fill="red", font=font)
        img.save(out / f"{year}_{sheet + 1}.jpg", quality=82)
    print(year, flush=True)
