"""Capitoli: lettura di scalette incollate, file TXT e XML, ricerca su MusicBrainz, controllo e scrittura per ffmpeg.

Un capitolo è {"t": secondi oppure None, "titolo": testo, "dubbio": vero se il tempo è calcolato e non controllato}."""
import math
import re
import threading
import time
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

import audio
import comune
from comune import Errore, M

NOMI = {"it": "Capitolo", "en": "Chapter", "fr": "Chapitre", "es": "Capítulo", "de": "Kapitel"}
MASSIMO = 500

# 1:01  01:01  0:01:01  1:02:03.500, anche fra parentesi
TEMPO = re.compile(r"[\[(]?(?<![\d:.,])(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?:[.,](\d{1,9}))?(?![\d:])[\])]?")
A_PAROLE = re.compile(r"""\b(?:(\d{1,2})\s*h(?:\s*|\.))?(\d{1,3})\s*(?:min|m|['′’])\s*([0-5]?\d)\s*(?:sec\b|s\b|["″”]|''|’’)""", re.I)
NUMERO = re.compile(r"^\s*(?:[(#]?\d{1,3}\s*[.)\]:]\s*(?=\D)|\d{1,3}\s+[-–—]\s+|\d{1,3}\t+|0\d\s+(?=\D))")
BORDI = " \t\u00a0-–—|•·:,;=>~*"


def _secondi(h, m, s, d=None):
    return int(h or 0) * 3600 + int(m) * 60 + int(s) + (float("0." + d) if d else 0)


def _titolo(testo):
    t = re.sub(r"[\x00-\x1f\u200b\ufeff]+", " ", testo)
    return re.sub(r"\s+", " ", t).strip(BORDI)[:300]


def _senza_numero(testo):
    pulito = _titolo(NUMERO.sub("", testo.strip(BORDI), count=1))
    return pulito or _titolo(testo)


def _da_xml(testo):
    if "<!ENTITY" in testo:
        raise Errore("Questo file XML non contiene capitoli leggibili.")
    try:
        radice = ET.fromstring(testo.encode("utf-8") if not testo.lstrip().startswith("<?xml") else re.sub(r"^\s*<\?xml.*?\?>", "", testo, count=1, flags=re.S).encode("utf-8"))
    except ET.ParseError:
        raise Errore("Questo file XML non contiene capitoli leggibili.")
    edizioni = list(radice.iter("EditionEntry"))
    scelta = next((e for e in edizioni if (e.findtext("EditionFlagDefault") or "").strip() == "1"), edizioni[0] if edizioni else radice)
    r = []
    for a in scelta.findall("ChapterAtom"):  # solo il primo livello: i sottocapitoli confonderebbero i lettori
        m = re.fullmatch(r"\s*(\d+):(\d{1,2}):(\d{1,2})(?:\.(\d+))?\s*", a.findtext("ChapterTimeStart") or "")
        if m and (a.findtext("ChapterFlagHidden") or "0").strip() != "1" and (a.findtext("ChapterFlagEnabled") or "1").strip() != "0":
            r.append({"t": _secondi(*m.groups()), "titolo": _titolo(a.findtext("ChapterDisplay/ChapterString") or ""), "dubbio": False})
    if not r:
        raise Errore("Questo file XML non contiene capitoli leggibili.")
    return r


def _da_ogm(testo):
    tempi = {int(n): _secondi(h, m, s, d) for n, h, m, s, d in re.findall(r"(?im)^\s*CHAPTER(\d+)\s*=\s*(\d+):(\d+):(\d+)(?:[.,](\d+))?", testo)}
    nomi = {int(n): t for n, t in re.findall(r"(?im)^\s*CHAPTER(\d+)NAME\s*=(.*)$", testo)}
    return [{"t": t, "titolo": _titolo(nomi.get(n, "")), "dubbio": False} for n, t in sorted(tempi.items())]


def _righe(testo):
    """Coppie (tempo o None, titolo) da un testo libero, e quante righe senza tempo sono state saltate."""
    voci = []
    for riga in testo.splitlines():
        if not riga.strip():
            continue
        riga = A_PAROLE.sub(lambda m: f" {int(m[1] or 0)}:{int(m[2]):02d}:{int(m[3]):02d} ", riga)
        trovati = list(TEMPO.finditer(riga))
        if not trovati:
            voci.append((None, _senza_numero(riga)))
            continue
        resto = riga
        for m in reversed(trovati):
            resto = resto[:m.start()] + " " + resto[m.end():]
        titolo = _senza_numero(resto)
        if (not titolo or titolo.isdigit()) and len(trovati) > 1:
            titolo = _titolo(trovati[-1][0])  # un brano può chiamarsi «5:15»
        elif titolo.isdigit() and NUMERO.match(riga):
            titolo = ""  # era solo il numero della riga
        voci.append((_secondi(*trovati[0].groups()), titolo))
    con = [v for v in voci if v[0] is not None]
    if not con:
        return voci, 0
    if not any(t for _, t in con) and len(con) < len(voci):  # tempo e titolo su righe alternate
        coppie, prima_tempo, attesa = [], voci[0][0] is not None, None
        for t, titolo in voci:
            if prima_tempo:
                if t is not None:
                    coppie.append((t, ""))
                elif coppie and not coppie[-1][1]:
                    coppie[-1] = (coppie[-1][0], titolo)
            elif t is None:
                attesa = titolo
            else:
                coppie.append((t, attesa or ""))
                attesa = None
        return coppie, 0
    return con, len(voci) - len(con)


def leggi(testo, tempi="auto"):
    """Riconosce il formato. «tempi»: auto, inizi (quando parte il brano) o durate (quanto dura)."""
    testo = str(testo or "").replace("\ufeff", "")[:1_000_000]
    if re.search(r"<\s*(Chapters|EditionEntry|ChapterAtom)\b", testo):
        return _esito(_da_xml(testo))
    if re.search(r"(?im)^\s*CHAPTER\d+\s*=", testo):
        return _esito(_da_ogm(testo))
    voci, saltate = _righe(testo)
    if not voci:
        raise Errore("Non ho trovato nessun capitolo in questo testo.")
    note = M("Righe senza tempo non usate: {n}.", n=saltate) if saltate else []
    if voci[0][0] is None:
        return _esito([{"t": None, "titolo": t, "dubbio": False} for _, t in voci], M("Ho trovato solo i titoli: i tempi vanno aggiunti."), "nessuno")
    valori = [t for t, _ in voci]
    cali = sum(b <= a for a, b in zip(valori, valori[1:]))
    durate = tempi == "durate" or (tempi != "inizi" and cali * 4 >= len(valori) - 1 and cali > 0)
    if not durate:
        return _esito([{"t": t, "titolo": x, "dubbio": False} for t, x in voci], note, "inizi")
    r, somma = [], 0
    for t, x in voci:
        r.append({"t": round(somma, 3), "titolo": x, "dubbio": True})
        somma += t
    return _esito(r, note + M("I tempi sembrano la durata dei brani: l'inizio di ogni capitolo è calcolato sommandole."), "durate")


def _esito(r, note=(), tempi="inizi"):
    if len(r) > MASSIMO:
        raise Errore("Troppi capitoli: il massimo è {n}.", n=MASSIMO)
    return {"capitoli": r, "note": list(note), "tempi": tempi}


def leggi_file(percorso):
    p = Path(comune.scelto(percorso))
    if not p.is_file() or p.suffix.lower() not in (".txt", ".xml") or p.stat().st_size > 1_000_000:
        raise Errore("Scegli un file TXT o XML con i capitoli.")
    dati = p.read_bytes()
    if dati[:2] in (b"\xff\xfe", b"\xfe\xff"):
        testo = dati.decode("utf-16", "replace")
    else:
        try:
            testo = dati.decode("utf-8-sig")
        except UnicodeDecodeError:
            testo = dati.decode("cp1252", "replace")  # i vecchi file di Blocco note
    return {**leggi(testo), "testo": testo if p.suffix.lower() == ".txt" else ""}


# ---------------------------------------------------------------- controllo e scrittura
def controlla(elenco, durata, lingua="it", confermati=False):
    """Restituisce solo capitoli sicuri da scrivere: tempi in ordine e dentro la durata. Altrimenti si ferma."""
    if not isinstance(elenco, list) or len(elenco) > MASSIMO:
        raise Errore("Troppi capitoli: il massimo è {n}.", n=MASSIMO)
    r, prima = [], -1
    for n, c in enumerate(elenco, 1):
        t = c.get("t") if isinstance(c, dict) else None
        if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
            raise Errore("Riga {n}: manca il tempo.", n=n)
        t = round(t * 1000)
        if t < 0 or t >= durata * 1000:
            raise Errore("Riga {n}: il tempo è oltre la fine del video.", n=n)
        if t <= prima:
            raise Errore("Riga {n}: il tempo deve venire dopo quello della riga precedente.", n=n)
        if c.get("dubbio") and not confermati:
            raise Errore("Alcuni tempi sono da controllare: serve la tua conferma.")
        prima = t
        r.append({"t": t / 1000, "titolo": _titolo(str(c.get("titolo") or "")) or f"{NOMI.get(lingua, NOMI['it'])} {n}"})
    return r


def scrivi_metadati(file, capitoli, durata):
    """File in formato ffmetadata, da dare a ffmpeg come secondo ingresso."""
    fuga = lambda s: re.sub(r"([=;#\\])", r"\\\1", s)
    righe = [";FFMETADATA1"]
    for n, c in enumerate(capitoli):
        fine = capitoli[n + 1]["t"] if n + 1 < len(capitoli) else durata
        righe += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={round(c['t'] * 1000)}", f"END={max(round(fine * 1000), round(c['t'] * 1000) + 1)}", "title=" + fuga(c["titolo"])]
    Path(file).write_text("\n".join(righe) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- MusicBrainz
_turno, _ultima = threading.Lock(), [0.0]


def _mb(indirizzo):
    with _turno:
        for pausa in (1, 1, 2, 3, 4, 5, None):  # 503: servizio sovraccarico, chiede di riprovare dopo un secondo
            time.sleep(max(0, _ultima[0] + 1.1 - time.monotonic()))  # MusicBrainz ammette una richiesta al secondo
            try:
                return audio.http_json("https://musicbrainz.org/ws/2/" + indirizzo, timeout=15)
            except urllib.error.HTTPError as e:
                if e.code != 503 or pausa is None:
                    raise Errore("MusicBrainz in questo momento non risponde: riprova fra qualche minuto.")
            except (urllib.error.URLError, OSError, ValueError):
                raise Errore("Non riesco a raggiungere MusicBrainz: controlla la connessione e riprova.")
            finally:
                _ultima[0] = time.monotonic()
            time.sleep(pausa)


def _artista(x):
    return "".join(a.get("name", "") + a.get("joinphrase", "") for a in x.get("artist-credit") or [])


def cerca(testo):
    testo = re.sub(r"\s+", " ", str(testo or "")).strip()[:120]
    if len(testo) < 2:
        raise Errore("Scrivi l'artista e il titolo da cercare.")
    d = _mb(f"release/?query={quote(testo)}&dismax=true&fmt=json&limit=15")
    r = [{"id": x["id"], "titolo": x.get("title", ""), "artista": _artista(x), "anno": (x.get("date") or "")[:4], "paese": x.get("country") or "",
          "formati": " + ".join(m.get("format") or "?" for m in x.get("media") or []), "brani": x.get("track-count") or 0}
         for x in d.get("releases", []) if re.fullmatch(r"[0-9a-f-]{36}", x.get("id", ""))]
    video = re.compile(r"dvd|blu-?ray|vhs|laserdisc|video", re.I)
    return sorted(r, key=lambda x: not video.search(x["formati"]))  # prima le edizioni video, a parità l'ordine di MusicBrainz


def brani(ident):
    if not re.fullmatch(r"[0-9a-f-]{36}", str(ident or "")):
        raise Errore("Richiesta non valida.")
    d = _mb(f"release/{ident}?inc=recordings&fmt=json")
    dischi = []
    for m in d.get("media", []):
        elenco = [{"titolo": _titolo(t.get("title", "")), "durata": round(ms / 1000, 3) if (ms := t.get("length") or (t.get("recording") or {}).get("length")) else None}
                  for t in m.get("tracks", [])]
        if elenco:
            dischi.append({"numero": m.get("position"), "formato": m.get("format") or "", "titolo": m.get("title") or "", "brani": elenco})
    if not dischi:
        raise Errore("Per questa edizione MusicBrainz non ha l'elenco dei brani.")
    return dischi
