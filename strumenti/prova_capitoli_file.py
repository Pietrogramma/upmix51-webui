"""Prova dei capitoli su file veri, contro il programma acceso con UPMIX51_PROVE=1 e motore «processore».
Uso: python prova_capitoli_file.py PORTA CARTELLA_NUOVA [CARTELLA_VIDEO_TS]"""
import json, os, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
porta, base = sys.argv[1], os.path.abspath(sys.argv[2]); DVD = sys.argv[3] if len(sys.argv) > 3 else ""
U = f"http://127.0.0.1:{porta}"; SRC, LAV, OUT = (rf"{base}\{x}" for x in ("Sorgenti", "Lavoro", "Risultati")); falliti = 0
for d in (SRC, LAV, OUT): os.makedirs(d, exist_ok=True)


def chiama(u, corpo=None):
    r = urllib.request.Request(U + u, None if corpo is None else json.dumps(corpo).encode(), {"Content-Type": "application/json", "X-Converti": "1"})
    try:
        with urllib.request.urlopen(r, timeout=120) as x: b = x.read(); return x.status, (json.loads(b) if "json" in x.headers["Content-Type"] else b)
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())


def ok(nome, cond, dettaglio=""):
    global falliti
    falliti += not cond; print("OK  " if cond else "ERRORE", nome, "" if cond else str(dettaglio)[:900], flush=True)


ff = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True, cwd=SRC)
sonda = lambda f: json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-show_format", "-of", "json", f], capture_output=True, text=True, encoding="utf-8").stdout)
open(SRC + r"\s.srt", "w", encoding="utf-8").write("1\n00:00:01,000 --> 00:00:03,000\nCiao è\n\n2\n00:00:20,000 --> 00:00:22,000\nFine\n")
open(SRC + r"\m.txt", "w", encoding="utf-8").write(";FFMETADATA1\ntitle=Il mio concerto\n[CHAPTER]\nTIMEBASE=1/1\nSTART=0\nEND=10\ntitle=Vecchio\n")
open(SRC + r"\font.ttf", "wb").write(b"finto font" * 50)
ff("-f", "lavfi", "-i", "testsrc=s=300x300:d=1", "-frames:v", "1", "copertina.jpg")
base_in = ["-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=40", "-f", "lavfi", "-i", "sine=d=40", "-i", "s.srt", "-i", "m.txt"]
ff(*base_in, "-map", "0:v", "-map", "1:a", "-map", "1:a", "-map", "2:s", "-map_metadata", "3", "-map_chapters", "3", "-c:v", "libx264", "-c:a:0", "ac3", "-c:a:1", "flac", "-metadata:s:a:0", "language=ita",
   "-metadata:s:a:1", "title=Seconda", "-disposition:a:1", "default", "-disposition:a:0", "0", "-attach", "font.ttf", "-metadata:s:t:0", "mimetype=font/ttf", "-attach", "copertina.jpg", "-metadata:s:t:1", "mimetype=image/jpeg", "-metadata:s:t:1", "filename=cover.jpg", "è un ’mkv’.mkv")
ff(*base_in, "-i", "copertina.jpg", "-map", "0:v", "-map", "1:a", "-map", "2:s", "-map", "4", "-map_metadata", "3", "-map_chapters", "3", "-c:v:0", "libx264", "-c:a", "aac", "-c:s", "mov_text", "-c:v:1", "mjpeg", "-disposition:v:1", "attached_pic", "film.mp4")
ff(*base_in[:8], "-c:v", "libx264", "-c:a", "ac3", "ts.ts")
ff("-i", "è un ’mkv’.mkv", "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-map_chapters", "-1", "vuoto.mkv")
scegli = lambda t, p: chiama("/api/prove", {"tipo": t, "percorso": p})
scegli("lavoro", LAV); scegli("video", SRC); scegli("dest", OUT)
E_IT = [{"t": 1.25, "titolo": "Uno; è = #1 \\ fine"}, {"t": 12, "titolo": ""}, {"t": 30.5, "titolo": "Tre"}]; ATTESI = [(1.25, E_IT[0]["titolo"]), (12.0, "Capitolo 2"), (30.5, "Tre")]


def lavoro(nome, **k):
    s, r = chiama("/video/api/coda", {"percorso": rf"{SRC}\{nome}", "dest": OUT, "solo_capitoli": True, "capitoli": E_IT, "se_esiste": "nuovo", **k})
    if s != 200: return s, r
    while (l := next(x for x in chiama("/video/api/stato")[1]["lavori"] if x["id"] == r["id"]))["stato"] in ("attesa", "conversione", "verifica", "copia"): time.sleep(.2)
    return s, l


cap = lambda d: [(round(float(c["start_time"]), 2), c.get("tags", {}).get("title", "")) for c in d["chapters"]]
riass = lambda d: [(s["codec_type"], s.get("codec_name"), {k: v for k, v in s["disposition"].items() if v and k != "timed_thumbnails"}, {k: v for k, v in s.get("tags", {}).items() if k.lower() in ("language", "title", "filename", "mimetype") and v != "und"}) for s in d["streams"] if s["codec_type"] != "data"]
for nome, atteso in (("è un ’mkv’.mkv", None), ("film.mp4", None), ("vuoto.mkv", None), ("ts.ts", "ts.mkv")):
    s, l = lavoro(nome); ok("capitoli in " + nome, s == 200 and l["stato"] == "fatto", l)
    f = rf"{OUT}\{atteso or nome}"
    if not os.path.exists(f): continue
    a, b = sonda(rf"{SRC}\{nome}"), sonda(f); ok("  tempi e titoli", cap(b) == ([(0.0, "Inizio")] if nome == "film.mp4" else []) + ATTESI, cap(b))
    if not atteso: ok("  tracce, copertina, font, lingue e scelte predefinite uguali", riass(a) == riass(b), (riass(a), riass(b)))
    ok("  titolo del file", a["format"].get("tags", {}).get("title") == b["format"].get("tags", {}).get("title"))
    e = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", f, "-map", "0:v", "-map", "0:a", "-f", "null", "-"], capture_output=True); ok("  si legge tutto", not e.returncode and not e.stderr, e.stderr)
s, l = lavoro("è un ’mkv’.mkv", capitoli=[], nome_file="senza"); ok("tolti tutti", l["stato"] == "fatto" and not sonda(OUT + r"\senza.mkv")["chapters"], l)
ok("nessun capitolo da aggiungere", lavoro("vuoto.mkv", capitoli=[])[0] == 400)
ok("oltre la fine", lavoro("vuoto.mkv", capitoli=[{"t": 45, "titolo": "x"}])[0] == 400)
d = [{"t": 5, "titolo": "x", "dubbio": True}]; ok("tempi dubbi senza conferma", lavoro("vuoto.mkv", capitoli=d)[0] == 400); ok("tempi dubbi confermati", lavoro("vuoto.mkv", capitoli=d, capitoli_confermati=True)[1]["stato"] == "fatto")
s, r = chiama("/video/api/spezzone", {"percorso": SRC + r"\è un ’mkv’.mkv", "da": 20}); ok("lettore", s == 200 and (r[4:8] == b"ftyp" or r[:4] == b"\x1aE\xdf\xa3"), r)
open(base + r"\x.mp4", "wb").write(r); x = sonda(base + r"\x.mp4"); ok("  h264 e aac, 20 secondi", [k["codec_name"] for k in x["streams"]] in (["h264", "aac"], ["vp8", "opus"]) and abs(float(x["format"]["duration"]) - 20) < .3, x)
# conversione con capitoli nuovi e, insieme, una modifica dei soli capitoli
an = chiama("/video/api/analizza?percorso=" + urllib.parse.quote(SRC + r"\è un ’mkv’.mkv"))[1]
conv = {"solo_capitoli": False, "cq": 26, "motore": "processore", "deint": "auto", "video": "h265", "audio": [{"indice": an["audio"][0]["indice"], "modo": "copia"}], "sottotitoli": []}
s, l = lavoro("è un ’mkv’.mkv", **conv); ok("conversione con capitoli nuovi", l["stato"] == "fatto" and cap(sonda(OUT + r"\è un ’mkv’_H265.mkv")) == ATTESI, l)
s, l = lavoro("è un ’mkv’.mkv", **{**conv, "capitoli": None}); ok("conversione con i capitoli originali", l["stato"] == "fatto" and cap(sonda(l["uscita"])) == [(0.0, "Vecchio")], l)
if DVD:
    scegli("video", DVD); s, r = chiama("/video/api/spezzone", {"percorso": DVD, "titolo": 1, "da": 700}); ok("lettore dal DVD", s == 200 and r[4:8] == b"ftyp", r)
    ok("DVD nella sezione Capitoli", chiama("/video/api/coda", {"percorso": DVD, "titolo": 2, "dest": OUT, "solo_capitoli": True, "capitoli": E_IT})[0] == 400)
    s, r = chiama("/video/api/coda", {"percorso": DVD, "titolo": 2, "dest": OUT, "capitoli": E_IT, **{**conv, "audio": [{"indice": a["indice"], "modo": "ac3"} for a in chiama("/video/api/analizza?titolo=2&percorso=" + urllib.parse.quote(DVD))[1]["audio"]], "video": "copia"}, "nome_file": "dvd"})
    while s == 200 and (l := chiama("/video/api/stato")[1]["lavori"][-1])["stato"] in ("attesa", "conversione", "verifica", "copia"): time.sleep(.3)
    ok("DVD con capitoli miei", s == 200 and l["stato"] == "fatto" and cap(sonda(l["uscita"])) == ATTESI, l)
time.sleep(.5); ok("nessun file temporaneo", not [x for d, c, f in os.walk(LAV) for x in c + f], list(os.walk(LAV)))
print("Prove non riuscite:", falliti)
