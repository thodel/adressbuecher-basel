"""Neuen Prompt an einzelnen Seiten prüfen; schreibt nach full/basel<v>/probe_v2/, Produktionsdaten unberührt.
Aufruf: python3 probe_prompt.py 1874:111 1874:201 ..."""
import csv, sys
from concurrent.futures import ThreadPoolExecutor
import bs_gemini as bg
import bs_weekly as bw

q = {r["volume"]: r for r in csv.DictReader(open(bw.HERE / "queue.csv"))}
key = bg.load_key()

def one(arg):
    v, p = arg.split(":")
    vol = f"basel{v}"
    out = bg.WORK / "full" / vol / "probe_v2"
    out.mkdir(exist_ok=True)
    src = bw.Source(bw.SRC / q[v]["src"])
    return arg, bg.read_page({"page": int(p)}, vol, out, key, src)

with ThreadPoolExecutor(4) as ex:
    tot = 0
    for arg, usd in ex.map(one, sys.argv[1:]):
        print(arg, usd); tot += usd or 0
print("zusammen", round(tot, 3), "$")
