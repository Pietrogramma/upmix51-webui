"""Prova completa contro il programma acceso con UPMIX51_PROVE=1, dati nuovi e motore «processore».
Uso: python prova.py PORTA CARTELLA [CARTELLA_SU_UN_ALTRO_DISCO] [CARTELLA_VIDEO_TS]. In CARTELLA serve «Sorgenti è prova»
con il video NOME: i caratteri fuori da cp1252 sono voluti."""
import json, os, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
porta, base = sys.argv[1], os.path.abspath(sys.argv[2]); ALTRO, DVD = (sys.argv[3:] + ["", ""])[:2]
U = f"http://127.0.0.1:{porta}"; NOME = "AC⁄DC è ’prova’ 東京 😀.mkv"; CART = rf"{base}\Sorgenti è prova"; SRC = rf"{CART}\{NOME}"
OUT, LAV, VUOTA = rf"{base}\Risultati AC⁄DC 😀", rf"{base}\Lavoro", rf"{base}\Vuota"
falliti = 0


def chiama(u, corpo=None, h=None):
    d = None if corpo is None else json.dumps(corpo).encode()
    r = urllib.request.Request(U + u, d, {"Content-Type": "application/json", "X-Converti": "1", **(h or {})})
    try:
        with urllib.request.urlopen(r, timeout=300) as x:
            b = x.read(); return x.status, (json.loads(b) if "json" in x.headers["Content-Type"] else b)
    except urllib.error.HTTPError as e:
        b = e.read()
        try: return e.code, json.loads(b)
        except ValueError: return e.code, b


def ok(nome, cond, dettaglio=""):
    global falliti
    falliti += not cond
    print("OK  " if cond else "ERRORE", nome, "" if cond else str(dettaglio)[:700], flush=True)


Q = urllib.parse.quote
scegli = lambda tipo, p: chiama("/api/prove", {"tipo": tipo, "percorso": p})
avanzi = lambda: [os.path.join(d, x) for d, c, f in os.walk(LAV) for x in c + f]
def senza_avanzi(nome):
    for _ in range(30):
        if not avanzi(): break
        time.sleep(.2)
    ok("nessun file temporaneo dopo " + nome, not avanzi(), avanzi())
def audio_fine(ident):
    while (x := next(k for k in chiama("/api/jobs")[1] if k["id"] == ident))["state"] in ("queued", "running"): time.sleep(.3)
    return x
def video_fine():
    while (x := chiama("/video/api/stato")[1]["lavori"][-1])["stato"] in ("attesa", "conversione", "verifica", "copia"): time.sleep(.5)
    return x


for d in (OUT, LAV, VUOTA): os.makedirs(d, exist_ok=True)
prima_src = (os.path.getsize(SRC), os.path.getmtime(SRC))
for p in ("/", "/video/", "/api/presets", "/api/settings", "/video/api/stato", "/video/api/upmix", "/api/pc"):
    s, r = chiama(p); ok("GET " + p, s == 200, r)
ok("altro sito (Host)", chiama("/api/pc", h={"Host": "evil.com"})[0] == 403)
ok("altro sito (Origin)", chiama("/api/jobs", {}, {"Origin": "http://evil.com"})[0] == 403)
ok("video senza intestazione", chiama("/video/api/coda", {}, {"X-Converti": ""})[0] == 403)
ok("motore: processore", chiama("/video/api/motore", {"motore": "processore"})[0] == 200 and chiama("/video/api/stato")[1]["motore"] == "processore")
ok("motore inesistente o non provato", chiama("/video/api/motore", {"motore": "boh"})[0] >= 400 and chiama("/video/api/motore", {"motore": "qsv"})[0] >= 400)
# cartella di lavoro
r = chiama("/api/pc")[1]; D = {"docker": bool(r.get("docker"))}; ok("primo avvio: cartella da scegliere", D["docker"] and not r["errore"] or r["errore"] and r["errore"]["error"] == "lavoro_manca", r)
ok("cartella di lavoro inesistente", scegli("lavoro", base + r"\non c'è")[1].get("error") == "lavoro_assente")
s, r = scegli("lavoro", r"\\localhost\C$\Windows"); ok("cartella di lavoro in rete", r.get("error") in ("lavoro_rete", "lavoro_assente"), r)
s, r = scegli("lavoro", LAV); ok("cartella di lavoro", s == 200 and chiama("/api/pc")[1] == {"lavoro": LAV, "errore": None, **D}, r)
# file scelti
ok("audio: file non scelto", chiama("/api/info?path=" + Q(SRC))[1].get("error") == "file_scegli")
ok("video: file non scelto", chiama("/video/api/analizza?percorso=" + Q(SRC))[0] >= 400)
ok("cartella senza file", scegli("audio", VUOTA)[0] == 200 and chiama("/api/cartella?path=" + Q(VUOTA))[1].get("error") == "cartella_vuota")
ok("video: cartella senza file", chiama("/video/api/apri?percorso=" + Q(VUOTA))[0] >= 400)
scegli("audio", CART); s, r = chiama("/api/cartella?path=" + Q(CART)); ok("audio: cartella scelta", s == 200 and SRC in r, r)
ok("audio: cartella al posto del file", chiama("/api/info?path=" + Q(CART))[1].get("error") == "not_file")
s, r = chiama("/video/api/apri?percorso=" + Q(CART)); ok("video: cartella scelta", s == 200 and SRC in r["file"] and not r["titoli"], r)
ok("fuori con ..", chiama("/api/info?path=" + Q(CART + r"\..\dati\config.json"))[0] >= 400)
scegli("audio", SRC)
s, r = chiama("/api/info?path=" + Q(SRC)); ok("analisi audio", s == 200 and r["audio"][0]["channels"] == 2, r)
P = chiama("/api/presets")[1]; PAR = next(iter(P["builtin"].values())) if "builtin" in P else {}
s, r = chiama("/api/preview", {"path": SRC, "track": 0, "params": PAR, "start": 5}); ok("anteprima", s == 200, r)
s, r = chiama("/api/thumb?t=3&path=" + Q(SRC)); ok("fotogramma", s == 200 and r[:2] == b"\xff\xd8", r)
# lavori audio
job = lambda **k: chiama("/api/jobs", {"path": SRC, "track": 0, "params": PAR, "outdir": OUT, "outname": "audio.mkv", "keep_original": True, "se_esiste": "nuovo", **k})
ok("destinazione non scelta", job()[1].get("error") == "dest_assente"); scegli("dest", OUT)
ok("nome vietato (:)", job(outname="a:b.mkv")[0] == 400); ok("nome vietato (CON)", job(outname="con.mkv")[0] == 400)
s, j = job(); ok("lavoro audio in coda", s == 200, j)
ok("cartella di lavoro ferma durante un lavoro", scegli("lavoro", VUOTA)[1].get("error") == "busy")
x = audio_fine(j["id"]); ok("lavoro audio finito", x["state"] == "done" and os.path.exists(OUT + r"\audio.mkv"), x); senza_avanzi("lavoro audio")
x = audio_fine(job()[1]["id"]); ok("nome occupato: numero", x["state"] == "done" and os.path.exists(OUT + r"\audio_2.mkv"), x)
j = job(outname="annullato.mkv")[1]
while next(k for k in chiama("/api/jobs")[1] if k["id"] == j["id"])["state"] == "queued": pass   # appena parte: su un file corto la conversione dura un attimo
chiama(f"/api/jobs/{j['id']}/cancel", {})
x = audio_fine(j["id"]); ok("lavoro audio annullato", x["state"] == "cancelled" and not os.path.exists(OUT + r"\annullato.mkv"), x); senza_avanzi("annullamento audio")
# lavori video
s, d = chiama("/video/api/analizza?percorso=" + Q(SRC)); ok("analisi video", s == 200, d)
i = d["audio"][0]["indice"]; V = next(p for p in chiama("/video/api/upmix")[1] if p["id"] == "stalls")["valori"]
corpo = {"percorso": SRC, "dest": OUT, "nome_file": "video", "cq": 26, "motore": "processore", "deint": "auto", "video": "h265", "confermato": True, "se_esiste": "nuovo",
         "audio": [{"indice": i, "modo": "upmix", "preset": "stalls", "valori": {**V, "fc": -20}}, {"indice": i, "modo": "copia"}], "sottotitoli": []}
s, r = chiama("/video/api/stima", corpo); ok("stima", s == 200 and r["byte"] > 0, r); senza_avanzi("stima")
s, r = chiama("/video/api/coda", {**corpo, "dest": VUOTA}); ok("video: destinazione non scelta", s >= 400, r)
s, r = chiama("/video/api/coda", corpo); ok("lavoro video in coda", s == 200, r)
l = video_fine(); ok("lavoro video finito", l["stato"] == "fatto", l); senza_avanzi("lavoro video")
chiama("/video/api/coda", {**corpo, "nome_file": "video annullato"}); time.sleep(2.5); l = chiama("/video/api/stato")[1]["lavori"][-1]
chiama("/video/api/annulla", {"id": l["id"]}); l = video_fine(); ok("lavoro video annullato", l["stato"] == "annullato", l); senza_avanzi("annullamento video")
if ALTRO:  # copia verificata su un altro disco
    os.makedirs(ALTRO, exist_ok=True); scegli("dest", ALTRO)
    x = audio_fine(job(outdir=ALTRO)[1]["id"]); ok("audio su un altro disco", x["state"] == "done", x)
    chiama("/video/api/coda", {**corpo, "dest": ALTRO}); l = video_fine(); ok("video su un altro disco", l["stato"] == "fatto", l)
    ok("altro disco: solo i risultati", sorted(os.listdir(ALTRO)) == sorted(["audio.mkv", "video.mkv"]), os.listdir(ALTRO)); senza_avanzi("copia su un altro disco")
    # destinazione sparita durante il lavoro: il risultato non si perde
    sparita = ALTRO + r"\sparita"; os.makedirs(sparita); scegli("dest", sparita); j = job(outdir=sparita, outname="salvo.mkv")[1]; os.rmdir(sparita)
    x = audio_fine(j["id"]); ok("destinazione sparita: file salvo", x["state"] == "error" and os.path.exists(LAV + r"\salvo.mkv") and not os.path.exists(LAV + r"\Upmix51_temp"), (x, avanzi()))
    if os.path.exists(LAV + r"\salvo.mkv"): os.remove(LAV + r"\salvo.mkv")
if DVD:
    scegli("video", DVD); s, r = chiama("/video/api/apri?percorso=" + Q(DVD)); ok("DVD: cartella scelta", s == 200 and r["titoli"], r)
    print("    ", [(t["titolo"], t["durata"], t["principale"]) for t in r["titoli"]])
    n = min(r["titoli"], key=lambda t: t["durata"])["titolo"] if r["titoli"] else 1
    s, d = chiama(f"/video/api/analizza?titolo={n}&percorso=" + Q(DVD)); ok("DVD: analisi", s == 200, d)
    au = [{"indice": a["indice"], "modo": "copia" if "copia" in a["modi"] else "ac3"} for a in d.get("audio", [])]
    s, r = chiama("/video/api/coda", {**corpo, "percorso": DVD, "titolo": n, "nome_file": "dvd", "audio": au}); ok("DVD: in coda", s == 200, r)
    if s == 200: l = video_fine(); ok("DVD: finito", l["stato"] == "fatto", l); senza_avanzi("DVD")
for c in filter(None, (OUT, ALTRO)):
    for f in sorted(os.listdir(c)):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,channels:format=duration,size", "-of", "compact=nk=1", rf"{c}\{f}"], capture_output=True, text=True, encoding="utf-8")
        e = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", rf"{c}\{f}", "-f", "null", "-"], capture_output=True)
        ok("decodifica " + f, e.returncode == 0 and not e.stderr, e.stderr); print("    ", r.stdout.replace("\n", " | "))
ok("file originale intatto", prima_src == (os.path.getsize(SRC), os.path.getmtime(SRC)))
print("Prove non riuscite:", falliti)
