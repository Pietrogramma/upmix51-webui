"""Nome, cartella e scelta fra sovrascrivere e creare un file nuovo, contro il programma acceso con UPMIX51_PROVE=1.
Uso: python prova_sovrascrivi.py PORTA CARTELLA_NUOVA [CARTELLA_SU_UN_ALTRO_DISCO]. I video di prova li crea da solo."""
import json, os, subprocess, sys, time, urllib.error, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
porta, base = sys.argv[1], os.path.abspath(sys.argv[2]); ALTRO = sys.argv[3] if len(sys.argv) > 3 else ""
SRC, LAV, OUT = (rf"{base}\{x}" for x in ("Sorgenti AC⁄DC", "Lavoro", "Risultati")); falliti = 0
for d in filter(None, (SRC, LAV, OUT, ALTRO)): os.makedirs(d, exist_ok=True)


def chiama(u, corpo=None):
    r = urllib.request.Request(f"http://127.0.0.1:{porta}" + u, None if corpo is None else json.dumps(corpo).encode(), {"Content-Type": "application/json", "X-Converti": "1"})
    try:
        with urllib.request.urlopen(r, timeout=120) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())


def ok(nome, cond, dettaglio=""):
    global falliti
    falliti += not cond; print("OK  " if cond else "ERRORE", nome, "" if cond else str(dettaglio)[:900], flush=True)


def crea(nome, secondi=6):
    p = rf"{SRC}\{nome}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=640x360:r=25:d={secondi}", "-f", "lavfi", "-i", f"sine=f=440:d={secondi}", "-ac", "2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", p], check=True); return p
def vecchio(p): open(p, "wb").write(b"vecchio"); return p
def leggi(p): return open(p, "rb").read(7)
def fine(tipo, i):
    while True:
        l = next(x for x in chiama("/api/jobs" if tipo == "audio" else "/video/api/stato")[1][slice(None) if tipo == "audio" else "lavori"] if x["id"] == i)
        s = l.get("state") or l["stato"]
        if s not in ("queued", "running", "attesa", "conversione", "verifica", "copia"): return s, l
        time.sleep(.1)
def manda(tipo, src, dest, nome, **k):
    if tipo == "audio": return chiama("/api/jobs", {"path": src, "track": 0, "params": {}, "outdir": dest, "outname": nome, "keep_original": True, **k})
    c = {"percorso": src, "dest": dest, "nome_file": nome, "motore": "processore", **k}
    if tipo == "capitoli": return chiama("/video/api/coda", {**c, "solo_capitoli": True, "capitoli": [{"t": 0, "titolo": "Uno"}, {"t": 3, "titolo": "Due"}]})
    return chiama("/video/api/coda", {**c, "cq": 30, "deint": "auto", "video": "h265", "confermato": True, "audio": [{"indice": 1, "modo": "copia"}], "sottotitoli": []})
canali = lambda p: subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "csv=p=0", p], capture_output=True, text=True, encoding="utf-8").stdout.strip()

s = chiama("/api/prove", {"tipo": "lavoro", "percorso": LAV}); ok("cartella di lavoro", s[0] == 200, s)
chiama("/api/prove", {"tipo": "audio", "percorso": SRC}); chiama("/api/prove", {"tipo": "video", "percorso": SRC})
for d in filter(None, (SRC, OUT, ALTRO)): chiama("/api/prove", {"tipo": "dest", "percorso": d})
for tipo in ("audio", "video", "capitoli"):
    src = crea(f"{tipo} 東京.mkv"); chiama("/api/prove", {"tipo": "audio", "percorso": SRC})
    for dove in filter(None, (OUT, ALTRO)):
        n = f"Nome scelto {tipo}.mkv"; p = rf"{dove}\{n}"; q = p[:-4] + "_2.mkv"; e = f"{tipo}, {'altro disco' if dove == ALTRO else 'stesso disco'}: "
        s, r = manda(tipo, src, dove, n); st, l = fine(tipo, r["id"]); ok(e + "nome scelto", st in ("done", "fatto") and os.path.exists(p), l)
        vecchio(p); s, r = manda(tipo, src, dove, n); ok(e + "chiede", s == 200 and r == {"esiste": n, "originale": False} and leggi(p) == b"vecchio", r)
        s, r = manda(tipo, src, dove, n, se_esiste="nuovo"); st, l = fine(tipo, r["id"]); ok(e + "file nuovo", leggi(p) == b"vecchio" and os.path.exists(q), l)
        s, r = manda(tipo, src, dove, n, se_esiste="sovrascrivi"); st, l = fine(tipo, r["id"])
        ok(e + "sovrascritto", st in ("done", "fatto") and leggi(p) != b"vecchio" and not os.path.exists(p[:-4] + "_3.mkv") and canali(p) == ("6" if tipo == "audio" else "2"), l)
        if tipo != "audio": ok(e + "lo dice", "sostituito" in json.dumps(l["messaggio"], ensure_ascii=False), l)
    # aperto da un altro programma: Windows non lascia sostituirlo, il vecchio resta e il nuovo è salvo
    p = rf"{OUT}\Aperto {tipo}.mkv"; vecchio(p)
    with open(p, "rb"):
        s, r = manda(tipo, src, OUT, os.path.basename(p), se_esiste="sovrascrivi"); st, l = fine(tipo, r["id"])
    ok(tipo + ": file aperto altrove, niente perso", os.name != "nt" or leggi(p) == b"vecchio" and st in ("error", "controllare") and os.path.exists(rf"{LAV}\Aperto {tipo}.mkv"), l)
    s, r = manda(tipo, src, SRC, os.path.basename(src)); ok(tipo + ": avvisa che è l'originale", r.get("originale") is True, r)
    prima = open(src, "rb").read(); s, r = manda(tipo, src, SRC, os.path.basename(src), se_esiste="sovrascrivi"); st, l = fine(tipo, r["id"])
    ok(tipo + ": originale sostituito", st in ("done", "fatto") and open(src, "rb").read() != prima and canali(src) == ("6" if tipo == "audio" else "2"), l)
# cambiato dopo la risposta, annullato, ancora utile a un altro lavoro
lungo = crea("lungo.mkv", 1500); altro = crea("altro.mkv"); chiama("/api/prove", {"tipo": "audio", "percorso": SRC})
p = vecchio(rf"{OUT}\Cambiato.mkv"); s, r = manda("audio", lungo, OUT, "Cambiato.mkv", se_esiste="sovrascrivi"); open(p, "wb").write(b"vecchio e diverso"); st, l = fine("audio", r["id"])
ok("cambiato nel frattempo: resta", st == "done" and leggi(p) == b"vecchio" and os.path.exists(rf"{OUT}\Cambiato_2.mkv"), l)
p = vecchio(rf"{OUT}\Annullato.mkv"); s, r = manda("audio", lungo, OUT, "Annullato.mkv", se_esiste="sovrascrivi"); time.sleep(.5); chiama(f"/api/jobs/{r['id']}/cancel", {}); st, l = fine("audio", r["id"])
ok("annullato: il vecchio resta", st == "cancelled" and leggi(p) == b"vecchio", l)
a = manda("audio", lungo, OUT, "lavoro lungo.mkv")[1]; prima = os.path.getmtime(lungo)
s, r = manda("capitoli", altro, SRC, "lungo", se_esiste="sovrascrivi"); st, l = fine("capitoli", r["id"]); sa = fine("audio", a["id"])[0]
ok("sorgente di un altro lavoro: resta", st == "fatto" and sa == "done" and os.path.getmtime(lungo) == prima and os.path.exists(rf"{SRC}\lungo_2.mkv"), (l, sa))
s, r = manda("video", altro, OUT, "Con estensione.mkv"); fine("video", r["id"]); ok("estensione scritta a mano non doppia", os.path.exists(rf"{OUT}\Con estensione.mkv") and not os.path.exists(rf"{OUT}\Con estensione.mkv.mkv"))
ok("nessun avanzo", not [f for d, c, ff in os.walk(LAV) for f in ff if "Aperto" not in f] and not [f for x in filter(None, (OUT, ALTRO, SRC)) for f in os.listdir(x) if f.endswith(".parziale")])
print("Prove non riuscite:", falliti)
