"""Prove della sezione Foto, contro il programma acceso con UPMIX51_PROVE=1. Serve Pillow: usare costruzione/venv.
Uso: python prova_foto.py PORTA CARTELLA_NUOVA FOTO_VERA.jpg [veloce]. Le immagini di prova le crea da solo; l'originale si legge soltanto."""
import base64, hashlib, io, json, os, sys, time, urllib.error, urllib.parse, urllib.request
import numpy as np
from PIL import Image, ImageCms
sys.stdout.reconfigure(encoding="utf-8")
porta, base, VERA = sys.argv[1], os.path.abspath(sys.argv[2]), sys.argv[3]; VELOCE = "veloce" in sys.argv
SRC, LAV, OUT = (rf"{base}\{x}" for x in ("Foto AC⁄DC è 東京", "Lavoro", "Risultati")); falliti = 0
for d in (SRC, LAV, OUT, base + r"\vuota"): os.makedirs(d, exist_ok=True)


def chiama(u, corpo=None, h={"X-Converti": "1"}):
    r = urllib.request.Request(f"http://127.0.0.1:{porta}" + u, None if corpo is None else json.dumps(corpo).encode(), {"Content-Type": "application/json", **h})
    try:
        with urllib.request.urlopen(r, timeout=200) as x: return x.status, json.loads(x.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())


def ok(nome, cond, dettaglio=""):
    global falliti
    falliti += not cond; print("OK  " if cond else "ERRORE", nome, "" if cond else str(dettaglio)[:600], flush=True)


Q = urllib.parse.quote; A = lambda p: chiama("/api/foto/analizza?percorso=" + Q(p)); testo = lambda r: json.dumps(r, ensure_ascii=False)
def fine(i):
    while (l := next(x for x in chiama("/api/foto/stato")[1]["lavori"] if x["id"] == i))["stato"] in ("attesa", "corso", "copia"): time.sleep(.1)
    return l
def coda(p, nome, **k): return chiama("/api/foto/coda", {"percorso": p, "dest": OUT, "nome_file": nome, "se_esiste": "nuovo", **k})
def fai(p, nome, **k):
    s, r = coda(p, nome, **k); return fine(r["id"]) if "id" in r else r


v = Image.open(VERA).convert("RGB"); v = v.crop((0, 0, 170, 120)); a = np.asarray(v)
ex = Image.Exif(); ex[0x0112] = 6; ex[0x010F] = "Prova"; ex.get_ifd(0x8769)[0x9003] = "2026:12:28 10:00:00"; ex.get_ifd(0x8769)[0xA002] = 170; ex.get_ifd(0x8825)[1] = "N"
icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes(); alfa = v.copy(); m = Image.new("L", v.size, 0); m.paste(255, (40, 30, 130, 90)); alfa.putalpha(m)
F = {"ruotata.jpg": lambda p: v.save(p, exif=ex, icc_profile=icc, dpi=(300, 300)), "alfa.png": alfa.save, "grigia.png": v.convert("L").save, "cmyk.jpg": v.convert("CMYK").save, "tavolozza.png": v.convert("P").save,
     "sedici.png": Image.fromarray(np.asarray(v.convert("L")).astype("u2") * 257).save, "web.webp": v.save, "vecchia.bmp": v.save, "scansione.tif": v.save, "bn.tif": v.convert("1").save}
for n, f in F.items(): f(rf"{SRC}\{n}")
open(SRC + r"\rotta.jpg", "wb").write(open(SRC + r"\ruotata.jpg", "rb").read()[:-400]); open(SRC + r"\finta.png", "wb").write(b"non sono una foto"); open(SRC + r"\telefono.heic", "wb").write(b"x" * 99)
v.save(SRC + r"\animata.webp", save_all=True, append_images=[v.rotate(180)]); v.resize((1, 1)).save(SRC + r"\minima.png")
impronte = lambda: {n: hashlib.sha256(open(rf"{SRC}\{n}", "rb").read()).hexdigest() for n in os.listdir(SRC)}
prima = impronte()

chiama("/api/prove", {"tipo": "lavoro", "percorso": LAV})
ok("foto non scelta", A(SRC + r"\web.webp")[0] == 400); ok("senza intestazione", chiama("/api/foto/coda", {"a": 1}, {})[0] == 403)
for p in (SRC, base + r"\vuota"): chiama("/api/prove", {"tipo": "video", "percorso": p})
chiama("/api/prove", {"tipo": "dest", "percorso": OUT}); chiama("/api/prove", {"tipo": "dest", "percorso": SRC})
s, r = chiama("/api/foto/apri?percorso=" + Q(SRC)); ok("cartella", s == 200 and len(r["file"]) == len(prima) - 1, r)
ok("cartella senza foto", chiama("/api/foto/apri?percorso=" + Q(base + r"\vuota"))[0] == 400)
for n in F:
    s, r = A(rf"{SRC}\{n}"); w, h = (120, 170) if n == "ruotata.jpg" else (170, 120)
    ok("apre " + n, s == 200 and (r["larghezza"], r["altezza"]) == (w, h) and Image.open(io.BytesIO(base64.b64decode(r["vista"].split(",")[1]))).size == (w, h), r)
for n in ("rotta.jpg", "finta.png", "telefono.heic", "animata.webp"): s, r = A(rf"{SRC}\{n}"); ok("rifiuta " + n, s == 400 and "errore" in r, r)
# riduzione, da ogni formato
rif = np.asarray(v.resize((85, 60), Image.Resampling.LANCZOS)).astype(int)
for n in F:
    mis = (60, 85) if n == "ruotata.jpg" else (85, 60); est = ".webp" if n == "web.webp" else ".jpg" if n in ("ruotata.jpg", "cmyk.jpg") else ".png"
    l = fai(rf"{SRC}\{n}", n[:-4] + "_rid" + est, op="riduci", misura=mis); buona = l.get("stato") == "fatto"; ok("riduce " + n, buona and Image.open(l["uscita"]).size == mis, l)
    if buona and n in ("web.webp", "vecchia.bmp", "scansione.tif", "cmyk.jpg"): d = abs(np.asarray(Image.open(l["uscita"]).convert("RGB")).astype(int) - rif).mean(); ok("  colori giusti", d < 6, d)
    if buona and n in ("grigia.png", "sedici.png"): i = Image.open(l["uscita"]); d = abs(np.asarray(i).astype(int) - np.asarray(v.convert("L").resize((85, 60), Image.Resampling.LANCZOS)).astype(int)).mean(); ok("  resta in grigio", i.mode == "L" and d < 2, (i.mode, d))
    if buona and n == "alfa.png": i = Image.open(l["uscita"]); ok("  trasparenza", i.mode == "RGBA" and i.getpixel((0, 0))[3] == 0 and i.getpixel((42, 30))[3] == 255)
    if buona and n == "ruotata.jpg":
        i = Image.open(l["uscita"]); e = i.getexif(); d = abs(np.asarray(i).astype(int) - np.asarray(v.rotate(-90, expand=True).resize((60, 85), Image.Resampling.LANCZOS)).astype(int)).mean()
        ok("  dritta, con data, luogo, profilo e risoluzione", d < 6 and 0x0112 not in e and e[0x010F] == "Prova" and e.get_ifd(0x8769)[0x9003].startswith("2026") and e.get_ifd(0x8769)[0xA002] == 60 and e.get_ifd(0x8825)[1] == "N" and i.info.get("icc_profile") == icc and round(i.info["dpi"][0]) == 300, (d, dict(e)))
l = fai(SRC + r"\alfa.png", "alfa.jpg", op="riduci", misura=(85, 60)); ok("trasparenza in JPEG: sfondo bianco", min(Image.open(l["uscita"]).getpixel((2, 2))) > 245, l)
# richieste sbagliate
W = SRC + r"\web.webp"
for n, k in (("più grande", dict(op="riduci", misura=[171, 120])), ("uguale", dict(op="riduci", misura=[170, 120])), ("zero", dict(op="riduci", misura=[0, 5])), ("testo", dict(op="riduci", misura="ab")), ("scala 3", dict(op="ingrandisci", scala=3)), ("senza scala", dict(op="ingrandisci"))):
    ok("rifiuta: " + n, coda(W, "x.png", **k)[0] == 400)
ok("rifiuta: formato", coda(W, "x.exe", op="riduci", misura=[9, 9])[0] == 400); ok("rifiuta: nome", coda(W, r"..\x.png", op="riduci", misura=[9, 9])[0] == 400)
# file che c'è già
p = OUT + r"\gia.png"; open(p, "wb").write(b"vecchio"); k = dict(op="riduci", misura=[85, 60])
s, r = coda(W, "gia.png", **{**k, "se_esiste": None}); ok("chiede se sovrascrivere", r == {"esiste": "gia.png", "originale": False}, r)
l = fai(W, "gia.png", **k); ok("file nuovo", l["uscita"].endswith("gia_2.png") and open(p, "rb").read() == b"vecchio", l)
l = fai(W, "gia.png", **{**k, "se_esiste": "sovrascrivi"}); ok("sovrascritto", l["uscita"] == p and Image.open(p).size == (85, 60) and "sostituito" in testo(l), l)
s, r = chiama("/api/foto/coda", {"percorso": W, "dest": SRC, "nome_file": "web.webp", **k}); ok("avvisa che è l'originale", r.get("originale") is True, r)
# prova di un punto e ingrandimento
s, r = chiama("/api/foto/prova", {"percorso": SRC + r"\ruotata.jpg", "scala": 2, "x": 9999, "y": -5}); i = lambda k: Image.open(io.BytesIO(base64.b64decode(r[k].split(",")[1])))
ok("prova di un punto", s == 200 and i("normale").size == i("nuova").size == (240, 340) and i("normale").tobytes() != i("nuova").tobytes(), str(r)[:200])
if not VELOCE:
    t = time.time(); s, r = coda(SRC + r"\alfa.png", "alfa_2x.png", op="ingrandisci", scala=2); l = fine(r["id"]); g = Image.open(l["uscita"])
    ok("ingrandita 2x con trasparenza", l["stato"] == "fatto" and g.size == (340, 240) and g.getpixel((0, 0))[3] == 0 and g.getpixel((170, 120))[3] == 255, l); print("     secondi", round(time.time() - t, 1))
    l = fai(SRC + r"\ruotata.jpg", "r4.jpg", op="ingrandisci", scala=4, effetto="deciso"); g = Image.open(l["uscita"]); d = abs(np.asarray(g.resize((120, 170), Image.Resampling.LANCZOS)).astype(int) - np.asarray(v.rotate(-90, expand=True)).astype(int)).mean()
    ok("ingrandita 4x, stessa foto e dritta", g.size == (480, 680) and d < 8 and g.getexif()[0x010F] == "Prova", (l, d))
    l = fai(SRC + r"\minima.png", "minima.png", op="ingrandisci", scala=4); ok("un solo pixel", l["stato"] == "fatto" and Image.open(l["uscita"]).size == (4, 4), l)
s, r = coda(W, "ann.png", op="ingrandisci", scala=4); s, r2 = coda(W, "ann2.png", op="ingrandisci", scala=4); time.sleep(2.5)
for x in (r2, r): chiama("/api/foto/annulla", {"id": x["id"]})
t = time.time(); l, l2 = fine(r["id"]), fine(r2["id"]); ok("annullate subito", l["stato"] == l2["stato"] == "annullato" and time.time() - t < 3 and not os.path.exists(OUT + r"\ann.png"), (l, l2))
chiama("/api/foto/rimuovi", {"x": 1}); ok("elenco pulito", chiama("/api/foto/stato")[1]["lavori"] == [])
time.sleep(1); ok("originali intatti", impronte() == prima); ok("nessun avanzo", not [x for d, c, f in os.walk(LAV) for x in c + f], os.listdir(LAV))
print("Prove non riuscite:", falliti)
