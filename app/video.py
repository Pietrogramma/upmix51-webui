"""Upmix51, sezione video: conversione in H.265 con il processore o con la scheda video.

Regole di sicurezza:
- i file originali vengono solo letti, mai modificati o cancellati;
- si converte e si verifica nella cartella di lavoro, sempre su un disco di questo PC;
- solo dopo il file va nella cartella di destinazione (anche sul NAS), con confronto SHA-256;
- finito il lavoro, i file temporanei si tolgono;
- nessun file esistente viene sovrascritto; sul NAS si toglie solo la propria copia incompleta;
- una sola conversione alla volta.
"""
import json
import os
import re
import shutil
import struct
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import aggiorna
import audio
import capitoli
import comune
import hardware
from comune import CFG, FFMPEG, FFPROBE, Errore, M, sp

CODA = comune.DATI / "coda_video.json"
REGISTRI = comune.DATI / "registri"
VIDEO = {".mkv", ".mp4", ".m4v", ".ts", ".m2ts", ".mts", ".avi", ".mov", ".wmv", ".mpg", ".mpeg", ".vob", ".webm"}
COPIABILI = {"aac", "ac3", "eac3", "dts", "truehd", "flac", "opus", "vorbis", "mp3", "mp2", "pcm_s16le", "pcm_s24le"}
SOTTOTITOLI = {"subrip": "copy", "ass": "copy", "ssa": "copy", "hdmv_pgs_subtitle": "copy",
               "dvd_subtitle": "copy", "dvb_subtitle": "copy", "mov_text": "srt", "webvtt": "srt"}


CAPITOLO = capitoli.NOMI  # titoli nei file dei DVD
INIZIO = {"it": "Inizio", "en": "Start", "fr": "Début", "es": "Inicio", "de": "Anfang"}
CONTENITORI = {".mkv": "matroska", ".webm": "webm", ".mp4": "mp4", ".m4v": "mp4", ".mov": "mov"}  # gli altri diventano MKV
IN_CORSO = ("conversione", "verifica", "copia")


# ---------------------------------------------------------------- DVD
def e_dvd(cartella):
    return (Path(cartella) / "VIDEO_TS.IFO").is_file()


def titoli_dvd(cartella):
    """Titoli di una cartella VIDEO_TS, letti dai file IFO: capitoli, durata e dimensione."""
    u16 = lambda b, o: struct.unpack_from(">H", b, o)[0]
    u32 = lambda b, o: struct.unpack_from(">I", b, o)[0]
    bcd = lambda x: (x >> 4) * 10 + (x & 15)
    titoli, ifo = [], {}
    try:
        v = (cartella / "VIDEO_TS.IFO").read_bytes()
        if v[:12] != b"DVDVIDEO-VMG":
            raise ValueError
        t = u32(v, 0xC4) * 2048
        for i in range(min(u16(v, t), 99)):
            e = t + 8 + 12 * i
            capitoli, vts, ttn = u16(v, e + 2), v[e + 6], v[e + 7]
            try:
                if vts not in ifo:
                    ifo[vts] = (cartella / f"VTS_{vts:02d}_0.IFO").read_bytes()
                b = ifo[vts]
                ptt, pgci = u32(b, 0xC8) * 2048, u32(b, 0xCC) * 2048
                inizio = ptt + u32(b, ptt + 8 + 4 * (ttn - 1))
                programmi = list(dict.fromkeys(u16(b, inizio + 4 * k) for k in range(capitoli)))
                durata, settori = 0.0, 0
                for n in programmi:
                    p = pgci + u32(b, pgci + 8 + 8 * (n - 1) + 4)
                    h, m, sec, f = b[p + 4:p + 8]
                    durata += bcd(h) * 3600 + bcd(m) * 60 + bcd(sec) + bcd(f & 63) / (25 if f >> 6 == 1 else 30)
                    celle = p + u16(b, p + 0xE8)
                    settori += sum(u32(b, celle + 24 * k + 20) - u32(b, celle + 24 * k + 8) + 1 for k in range(b[p + 3]))
                titoli.append({"titolo": i + 1, "capitoli": capitoli, "durata": round(durata, 2),
                               "byte": settori * 2048, "vts": vts, "programma": programmi[0]})
            except (OSError, struct.error, IndexError, ValueError):
                continue  # titolo illeggibile: gli altri restano disponibili
    except (OSError, struct.error, IndexError, ValueError):
        raise Errore("Non riesco a leggere l'indice di questo DVD (VIDEO_TS.IFO).")
    if not titoli:
        raise Errore("In questo DVD non ci sono titoli leggibili.")
    return titoli


def lettura_vietata(file):
    """Con un disco originale nel lettore, Windows rifiuta la lettura dei settori cifrati: lo dice solo il suo codice d'errore."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.ReadFile.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
    k.CloseHandle.argtypes = [w.HANDLE]
    h = k.CreateFileW(str(file), 0x80000000, 1, None, 3, 0, None)
    if h in (None, w.HANDLE(-1).value):
        return False
    try:
        ok = k.ReadFile(h, ctypes.create_string_buffer(2048), 2048, ctypes.byref(w.DWORD()), None)
        return not ok and 0x80030305 <= ctypes.get_last_error() & 0xFFFFFFFF <= 0x8003030A  # errori CSS di Windows
    finally:
        k.CloseHandle(h)


def dvd_protetto(cartella, vts):
    """Guarda se i settori video sono cifrati: in quel caso la conversione darebbe un video rovinato."""
    try:
        with open(cartella / f"VTS_{vts:02d}_1.VOB", "rb") as f:
            for _ in range(4000):
                b = f.read(2048)
                if len(b) < 2048:
                    break
                if b[14:17] == b"\0\0\1" and b[17] in (0xBD, 0xC0, 0xE0) and b[20] & 0x30:
                    return True
    except OSError as err:
        if lettura_vietata(cartella / f"VTS_{vts:02d}_1.VOB"):
            return True
        raise Errore("Non riesco a leggere il DVD: {errore}", errore=str(err.strerror or err))
    return False


def ingresso(sorgente, dvd=None, capitolo=None):
    """Argomenti di ffmpeg per aprire un file oppure un titolo di un DVD."""
    if not dvd:
        return ["-i", str(sorgente)]
    c = ["-f", "dvdvideo", "-title", str(dvd["titolo"])]
    if dvd.get("programma"):
        c += ["-pgc", str(dvd["programma"]), "-pg", "1"]
    elif capitolo:
        c += ["-chapter_start", str(capitolo)]
    return c + ["-i", str(sorgente)]


def nome_pulito(nome):
    """Nome di file valido per Windows, senza percorsi."""
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(nome or ""))
    n = re.sub(r"\s+", " ", n).strip(" .")[:200].strip(" .")
    if not n or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", n):
        raise Errore("Scrivi un nome valido per il file.")
    return n


def sorgente_scelta(percorso):
    """Il file o la cartella scelti dall'utente. Un file di un DVD (IFO, VOB, BUP) vale per tutto il DVD."""
    p = comune.scelto(percorso)
    if p.is_dir():
        return next((d for d in (p, p / "VIDEO_TS") if e_dvd(d)), p)
    if p.suffix.lower() in (".ifo", ".vob", ".bup") and e_dvd(p.parent):
        return p.parent
    if p.suffix.lower() not in VIDEO:
        raise Errore("Il file non esiste o non è un video.")
    return p


def apri(percorso):
    """Per un DVD, i titoli fra cui scegliere, dal più lungo; per un'altra cartella, i video che contiene."""
    p = sorgente_scelta(percorso)
    if not p.is_dir():
        return {"titoli": [], "file": []}
    if not e_dvd(p):
        return {"titoli": [], "file": comune.file_in(p, VIDEO)}
    titoli = titoli_dvd(p)
    lungo = max(titoli, key=lambda t: t["durata"])
    return {"file": [], "titoli": [{"principale": t is lungo, **{k: t[k] for k in ("titolo", "byte", "durata", "capitoli")}}
                       for t in sorted(titoli, key=lambda t: (t is not lungo, t["titolo"]))]}


def intero(v, base=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return base


def sonda(percorso, dvd=None):
    r = sp.run(
        [FFPROBE, "-v", "error", "-probesize", "50M", "-analyzeduration", "20M", "-show_format",
         "-show_streams", "-show_chapters", "-of", "json"] + ingresso(percorso, dvd),
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90, stdin=sp.DEVNULL)
    if r.returncode and dvd:
        raise Errore("Non riesco a leggere questo titolo del DVD.")
    if r.returncode:
        raise Errore("Non riesco a leggere questo file: {errore}", errore=(r.stderr.strip().splitlines() or ["?"])[-1])
    return json.loads(r.stdout)


# ---------------------------------------------------------------- upmix 5.1
# filtro, limiti e preset sono quelli della sezione audio: una sola versione per tutto il programma
UPMIX_NOMI = {"stalls": "Platea (consigliato)", "front": "Palco frontale (surround discreti)",
              "immersive": "Immersivo (in mezzo alla band)", "film": "Film (dialoghi al centro)"}


def upmix_elenco():
    return ([{"id": k, "nome": UPMIX_NOMI.get(k, k), "mio": False, "valori": v} for k, v in audio.PRESETS_BUILTIN.items()]
            + [{"id": "mio:" + n, "nome": n, "mio": True, "valori": v} for n, v in audio.load_presets()["user"].items()])


def upmix_parametri(ident, valori=None):
    if isinstance(valori, dict):  # volumi regolati a mano nella pagina
        p = {k: valori.get(k) is not False if k == "limiter" else audio.num(valori, k, -60, 640) for k in audio.DEFAULTS}
    elif ident in audio.PRESETS_BUILTIN:
        p = audio.PRESETS_BUILTIN[ident]
    else:
        p = audio.load_presets()["user"].get(ident[4:]) if isinstance(ident, str) and ident.startswith("mio:") else None
        if not isinstance(p, dict):
            raise Errore("Preset di upmix non valido.")
    return {**p, "bitrate": int(audio.num(p, "bitrate", 192, 640))}


def crf_consigliato(larghezza, altezza):
    """Qualità consigliata per x265. Gli altri motori hanno scale diverse: vedi hardware.qualita."""
    if larghezza > 1920 or altezza > 1088:
        return 24
    if larghezza > 1280 or altezza > 720:
        return 22
    if larghezza > 1024 or altezza > 576:
        return 21
    return 20


def analizza(percorso, titolo=None):
    dvd = None
    if titolo is not None:
        t = next((t for t in titoli_dvd(percorso) if t["titolo"] == titolo), None)
        if not t:
            raise Errore("Titolo del DVD non trovato.")
        if dvd_protetto(percorso, t["vts"]):
            raise Errore("Questo DVD è protetto (cifrato): non può essere convertito da qui.")
        dvd = {"titolo": titolo}
        try:
            dati = sonda(percorso, dvd)
            if abs(float(dati.get("format", {}).get("duration") or 0) - t["durata"]) > 2:
                raise Errore("Durata incoerente.")
        except Errore:  # indice dei capitoli difettoso: si legge il titolo senza capitoli
            dvd["programma"] = t["programma"]
            dati = sonda(percorso, dvd)
    else:
        dati = sonda(percorso)
    flussi = dati.get("streams", [])
    fmt = dati.get("format", {})
    durata = float(fmt.get("duration") or 0)
    if dvd and dvd.get("programma"):
        durata = t["durata"]  # in questa modalità ffmpeg non la indica
    byte = t["byte"] if dvd else intero(fmt.get("size")) or percorso.stat().st_size
    video = next((s for s in flussi if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    if not video or durata <= 0:
        raise Errore("Nel file non c'è un video leggibile.")

    audio, preferita = [], None
    for s in flussi:
        if s.get("codec_type") != "audio":
            continue
        tag = {k.lower(): v for k, v in s.get("tags", {}).items()}
        codec, profilo = s.get("codec_name", "?"), s.get("profile", "") or ""
        modi = []
        if codec == "dts" and "HD" in profilo.upper():
            modi.append("core")
        if codec in COPIABILI:
            modi.append("copia")
        modi.append("ac3")
        if s.get("channels") == 2:
            modi.append("upmix")
        audio.append({
            "indice": s["index"], "codec": codec, "profilo": profilo, "canali": s.get("channels", 0),
            "kbps": intero(s.get("bit_rate") or tag.get("bps")) // 1000,
            "lingua": tag.get("language", ""), "titolo": tag.get("title", ""), "modi": modi})
    if audio:
        preferita = next((a for a in audio if a["codec"] == "dts"), audio[0])["indice"]
        if dvd and not any(a["codec"] == "dts" for a in audio):
            preferita = max(audio, key=lambda a: a["canali"])["indice"]  # a parità resta la prima

    sottotitoli = []
    for s in flussi:
        if s.get("codec_type") == "subtitle" and s.get("codec_name") in SOTTOTITOLI:
            tag = {k.lower(): v for k, v in s.get("tags", {}).items()}
            sottotitoli.append({"indice": s["index"], "codec": s["codec_name"],
                                "lingua": tag.get("language", ""), "titolo": tag.get("title", "")})

    larghezza, altezza = video.get("width", 0), video.get("height", 0)
    tagv = {k.lower(): v for k, v in video.get("tags", {}).items()}
    kbps = intero(video.get("bit_rate") or tagv.get("bps")) // 1000
    if not kbps:
        kbps = max(0, int(byte * 8 / durata / 1000) - sum(a["kbps"] for a in audio))
    try:
        n, d = (video.get("avg_frame_rate") or "0/1").split("/")
        fps = round(int(n) / int(d), 3)
    except (ValueError, ZeroDivisionError):
        fps = 0
    interlacciato = video.get("field_order", "progressive") in ("tt", "bb", "tb", "bt")
    trasferimento = video.get("color_transfer", "")
    hdr = "HDR10/PQ" if trasferimento == "smpte2084" else "HLG" if trasferimento == "arib-std-b67" else ""
    dolby = any("DOVI" in x.get("side_data_type", "") for x in video.get("side_data_list", []))

    codec = video.get("codec_name", "?")
    soglia = 8000 if altezza > 1088 or larghezza > 1920 else 3500 if altezza > 720 or larghezza > 1280 \
        else 2200 if altezza > 576 or larghezza > 1024 else 1200
    if codec in ("hevc", "av1", "vp9"):
        giudizio = {"tipo": "no", "testo": M("Il video è già in {codec}: riconvertirlo toglie qualità e fa risparmiare poco.", codec=codec.upper())}
    elif kbps < soglia:
        giudizio = {"tipo": "poco", "testo": M("Il video è già piuttosto compresso: probabilmente risparmi poco. Usa «Stima» prima di decidere.")}
    else:
        giudizio = {"tipo": "si", "testo": M("Buon candidato: c'è margine per ridurlo. Con «Stima» vedi quanto.")}

    segni = dati.get("chapters", [])
    avvisi, conferma = [], False
    if segni and max(float(c.get("start_time", 0)) for c in segni) >= durata:
        avvisi.append(M("I tempi dei capitoli non corrispondono alla durata del video: controllali prima di convertire."))
        conferma = True
    if dolby:
        avvisi.append(M("Contiene Dolby Vision: le sue informazioni non vengono mantenute."))
    if hdr:
        avvisi.append(M("Video {hdr}: i colori HDR dovrebbero restare, ma non è ancora stato provato. Controlla il risultato.", hdr=hdr))
    if interlacciato:
        avvisi.append(M("Video interlacciato: con «Automatico» viene deinterlacciato."))
    if not audio:
        avvisi.append(M("Il file non ha tracce audio."))
    if dvd and dvd.get("programma"):
        avvisi.append(M("L'indice dei capitoli di questo titolo è difettoso: il video uscirà senza capitoli."))
    if dvd and abs(durata - t["durata"]) > 2:
        avvisi.append(M("Il DVD dichiara {a} secondi ma ne risultano leggibili {b}: controlla il risultato.", a=round(t["durata"]), b=round(durata)))
        conferma = True

    nome = percorso.name
    if dvd:
        cartella = percorso.parent if percorso.name.upper() == "VIDEO_TS" else percorso
        nome = cartella.name or "DVD"

    return {"nome": nome, "dvd": dvd, "inizi": [float(c.get("start_time", 0)) for c in segni] if dvd else [],
            "segni": [{"t": float(c.get("start_time", 0)), "titolo": (c.get("tags") or {}).get("title", "")} for c in segni],
            "byte": byte, "durata": durata, "larghezza": larghezza, "altezza": altezza,
            "codec": codec, "fps": fps, "kbps": kbps, "interlacciato": interlacciato, "hdr": hdr,
            "video": video["index"], "audio": audio, "audio_preferito": preferita, "sottotitoli": sottotitoli,
            "capitoli": len(segni), "qualita": hardware.qualita(crf_consigliato(larghezza, altezza)), "giudizio": giudizio,
            "avvisi": avvisi, "conferma": conferma}


def lingua(r):
    return r.get("lingua") if r.get("lingua") in CAPITOLO else "it"


def capitoli_scelti(info, r):
    """I capitoli preparati nella pagina, controllati; None se restano quelli dell'originale."""
    return None if r.get("capitoli") is None else capitoli.controlla(r["capitoli"], info["durata"], lingua(r), r.get("capitoli_confermati") is True)


def normalizza(info, r):
    """Controlla le scelte arrivate dalla pagina e restituisce solo valori ammessi."""
    motore = hardware.normale(r.get("motore", CFG["motore"]))
    if motore == "auto":
        motore = hardware.scelta_automatica()
    if motore != "processore" and motore not in hardware.SCHEDE:
        raise Errore("Scegli se usare il processore o la scheda video.")
    if not hardware.utilizzabile(motore):
        raise Errore("Questa scheda video non ha superato la prova: provala dalle Impostazioni oppure usa il processore.")
    # la qualità scelta vale per il motore mostrato nella pagina: se nel frattempo è cambiato, si usa quella consigliata
    cq = intero(r.get("cq")) if r.get("motore_cq", motore) == motore and r.get("cq") is not None else info["qualita"][motore]
    if not 15 <= cq <= 40:
        raise Errore("Il valore di qualità deve essere fra 15 e 40.")
    note = {a["indice"]: a for a in info["audio"]}
    audio = []
    for a in r.get("audio") or []:
        traccia = note.get(a.get("indice"))
        if not traccia or a.get("modo") not in traccia["modi"]:
            raise Errore("Traccia audio non valida.")
        audio.append({"indice": traccia["indice"], "modo": a["modo"], "canali": traccia["canali"], "kbps": traccia["kbps"]})
        if a["modo"] == "upmix":
            audio[-1]["upmix"] = upmix_parametri(a.get("preset", "stalls"), a.get("valori"))
    if info["audio"] and not audio:
        raise Errore("Scegli almeno una traccia audio.")
    subs = {s["indice"]: s for s in info["sottotitoli"]}
    sottotitoli = []
    for i in r.get("sottotitoli") or []:
        if i not in subs:
            raise Errore("Sottotitolo non valido.")
        sottotitoli.append({"indice": i, "modo": SOTTOTITOLI[subs[i]["codec"]]})
    deint = r.get("deint", "auto")
    if deint not in ("auto", "si", "no"):
        raise Errore("Scelta di deinterlacciamento non valida.")
    video = r.get("video", "h265")
    if video not in ("h265", "copia") or (video == "copia" and not info.get("dvd")):
        raise Errore("Scelta del video non valida.")
    if video == "copia":
        motore, cq = "processore", info["qualita"]["processore"]  # non si codifica nulla: la scheda non serve
    return {"cq": cq, "motore": motore, "video": video, "audio": audio, "sottotitoli": sottotitoli,
            "lingua": lingua(r), "capitoli": capitoli_scelti(info, r), "deint": deint == "si" or (deint == "auto" and info["interlacciato"])}


def opzioni_video(scelte):
    if scelte.get("video") == "copia":
        return ["-c:v", "copy"]
    opz = hardware.codifica(scelte["motore"], scelte["cq"])
    if scelte["deint"]:
        opz = ["-vf", "bwdif=mode=send_frame:parity=auto:deint=all"] + opz
    return opz


def comando(sorgente, uscita, info, scelte):
    c = [FFMPEG, "-hide_banner", "-nostdin", "-n", "-v", "warning", "-nostats", "-progress", "pipe:1",
         "-fflags", "+genpts"] + hardware.decodifica(scelte["motore"]) + ingresso(sorgente, info.get("dvd"))
    miei = scelte.get("capitoli")
    if miei is not None:
        c += _metadati(uscita, miei, info["durata"])
    c += ["-map", f"0:{info['video']}"]
    for a in scelte["audio"]:
        c += ["-map", f"0:{a['indice']}"]
    for s in scelte["sottotitoli"]:
        c += ["-map", f"0:{s['indice']}"]
    c += ["-map_metadata", "0", "-map_chapters", "0" if miei is None else "1"] + opzioni_video(scelte)
    for n, a in enumerate(scelte["audio"]):
        if a["modo"] == "ac3":
            canali = min(max(a["canali"], 1), 6)
            c += [f"-c:a:{n}", "ac3", f"-b:a:{n}", "640k" if canali > 2 else "256k", f"-ac:a:{n}", str(canali)]
        elif a["modo"] == "upmix":
            c += [f"-filter:a:{n}", audio.build_filter(a["upmix"]), f"-c:a:{n}", "ac3",
                  f"-b:a:{n}", f"{int(a['upmix']['bitrate'])}k", f"-metadata:s:a:{n}", "title=" + audio.UPMIX_TITLE]
        else:
            c += [f"-c:a:{n}", "copy"]
            if a["modo"] == "core":
                c += [f"-bsf:a:{n}", "dca_core"]
        c += [f"-disposition:a:{n}", "default" if n == 0 else "0"]
    for n, s in enumerate(scelte["sottotitoli"]):
        c += [f"-c:s:{n}", s["modo"]]
    if info.get("dvd") and miei is None:
        for n in range(info["capitoli"]):  # il DVD ha solo i tempi, non i titoli dei brani
            c += [f"-metadata:c:{n}", f"title={CAPITOLO[scelte.get('lingua', 'it')]} {n + 1}"]
    return c + ["-max_muxing_queue_size", "4096", "-f", "matroska", str(uscita)]


def _metadati(uscita, elenco, durata):
    """Secondo ingresso di ffmpeg con i capitoli nuovi, scritto accanto al file in lavorazione."""
    f = Path(uscita).with_name("capitoli.txt")
    capitoli.scrivi_metadati(f, elenco, durata)
    return ["-f", "ffmetadata", "-i", str(f)]


def _impronte(file):
    """Le impronte delle tracce. Dei sottotitoli MP4 non conta l'intestazione, che ffmpeg riscrive: il testo sì."""
    testo = file.read_text()
    riscritte = set(re.findall(r"^#codec_id (\d+): mov_text", testo, re.M))
    return [r for r in testo.splitlines() if not ((m := re.match(r"#extradata (\d+),", r)) and m[1] in riscritte)]


def comando_capitoli(sorgente, uscita, info, elenco, cartella):
    """Copia tutto senza riconvertire e cambia solo i capitoli. Nello stesso passaggio calcola le impronte delle tracce originali."""
    flussi = sonda(sorgente)["streams"]
    mkv = uscita.suffix == ".mkv"
    copertine = [s for s in flussi if s.get("disposition", {}).get("attached_pic")]
    tracce = [s for s in flussi if s.get("codec_type") in ("video", "audio", "subtitle") and s not in copertine]
    copertine = [s for s in copertine if not str(s.get("nb_frames", "")).isdigit() or int(s["nb_frames"]) < 2]  # più immagini: illustrano i vecchi capitoli
    allegati = [s for s in flussi if s.get("codec_type") == "attachment"] if mkv else []
    c = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-v", "warning", "-nostats", "-progress", "pipe:1", "-i", str(sorgente)] + _metadati(uscita, elenco, info["durata"])
    mappe = [x for s in tracce for x in ("-map", f"0:{s['index']}")]
    c += mappe + [x for s in allegati + ([] if mkv else copertine) for x in ("-map", f"0:{s['index']}")]
    c += ["-map_metadata", "0", "-map_chapters", "1" if elenco else "-1", "-c", "copy", "-max_muxing_queue_size", "4096"]
    if mkv:
        c += ["-default_mode", "passthrough"]
        if sorgente.suffix.lower() != ".mkv":
            for n, s in enumerate(x for x in tracce if x["codec_type"] == "subtitle"):
                if s.get("codec_name") == "mov_text":
                    c += [f"-c:s:{n}", "srt"]
        for n, s in enumerate(copertine):  # nell'MKV le copertine sono allegati: ffmpeg da solo le trasformerebbe in tracce video
            tag = {k.lower(): x for k, x in s.get("tags", {}).items()}
            f = cartella / f"copertina_{n}"
            r = sp.run([FFMPEG, "-v", "error", "-nostdin", "-y", "-i", str(sorgente), "-map", f"0:{s['index']}", "-c", "copy", "-frames:v", "1", "-f", "image2", "-update", "1", str(f)],
                       capture_output=True, text=True, timeout=300)
            if r.returncode or not f.exists():
                raise Errore("Non riesco a leggere la copertina del file.")
            k = len(allegati) + n
            png = s.get("codec_name") == "png"
            c += ["-attach", str(f), f"-metadata:s:t:{k}", "mimetype=" + tag.get("mimetype", "image/png" if png else "image/jpeg"),
                  f"-metadata:s:t:{k}", "filename=" + tag.get("filename", "cover.png" if png else "cover.jpg")]
    elif uscita.suffix != ".webm":
        c += ["-movflags", "+faststart"]
        filmati = sum(s["codec_type"] == "video" for s in tracce)
        c += [x for n in range(len(copertine)) for x in (f"-disposition:v:{filmati + n}", "attached_pic")]
    c += ["-f", CONTENITORI[uscita.suffix], str(uscita)]
    return c + mappe + ["-map_chapters", "-1", "-c", "copy", "-f", "streamhash", str(cartella / "impronte.txt")], mappe


# ---------------------------------------------------------------- lettore per trovare i tempi
_analisi, uno_spezzone = {}, threading.Lock()
LUNGO = 30
LETTORE = "mp4" if comune.WINDOWS or comune.DOCKER else "webm"


def analisi(sorgente, titolo):
    chiave = (str(sorgente), titolo, sorgente.stat().st_mtime_ns)
    if chiave not in _analisi:
        _analisi.clear()
        _analisi[chiave] = analizza(sorgente, titolo)
    return _analisi[chiave]


def spezzone(sorgente, titolo, da):
    """Mezzo minuto di filmato, piccolo e adatto alla finestra, a partire dal secondo indicato. Usa solo il processore."""
    info = analisi(sorgente, titolo)
    da = min(max(0.0, da), max(0.0, info["durata"] - 1))
    dvd = info["dvd"]
    if dvd and dvd.get("programma"):
        raise Errore("Per questo titolo l'anteprima non è possibile.")
    if dvd:  # nel DVD ci si sposta all'inizio di un capitolo e poi si avanza
        n = max((n for n, x in enumerate(info["inizi"], 1) if x <= da), default=1)
        apre = ingresso(sorgente, dvd, n) + ["-ss", f"{da - (info['inizi'][n - 1] if info['inizi'] else 0):.3f}"]
    else:
        apre = ["-ss", f"{da:.3f}"] + ingresso(sorgente)
    filtro = ("bwdif=mode=send_frame:deint=all," if info["interlacciato"] else "") + "scale=trunc(ih*dar/2)*2:ih,setsar=1,scale=640:-2,format=yuv420p"
    with uno_spezzone, tempfile.TemporaryDirectory(prefix="stima_", dir=comune.temp()) as tmp:
        f = Path(tmp) / f"spezzone.{LETTORE}"  # la finestra di Linux non legge H.264
        codifica = (["-c:v", "libx264", "-preset", "ultrafast", "-crf", "27", "-g", "25", "-c:a", "aac", "-ac", "2", "-b:a", "128k", "-movflags", "+faststart"]
                    if LETTORE == "mp4" else ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "1500k", "-g", "25",
                                              "-c:a", "libopus", "-ac", "2", "-ar", "48000", "-b:a", "128k"])
        r = sp.run([FFMPEG, "-hide_banner", "-nostdin", "-v", "error"] + apre + ["-t", str(LUNGO), "-map", f"0:{info['video']}"]
                   + (["-map", f"0:{info['audio_preferito']}"] if info["audio"] else []) + ["-map_chapters", "-1", "-sn", "-vf", filtro] + codifica + [str(f)],
                   capture_output=True, text=True, timeout=90)
        if r.returncode or not f.exists():
            raise Errore("Anteprima non riuscita: {errore}", errore=(r.stderr.strip().splitlines() or ["?"])[-1])
        dati = f.read_bytes()
    comune.sgombra()
    return dati


def kbps_audio(scelte):
    tot = 0
    for a in scelte["audio"]:
        if a["modo"] == "upmix":
            tot += int(a["upmix"]["bitrate"])
            continue
        tot += (640 if a["canali"] > 2 else 256) if a["modo"] == "ac3" else 1509 if a["modo"] == "core" else a["kbps"]
    return tot


stima_libera = threading.Lock()


def stima(sorgente, info, scelte):
    """Codifica tre spezzoni da 20 secondi in una cartella temporanea locale e calcola la dimensione finale."""
    if not stima_libera.acquire(blocking=False):
        raise Errore("C'è già una stima in corso: aspetta che finisca.")
    try:
        lung = min(20.0, info["durata"] / 4)
        dvd, punti = info.get("dvd"), [0.15, 0.5, 0.82]
        if scelte.get("video") == "copia":
            raise Errore("Senza conversione la dimensione resta circa quella del titolo sul DVD.")
        if dvd:  # nel DVD ci si può spostare solo all'inizio di un capitolo
            adatti = [n for n, x in enumerate(info["inizi"], 1) if x + lung + 5 < info["durata"]]
            if dvd.get("programma") or not adatti:
                raise Errore("Per questo titolo la stima non è possibile.")
            punti = sorted({min(adatti, key=lambda n: abs(info["inizi"][n - 1] - info["durata"] * x)) for x in punti})
        byte, secondi = 0, 0.0
        with tempfile.TemporaryDirectory(prefix="stima_", dir=comune.temp()) as tmp:
            for n, punto in enumerate(punti):
                f = Path(tmp) / f"{n}.hevc"
                cmd = (
                    [FFMPEG, "-hide_banner", "-nostdin", "-v", "error"] + hardware.decodifica(scelte["motore"])
                    + ([] if dvd else ["-ss", f"{info['durata'] * punto:.2f}"]) + ["-t", f"{lung:.2f}"]
                    + ingresso(sorgente, dvd, punto) + ["-map", f"0:{info['video']}"] + opzioni_video(scelte) + ["-f", "hevc", str(f)])
                with hardware.uso(scelte["motore"], "stima"):
                    r = sp.run(cmd, capture_output=True, text=True, timeout=900 if scelte["motore"] == "processore" else 300)
                if r.returncode or not f.exists() or not f.stat().st_size:
                    consiglio = [] if scelte["motore"] == "processore" else M("Prova a scegliere il processore.")
                    raise Errore(M("Stima non riuscita.") + consiglio + M("Errore: {errore}", errore=(r.stderr.strip().splitlines() or ["?"])[-1]))
                byte += f.stat().st_size
                secondi += lung
        video = byte / secondi * info["durata"]
        totale = int(video + kbps_audio(scelte) * 125 * info["durata"])
        return {"byte": totale, "kbps": int(byte * 8 / secondi / 1000),
                "risparmio": round(100 * (1 - totale / info["byte"]))}
    finally:
        comune.sgombra()
        stima_libera.release()


# ---------------------------------------------------------------- coda

blocco = threading.RLock()
novita = threading.Condition(blocco)
lavori = []
processi = {}  # id del lavoro -> ffmpeg in corso: una conversione e, in parallelo, una modifica dei capitoli


def salva():
    if comune.stato_sessione.get("chiuso"):
        return  # il programma si sta chiudendo: vale lo stato già salvato
    comune.scrivi_sicuro(CODA, json.dumps(lavori, indent=1, ensure_ascii=False))


def con_processore(l):
    """Passa il lavoro al processore mantenendo lo stesso livello di qualità rispetto al valore consigliato."""
    s, q = l["scelte"], hardware.qualita(crf_consigliato(l["info"]["larghezza"], l["info"]["altezza"]))
    if s["motore"] != "processore":
        s.update(cq=min(40, max(15, q["processore"] + s["cq"] - q[s["motore"]])), motore="processore")


def carica_coda():
    if CODA.exists():
        try:
            lavori.extend(json.loads(CODA.read_text(encoding="utf-8")))
        except ValueError:
            os.replace(CODA, CODA.with_suffix(".rovinata.json"))
    for l in lavori:
        l["scelte"]["motore"] = hardware.normale(l["scelte"].get("motore", "processore"))
        if l["stato"] == "attesa" and not hardware.utilizzabile(l["scelte"]["motore"]):
            con_processore(l)  # la scheda è sospetta o cambiata: la coda riparte da sola, quindi senza rischi
        if l["stato"] in IN_CORSO:
            if l["stato"] == "copia":
                try:  # il file era già convertito e verificato: non va perso
                    l["uscita"] = str(comune.salva_risultato(l["locale"], l.get("base", "video") + l.get("suffisso", "")))
                    l.update(stato="controllare", messaggio=M("Copia interrotta: il file convertito e verificato è in {percorso}.", percorso=l["uscita"]))
                except (Errore, OSError):
                    l.update(stato="errore", riprova=True, messaggio=M("Interrotto: il programma è stato chiuso durante il lavoro."))
            else:
                spento = hardware.pc_riavviato(l.get("accensione"))
                l.update(stato="errore", riprova=True, messaggio=M("Interrotto: il PC si è spento o riavviato durante il lavoro.") if spento
                         else M("Interrotto: il programma è stato chiuso durante il lavoro."))
                if spento and l["scelte"].get("motore") != "processore":
                    l["messaggio"] += M("Era in uso la scheda video {scheda}: conviene riprovare con il processore.", scheda=hardware.nome(l["scelte"]["motore"]))


def estensione(sorgente):
    """Il formato del file con i soli capitoli nuovi: quello dell'originale, se può contenerli."""
    return sorgente.suffix.lower() if sorgente.suffix.lower() in CONTENITORI else ".mkv"


def in_uso(ident):
    with blocco:
        return [l["sorgente"] for l in lavori if l["id"] != ident and l["stato"] in ("attesa", *IN_CORSO)]


comune.sorgenti_in_uso.append(in_uso)


def accoda(r):
    sorgente = sorgente_scelta(r.get("percorso"))
    titolo = r.get("titolo")
    if sorgente.is_dir() != (type(titolo) is int) or (sorgente.is_dir() and not e_dvd(sorgente)):
        raise Errore("Titolo del DVD non trovato.")
    info = analizza(sorgente, titolo)
    solo = r.get("solo_capitoli") is True
    if solo and info["dvd"]:
        raise Errore("I capitoli di un DVD si cambiano in «Ridurre un video pesante», fra le altre opzioni.")
    # se i capitoli sbagliati vengono sostituiti, non c'è nulla da confermare
    if info["conferma"] and r.get("confermato") is not True and (info["dvd"] or r.get("capitoli") is None):
        raise Errore("I capitoli non corrispondono alla durata: serve la tua conferma.")
    if solo:
        nuovi = capitoli_scelti(info, r)
        if not nuovi and not info["capitoli"]:
            raise Errore("Aggiungi almeno un capitolo.")
        if nuovi and nuovi[0]["t"] > 0 and CONTENITORI.get(sorgente.suffix.lower()) in ("mp4", "mov"):
            nuovi.insert(0, {"t": 0.0, "titolo": INIZIO[lingua(r)]})  # in questi formati il primo capitolo parte per forza da zero
        scelte = {"motore": "processore", "cq": None, "video": "originale", "capitoli": nuovi or [], "audio": [], "sottotitoli": []}
    else:
        scelte = normalizza(info, r)
    comune.cartella_lavoro()
    dest = comune.scelta_dest(r.get("dest"))
    est = estensione(sorgente) if solo else ".mkv"
    if r.get("nome_file"):  # il nome scelto vale così com'è
        n = str(r["nome_file"]).strip()
        n = n[:-len(est)] if n.lower().endswith(est) else n
        base = n if len(n) <= 200 and not comune.NOME_VIETATO.search(n) else nome_pulito(n)
    else:
        base = nome_pulito((info["nome"] if info["dvd"] else sorgente.stem) + ("" if solo or scelte["video"] == "copia" else "_H265"))
    domanda, sostituisci = comune.se_esiste(r, dest, base + est, sorgente)
    if domanda:
        return domanda
    lavoro = {"id": uuid.uuid4().hex[:10], "nome": base if info["dvd"] else info["nome"],
              "base": base, "solo_capitoli": solo, "suffisso": "", "sostituisci": sostituisci, "sorgente": str(sorgente), "info": info,
              "scelte": scelte, "stato": "attesa", "messaggio": "", "avanzamento": 0, "creato": time.time(),
              "fps": 0, "resto": None, "scritti": 0, "_fatto": 0, "annulla": False, "uscita": None,
              "byte_finali": None, "iniziato": None, "finito": None, "registro": None,
              "dest": str(dest), "locale": None}
    with novita:
        if any(l["sorgente"] == lavoro["sorgente"] and l["info"].get("dvd") == info["dvd"] and l["stato"] in ("attesa", *IN_CORSO) for l in lavori):
            raise Errore("Questo file è già in coda.")
        lavori.append(lavoro)
        salva()
        novita.notify_all()
    return {"id": lavoro["id"]}


def annulla(ident):
    with novita:
        l = next((x for x in lavori if x["id"] == ident), None)
        if not l:
            raise Errore("Lavoro non trovato.")
        if l["stato"] == "attesa":
            l.update(stato="annullato", messaggio=M("Tolto dalla coda."))
        elif l["stato"] in IN_CORSO:
            l["annulla"] = True
            if ident in processi:
                processi[ident].terminate()
        salva()
    return {}


def rimuovi(ident):
    """Toglie il lavoro dall'elenco. Non cancella nessun video."""
    with novita:
        l = next((x for x in lavori if x["id"] == ident), None)
        if l and l["stato"] in IN_CORSO:
            raise Errore("Il lavoro è in corso: prima annullalo.")
        if l:
            lavori.remove(l)
            salva()
    return {}


def riprova(ident):
    """Rimette in coda, con il processore, un lavoro interrotto o non riuscito."""
    with novita:
        l = next((x for x in lavori if x["id"] == ident), None)
        if not l or l["stato"] != "errore" or not l.get("riprova"):
            raise Errore("Questo lavoro non si può riprovare.")
        if any(x is not l and x["sorgente"] == l["sorgente"] and x["info"].get("dvd") == l["info"].get("dvd")
               and x["stato"] in ("attesa", *IN_CORSO) for x in lavori):
            raise Errore("Questo file è già in coda.")
        con_processore(l)
        l.update(stato="attesa", messaggio="", avanzamento=0, fps=0, resto=None, scritti=0, annulla=False, riprova=False,
                 uscita=None, byte_finali=None, iniziato=None, finito=None)
        lavori.remove(l)
        lavori.append(l)
        salva()
        novita.notify_all()
    return {}


FERMO = 300  # secondi senza alcun progresso prima di rinunciare alla scheda video


def esegui(l, cmd, registro, durata, inizio, fine, scheda=False):
    """Avvia ffmpeg e aggiorna l'avanzamento fra le percentuali inizio e fine."""
    with open(registro, "a", encoding="utf-8") as log:
        log.write("\n> " + sp.list2cmdline(cmd) + "\n")
        log.flush()
        with blocco:
            if l.get("annulla"):
                return -1
            p = sp.Popen(cmd, stdout=sp.PIPE, stderr=log, stdin=sp.DEVNULL, text=True,
                                 encoding="utf-8", errors="replace")
            processi[l["id"]] = p
        ultimo, finito = [time.monotonic(), -1], threading.Event()

        def sorveglia():  # una scheda in difficoltà può restare ferma senza dare errori
            while not finito.wait(5):
                if time.monotonic() - ultimo[0] > FERMO:
                    log.write("La scheda video non risponde: conversione fermata.\n")
                    log.flush()
                    return p.kill()
        if scheda:
            threading.Thread(target=sorveglia, daemon=True).start()
        try:
            for riga in p.stdout:
                k, _, v = riga.strip().partition("=")
                if k == "out_time_us" and v != ultimo[1]:
                    ultimo[:] = time.monotonic(), v
                if k == "out_time_us" and v.lstrip("-").isdigit():
                    fatto = min(1.0, max(0.0, int(v) / 1e6 / durata))
                    l["avanzamento"] = round(inizio + (fine - inizio) * fatto, 1)
                    l["_fatto"] = fatto
                elif k == "fps":
                    l["fps"] = intero(v)
                elif k == "total_size":
                    l["scritti"] = intero(v)
                elif k == "speed":
                    velocita = intero(float(v[:-1]) * 1000) / 1000 if re.fullmatch(r"\s*[\d.]+x", v) else 0
                    l["resto"] = int(durata * (1 - l.get("_fatto", 0)) / velocita) if velocita else None
            return p.wait()
        finally:
            finito.set()
            if p.poll() is None:
                p.kill()
                p.wait()
            with blocco:
                processi.pop(l["id"], None)


def ultime_righe(registro, massimo=300):
    righe = [r for r in registro.read_text(encoding="utf-8", errors="replace").splitlines() if r.strip() and not r.startswith(">")]
    return righe[-1][:massimo] if righe else M("errore sconosciuto")


def converti(l, sorgente, parziale, registro):
    """Converte e poi rilegge tutto il file con il processore. Restituisce difetti dell'originale, codice d'uscita, errori."""
    info, scelte = l["info"], l["scelte"]
    prima = registro.stat().st_size if registro.exists() else 0
    motore = scelte["motore"]
    with hardware.uso(motore, "conversione"):
        esito = esegui(l, comando(sorgente, parziale, info, scelte), registro, info["durata"], 0, 90, motore != "processore")
    if esito or l.get("annulla"):
        return 0, esito or -1, []
    difetti = len(re.findall(r"error while decoding|corrupt|concealing|Invalid data", dal_punto(registro, prima)))
    # verifica: decodifica completa, sempre col processore perché sia un controllo indipendente dalla scheda
    l.update(stato="verifica", fps=0, resto=None)
    prima = registro.stat().st_size
    esito = esegui(l, [FFMPEG, "-hide_banner", "-nostdin", "-v", "error", "-nostats", "-progress", "pipe:1",
                       "-i", str(parziale), "-map", "0:v", "-map", "0:a?", "-f", "null", "-"], registro, info["durata"], 90, 100)
    return difetti, esito, [r for r in dal_punto(registro, prima).splitlines() if r.strip() and not r.startswith(">")]


def dal_punto(registro, byte):
    with open(registro, "rb") as f:
        f.seek(byte)
        return f.read().decode("utf-8", "replace")


def togli_registro(l):
    try:
        Path(l["registro"]).unlink(missing_ok=True)
        REGISTRI.rmdir()  # riesce solo se è vuota
    except OSError:
        pass
    l["registro"] = None


def lavora(l):
    info, scelte, sorgente = l["info"], l["scelte"], Path(l["sorgente"])
    dest = Path(l["dest"])
    if not dest.is_dir():
        raise Errore("La cartella di destinazione non è raggiungibile.")
    if shutil.disk_usage(comune.cartella_lavoro()).free < info["byte"] + 5 * 1024 ** 3:
        raise Errore("Nella cartella di lavoro non c'è abbastanza spazio.")
    if not (e_dvd(sorgente) if info.get("dvd") else sorgente.is_file()):
        raise Errore("Il file sorgente non è raggiungibile.")
    REGISTRI.mkdir(exist_ok=True)
    registro = REGISTRI / f"{time.strftime('%Y%m%d-%H%M%S')}_{l['id']}.txt"
    parziale = comune.temp(l["id"]) / "lavoro.mkv"
    base = (l.get("base") or sorgente.stem) + l.get("suffisso", "_H265")
    l.update(registro=str(registro), iniziato=time.time(), accensione=hardware.ora_accensione())
    with blocco:
        salva()
    try:
        ripiego = []
        difetti, esito, errori = converti(l, sorgente, parziale, registro)
        if scelte["motore"] != "processore" and (esito or errori) and not l.get("annulla"):
            # la scheda ha dato errore: si ricomincia da capo con il processore
            if not (e_dvd(sorgente) if info.get("dvd") else sorgente.is_file()):
                raise Errore("Il file sorgente non è più raggiungibile.")
            if parziale.exists():
                parziale.unlink()
            ripiego = M("La scheda video ha dato errore ({errore}): convertito con il processore.", errore=ultime_righe(registro, 120))
            with blocco:
                con_processore(l)
                l.update(stato="conversione", avanzamento=0, fps=0, resto=None, scritti=0, _fatto=0, riprova=False)
                salva()
            difetti, esito, errori = converti(l, sorgente, parziale, registro)
        if l.get("annulla"):
            l.update(stato="annullato", messaggio=M("Annullato: i file temporanei sono stati tolti."))
            return
        if esito and l["stato"] == "conversione":
            raise Errore("Conversione non riuscita: {errore}", errore=ultime_righe(registro))
        nuovo = analizza(parziale)
        problemi = []
        if esito or errori:
            problemi.append(M("la decodifica ha dato {n} errori", n=max(len(errori), 1)))
        if abs(nuovo["durata"] - info["durata"]) > max(2, info["durata"] * 0.002):
            problemi.append(M("durata diversa ({a} s invece di {b} s)", a=round(nuovo["durata"]), b=round(info["durata"])))
        problemi += capitoli_diversi(nuovo, scelte.get("capitoli"), info["capitoli"])
        if len(nuovo["audio"]) != len(scelte["audio"]):
            problemi.append(M("numero di tracce audio diverso"))
        elif any(a["modo"] == "upmix" and b["canali"] != 6 for a, b in zip(scelte["audio"], nuovo["audio"])):
            problemi.append(M("la traccia upmix non è 5.1"))
        if (nuovo["larghezza"], nuovo["altezza"]) != (info["larghezza"], info["altezza"]):
            problemi.append(M("risoluzione diversa"))
        if difetti:
            problemi.append(M("il file originale ha {n} punti difettosi", n=difetti))

        chiudi_lavoro(l, nuovo, parziale, dest, base, problemi, M("Verificato: nessun errore di decodifica.") + ripiego, ripiego)
    finally:
        l["finito"] = time.time()
        comune.pulisci(l["id"])
        if l["stato"] in ("fatto", "annullato"):
            togli_registro(l)


def capitoli_diversi(nuovo, scelti, quanti):
    """Problemi se il file finito non ha proprio i capitoli voluti."""
    attesi = quanti if scelti is None else len(scelti)
    if nuovo["capitoli"] != attesi:
        return [M("capitoli {a} invece di {b}", a=nuovo["capitoli"], b=attesi)]
    if scelti and any(abs(a["t"] - b["t"]) > 0.05 or a["titolo"] != b["titolo"] for a, b in zip(nuovo["segni"], scelti)):
        return [M("tempi o titoli dei capitoli diversi da quelli scelti")]
    return []


def chiudi_lavoro(l, nuovo, parziale, dest, base, problemi, testo, ripiego=()):
    """Consegna il file verificato nella destinazione, oppure lo lascia nella cartella di lavoro spiegando perché."""
    l["byte_finali"] = nuovo["byte"]
    if problemi:
        problemi.append(M("per questo non è stato copiato nella destinazione"))
    else:
        with blocco:
            l.update(stato="copia", avanzamento=0, fps=0, resto=None, locale=str(parziale))
            salva()
        try:
            finale, copiato = comune.consegna(parziale, dest, base, l["id"], lambda x: l.update(avanzamento=round(100 * x, 1)),
                                              lambda: l.get("annulla"), l.get("sostituisci"))
            l["uscita"] = str(finale)
            if l.get("sostituisci"):
                testo += M("Il file precedente è stato sostituito.") if finale == dest / (base + parziale.suffix) else M("Il file da sostituire era cambiato o ancora in uso: è rimasto, e quello nuovo ha un altro nome.")
            testo += (M("Copia identica (SHA-256).") if copiato else []) + M("File temporanei tolti.")
        except comune.Annullato:
            problemi.append(M("copia annullata, il file convertito resta nella cartella di lavoro"))
        except (Errore, OSError) as e:
            motivo = e.m if isinstance(e, Errore) else str(e.strerror or e)
            problemi.append(M("copia nella destinazione non riuscita ({motivo}), il file convertito resta nella cartella di lavoro", motivo=motivo))
    if problemi:
        l["uscita"] = str(comune.salva_risultato(parziale, base))
    l.update(avanzamento=100, locale=None, stato="controllare" if problemi else "fatto",
             messaggio=(M("Da controllare: {problemi}.", problemi={"elenco": problemi}) + list(ripiego)) if problemi else testo)


def lavora_capitoli(l):
    """Nuovo file con gli stessi audio e video, copiati senza riconversione, e i capitoli scelti."""
    info, elenco, sorgente, dest = l["info"], l["scelte"]["capitoli"], Path(l["sorgente"]), Path(l["dest"])
    if not dest.is_dir():
        raise Errore("La cartella di destinazione non è raggiungibile.")
    if not sorgente.is_file():
        raise Errore("Il file sorgente non è raggiungibile.")
    if shutil.disk_usage(comune.cartella_lavoro()).free < info["byte"] * 1.05 + 2 * 1024 ** 3:
        raise Errore("Nella cartella di lavoro non c'è abbastanza spazio.")
    REGISTRI.mkdir(exist_ok=True)
    registro = REGISTRI / f"{time.strftime('%Y%m%d-%H%M%S')}_{l['id']}.txt"
    cartella = comune.temp(l["id"])
    est = estensione(sorgente)
    parziale = cartella / ("lavoro" + est)
    l.update(registro=str(registro), iniziato=time.time(), accensione=hardware.ora_accensione())
    with blocco:
        salva()
    try:
        cmd, mappe = comando_capitoli(sorgente, parziale, info, elenco, cartella)
        esito = esegui(l, cmd, registro, info["durata"], 0, 60)
        if not l.get("annulla") and esito:
            raise Errore("Scrittura dei capitoli non riuscita: {errore}", errore=ultime_righe(registro))
        problemi, testo = [], M("Verificato: audio e video identici all'originale.")
        if not l.get("annulla"):
            l.update(stato="verifica", fps=0, resto=None)
            prima = registro.stat().st_size
            if est == sorgente.suffix.lower():  # stesso formato: le tracce devono essere uguali bit per bit
                ordine = [x for n in range(len(mappe) // 2) for x in ("-map", f"0:{n}")]
                esito = esegui(l, [FFMPEG, "-hide_banner", "-nostdin", "-y", "-v", "error", "-nostats", "-progress", "pipe:1", "-i", str(parziale)] + ordine
                               + ["-map_chapters", "-1", "-c", "copy", "-f", "streamhash", str(cartella / "nuove.txt")], registro, info["durata"], 60, 100)
                if not l.get("annulla") and (esito or _impronte(cartella / "impronte.txt") != _impronte(cartella / "nuove.txt")):
                    problemi.append(M("audio o video non identici all'originale"))
            else:  # da un altro formato i dati cambiano forma: si controlla che si leggano tutti
                testo = M("Verificato: nessun errore di decodifica.")
                esito = esegui(l, [FFMPEG, "-hide_banner", "-nostdin", "-v", "error", "-nostats", "-progress", "pipe:1", "-i", str(parziale), "-map", "0:v", "-map", "0:a?",
                                   "-f", "null", "-"], registro, info["durata"], 60, 100)
                errori = [r for r in dal_punto(registro, prima).splitlines() if r.strip() and not r.startswith(">")]
                if esito or errori:
                    problemi.append(M("la decodifica ha dato {n} errori", n=max(len(errori), 1)))
        if l.get("annulla"):
            l.update(stato="annullato", messaggio=M("Annullato: i file temporanei sono stati tolti."))
            return
        nuovo = analizza(parziale)
        if abs(nuovo["durata"] - info["durata"]) > max(2, info["durata"] * 0.002):
            problemi.append(M("durata diversa ({a} s invece di {b} s)", a=round(nuovo["durata"]), b=round(info["durata"])))
        problemi += capitoli_diversi(nuovo, elenco, 0)
        chiudi_lavoro(l, nuovo, parziale, dest, l["base"], problemi, testo)
    finally:
        l["finito"] = time.time()
        comune.pulisci(l["id"])
        if l["stato"] in ("fatto", "annullato"):
            togli_registro(l)


def ciclo(solo=False):
    """Due file indipendenti: le conversioni e le modifiche dei soli capitoli, che non devono aspettare ore."""
    while True:
        with novita:
            l = next((x for x in lavori if x["stato"] == "attesa" and bool(x.get("solo_capitoli")) == solo), None)
            if not l or not CFG["lavoro"] or comune.stato_sessione.get("chiuso"):
                novita.wait()
                continue
            l.update(stato="conversione", avanzamento=0)
            salva()
        try:
            (lavora_capitoli if solo else lavora)(l)
        except Errore as e:
            l.update(stato="errore", messaggio=e.m)
        except Exception as e:  # il ciclo non deve fermarsi per un singolo file
            l.update(stato="errore", messaggio=M("Errore imprevisto: {errore}", errore=str(e)))
        with blocco:
            l.pop("_fatto", None)
            salva()


def stato():
    campi = ("id", "nome", "stato", "messaggio", "avanzamento", "fps", "resto", "scritti", "uscita", "byte_finali", "iniziato", "finito", "dest")
    with blocco:
        elenco = [{**{k: l.get(k) for k in campi}, "byte": l["info"]["byte"], "titolo": (l["info"].get("dvd") or {}).get("titolo"), "cq": l["scelte"]["cq"],
                   "motore": l["scelte"]["motore"], "riprova": bool(l.get("riprova")), "solo_capitoli": bool(l.get("solo_capitoli")), "quanti": len(l["scelte"].get("capitoli") or [])} for l in lavori]
    return {"motore": hardware.normale(CFG["motore"]), "hardware": hardware.riassunto(), "lavori": elenco}


def scegli_motore(motore):
    """La scelta fatta nelle Impostazioni: vale per i lavori aggiunti da adesso in poi e resta salvata."""
    if motore != "auto" and motore not in hardware.SCHEDE and motore != "processore":
        raise Errore("Scegli se usare il processore o la scheda video.")
    if motore != "auto" and not hardware.utilizzabile(motore):
        raise Errore("Questa scheda video non ha superato la prova: provala dalle Impostazioni oppure usa il processore.")
    with comune.blocco:
        CFG["motore"] = motore
        comune.salva()
    return {"motore": motore}


def prova_hardware():
    """Prova chiesta dall'utente. Non durante una conversione: si disturberebbero a vicenda."""
    with blocco:
        if any(l["stato"] in IN_CORSO for l in lavori):
            raise Errore("C'è una conversione in corso: aspetta che finisca.")
    if not hardware.prova_tutto():
        raise Errore("La prova è già in corso.")
    return hardware.riassunto()


# ---------------------------------------------------------------- web

class Pagina(BaseHTTPRequestHandler):
    server_version = "ConvertiVideo"

    def log_message(self, *a):
        pass

    def rispondi(self, codice, corpo, tipo="application/json; charset=utf-8"):
        dati = corpo if isinstance(corpo, bytes) else json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codice)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dati)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(dati)

    def gestisci(self, azione):
        try:
            self.rispondi(200, azione())
        except Errore as e:
            self.rispondi(400, {"errore": e.m})
        except sp.TimeoutExpired:
            self.rispondi(504, {"errore": M("Il file ha impiegato troppo a rispondere.")})
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as e:
            self.rispondi(500, {"errore": M("Errore imprevisto: {errore}", errore=str(e))})

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/":
            return self.rispondi(200, (comune.APP / "static" / "video.html").read_bytes(), "text/html; charset=utf-8")
        if u.path == "/lingue.js":
            return self.rispondi(200, (comune.APP / "static" / "video_lingue.js").read_bytes(), "text/javascript; charset=utf-8")
        if u.path == "/api/stato":
            return self.gestisci(stato)
        if u.path == "/api/apri":
            return self.gestisci(lambda: apri(q.get("percorso", "")))
        if u.path == "/api/upmix":
            return self.gestisci(upmix_elenco)
        if u.path == "/api/analizza":
            return self.gestisci(lambda: analizza(sorgente_scelta(q.get("percorso", "")), intero(q["titolo"]) if "titolo" in q else None))
        self.rispondi(404, {"errore": M("Non trovato.")})

    def do_POST(self):
        # l'intestazione propria impedisce a un altro sito di inviare comandi dal browser
        if self.headers.get("X-Converti") != "1":
            return self.rispondi(403, {"errore": M("Richiesta non ammessa.")})
        try:
            lung = int(self.headers.get("Content-Length", 0))
            if not 0 < lung <= 2_000_000:
                raise ValueError
            r = json.loads(self.rfile.read(lung))
            if not isinstance(r, dict):
                raise ValueError
        except ValueError:
            return self.rispondi(400, {"errore": M("Richiesta non valida.")})

        def fai_stima():
            f = sorgente_scelta(r.get("percorso"))
            info = analizza(f, intero(r["titolo"]) if r.get("titolo") is not None else None)
            return stima(f, info, normalizza(info, r))

        titolo = intero(r["titolo"]) if r.get("titolo") is not None else None
        if self.path == "/api/spezzone":
            try:
                return self.rispondi(200, spezzone(sorgente_scelta(r.get("percorso")), titolo, float(r.get("da") or 0)), "video/" + LETTORE)
            except (Errore, sp.TimeoutExpired, ValueError, TypeError) as e:
                return self.rispondi(400, {"errore": e.m if isinstance(e, Errore) else M("Il file ha impiegato troppo a rispondere.")})
        azioni = {"/api/capitoli/testo": lambda: capitoli.leggi(r.get("testo"), r.get("tempi", "auto")), "/api/capitoli/file": lambda: capitoli.leggi_file(r.get("percorso")),
                  "/api/capitoli/cerca": lambda: capitoli.cerca(r.get("testo")), "/api/capitoli/brani": lambda: capitoli.brani(r.get("id")),
                  "/api/stima": fai_stima, "/api/coda": lambda: accoda(r),
                  "/api/annulla": lambda: annulla(r.get("id")), "/api/rimuovi": lambda: rimuovi(r.get("id")), "/api/riprova": lambda: riprova(r.get("id")),
                  "/api/aggiorna": lambda: aggiorna.azione(r), "/api/prova_hardware": prova_hardware, "/api/motore": lambda: scegli_motore(r.get("motore"))}
        if self.path not in azioni:
            return self.rispondi(404, {"errore": M("Non trovato.")})
        self.gestisci(azioni[self.path])


def chiusura():
    """Salva lo stato e ferma la conversione. Un file già verificato, in copia, non si tocca: lo recupera il prossimo avvio."""
    with blocco:
        for l in lavori:
            l["accensione"] = None
        salva()
        comune.stato_sessione["chiuso"] = True
        for l in lavori:
            if l["stato"] in ("conversione", "verifica"):
                l["annulla"] = True
        for p in processi.values():
            p.terminate()
        return [l["id"] for l in lavori if l["stato"] == "copia"]


def avvia():
    carica_coda()
    for solo in (False, True):
        threading.Thread(target=ciclo, args=(solo,), daemon=True).start()
