"""Foto: ingrandimento con un modello di intelligenza artificiale e riduzione, sempre con il processore."""
import base64
import io
import json
import math
import os
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

import comune
from comune import Errore, M, sp

FORMATI = ("jpg", "jpeg", "png", "webp")  # quelli in cui si salva
ESTENSIONI = {"." + e for e in FORMATI} | {".bmp", ".tif", ".tiff"}
MASSIMO = 100e6  # pixel del risultato: oltre servirebbero troppa memoria e troppe ore
LATO_PROVA = 176  # un solo riquadro del modello, vedi foto_motore.py


def _processori():
    """Quanti processori si possono usare: in Docker vale il limite dato al contenitore."""
    n = os.cpu_count() or 2
    try:
        quota, periodo = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        return min(n, max(1, round(int(quota) / int(periodo)))) * 2 if quota != "max" else n
    except (OSError, ValueError):
        return n


FILI = max(1, _processori() // 2)
MODELLO = str(comune.APP / "modelli" / "4xRealWebPhoto_v4_dat2_fp32_opset17.onnx")
NATURALE = .7  # quanto conta il modello rispetto all'ingrandimento normale; la pagina lo mostra nella prova
lavori = []
novita = threading.Condition()
blocco_prova = threading.Lock()
prova = {"processo": None, "giro": 0}
velocita = {"secondi": 60 / FILI, "misurata": False}  # per ogni riquadro; si corregge con le misure vere
IN_CORSO = ("attesa", "corso", "copia")


def apri(percorso):
    """I file di una cartella scelta, oppure il file scelto."""
    p = comune.scelto(percorso)
    if p.is_dir():
        try:
            return {"file": comune.file_in(p, ESTENSIONI)}
        except comune.ErrorePC:
            raise Errore("In questa cartella non ci sono foto che posso aprire.")
    return {"file": [str(p)]}


def leggi(percorso):
    from PIL import Image
    p = comune.scelto(percorso)
    if not p.is_file():
        raise Errore("Scegli una foto.")
    if p.suffix.lower() in (".heic", ".heif", ".avif"):
        raise Errore("Le foto HEIC e AVIF non si possono aprire: esportale prima in JPEG.")
    Image.MAX_IMAGE_PIXELS = None
    try:
        im = Image.open(p)
        if im.format not in ("JPEG", "MPO", "PNG", "WEBP", "BMP", "TIFF"):
            raise Errore("Questo formato non è supportato: servono JPEG, PNG, WebP, BMP o TIFF.")
        if im.format != "MPO" and getattr(im, "n_frames", 1) > 1:
            raise Errore("Questo file contiene più immagini, per esempio un'animazione: non è supportato.")
        if im.width * im.height > 2 * MASSIMO:
            raise Errore("Questa foto è troppo grande.")
        return p, im
    except Errore:
        raise
    except Exception:  # noqa: BLE001 - Pillow ha molti errori diversi per un file rovinato
        raise Errore("Non riesco a leggere questa foto: il file potrebbe essere rovinato.")


def misura(im):
    """Larghezza e altezza della foto dritta."""
    return (im.height, im.width) if im.getexif().get(0x0112, 1) in (5, 6, 7, 8) else im.size


def analizza(percorso):
    from PIL import ImageOps
    p, im = leggi(percorso)
    w, h = misura(im)
    try:
        formato = "JPEG" if im.format == "MPO" else im.format
        if im.mode in ("RGB", "RGBA", "L", "LA", "P"):
            im.draft("RGB", (1400, 1400))
            im = ImageOps.exif_transpose(im)
        else:  # CMYK, 16 bit...
            import foto_motore
            im = foto_motore.apri(p)[0]
        im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
        im.thumbnail((1400, 1400))
        b = io.BytesIO()
        im.save(b, "WEBP", quality=85)
    except Exception:  # noqa: BLE001
        raise Errore("Non riesco a leggere questa foto: il file potrebbe essere rovinato.")
    est = p.suffix.lower().lstrip(".")
    return {"percorso": str(p), "nome": p.name, "larghezza": w, "altezza": h, "byte": p.stat().st_size, "formato": formato,
            "estensione": est if est in FORMATI else "png", "vista": "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode(),
            "secondi": stima(w, h), "misurata": velocita["misurata"], "scale": [s for s in (2, 4) if w * h * s * s <= MASSIMO], "lato_prova": LATO_PROVA, "naturale": NATURALE}


def stima(w, h):
    import foto_motore
    return round(foto_motore.quanti(w, h) * velocita["secondi"] + 3)


def avvia_motore(cartella, **istruzioni):
    file = cartella / "istruzioni.json"
    istruzioni.update(stato=str(cartella / "stato.json"), modello=MODELLO, fili=FILI)
    file.write_text(json.dumps(istruzioni), encoding="utf-8")
    io_stesso = [sys.executable, "--foto"] if getattr(sys, "frozen", False) else [sys.executable, str(comune.APP / "foto_motore.py")]
    # su Linux il programma impacchettato ritrova da solo le proprie librerie
    return sp.Popen(io_stesso + [str(file)], stdout=sp.DEVNULL, stderr=sp.DEVNULL)


def stato_motore(cartella):
    try:
        return json.loads((cartella / "stato.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ricorda_velocita(s):
    if s.get("secondi"):
        velocita.update(secondi=s["secondi"], misurata=True)


def controlla(s, uscita=0):
    if s.get("fine"):
        return s
    if s.get("errore") == "memoria" or not s.get("errore") and uscita == -9:  # Linux chiude di colpo chi ne chiede troppa
        raise Errore("Non c'è abbastanza memoria libera: chiudi qualche programma e riprova.")
    raise Errore("Elaborazione della foto non riuscita: {errore}", errore=s.get("errore") or "?")


def ferma_prova():
    with blocco_prova:
        prova["giro"] += 1
        if prova["processo"]:
            prova["processo"].kill()
    return {}


def fai_prova(r):
    """Un pezzetto della foto, ingrandito nei due modi, da confrontare prima di lanciare tutto."""
    p, im = leggi(r.get("percorso"))
    w, h = misura(im)
    im.close()
    scala = 4 if r.get("scala") == 4 else 2
    lato = min(LATO_PROVA, w), min(LATO_PROVA, h)
    x, y = (max(0, min(int(float(r.get(k) or 0)), t - n)) for k, t, n in (("x", w, lato[0]), ("y", h, lato[1])))
    ferma_prova()
    cartella = comune.temp("stima_foto_" + uuid.uuid4().hex[:8])
    try:
        with blocco_prova:
            mio = prova["giro"]
            q = prova["processo"] = avvia_motore(cartella, src=str(p), op="ingrandisci", scala=scala, ritaglio=[x, y, x + lato[0], y + lato[1]],
                                                 normale=str(cartella / "normale.png"), out=str(cartella / "nuova.png"))
        q.wait()
        with blocco_prova:
            if prova["giro"] != mio:
                return {"fermata": True}
            prova["processo"] = None
        s = controlla(stato_motore(cartella), q.returncode)
        dati = lambda n: "data:image/png;base64," + base64.b64encode((cartella / n).read_bytes()).decode()
        return {"normale": dati("normale.png"), "nuova": dati("nuova.png"), "x": x, "y": y, "lati": lato, "secondi": stima(w, h)}
    finally:
        comune.pulisci(cartella.name)


def accoda(r):
    p, im = leggi(r.get("percorso"))
    w, h = misura(im)
    im.close()
    if r.get("op") == "riduci":
        try:
            nw, nh = int(r["misura"][0]), int(r["misura"][1])
        except (KeyError, TypeError, ValueError, IndexError):
            raise Errore("Scrivi una misura valida.")
        if not (0 < nw <= w and 0 < nh <= h) or (nw, nh) == (w, h):
            raise Errore("La nuova misura deve essere più piccola di quella attuale.")
        cosa = {"op": "riduci", "misura": [nw, nh]}
    else:
        scala = r.get("scala")
        if scala not in (2, 4):
            raise Errore("Scegli di quanto ingrandire la foto.")
        if w * h * scala * scala > MASSIMO:
            raise Errore("Il risultato sarebbe troppo grande: scegli un ingrandimento minore.")
        nw, nh = w * scala, h * scala
        cosa = {"op": "ingrandisci", "scala": scala, "forza": 1 if r.get("effetto") == "deciso" else NATURALE}
    nome = str(r.get("nome_file") or "").strip()
    base, est = os.path.splitext(nome)
    if est.lower().lstrip(".") not in FORMATI or not base or len(base) > 200 or comune.NOME_VIETATO.search(nome):
        raise Errore("Scrivi un nome valido per il file.")
    lato = max(nw, nh)
    if lato > {".webp": 16383, ".png": 10 ** 9}.get(est.lower(), 65500):
        raise Errore("In questo formato la foto sarebbe troppo grande: salvala in PNG.")
    comune.cartella_lavoro()
    dest = comune.scelta_dest(r.get("dest"))
    domanda, sostituisci = comune.se_esiste(r, dest, nome, p)
    if domanda:
        return domanda
    l = {"id": uuid.uuid4().hex[:10], "nome": p.name, "sorgente": str(p), "dest": str(dest), "base": base, "est": est, "cosa": cosa, "sostituisci": sostituisci,
         "misura": [nw, nh], "prima": [w, h], "stato": "attesa", "avanzamento": 0, "resto": None, "messaggio": "", "uscita": None, "annulla": False}
    with novita:
        lavori.append(l)
        novita.notify_all()
    return {"id": l["id"]}


def lavora(l):
    cartella = comune.temp(l["id"])
    try:
        w, h = l["misura"]
        if shutil.disk_usage(cartella).free < w * h * 4 + 1024 ** 3:
            raise Errore("Nella cartella di lavoro non c'è abbastanza spazio.")
        parziale = cartella / ("lavoro" + l["est"].lower())
        l["_processo"] = q = avvia_motore(cartella, src=l["sorgente"], out=str(parziale), **l["cosa"])
        while q.poll() is None:
            if l["annulla"]:
                q.kill()
            s = stato_motore(cartella)
            if s.get("tutti"):
                l.update(avanzamento=min(99, 100 * s["fatti"] / s["tutti"]), resto=round((s["tutti"] - s["fatti"]) * s["secondi"]))
                ricorda_velocita(s)
            time.sleep(.2)
        if l["annulla"]:
            raise comune.Annullato
        s = controlla(stato_motore(cartella), q.returncode)
        l.update(stato="copia", avanzamento=0, resto=None)
        try:
            finale, _ = comune.consegna(parziale, l["dest"], l["base"], l["id"], lambda x: l.update(avanzamento=min(99, 100 * x)), lambda: l["annulla"], l["sostituisci"])
        except (Errore, OSError) as e:
            salvo = comune.salva_risultato(parziale, l["base"])  # il lavoro fatto non si butta
            l["uscita"] = str(salvo)
            raise Errore("La foto è pronta, ma non sono riuscito a salvarla nella cartella scelta ({motivo}). La trovi nella cartella di lavoro.",
                         motivo=e.m if isinstance(e, Errore) else str(e.strerror or e))
        testo = M("Da {a} a {b} pixel.", a=" x ".join(map(str, l["prima"])), b=" x ".join(map(str, l["misura"])))
        if l["sostituisci"]:
            testo += M("Il file precedente è stato sostituito.") if finale.stem == l["base"] else M("Il file da sostituire era cambiato o ancora in uso: è rimasto, e quello nuovo ha un altro nome.")
        if not s.get("exif", True):
            testo += M("Data e altri dati dello scatto non sono stati copiati: nell'originale sono rovinati.")
        l.update(stato="fatto", avanzamento=100, uscita=str(finale), byte=finale.stat().st_size, messaggio=testo)
    finally:
        l.pop("_processo", None)
        comune.pulisci(l["id"])


def ciclo():
    while True:
        with novita:
            l = next((x for x in lavori if x["stato"] == "attesa"), None)
            if not l or comune.stato_sessione.get("chiuso"):
                novita.wait()
                continue
            l["stato"] = "corso"
        try:
            lavora(l)
        except comune.Annullato:
            l.update(stato="annullato", messaggio=M("Annullato: i file temporanei sono stati tolti."))
        except Errore as e:
            l.update(stato="errore", messaggio=e.m)
        except Exception as e:  # noqa: BLE001 - un errore imprevisto non deve fermare la coda
            l.update(stato="errore", messaggio=M("Elaborazione della foto non riuscita: {errore}", errore=str(e)))


def elenco():
    campi = ("id", "nome", "stato", "avanzamento", "resto", "messaggio", "uscita", "dest", "byte")
    with novita:
        return {"lavori": [{k: l.get(k) for k in campi} for l in reversed(lavori)]}


def annulla(ident):
    with novita:
        for l in lavori:
            if l["id"] == ident and l["stato"] in IN_CORSO:
                l["annulla"] = True
                if l["stato"] == "attesa":
                    l.update(stato="annullato", messaggio=M("Tolto dalla coda."))
    return {}


def rimuovi(ident=None):
    """Toglie dall'elenco un lavoro finito, o tutti quelli finiti. Non cancella nessuna foto."""
    with novita:
        lavori[:] = [l for l in lavori if l["stato"] in IN_CORSO or (ident and l["id"] != ident)]
    return {}


def in_uso(ident):
    with novita:
        return [l["sorgente"] for l in lavori if l["id"] != ident and l["stato"] in IN_CORSO]


comune.sorgenti_in_uso.append(in_uso)


def al_lavoro():
    with novita:
        return any(l["stato"] in IN_CORSO for l in lavori)


def avvia():
    threading.Thread(target=ciclo, daemon=True).start()


def chiusura():
    ferma_prova()
    with novita:
        for l in lavori:
            if l["stato"] in IN_CORSO:
                l["annulla"] = True
                if l["stato"] == "attesa":
                    l["stato"] = "annullato"


GET = {"apri": lambda q: apri(q.get("percorso", "")), "analizza": lambda q: analizza(q.get("percorso", "")), "stato": lambda q: elenco()}
POST = {"prova": fai_prova, "ferma_prova": lambda r: ferma_prova(), "coda": accoda, "annulla": lambda r: annulla(r.get("id")), "rimuovi": lambda r: rimuovi(r.get("id"))}
