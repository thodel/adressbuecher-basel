"""Basel Antiqua: Zeilen entfernen, die keine Einträge sind (am Bild bzw. an der Nachbarseite geprüft, 4.12.2026)."""
import csv,json,os,shutil,subprocess,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,"/home/dh/adressbuch_qwen/weekly_basel"); import bs_weekly as bw
ALL={1910:{24:"Anzeigen",25:"Anzeige"},1911:{24:"Anzeigen"},1912:{517:"Behörden und Vereine Riehen"},
     1913:{27:"Anzeige, Rand der Nachbarseite",534:"Behörden und Vereine Riehen",535:"Strassenverzeichnis Riehen",536:"Strassenverzeichnis Riehen, Anzeige"},
     1914:{26:"Anzeigen",27:"Anzeige, Rand der Nachbarseite",548:"Behörden und Vereine Riehen",549:"Strassenverzeichnis Riehen",550:"Strassenverzeichnis Riehen, Anzeigen"}}
RAND={1908:{360:(1,36)},1909:{707:(61,76)},1910:{280:(1,44)},1913:{346:(1,48)}}
NOTE=("Berufs- und Wohnungsänd","Geschäftsinhaber, die"); NV={1892:[462],1893:[481],1894:[496],1903:[588],1905:[717],1906:[630],1907:[641],1908:[662,763]}
key=lambda r:(r["page"],r["text"])
tot=Counter(); st=bw.load_state()
for v in sorted({*ALL,*RAND,*NV}):
    d=bw.WORK/f"full/basel{v}"; k=d/"korrektur"; k.mkdir(exist_ok=True); old=list(csv.DictReader((d/"entries.csv").open(encoding="utf-8"))); gone=0
    todo=[(p,lambda i,t:True,w) for p,w in ALL.get(v,{}).items()]+[(p,(lambda a,b:lambda i,t:a<=i<=b)(*ab),"Rand der Nachbarseite") for p,ab in RAND.get(v,{}).items()]+[(p,lambda i,t:t.startswith(NOTE),"Hinweis des Kontrollbureaus") for p in NV.get(v,[])]
    for p,test,why in todo:
        f=d/"results"/f"basel{v}_p{p:04d}_x2.jsonl"; b=k/f"{f.stem}.vor_bereinigung.jsonl"
        if b.exists(): sys.exit(f"{b} gibt es schon")
        out,i,n=[],0,0
        for l in f.read_text(encoding="utf-8").splitlines():
            if not l.strip(): continue
            r=json.loads(l)
            if r.get("type") in("entry","row"):
                i+=1
                if test(i,r.get("text","")): n+=1; continue
            out.append(l)
        assert n,(v,p)
        shutil.copy2(f,b); f.write_text("\n".join(out)+"\n",encoding="utf-8"); m=f.with_suffix(".json"); j=json.loads(m.read_text(encoding="utf-8"))
        j["korrektur"]="; ".join(x for x in (j.get("korrektur",""),f"{n} Zeilen entfernt: {why}") if x); m.write_text(json.dumps(j,ensure_ascii=False,indent=1),encoding="utf-8")
        gone+=n; tot[why]+=n
    subprocess.run([sys.executable,"collect.py",str(d/"results"),"--volume",f"basel{v}","--out",str(d/"entries.csv"),"--fix-allianz"],cwd=bw.WORK,check=True,stdout=subprocess.DEVNULL)
    new=list(csv.DictReader((d/"entries.csv").open(encoding="utf-8"))); A,B=Counter(map(key,old)),Counter(map(key,new)); ch=Counter()
    it=iter(old)
    for n_ in new:
        o=next(x for x in it if key(x)==key(n_))
        for c in o:
            if o[c]!=n_[c] and c not in("seq","entry_id"): ch[c]+=1
    rc=subprocess.run(["rsync","-rt","--exclude","pages/",f"{d}/",str(bw.SHARE/"full"/d.name)+"/"]).returncode
    ok=(bw.SHARE/"full"/d.name/"entries.csv").read_bytes()==(d/"entries.csv").read_bytes()
    st[str(v)]["entries"]=len(new); print(v,len(old),"->",len(new),"entfernt",gone,sum((A-B).values()),"neu",sum((B-A).values()),"sonst geändert",dict(ch),"share",rc,ok)
bw.save_state(st); print(tot,sum(tot.values()))
