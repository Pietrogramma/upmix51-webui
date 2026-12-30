"""Prove delle voci su un'altra traccia, contro il programma acceso con UPMIX51_PROVE=1. Serve numpy: usare costruzione/venv.
Uso: python prova_voci.py PORTA CARTELLA_NUOVA. I film finti li crea da solo, con ritardi e polarità noti; servono circa 2 GB."""
import hashlib, json, os, subprocess as sp, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
sys.stdout.reconfigure(encoding="utf-8")
porta, base = sys.argv[1], os.path.abspath(sys.argv[2]); SRC, LAV, OUT = (os.path.join(base, x) for x in ("Film AC⁄DC è 東京", "Lavoro", "Risultati")); falliti = 0
for d in (SRC, LAV, OUT): os.makedirs(d, exist_ok=True)
HZ, DUR = 48000, 400
MAPPA = [(0, 1230), (130, 1140), (262, 1212)]  # da questo secondo, la traccia delle voci è in ritardo di tanti millisecondi


def ok(nome, cond, dettaglio=""):
    global falliti
    falliti += not cond; print("OK  " if cond else "ERRORE", nome, "" if cond else str(dettaglio)[:700], flush=True)
def chiama(u, corpo=None, h={"X-Converti": "1"}):
    r = urllib.request.Request(f"http://127.0.0.1:{porta}" + u, None if corpo is None else json.dumps(corpo).encode(), {"Content-Type": "application/json", **h})
    try:
        with urllib.request.urlopen(r, timeout=200) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
def ff(*c, dati=None):
    r = sp.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *c] if dati is None else ["ffmpeg", "-v", "error", "-y", *c], input=dati, capture_output=True); assert not r.returncode, r.stderr.decode()[-900:]; return r.stdout
def onda(f, traccia, lay, da=0, t=None): return np.frombuffer(ff(*(["-ss", str(da)] if da else []), *(["-t", str(t)] if t else []), "-i", f, "-map", f"0:a:{traccia}", "-ar", str(HZ), "-f", "f32le", "-"), "<f4").reshape(-1, 8 if lay == "7.1" else 6)
def corr(a, b, gioco=0):  # «gioco»: di quanti campioni può spostarsi la lettura dopo un salto (con FFmpeg 9.1 sono 16 nel Dolby Digital, 0,3 millesimi di secondo)
    n = min(len(a), len(b)) - 2 * gioco; a = a[gioco:gioco + n]; return max(float((a * b[k:k + n]).sum() / (np.linalg.norm(a) * np.linalg.norm(b[k:k + n]) + 1e-9)) for k in range(2 * gioco + 1))


# ---- film finti
g = np.random.default_rng(5); n = DUR * HZ
def rumore(giri):  # rumore che cambia forza nel tempo, come musica ed effetti
    x = g.standard_normal(n).astype("f4"); x = (x + np.roll(x, 1) + np.roll(x, 2) + np.roll(x, 3)) / 4
    return x * (.02 + .1 * np.repeat(g.random(DUR * giri // 1 + 1), HZ // giri)[:n]).astype("f4")
def parole():  # frasi con pause: rumore grave, forte, diverso per ogni lingua
    s = np.repeat((g.random(DUR * 2 + 1) > .45).astype("f4"), HZ // 2)[:n]; return rumore(4) * 4 * s
lati = np.stack([rumore(2) for _ in range(5)]); fondo = rumore(2) * .5; it, en = parole(), parole()
LFE = lati[4] * .3
inglese = np.stack([lati[0], lati[1], fondo + en, LFE, lati[2], lati[3]], 1); voci = fondo + it
centro_giusto = voci.copy(); italiano = np.zeros_like(inglese); tutto = np.stack([lati[0], lati[1], voci, LFE, lati[2], lati[3]], 1)
for k, (s, r) in enumerate(MAPPA):
    a, b = s * HZ, (MAPPA[k + 1][0] if k + 1 < len(MAPPA) else DUR) * HZ; r = r * HZ // 1000
    italiano[a + r:min(n, b + r)] = -tutto[a:b][:max(0, n - a - r)]  # polarità opposta
settuno = np.concatenate([inglese[:, :4], np.stack([lati[2], lati[3], lati[2] * .8, lati[3] * .8], 1)], 1)
DA, AL = 330, 365  # qui la traccia inglese ha tutt'altro audio, come certi titoli di coda
VA, VB = 60, 85  # qui la voce inglese esce anche dalle casse davanti
PA, PB = 180, 210  # qui esce piano, come un narratore: 15 dB sotto il centrale
def diversa(x): x = x.copy(); x[PA * HZ:PB * HZ, :2] = x[PA * HZ:PB * HZ, :2] * .15 + .18 * en[PA * HZ:PB * HZ, None]; x[VA * HZ:VB * HZ, :2] += .6 * en[VA * HZ:VB * HZ, None]; x[DA * HZ:AL * HZ] = np.stack([rumore(2) for _ in range(x.shape[1])], 1)[DA * HZ:AL * HZ]; return x
inglese_d, settuno_d = diversa(inglese), diversa(settuno)
RM = 220 * HZ // 1000  # altro missaggio: stesso film, ma con suoni in gran parte rifatti e l'italiano in anticipo
comune_ = np.stack([*lati[:2], fondo, LFE, *lati[2:4]], 1) * .3
rifatto = lambda: np.stack([rumore(2) for _ in range(6)], 1)
inglese_m = comune_ + rifatto(); inglese_m[:, 2] += en; m_it = comune_ + rifatto(); m_it[:, 2] += it; centro_m = m_it[:, 2].copy(); italiano_m = np.zeros_like(m_it); italiano_m[:-RM] = m_it[RM:]
italiano_s = np.zeros_like(m_it)  # lo stesso, con il ritardo che scivola piano: 8 millesimi ogni 80 secondi
for k in range(5):
    r_ = RM + k * 8 * HZ // 1000; a, b = max(k * 80 * HZ, r_), (k + 1) * 80 * HZ; italiano_s[a - r_:b - r_] = m_it[a:b]
estranea = np.stack([rumore(2) for _ in range(6)], 1)
pcm = lambda x: (x.clip(-1, 1) * 32767).astype("<i2").tobytes()
def wav(nome, x, lay): f = os.path.join(base, nome + ".flac"); ff("-f", "s16le", "-ar", str(HZ), "-ch_layout", lay, "-i", "pipe:0", f, dati=pcm(x)); return f
with ThreadPoolExecutor(3) as p:
    fi, fe, f7, fx, fd, fd7, fmi, fme, fsc = p.map(lambda a: wav(*a), (("it", italiano, "5.1(side)"), ("en", inglese, "5.1"), ("en7", settuno, "7.1"), ("altra", estranea, "5.1(side)"), ("en_d", inglese_d, "5.1"), ("en7_d", settuno_d, "7.1"), ("it_m", italiano_m, "5.1(side)"), ("en_m", inglese_m, "5.1"), ("it_s", italiano_s, "5.1(side)")))
srt, cap = os.path.join(base, "s.srt"), os.path.join(base, "c.txt")
open(srt, "w").write("1\n00:00:01,000 --> 00:00:03,000\nciao\n"); open(cap, "w").write(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1\nSTART=0\nEND=200\ntitle=Uno\n[CHAPTER]\nTIMEBASE=1/1\nSTART=200\nEND=400\ntitle=Due\n")
VID = ("-f", "lavfi", "-i", f"testsrc=s=320x180:r=24:d={DUR}"); X264 = ("-c:v", "libx264", "-preset", "ultrafast")
def film(nome, voce, orig, *extra, c1="ac3", c2="flac"):
    f = os.path.join(SRC, nome); ff(*VID, "-i", voce, "-i", orig, "-i", srt, "-i", cap, "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s", "-map_chapters", "4", *X264, "-c:a:0", c1, "-b:a:0", "640k", "-c:a:1", c2, "-b:a:1", "640k",
        "-metadata:s:a:0", "language=ita", "-metadata:s:a:1", "language=eng", *extra, f); return f
with ThreadPoolExecutor(3) as p:
    A, B, C, D, E5, E7, MX, SC = [q.result() for q in (p.submit(film, "Senza perdita.mkv", fi, fe), p.submit(film, "Sette uno.mkv", fi, f7), p.submit(film, "Diverse.mkv", fx, fe), p.submit(film, "Veloce.mkv", fi, fe, "-filter:a:0", "asetrate=50000,aresample=48000"), p.submit(film, "Coda.mkv", fi, fd), p.submit(film, "Coda sette.mkv", fi, fd7), p.submit(film, "Missaggio.mkv", fmi, fme), p.submit(film, "Scivolo.mkv", fsc, fme))]
stereo = os.path.join(SRC, "Stereo.mkv"); ff(*VID, "-i", fe, "-map", "0:v", "-map", "1:a", *X264, "-t", "20", "-ac", "2", stereo); corto = os.path.join(SRC, "Corto.mkv"); ff("-i", A, "-t", "60", "-map", "0", "-c", "copy", corto)
impronte = lambda: {x: hashlib.sha256(open(os.path.join(SRC, x), "rb").read()).hexdigest() for x in os.listdir(SRC)}
prima = impronte(); print("film finti pronti", flush=True)

# ---- richieste
chiama("/api/prove", {"tipo": "lavoro", "percorso": LAV}); Q = urllib.parse.quote
ok("file non scelto", chiama("/api/voci/tracce?percorso=" + Q(A))[0] == 400); ok("senza intestazione", chiama("/api/voci/confronta", {"a": 1}, {})[0] == 403)
def scegli(p): chiama("/api/prove", {"tipo": "audio", "percorso": p})
def confronta(p, voce=0, orig=1):
    scegli(p); s, r = chiama("/api/voci/confronta", {"percorso": p, "voce": voce, "base": orig})
    if s != 200: return {"stato": "rifiutato", "messaggio": r}
    while (c := chiama("/api/voci/stato")[1]["confronto"])["stato"] == "corso": time.sleep(.1)
    return c
def fine(i):
    while (l := next(x for x in chiama("/api/voci/stato")[1]["lavori"] if x["id"] == i))["stato"] in ("attesa", "corso", "copia"): time.sleep(.1)
    return l
def coda(c, nome, **k): return chiama("/api/voci/coda", {"id": c["id"], "dest": OUT, "nome_file": nome, "formato": "flac", "se_esiste": "nuovo", **k})
chiama("/api/prove", {"tipo": "dest", "percorso": OUT}); chiama("/api/prove", {"tipo": "dest", "percorso": SRC})
scegli(A); s, r = chiama("/api/voci/tracce?percorso=" + Q(A)); ok("tracce", [(t["codec"], t["senza_perdita"], t["lingua"]) for t in r["tracce"]] == [("ac3", False, "ita"), ("flac", True, "eng")], r)
scegli(stereo); ok("stereo: nessuna traccia adatta", chiama("/api/voci/tracce?percorso=" + Q(stereo))[1]["tracce"] == [])
ok("stessa traccia due volte", confronta(A, 0, 0)["stato"] == "rifiutato"); ok("troppo corto", "corto" in str(confronta(corto)))
c = confronta(C); ok("tracce estranee: rifiuta", c["stato"] == "errore" and "somigliano" in str(c["messaggio"]), c)
c = confronta(D); ok("velocità diversa: rifiuta", c["stato"] == "errore" and "Qui non posso" in str(c["messaggio"]), c)
ok("coda senza confronto", coda(c, "x.mkv")[0] == 400)

# ---- allineamento noto
c = confronta(A); e = c["esito"] or {}; ok("confronto riuscito", c["stato"] == "fatto" and e["polarita"] == -1 and len(e["tratti"]) == 3, c)
ok("ritardi giusti entro mezzo millisecondo", all(abs(r - v) < .5 for (_, r), (_, v) in zip(e["tratti"], MAPPA)), e.get("tratti")); ok("cambi al punto giusto entro 2 secondi", all(abs(q - s) < 2 for (q, _), (s, _) in zip(e["tratti"], MAPPA)), e.get("tratti"))
t = time.time(); s, a = chiama("/api/voci/anteprima", {"id": c["id"], "da": 200, "volume": 0}); print("     anteprima in secondi", round(time.time() - t, 1)); giu = lambda u: urllib.request.urlopen(f"http://127.0.0.1:{porta}" + u).read()
if s == 200:
    f = os.path.join(base, "ant.flac"); open(f, "wb").write(giu(a["nuova"])); y = onda(f, 0, ""); k = slice(200 * HZ, 230 * HZ)
    ok("anteprima: voci italiane a tempo, resto inglese", abs(len(y) / HZ - 30) < .1 and corr(y[:, 2], centro_giusto[k], 24) > .97 and corr(y[:, 0], inglese[k, 0], 12) > .999, (len(y), corr(y[:, 2], centro_giusto[k], 24), corr(y[:, 0], inglese[k, 0], 12)))
    open(f, "wb").write(giu(a["prima"])); ok("anteprima: traccia di partenza", abs(len(onda(f, 0, "")) / HZ - 30) < .1)
    if ok("anteprima: c'è il video", bool(a.get("video")), a) or a.get("video"):
        for q in ("nuova", "prima"):
            f = os.path.join(base, f"ant_{q}.mp4"); open(f, "wb").write(giu(a["video"][q])); z = onda(f, 0, "") if a["video"][q].endswith("mp4") else None
            qua = lambda file, t, n=1: np.frombuffer(ff("-ss", f"{t:.4f}", "-i", file, "-map", "0:v:0", "-frames:v", str(n), "-vf", "scale=160:90,format=gray", "-f", "rawvideo", "-"), "u1").reshape(n, -1).astype("f4")
            film_, mio_ = qua(A, 200 + 14.5, 25), qua(f, 15)[0]; d = int(np.abs(film_ - mio_).mean(1).argmin())  # 25 immagini del film attorno a quella giusta, la numero 12
            ok(f"anteprima video, {q}: immagini al momento giusto", abs(d - 12) <= 1, d)
            suono = onda(os.path.join(base, "ant.flac"), 0, "") if q == "prima" else y
            if open(f, "rb").read(4) == b"\x1aE\xdf\xa3":  # finestra di Linux: Opus stereo, quindi non identico; deve essere lo stesso suono, al momento giusto
                mono = lambda *e: np.frombuffer(ff(*e, "-ac", "1", "-ar", str(HZ), "-f", "f32le", "-"), "<f4"); a_, b_ = mono("-i", f, "-map", "0:a"), suono[:, [0, 1, 2, 4, 5]] @ np.array([.5, .5, .707, .354, .354], "f4")
                v = [corr(a_[k * HZ:(k + 1) * HZ], b_[k * HZ:(k + 1) * HZ], 24) for k in (2, 9, 15, 22, 28)]; ok(f"anteprima video, {q}: stesso audio dell'anteprima", min(v) > .9, v)
            else: ok(f"anteprima video, {q}: stesso audio dell'anteprima", len(z) and corr(z[:, 2], suono[:, 2], 12) > .999)
else: ok("anteprima", False, a)
for nome, k in (("formato", {"formato": "mp3"}), ("estensione", {"nome_file": "x.mp4"}), ("nome", {"nome_file": r"..\x.mkv"}), ("id", {"id": "zz"})): ok("rifiuta: " + nome, coda(c, "x.mkv", **k)[0] == 400)
def controlla(nome, l, orig, lay, durata=DUR):
    ok(nome + ": riuscito", l["stato"] == "fatto", l)
    if l["stato"] != "fatto": return
    y = onda(l["uscita"], 0, lay); lon = [corr(y[s * HZ:(s + 5) * HZ, 2], centro_giusto[s * HZ:(s + 5) * HZ]) for s in range(5, DUR - 10, 5) if not any(abs(s + 2 - q) < 8 for q, _ in MAPPA)]
    ok(nome + ": voci a tempo ovunque", min(lon) > .9, (min(lon), lon.index(min(lon)))); ok(nome + ": durata", abs(len(y) / HZ - durata) < .1, len(y) / HZ)
    p = json.loads(sp.run(["ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-of", "json", l["uscita"]], capture_output=True).stdout); tipi = [q["codec_type"] for q in p["streams"]]
    ok(nome + ": tutte le tracce, capitoli e lingua", tipi == ["video", "audio", "audio", "audio", "subtitle"] and len(p["chapters"]) == 2 and p["streams"][1]["tags"]["language"] == "ita" and p["streams"][1]["disposition"]["default"] == 1, p["streams"][1]); return y
l = fine(coda(c, "Uno.mkv")[1]["id"]); y = controlla("FLAC", l, inglese, "5.1")
if y is not None:
    v = np.frombuffer(ff("-i", l["uscita"], "-map", "0:a:0", "-f", "s32le", "-"), "<i4").reshape(-1, 6) >> 16; o = np.frombuffer(pcm(inglese), "<i2").reshape(-1, 6); m = min(len(v), len(o))
    ok("FLAC: gli altri 5 canali identici all'originale, campione per campione", m > n - 200 and all((v[:m, q] == o[:m, q]).all() for q in (0, 1, 3, 4, 5)), [int((v[:m, q] != o[:m, q]).sum()) for q in range(6)])
    m = lambda f, q: ff("-i", f, "-map", q, "-c", "copy", "-f", "md5", "-"); ok("tracce originali identiche", m(l["uscita"], "0:a:1") == m(A, "0:a:0") and m(l["uscita"], "0:a:2") == m(A, "0:a:1") and m(l["uscita"], "0:v") == m(A, "0:v"))
    scegli(l["uscita"]); ok("rifacendo il lavoro la traccia creata non si propone", len(chiama("/api/voci/tracce?percorso=" + Q(l["uscita"]))[1]["tracce"]) == 2)
# ---- quali tracce tenere: solo la nuova, oppure la nuova e una sola delle altre
scegli(A); r = chiama("/api/voci/tracce?percorso=" + Q(A))[1]; ok("elenco di tutte le tracce", [t["indice"] for t in r["tutte"]] == [0, 1], r); r = chiama("/api/voci/tracce?percorso=" + Q(stereo))[1]; ok("stereo: nell'elenco, ma non adatta", r["tracce"] == [] and len(r["tutte"]) >= 1, r)
c = confronta(A); md = lambda f, q: ff("-i", f, "-map", q, "-c", "copy", "-f", "md5", "-")
for tieni in ([], [0], [1]):
    l = fine(coda(c, f"Tieni {tieni}.mkv", tieni=tieni)[1]["id"]); ok(f"tieni {tieni}: riuscito, con il messaggio giusto", l["stato"] == "fatto" and "scelto" in str(l["messaggio"]), l)
    if l["stato"] != "fatto": continue
    p = json.loads(sp.run(["ffprobe", "-v", "error", "-show_streams", "-show_chapters", "-of", "json", l["uscita"]], capture_output=True).stdout); a = [q for q in p["streams"] if q["codec_type"] == "audio"]
    ok(f"tieni {tieni}: ci sono solo quelle", len(a) == 1 + len(tieni) and "Upmix51" in a[0]["tags"]["title"] and a[0]["disposition"]["default"] == 1 and [q["codec_type"] for q in p["streams"]][-1] == "subtitle" and len(p["chapters"]) == 2, p["streams"])
    ok(f"tieni {tieni}: identiche all'originale", all(md(l["uscita"], f"0:a:{n + 1}") == md(A, f"0:a:{q}") for n, q in enumerate(tieni)) and md(l["uscita"], "0:v") == md(A, "0:v"))
for q in ([5], ["0"], "0", [True], None): ok(f"tieni: rifiuta {q!r}", coda(c, "x.mkv", tieni=q)[0] == 400)
ok("sovrascrivere l'originale: avvisa che si perdono tracce", coda(c, os.path.basename(A), dest=SRC, se_esiste=None, tieni=[0])[1].get("perse") is True); ok("sovrascrivere l'originale tenendo tutto: nessuna perdita", coda(c, os.path.basename(A), dest=SRC, se_esiste=None, tieni=[0, 1])[1].get("perse") is False); scegli(stereo)
ok("cambiando file il confronto si dimentica", chiama("/api/voci/stato")[1]["confronto"]["stato"] == "vuoto")
c = confronta(B); ok("7.1: ritardi giusti", c["stato"] == "fatto" and all(abs(r - v) < .5 for (_, r), (_, v) in zip(c["esito"]["tratti"], MAPPA)), c)
la, lb = coda(c, "Sette.mkv")[1], coda(c, "Sette DD.mkv", formato="ac3")[1]; controlla("FLAC 7.1", fine(la["id"]), settuno, "7.1"); y = controlla("Dolby Digital da 7.1", fine(lb["id"]), settuno, "5.1")
if y is not None: ok("Dolby Digital: canali laterali conservati", corr(y[:, 0], inglese[:len(y), 0]) > .95 and corr(y[:, 4], lati[2][:len(y)]) > .95, (corr(y[:, 0], inglese[:len(y), 0]), corr(y[:, 4], lati[2][:len(y)])))
# ---- un tratto con audio diverso: lì si passa per intero alla traccia delle voci
def tratto_diverso(nome, l, orig, lay):
    ok(nome + ": riuscito", l["stato"] == "fatto", l)
    if l["stato"] != "fatto": return
    y = onda(l["uscita"], 0, lay); d, f = slice((DA + 1) * HZ, (AL - 1) * HZ), slice((DA - 25) * HZ, (DA - 4) * HZ)
    ls = 6 if lay == "7.1" else 4
    g = slice((VA + 1) * HZ, (VB - 1) * HZ); resto = lambda k: y[g, k] - (y[g, k] * tutto[g, k]).sum() / (tutto[g, k] ** 2).sum() * tutto[g, k]
    ok(nome + ": niente voce inglese dalle altre casse", all(corr(y[g, k], tutto[g, k], 24) > .9 and abs(corr(resto(k), en[g])) < .05 for k in (0, 1)), [(corr(y[g, k], tutto[g, k], 24), corr(resto(k), en[g])) for k in (0, 1)])
    ok(nome + ": dentro il tratto solo il doppiaggio", corr(y[d, 0], tutto[d, 0], 24) > .9 and corr(y[d, ls], tutto[d, 4], 24) > .9 and corr(y[d, 2], tutto[d, 2], 24) > .9 and abs(corr(y[d, 0], orig[d, 0], 24)) < .1, [corr(y[d, a], tutto[d, b], 24) for a, b in ((0, 0), (ls, 4), (2, 2))])
    ok(nome + ": fuori resta l'originale", corr(y[f, 0], orig[f, 0]) > .95 and corr(y[f, ls], orig[f, ls] if lay == orig_lay(orig) else lati[2][f]) > .9 and corr(y[380 * HZ:395 * HZ, 0], orig[380 * HZ:395 * HZ, 0]) > .95)
    liv = [float(np.sqrt((y[int(s * HZ):int(s * HZ) + HZ // 2, 0] ** 2).mean())) for s in np.arange(DA - 6, AL + 6, .5)]; ok(nome + ": nessun buco e nessun picco ai bordi", min(liv) > .002 and np.abs(y[:, [0, 1, 4, 5]]).max() < 1, min(liv)); return y  # il centrale di questi film finti supera il massimo già da solo, nel Dolby Digital
orig_lay = lambda x: "7.1" if x.shape[1] == 8 else "5.1"
c = confronta(A); ok("film normale: nessun tratto diverso", c["esito"]["interi"] == [], c["esito"]["interi"])
c = confronta(E5); e = c["esito"] or {}; q = e.get("interi") or []; ok("voce inglese dalle altre casse: tratto trovato", len(q) == 3 and VA - 8 < q[0][0] <= VA + .5 and VB - .5 <= q[0][1] < VB + 8, q); ok("voce inglese piano, come un narratore: tratto trovato", len(q) == 3 and PA - 8 < q[1][0] <= PA + 1.5 and PB - 1.5 <= q[1][1] < PB + 8, q); q = q[2:]; ok("tratto diverso trovato, bordi entro 4 secondi", len(q) == 1 and DA - 4 < q[0][0] <= DA + .5 and AL - .5 <= q[0][1] < AL + 4, c)
ok("tratto diverso: segnalato una volta", [k["tipo"] for k in e.get("critici", []) if k["a"] > DA and k["da"] < AL] == ["diverse"], e.get("critici")); ok("tratto diverso: ritardi intatti", len(e.get("tratti", [])) == 3 and all(abs(r - v) < .5 for (_, r), (_, v) in zip(e["tratti"], MAPPA)), e.get("tratti"))
s, a = chiama("/api/voci/anteprima", {"id": c["id"], "da": DA - 10, "volume": 0}); f = os.path.join(base, "ant2.flac"); open(f, "wb").write(giu(a["nuova"])) if s == 200 else None
la, lb = coda(c, "Coda F.mkv")[1], coda(c, "Coda D.mkv", formato="ac3")[1]; y = tratto_diverso("Coda FLAC", fine(la["id"]), inglese_d, "5.1"); tratto_diverso("Coda Dolby Digital", fine(lb["id"]), inglese_d, "5.1")
if y is not None:
    ok("Coda FLAC: fuori dal tratto campioni identici", all((np.round(y[g, q] * 32768) == np.frombuffer(pcm(inglese_d[g][:, q]), "<i2")).all() for g in (slice(0, (VA - 10) * HZ), slice((VB + 10) * HZ, (PA - 10) * HZ), slice((PB + 10) * HZ, (DA - 6) * HZ), slice((AL + 6) * HZ, 395 * HZ)) for q in (0, 1, 3, 4, 5)))
    # secondo per secondo, lontano dai cambi: dentro il tratto la lettura può essere spostata, fuori no. Non più di .9: il Dolby Digital ricrea i rumori in modo un po' diverso a ogni lettura
    z = onda(f, 0, ""); y = y[(DA - 10) * HZ:(DA + 20) * HZ]; bordi = [v - DA + 10 for v in q[0]]
    w = [min(corr(z[k * HZ:(k + 1) * HZ, x], y[k * HZ:(k + 1) * HZ, x], 24) for x in (0, 2)) for k in range(30) if all(k + 1 < b - 2 or k > b + 2 for b in bordi)]
    ok("Coda: l'anteprima è uguale al film finito", len(w) > 15 and min(w) > .9, [round(v, 3) for v in w]); print("     secondi confrontati", len(w), "minimo", round(min(w), 3))
i = c["id"]; s, a = chiama("/api/voci/correggi", {"id": i, "da": 110}); q = a.get("esito", {}); ok("correzione a mano: aggiunta", s == 200 and [110, 140] in q["interi"] and q["mano"] == [[110, 140]] and len(q["interi"]) == 4, a)
s, a = chiama("/api/voci/anteprima", {"id": i, "da": 112, "volume": 0}); open(f, "wb").write(giu(a["nuova"])); z = onda(f, 0, "")[:25 * HZ]; k = slice(112 * HZ, 137 * HZ); ok("correzione a mano: solo la traccia delle voci (compressa, quindi non identica alla base)", .9 < corr(z[:, 0], tutto[k, 0], 24) < .995 and corr(z[:, 2], tutto[k, 2], 24) > .97, (corr(z[:, 0], tutto[k, 0], 24), corr(z[:, 2], tutto[k, 2], 24)))
s, a = chiama("/api/voci/correggi", {"id": i, "da": 110, "togli": True}); ok("correzione a mano: tolta", s == 200 and a["esito"]["mano"] == [] and a["esito"]["interi"] == e["interi"], a); ok("correzione a mano: rifiuta senza un punto", chiama("/api/voci/correggi", {"id": i})[0] == 400)
c = confronta(E7); la, lb = coda(c, "Coda 7.mkv")[1], coda(c, "Coda 7D.mkv", formato="ac3")[1]; tratto_diverso("Coda 7.1", fine(la["id"]), settuno_d, "7.1"); tratto_diverso("Coda Dolby da 7.1", fine(lb["id"]), settuno_d, "5.1")
c = confronta(MX); e = c["esito"] or {}; ok("altro missaggio: accettato con l'avviso", c["stato"] == "fatto" and e.get("missaggio") is True, c); ok("altro missaggio: ritardo giusto", abs(e.get("tratti", [[0, 0]])[0][1] + 220) < 1 and e.get("polarita") == 1, e.get("tratti"))
if e:
    l = fine(coda(c, "Mix.mkv")[1]["id"]); y = onda(l["uscita"], 0, "5.1"); g = [slice(s * HZ, (s + 5) * HZ) for s in range(5, 385, 20) if not any(a - 2 < s + 5 and s < b + 2 for a, b in e["interi"])]
    ok("altro missaggio: voci a tempo, resto inglese", len(g) > 10 and min(corr(y[k, 2], centro_m[k], 24) for k in g) > .95 and min(corr(y[k, 0], inglese_m[k, 0]) for k in g) > .999, (len(g), e["interi"]))
c = confronta(SC); e = c["esito"] or {}; q = [r for _, r in e.get("tratti", [])]; ok("ritardo che scivola piano: seguito a piccoli passi", c["stato"] == "fatto" and e.get("missaggio") is True and 3 <= len(q) <= 6 and all(-20 < b - a < -5 for a, b in zip(q, q[1:])) and abs(q[0] + 220) < 10 and abs(q[-1] + 252) < 10, c)
if e:
    s, a = chiama("/api/voci/anteprima", {"id": c["id"], "da": 340, "volume": 0}); f = os.path.join(base, "ant3.flac"); open(f, "wb").write(giu(a["nuova"])); z = onda(f, 0, ""); k = slice(340 * HZ, 370 * HZ); ok("ritardo che scivola piano: voci a tempo verso la fine, entro un centesimo", corr(z[:, 2], centro_m[k], 480 + 24) > .8, corr(z[:, 2], centro_m[k], 504))
c = confronta(A); ok("film normale: nessun avviso sul missaggio", not c["esito"].get("missaggio"))
c = confronta(B)
# ---- file che c'è già, annullamento, avanzi
f = os.path.join(OUT, "gia.mkv"); open(f, "wb").write(b"vecchio"); s, r = coda(c, "gia.mkv", se_esiste=None); ok("chiede se sovrascrivere", r == {"esiste": "gia.mkv", "originale": False, "perse": False}, r)
s, r = coda(c, os.path.basename(B), dest=SRC, se_esiste=None); ok("avvisa che è l'originale", r.get("originale") is True, r)
x, z = coda(c, "ann.mkv")[1]["id"], coda(c, "ann2.mkv")[1]["id"]; time.sleep(1.2); [chiama("/api/voci/annulla", {"id": q}) for q in (z, x)]; t = time.time(); l = [fine(q)["stato"] for q in (x, z)]
ok("annullati subito", l == ["annullato"] * 2 and time.time() - t < 6 and not os.path.exists(os.path.join(OUT, "ann.mkv")), (l, time.time() - t))
s, r = chiama("/api/voci/confronta", {"percorso": B, "voce": 0, "base": 1}); time.sleep(1); t = time.time(); chiama("/api/voci/ferma", {"x": 1}); ok("confronto fermato subito", time.time() - t < 6 and chiama("/api/voci/stato")[1]["confronto"]["stato"] == "vuoto")
chiama("/api/voci/rimuovi", {"x": 1}); ok("elenco pulito", chiama("/api/voci/stato")[1]["lavori"] == []); scegli(stereo); time.sleep(2)
ok("originali intatti", impronte() == prima); ok("nessun avanzo", not [x for d, c, f in os.walk(LAV) for x in c + f if x not in ("Upmix51_temp", "sessione")], [x for x in os.walk(LAV)])
print("Prove non riuscite:", falliti)
