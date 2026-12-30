"""Voci di una traccia sull'audio di un'altra (sperimentale): per esempio il doppiaggio italiano sul 5.1 inglese senza perdita.
Il calcolo è in voci_motore.py, un processo a parte. Il file di partenza si legge soltanto: il risultato è sempre un MKV nuovo."""
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid

import audio
import comune
import video
from comune import FFMPEG, FFPROBE, Errore, M, sp

DISPOSIZIONI = {"5.1": 6, "5.1(side)": 6, "7.1": 8}
MIA = re.compile(r"\([^()]*, Upmix51\)$")  # il titolo delle tracce create da qui: rifacendo il lavoro non si conservano
MESSAGGI = {
    "diverse": M("Le due tracce non si somigliano abbastanza: forse sono versioni diverse del film. Qui non posso unirle: ti conviene tenere la traccia con il doppiaggio così com'è."),
    "montaggio": M("Le due tracce non restano allineate: forse hanno una velocità o un montaggio diversi. Qui non posso unirle: ti conviene tenere la traccia con il doppiaggio così com'è."),
}
lavori = []
novita = threading.Condition()
IN_CORSO = ("attesa", "corso", "copia")
confronto = {"id": None, "stato": "vuoto"}


# ---------------------------------------------------------------- tracce
def tracce(percorso):
    """Tutte le tracce audio del file, tranne quelle create da qui, con quello che serve per sceglierle. Per unire le voci valgono solo quelle 5.1 e 7.1."""
    p = comune.scelto(percorso)
    if not p.is_file():
        raise Errore("Scegli un film.")
    r = sp.run([FFPROBE, "-v", "error", "-show_entries", "format=duration,size:stream=index,codec_type,codec_name,profile,channels,channel_layout,sample_rate:stream_tags=language,title",
                "-of", "json", str(p)], capture_output=True, text=True, timeout=60)
    try:
        d = json.loads(r.stdout or "{}")
        durata, byte = float(d["format"]["duration"]), int(d["format"]["size"])
    except (KeyError, ValueError):
        raise Errore("Non riesco a leggere questo file: {errore}", errore=(r.stderr or "").strip()[-200:] or "?")
    ris = []
    for n, s in enumerate(x for x in d.get("streams", []) if x.get("codec_type") == "audio"):
        t, canali, profilo = s.get("tags") or {}, s.get("channels") or 0, s.get("profile") or ""
        disp = s.get("channel_layout") or {6: "5.1", 8: "7.1"}.get(canali, "")
        if MIA.search(t.get("title") or ""):
            continue
        codec = s.get("codec_name") or ""
        ris.append({"indice": n, "adatta": DISPOSIZIONI.get(disp) == canali, "codec": codec, "disposizione": disp or str(canali), "hz": int(s.get("sample_rate") or 48000), "lingua": t.get("language") or "", "titolo": t.get("title") or "",
                    "nome": {"ac3": "Dolby Digital", "eac3": "Dolby Digital Plus", "truehd": "Dolby TrueHD", "flac": "FLAC", "aac": "AAC"}.get(codec) or (profilo if codec == "dts" and profilo.startswith("DTS") else codec.upper().replace("_", " ")),
                    "senza_perdita": codec in ("truehd", "mlp", "flac", "alac") or codec.startswith("pcm_") or profilo.startswith("DTS-HD MA"),
                    "oggetti": "Atmos" in profilo or "DTS:X" in profilo})
    return p, durata, byte, ris


def coppia(percorso, r):
    p, durata, byte, elenco = tracce(percorso)
    per = {t["indice"]: t for t in elenco if t["adatta"]}
    v, b = per.get(r.get("voce")), per.get(r.get("base"))
    if not v or not b or v is b:
        raise Errore("Scegli due tracce 5.1 diverse.")
    return p, durata, byte, v, b


# ---------------------------------------------------------------- motore
def avvia_motore(cartella, **istruzioni):
    file = cartella / "istruzioni.json"
    istruzioni.update(stato=str(cartella / "stato.json"), cartella=str(cartella), ffmpeg=FFMPEG)
    file.write_text(json.dumps(istruzioni), encoding="utf-8")
    io_stesso = [sys.executable, "--voci"] if getattr(sys, "frozen", False) else [sys.executable, str(comune.APP / "voci_motore.py")]
    return sp.Popen(io_stesso + [str(file)], stdout=sp.DEVNULL, stderr=sp.DEVNULL)


def segui(q, cartella, avanza, fermo):
    """Aspetta la fine del motore. Per fermarlo glielo si chiede: così chiude anche ffmpeg e lascia liberi i file."""
    chiesto = None
    while q.poll() is None:
        if fermo() and not chiesto:
            (cartella / "ferma").touch()
            chiesto = time.time()
        if chiesto and time.time() - chiesto > 5:
            q.kill()
        avanza(leggi_stato(cartella))
        time.sleep(.2)
    if fermo():
        raise comune.Annullato
    s = leggi_stato(cartella)
    if s.get("fine"):
        return s
    if s.get("problema") in MESSAGGI:
        raise Errore(MESSAGGI[s["problema"]])
    if s.get("errore") == "memoria" or not s.get("errore") and q.returncode == -9:
        raise Errore("Non c'è abbastanza memoria libera: chiudi qualche programma e riprova.")
    raise Errore("Lavoro sulle voci non riuscito: {errore}", errore=s.get("errore") or "?")


def leggi_stato(cartella):
    try:
        return json.loads((cartella / "stato.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- confronto e anteprima
def confronta(r):
    p, durata, _, v, b = coppia(r.get("percorso"), r)
    if durata < 300:
        raise Errore("Il film è troppo corto: servono almeno 5 minuti per confrontare le tracce.")
    ferma()
    if shutil.disk_usage(comune.cartella_lavoro()).free < durata * 160e3 + 1024 ** 3:
        raise Errore("Nella cartella di lavoro non c'è abbastanza spazio.")
    c = {"id": uuid.uuid4().hex[:10], "percorso": str(p), "voce": v, "base": b, "stato": "corso", "fase": "lettura", "avanzamento": 0, "esito": None, "messaggio": "",
         "_impronta": comune.impronta(p), "_durata": durata}
    global confronto
    with novita:
        confronto = c
    threading.Thread(target=_confronta, args=(c,), daemon=True).start()
    return {"id": c["id"]}


def _confronta(c):
    nome = "stima_voci_" + c["id"]
    try:
        cartella = comune.temp(nome)
        q = avvia_motore(cartella, op="confronta", src=c["percorso"], voce=c["voce"], base=c["base"], durata=c["_durata"])
        s = segui(q, cartella, lambda s: c.update({k: s[k] for k in ("fase", "avanzamento") if k in s}), lambda: c.get("_ferma"))
        s.pop("fine")
        c.update(stato="fatto", avanzamento=100, esito={**s, "mano": []}, _trovati=s["interi"])
    except comune.Annullato:
        c["stato"] = "fermato"
    except Errore as e:
        c.update(stato="errore", messaggio=e.m)
    except Exception as e:  # noqa: BLE001
        c.update(stato="errore", messaggio=M("Lavoro sulle voci non riuscito: {errore}", errore=str(e)))
    finally:
        comune.pulisci(nome)


def ferma(aspetta=True):
    """Ferma il confronto o l'anteprima in corso e dimentica il risultato: serve quando si cambia file."""
    global confronto
    with novita:
        c, confronto = confronto, {"id": None, "stato": "vuoto"}
    c["_ferma"] = True
    fine = time.time() + 6
    while aspetta and c["stato"] == "corso" and time.time() < fine:
        time.sleep(.05)
    return {}


def pronto(r):
    """Il confronto già fatto per questo file, se il file non è cambiato."""
    c = confronto
    if c["stato"] != "fatto" or c["id"] != r.get("id") or comune.impronta(c["percorso"]) != c["_impronta"]:
        raise Errore("Prima confronta le due tracce.")
    return c


def correggi(r):
    """Una riserva per ciò che il controllo non ha trovato: in un punto indicato dall'utente si usa per intero la traccia delle voci, oppure si torna indietro."""
    c = pronto(r)
    e = c["esito"]
    try:
        da = max(0.0, min(float(r["da"]), e["durata"] - 31))
    except (KeyError, TypeError, ValueError):
        raise Errore("Prima guarda l'anteprima del punto da correggere.")
    mano = [q for q in e["mano"] if abs(q[0] - da) > .5] + ([] if r.get("togli") else [[da, da + 30]])
    interi = []
    for a, b in sorted(c["_trovati"] + mano):
        if interi and a - interi[-1][1] < 5:
            interi[-1][1] = max(interi[-1][1], b)
        else:
            interi.append([a, b])
    c["esito"] = {**e, "mano": sorted(mano), "interi": interi}  # una copia: i lavori già in coda tengono la loro
    return {"esito": c["esito"]}


def volume(r):
    try:
        return max(-6.0, min(6.0, float(r.get("volume") or 0)))
    except (TypeError, ValueError):
        return 0.0


def frequenza(base, formato):
    if formato == "ac3" or base["hz"] not in (44100, 48000, 88200, 96000):
        return 48000
    return base["hz"]


def immagini(percorso, da, uscita):
    """Avvia la codifica di 30 secondi di immagini, piccole e senza audio. None se il file non ha un video. Usa solo il processore."""
    r = sp.run([FFPROBE, "-v", "error", "-select_streams", "V:0", "-show_entries", "stream=color_transfer", "-of", "json", percorso], capture_output=True, text=True, timeout=60)
    v = json.loads(r.stdout or "{}").get("streams")
    if not v:
        return None
    filtro = "bwdif=mode=send_frame:deint=interlaced,scale=trunc(ih*dar/2)*2:ih,setsar=1,scale='trunc(min(960,iw)/2)*2':-2"
    if v[0].get("color_transfer") in ("smpte2084", "arib-std-b67"):  # HDR: senza questo i colori sarebbero slavati
        filtro += ",zscale=t=linear:npl=100,format=gbrpf32le,tonemap=hable:desat=0,zscale=p=bt709:t=bt709:m=bt709:r=tv"
    codifica = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-g", "24"] if uscita.suffix == ".mp4" else \
        ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "2500k", "-g", "24"]
    return sp.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", str(da), "-t", "30", "-i", percorso, "-map", "0:V:0", "-map_chapters", "-1",
                     "-vf", filtro + ",format=yuv420p", "-fps_mode", "passthrough", "-enc_time_base", "1:90000", *codifica, str(uscita)], stdout=sp.DEVNULL, stderr=sp.DEVNULL)


def con_immagini(muto, suono, uscita):
    """Mette insieme immagini e audio dell'anteprima. L'audio resta senza perdita, tranne nella finestra di Linux."""
    suoni = ["-c:a", "copy", "-movflags", "+faststart"] if uscita.suffix == ".mp4" else ["-af", "aformat=channel_layouts=stereo", "-c:a", "libopus", "-ar", "48000", "-b:a", "192k"]
    r = sp.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-copyts", "-i", str(muto), "-i", str(suono), "-map", "0:v", "-map", "1:a", "-c:v", "copy", *suoni, "-strict", "-2", str(uscita)],
               stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=120)
    return not r.returncode


def anteprima(r):
    """30 secondi con le voci nuove e gli stessi 30 secondi della traccia da cui vengono le voci, con le immagini del film se ci sono."""
    c = pronto(r)
    try:
        da = max(0.0, min(float(r.get("da") or 0), c["esito"]["durata"] - 31))
    except (TypeError, ValueError):
        da = 0.0
    nome, dove = "stima_voci_" + uuid.uuid4().hex[:10], audio.sessione("anteprime")
    cartella = comune.temp(nome)
    vede, muto = None, cartella / f"muto.{video.LETTORE}"
    try:
        vede = immagini(c["percorso"], da, muto)
        nuova, prima = uuid.uuid4().hex[:12], uuid.uuid4().hex[:12]
        q = avvia_motore(cartella, op="crea", src=c["percorso"], voce=c["voce"], base=c["base"], mappa=c["esito"], hz=frequenza(c["base"], "flac"),
                         formato="flac", volume=volume(r), da=da, lungo=30, out=str(cartella / "nuova.flac"))
        e = sp.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-ss", str(da), "-t", "30", "-i", c["percorso"], "-map", f"0:a:{c['voce']['indice']}",
                    "-af", "aresample=async=1:first_pts=0", "-c:a", "flac", str(cartella / "prima.flac")], capture_output=True, text=True, timeout=300)
        segui(q, cartella, lambda s: None, lambda: c.get("_ferma"))
        if e.returncode:
            raise Errore("Lavoro sulle voci non riuscito: {errore}", errore=e.stderr.strip()[-300:])
        fine = time.time() + 120
        while vede and vede.poll() is None and time.time() < fine:
            if c.get("_ferma"):
                raise comune.Annullato
            time.sleep(.1)
        # se le immagini non riescono resta l'anteprima con il solo audio
        est = video.LETTORE
        guarda = bool(vede) and vede.poll() == 0 and all(con_immagini(muto, cartella / f"{f}.flac", cartella / f"{f}.{est}") for f in ("prima", "nuova"))
        for n, f in ((prima, "prima"), (nuova, "nuova")):
            for e in ("flac", est) if guarda else ("flac",):
                shutil.move(cartella / f"{f}.{e}", os.path.join(dove, f"{n}.{e}"))
        audio._keep_latest(dove, 12)
        return {"nuova": f"/api/preview/{nuova}.flac", "prima": f"/api/preview/{prima}.flac", "da": da,
                "video": {"nuova": f"/api/preview/{nuova}.{est}", "prima": f"/api/preview/{prima}.{est}"} if guarda else None}
    except comune.Annullato:
        return {"fermata": True}
    finally:
        if vede and vede.poll() is None:
            vede.kill()
            vede.wait()
        comune.pulisci(nome)


# ---------------------------------------------------------------- lavori
def accoda(r):
    c = pronto(r)
    formato = r.get("formato")
    if formato not in ("flac", "ac3"):
        raise Errore("Scegli il formato della traccia nuova.")
    p = comune.scelto(c["percorso"])
    nome = str(r.get("nome_file") or "").strip()
    base, est = os.path.splitext(nome)
    if est.lower() != ".mkv" or not base or len(base) > 200 or comune.NOME_VIETATO.search(nome):
        raise Errore("Scrivi un nome valido per il file.")
    ci_sono = [t["indice"] for t in tracce(str(p))[3]]
    tieni = r.get("tieni", ci_sono)  # le tracce di partenza da mettere nel film nuovo
    if not isinstance(tieni, list) or any(type(t) is not int or t not in ci_sono for t in tieni):
        raise Errore("Scegli di nuovo le tracce da tenere.")
    comune.cartella_lavoro()
    dest = comune.scelta_dest(r.get("dest"))
    domanda, sostituisci = comune.se_esiste(r, dest, nome, p)
    if domanda:
        return {**domanda, "perse": domanda["originale"] and len(set(tieni)) < len(ci_sono)}
    l = {"id": uuid.uuid4().hex[:10], "nome": p.name, "sorgente": str(p), "dest": str(dest), "base": base, "est": est, "formato": formato, "volume": volume(r), "sostituisci": sostituisci,
         "voce": c["voce"], "traccia": c["base"], "tieni": sorted(set(tieni)), "tutte": len(set(tieni)) == len(ci_sono), "mappa": c["esito"], "durata": c["_durata"], "impronta": c["_impronta"],
         "stato": "attesa", "fase": "", "avanzamento": 0, "messaggio": "", "uscita": None, "annulla": False}
    with novita:
        lavori.append(l)
        novita.notify_all()
    return {"id": l["id"]}


def ffmpeg(l, cmd, da, a, durata):
    """Avvia ffmpeg e porta l'avanzamento del lavoro da «da» ad «a». Restituisce gli errori, vuoto se è andato tutto bene."""
    q = sp.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-nostats", "-progress", "pipe:1", *cmd], stdout=sp.PIPE, stderr=sp.PIPE, text=True)
    righe = []
    t = threading.Thread(target=lambda: righe.extend(x.strip() for x in q.stderr), daemon=True)
    t.start()
    for x in q.stdout:
        if l["annulla"]:
            q.kill()
            break
        if x.startswith("out_time_us=") and x[12:].strip().isdigit():
            l["avanzamento"] = max(l["avanzamento"], min(a, da + (a - da) * int(x[12:]) / 1e6 / durata))
    q.wait()
    t.join(2)
    if l["annulla"]:
        raise comune.Annullato
    return "" if not q.returncode else "\n".join(righe[-5:]) or "?"


def titolo(l):
    nome = "Dolby Digital 5.1" if l["formato"] == "ac3" else "FLAC " + l["traccia"]["disposizione"].split("(")[0]
    return f"{nome} ({(l['voce']['lingua'] or 'und').upper()} + {(l['traccia']['lingua'] or 'und').upper()}, Upmix51)"


def unisci(l, info, traccia, copertina, uscita, sottotitoli):
    cmd = ["-y", "-i", l["sorgente"], "-i", str(traccia), "-map", "0:V?", "-map", "1:a:0"]
    for n in l["tieni"]:
        cmd += ["-map", f"0:a:{n}"]
    if sottotitoli != "none":
        cmd += ["-map", "0:s?"]
    cmd += ["-map", "0:t?", "-map_chapters", "0", "-map_metadata", "0", "-c", "copy"]
    if sottotitoli == "srt":
        cmd += ["-c:s", "srt"]
    if copertina:
        n = len(info["attachments"])
        cmd += ["-attach", str(copertina), f"-metadata:s:t:{n}", "mimetype=image/jpeg", f"-metadata:s:t:{n}", "filename=cover.jpg"]
    # senza max_interleave_delta l'audio nuovo potrebbe finire lontano dalle immagini, e i lettori resterebbero muti
    return cmd + ["-max_interleave_delta", "0", "-metadata:s:a:0", "title=" + titolo(l), "-metadata:s:a:0", "language=" + (l["voce"]["lingua"] or "und"),
                  "-disposition:a", "0", "-disposition:a:0", "default", "-f", "matroska", str(uscita)]


def distanza(file, durata):
    """Quanti byte separano, al massimo, l'audio nuovo dalle immagini dello stesso momento, in 8 punti del film."""
    peggio = 0
    for k in range(8):
        t = durata * (k + .5) / 8
        r = sp.run([FFPROBE, "-v", "error", "-read_intervals", f"{t:.1f}%+4", "-show_entries", "packet=stream_index,codec_type,pts_time,pos", "-of", "json", str(file)], capture_output=True, text=True, timeout=300)
        p = [(x["codec_type"], x["stream_index"], float(x["pts_time"]), int(x["pos"])) for x in json.loads(r.stdout or "{}").get("packets", []) if x.get("pos") and x.get("pts_time")]
        primo = min((i for c, i, *_ in p if c == "audio"), default=None)
        v, a = [(q, w) for c, _, q, w in p if c == "video"], [(q, w) for c, i, q, w in p if c == "audio" and i == primo]
        if not v or not a:
            return None
        for q, w in a[:: max(1, len(a) // 10)]:
            vicino = min(v, key=lambda z: abs(z[0] - q))
            if abs(vicino[0] - q) < 1:
                peggio = max(peggio, abs(vicino[1] - w))
    return peggio


def verifica(l, info, file):
    """La traccia nuova si ascolta tutta e si controlla che stia accanto alle immagini."""
    try:
        n = audio.probe(str(file))
    except audio.ApiError:
        return M("Il file creato non si legge.")
    quante = len(l["tieni"]) + 1
    if len(n["audio"]) != quante or n["audio"][0]["title"] != titolo(l) or len(n["video"]) != len(info["video"]):
        return M("Nel file creato mancano delle tracce.")
    if abs(n["duration"] - l["durata"]) > max(2, l["durata"] * .002):
        return M("Il file creato ha una durata diversa dall'originale.")
    if ffmpeg(l, ["-xerror", "-i", str(file), "-map", "0:a:0", "-f", "null", "-"], 85, 98, l["durata"]):
        return M("L'audio creato ha degli errori.")
    if info["video"] and ((d := distanza(file, l["durata"])) is None or d > 64 << 20):
        return M("L'audio creato è troppo lontano dalle immagini: alcuni lettori resterebbero muti.")
    return None


def lavora(l):
    cartella = comune.temp(l["id"])
    try:
        if comune.impronta(l["sorgente"]) != l["impronta"]:
            raise Errore("Il film è cambiato dopo il confronto: scegli di nuovo il file.")
        info, hz = audio.probe(l["sorgente"]), frequenza(l["traccia"], l["formato"])
        pista = l["durata"] * (80e3 if l["formato"] == "ac3" else hz * 3 * DISPOSIZIONI[l["traccia"]["disposizione"]])
        if shutil.disk_usage(cartella).free < info["size"] * 1.05 + 2 * pista + 1024 ** 3:
            raise Errore("Nella cartella di lavoro non c'è abbastanza spazio.")
        traccia, parziale = cartella / "traccia.mka", cartella / "lavoro.mkv"
        l["fase"] = "traccia"
        q = avvia_motore(cartella, op="crea", src=l["sorgente"], voce=l["voce"], base=l["traccia"], mappa=l["mappa"], hz=hz, formato=l["formato"], volume=l["volume"], out=str(traccia))
        segui(q, cartella, lambda s: l.update(avanzamento=.6 * s.get("avanzamento", 0)), lambda: l["annulla"])
        l["fase"] = "unione"
        copertina, cs = None, info.get("cover_stream")
        if cs:
            copertina = cartella / "copertina.jpg"
            r = sp.run([FFMPEG, "-loglevel", "error", "-nostdin", "-y", "-i", l["sorgente"], "-map", f"0:v:{cs['index']}", "-frames:v", "1",
                        *(["-c:v", "copy"] if cs["codec"] == "mjpeg" else ["-q:v", "2"]), "-f", "image2", str(copertina)], capture_output=True, timeout=120)
            if r.returncode or not copertina.stat().st_size:
                copertina = None
        testo = M("Creata la traccia «{titolo}». Le tracce originali ci sono ancora.", titolo=titolo(l)) if l["tutte"] else \
            M("Creata la traccia «{titolo}». Nel film nuovo ci sono solo le tracce che hai scelto.", titolo=titolo(l))
        for modo in ("copy", "srt", "none"):
            errore = ffmpeg(l, unisci(l, info, traccia, copertina, parziale, modo), 60, 85, l["durata"])
            if not errore:
                if modo == "none" and info["subtitles"]:
                    testo += M("I sottotitoli non si possono mettere in un file MKV: non ci sono.")
                break
        else:
            raise Errore("Lavoro sulle voci non riuscito: {errore}", errore=errore[-300:])
        traccia.unlink(missing_ok=True)
        l["fase"] = "verifica"
        if problema := verifica(l, info, parziale):
            raise Errore(problema)
        l.update(stato="copia", fase="", avanzamento=0)
        try:
            finale, _ = comune.consegna(parziale, l["dest"], l["base"], l["id"], lambda x: l.update(avanzamento=min(99, 100 * x)), lambda: l["annulla"], l["sostituisci"])
        except (Errore, OSError) as e:
            salvo = comune.salva_risultato(parziale, l["base"])  # il lavoro fatto non si butta
            l["uscita"] = str(salvo)
            raise Errore("Il film è pronto, ma non sono riuscito a salvarlo nella cartella scelta ({motivo}). Lo trovi nella cartella di lavoro.",
                         motivo=e.m if isinstance(e, Errore) else str(e.strerror or e))
        if l["sostituisci"]:
            testo += M("Il file precedente è stato sostituito.") if finale.stem == l["base"] else M("Il file da sostituire era cambiato o ancora in uso: è rimasto, e quello nuovo ha un altro nome.")
        l.update(stato="fatto", avanzamento=100, uscita=str(finale), byte=finale.stat().st_size, messaggio=testo)
    finally:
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
            l.update(stato="errore", messaggio=M("Lavoro sulle voci non riuscito: {errore}", errore=str(e)))


def stato():
    campi = ("id", "nome", "stato", "fase", "avanzamento", "messaggio", "uscita", "dest", "byte")
    with novita:
        return {"confronto": {k: v for k, v in confronto.items() if k[0] != "_"}, "lavori": [{k: l.get(k) for k in campi} for l in reversed(lavori)]}


def annulla(ident):
    with novita:
        for l in lavori:
            if l["id"] == ident and l["stato"] in IN_CORSO:
                l["annulla"] = True
                if l["stato"] == "attesa":
                    l.update(stato="annullato", messaggio=M("Tolto dalla coda."))
    return {}


def rimuovi(ident=None):
    """Toglie dall'elenco un lavoro finito, o tutti quelli finiti. Non cancella nessun file."""
    with novita:
        lavori[:] = [l for l in lavori if l["stato"] in IN_CORSO or (ident and l["id"] != ident)]
    return {}


def in_uso(ident):
    with novita:
        return [l["sorgente"] for l in lavori if l["id"] != ident and l["stato"] in IN_CORSO]


comune.sorgenti_in_uso.append(in_uso)


def al_lavoro():
    with novita:
        return confronto["stato"] == "corso" or any(l["stato"] in IN_CORSO for l in lavori)


def avvia():
    threading.Thread(target=ciclo, daemon=True).start()


def chiusura():
    with novita:
        confronto["_ferma"] = True
        for l in lavori:
            if l["stato"] in IN_CORSO:
                l["annulla"] = True
                if l["stato"] == "attesa":
                    l["stato"] = "annullato"


def elenca(percorso):
    _, durata, _, ris = tracce(percorso)
    return {"tracce": [t for t in ris if t["adatta"]], "tutte": ris, "durata": durata}


GET = {"tracce": lambda q: elenca(q.get("percorso", "")), "stato": lambda q: stato()}
POST = {"confronta": confronta, "ferma": lambda r: ferma(), "anteprima": anteprima, "correggi": correggi, "coda": accoda, "annulla": lambda r: annulla(r.get("id")), "rimuovi": lambda r: rimuovi(r.get("id"))}
