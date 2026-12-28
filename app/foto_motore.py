"""Ingrandisce o riduce una foto. È un processo a parte (vedi foto.py): si può fermare subito e, se si blocca, il programma resta aperto.
Riceve un file JSON con le istruzioni e scrive l'avanzamento in un altro file."""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageOps

MODELLO = "4xRealWebPhoto_v4_dat2_fp32_opset17.onnx"
PEZZO, BORDO, SFUMA = 192, 8, 16  # riquadro letto dal modello, bordo che si scarta, parte in comune con il riquadro vicino
PASSO = PEZZO - 2 * BORDO - SFUMA
Image.MAX_IMAGE_PIXELS = None  # il limite lo mette foto.py, prima di arrivare qui
LANCZOS = Image.Resampling.LANCZOS


def pezzi(n):
    return max(1, math.ceil((n - SFUMA) / PASSO))


def quanti(larghezza, altezza):
    return pezzi(larghezza) * pezzi(altezza)


def apri(percorso):
    """La foto dritta, in RGB o RGBA, con quello che va conservato: profilo colore, dati EXIF, risoluzione di stampa."""
    im = Image.open(percorso)
    im.load()
    resto = {"dpi": im.info.get("dpi")}
    im = ImageOps.exif_transpose(im)
    icc = im.info.get("icc_profile")
    exif = im.getexif()
    if im.mode == "CMYK":
        if icc:
            import io

            from PIL import ImageCms
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        icc = None
    elif im.mode in ("L", "1", "LA", "I;16", "I;16B", "I", "F"):
        icc = None if im.mode not in ("L", "LA") else icc
        if im.mode.startswith("I;16") or im.mode == "I":
            im = Image.fromarray((np.asarray(im).astype("f4") / 257).round().clip(0, 255).astype("u1"))
    resto["grigia"] = im.mode in ("L", "1", "LA", "F")
    im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
    if im.mode == "RGBA" and im.getchannel("A").getextrema()[0] == 255:
        im = im.convert("RGB")
    if icc and resto["grigia"]:
        icc = None  # il profilo di una foto in grigio non vale per i tre colori
    return im, {**resto, "icc_profile": icc, "exif": exif}


def salva(im, percorso, resto):
    """Salva e rilegge il file per intero. Restituisce vero se anche i dati EXIF sono stati conservati."""
    est = os.path.splitext(percorso)[1].lower()
    k = {n: resto[n] for n in ("icc_profile", "dpi") if resto.get(n)}
    if est in (".jpg", ".jpeg"):
        if im.mode == "RGBA":
            sfondo = Image.new("RGB", im.size, "white")
            sfondo.paste(im, mask=im.getchannel("A"))
            im = sfondo
        k.update(format="JPEG", quality=92, subsampling=0, optimize=im.width * im.height < 40e6)
    elif est == ".webp":
        k.pop("dpi", None)
        k.update(format="WEBP", quality=92)
    else:
        k.update(format="PNG")
    if resto.get("grigia") and im.mode == "RGB" and est != ".webp":
        im = im.convert("L")
    conservati = True
    exif = resto.get("exif")
    if exif:
        try:
            exif.pop(0x0112, None)  # la foto è già dritta
            dentro = exif.get_ifd(0x8769)
            if 0xA002 in dentro:
                dentro[0xA002], dentro[0xA003] = im.size
            im.save(percorso, exif=exif.tobytes(), **k)
        except Exception:  # noqa: BLE001 - dati EXIF rovinati: conta di più la foto
            conservati = False
    if not exif or not conservati:
        im.save(percorso, **k)
    with Image.open(percorso) as v:
        v.load()
        if v.size != im.size:
            raise ValueError("dimensioni")
    return conservati


def rampa(n, prima, dopo):
    """Peso di un riquadro lungo un lato: sfuma dove si sovrappone al vicino."""
    p = np.ones(n, "f4")
    f = SFUMA * n // (PASSO + SFUMA)
    r = (np.arange(f, dtype="f4") + .5) / f
    if prima:
        p[:f] = r
    if dopo:
        p[-f:] = r[::-1]
    return p


def ingrandisci(im, scala, modello, fili, avanza):
    import onnxruntime as ort
    ort.disable_telemetry_events()
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.log_severity_level = fili, 3
    s = ort.InferenceSession(modello, o, providers=["CPUExecutionProvider"])
    a = np.asarray(im.convert("RGB"))
    grigia = bool((a[..., 0] == a[..., 1]).all() and (a[..., 1] == a[..., 2]).all())
    H, W = a.shape[:2]
    righe, colonne = pezzi(H), pezzi(W)
    a = np.pad(a, ((BORDO, righe * PASSO + SFUMA - H + BORDO), (BORDO, colonne * PASSO + SFUMA - W + BORDO), (0, 0)), "symmetric")
    lato, passo, f, b = (PASSO + SFUMA) * scala, PASSO * scala, SFUMA * scala, BORDO * scala
    fuori = np.empty((H * scala, W * scala, 3), "u1")
    coda = None
    for r in range(righe):
        striscia = np.zeros((lato, colonne * passo + f, 3), "f4")
        for c in range(colonne):
            x = a[r * PASSO:r * PASSO + PEZZO, c * PASSO:c * PASSO + PEZZO]
            y = s.run(None, {s.get_inputs()[0].name: (x.astype("f4") / 255).transpose(2, 0, 1)[None]})[0][0].transpose(1, 2, 0)
            y = y.clip(0, 1) * 255
            if grigia:
                y[:] = y.mean(2, keepdims=True)
            if scala != 4:
                y = np.stack([np.asarray(Image.fromarray(y[..., n]).resize((PEZZO * scala,) * 2, LANCZOS)) for n in range(3)], 2)
            y = y[b:b + lato, b:b + lato]
            striscia[:, c * passo:c * passo + lato] += y * rampa(lato, c > 0, c < colonne - 1)[None, :, None]
            avanza(r * colonne + c + 1, righe * colonne)
        striscia *= rampa(lato, r > 0, r < righe - 1)[:, None, None]
        if coda is not None:
            striscia[:f] += coda
        coda = striscia[-f:].copy()
        y0 = r * passo
        n = min(H * scala - y0, lato if r == righe - 1 else passo)
        fuori[y0:y0 + n] = striscia[:n, :W * scala].round().clip(0, 255).astype("u1")
    ris = Image.fromarray(fuori)
    if im.mode == "RGBA":
        ris.putalpha(im.getchannel("A").resize(ris.size, LANCZOS))
    return ris


def riduci(im, misura):
    if im.mode == "RGBA":  # senza questo passaggio i bordi trasparenti prenderebbero un alone
        return im.convert("RGBa").resize(misura, LANCZOS).convert("RGBA")
    return im.resize(misura, LANCZOS)


def main(istruzioni):
    with open(istruzioni, encoding="utf-8") as f:
        i = json.load(f)
    inizio = [0.0]

    def stato(**k):
        try:
            with open(i["stato"] + ".tmp", "w", encoding="utf-8") as f:
                json.dump(k, f)
            os.replace(i["stato"] + ".tmp", i["stato"])
        except OSError:
            pass  # il programma lo stava leggendo: si aggiorna al prossimo giro

    def avanza(fatti, tutti):
        stato(fatti=fatti, tutti=tutti, secondi=(time.time() - inizio[0]) / fatti)
    try:
        im, resto = apri(i["src"])
        if i.get("ritaglio"):
            im = im.crop(i["ritaglio"])
            im.resize((im.width * i["scala"], im.height * i["scala"]), LANCZOS).convert("RGB").save(i["normale"], "PNG")
            resto = {}
        inizio[0] = time.time()
        if i["op"] == "riduci":
            ris = riduci(im, tuple(i["misura"]))
        else:
            ris = ingrandisci(im, i["scala"], i["modello"], i["fili"], avanza)
            if i.get("forza", 1) < 1:  # «Naturale»: un po' di ingrandimento normale attenua i dettagli inventati
                ris = Image.blend(im.resize(ris.size, LANCZOS), ris, i["forza"])
        exif = salva(ris, i["out"], resto)
        esito = {"fine": True, "exif": exif, "misura": ris.size}
    except MemoryError:
        esito = {"errore": "memoria"}
    except Exception as e:  # noqa: BLE001
        t = f"{type(e).__name__}: {e}"
        esito = {"errore": "memoria" if "alloc" in t.lower() else t[:300]}
    for _ in range(50):  # l'esito deve arrivare
        stato(**esito)
        try:
            with open(i["stato"], encoding="utf-8") as f:
                if json.load(f) == json.loads(json.dumps(esito)):
                    break
        except (OSError, ValueError):
            pass
        time.sleep(.1)
    return 0 if "fine" in esito else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
