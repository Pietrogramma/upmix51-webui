"""Riconosce processore e schede video, le prova con una vera conversione e consiglia la più adatta.

- Una scheda è considerata buona solo se una breve conversione riesce, il risultato si decodifica col processore
  ed è fedele all'originale. Tutto il resto torna al processore.
- Prima di usare una scheda lo si annota su disco: se il PC si blocca o si spegne, alla riapertura quella scheda
  viene segnalata e non più scelta da sola, finché l'utente non chiede di riprovarla.
"""
import contextlib
import ctypes
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

import comune
from comune import CFG, FFMPEG, WINDOWS, Errore, M, sp

if WINDOWS:
    import winreg

FILE = comune.DATI / "hardware.json"
MARCHI = {"10DE": ("nvenc", "NVIDIA"), "8086": ("qsv", "Intel"), "1002": ("amf", "AMD")}
if not WINDOWS:
    del MARCHI["1002"]  # il codificatore AMD di Windows su Linux di norma non c'è: si usa il processore
SCHEDE = tuple(m for m, _ in MARCHI.values())
FOTOGRAMMI, SSIM_MINIMO = 48, 0.95
# differenza fra la scala di qualità di ogni motore e il CRF di x265; Intel e AMD sono valori di partenza da tarare
SCARTO = {"processore": {20: 20, 21: 21, 22: 22, 24: 24}, "nvenc": {20: 25, 21: 27, 22: 29, 24: 30},
          "qsv": {20: 21, 21: 22, 22: 23, 24: 25}, "amf": {20: 22, 21: 23, 22: 25, 24: 26}}
blocco = threading.RLock()
prova_in_corso = threading.Lock()
schede = []       # [{"motore", "nome", "driver"}]
dati = {"firma": "", "esiti": {}, "processore": None, "sospette": {}, "in_uso": None}
cpu = "Processore"
attive = {}


def qualita(crf):
    """Valori consigliati per ogni motore, partendo dal CRF adatto alla risoluzione."""
    return {m: t[crf] for m, t in SCARTO.items()}


def normale(motore):
    return "nvenc" if motore == "scheda" else motore  # nome usato dalle versioni precedenti


def decodifica(motore):
    """Solo NVIDIA legge anche il file di partenza con la scheda. Senza opzioni ffmpeg usa il processore."""
    return ["-hwaccel", "cuda"] if motore == "nvenc" else []


def codifica(motore, q):
    q = str(q)
    return {
        "nvenc": ["-c:v", "hevc_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", q, "-b:v", "0",
                  "-profile:v", "main10", "-pix_fmt", "p010le", "-spatial-aq", "1"],
        "qsv": ["-c:v", "hevc_qsv", "-preset", "slower", "-global_quality", q, "-profile:v", "main10", "-pix_fmt", "p010le"],
        "amf": ["-c:v", "hevc_amf", "-usage", "transcoding", "-quality", "quality", "-rc", "cqp", "-qp_i", q, "-qp_p", q,
                "-profile:v", "main10", "-bitdepth", "10", "-pix_fmt", "p010le"],
        "processore": ["-c:v", "libx265", "-preset", "medium", "-crf", q, "-profile:v", "main10",
                       "-pix_fmt", "yuv420p10le", "-x265-params", "log-level=error"],
    }[motore]


# ---------------------------------------------------------------- riconoscimento
def _registro(chiave, nome):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, chiave) as k:
            return str(winreg.QueryValueEx(k, nome)[0]).strip()
    except OSError:
        return ""


def _driver():
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    v = {}
    for n in range(32):
        nome = _registro(rf"{base}\{n:04d}", "DriverDesc")
        if nome:
            v[nome] = _registro(rf"{base}\{n:04d}", "DriverVersion")
    return v


def _leggi(file):
    try:
        return Path(file).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _schede_linux():
    trovate = {}
    for d in sorted(Path("/sys/bus/pci/devices").glob("*")):
        marca = _leggi(d / "vendor")[2:].upper()
        if _leggi(d / "class").startswith("0x03") and marca in MARCHI:
            motore, nome = MARCHI[marca]
            if motore == "nvenc":
                info = _leggi(f"/proc/driver/nvidia/gpus/{d.name}/information")
                nome = (re.search(r"Model:\s*(.+)", info) or ["", nome])[1]
            trovate.setdefault(motore, {"motore": motore, "nome": nome, "driver": _leggi("/sys/module/nvidia/version") if motore == "nvenc" else ""})
    return [trovate[m] for m in SCHEDE if m in trovate]


def trova_schede():
    """Schede video presenti adesso, secondo Windows: una per marca, nell'ordine NVIDIA, Intel, AMD."""
    if not WINDOWS:
        return _schede_linux()
    class Scheda(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("dispositivo", ctypes.c_wchar * 32), ("nome", ctypes.c_wchar * 128),
                    ("stato", ctypes.c_uint32), ("id", ctypes.c_wchar * 128), ("chiave", ctypes.c_wchar * 128)]
    trovate, driver, i = {}, _driver(), 0
    while True:
        s = Scheda(cb=ctypes.sizeof(Scheda))
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, i, ctypes.byref(s), 0):
            break
        i += 1
        m = re.search(r"VEN_([0-9A-F]{4})", s.id.upper())
        if m and m[1] in MARCHI:
            motore = MARCHI[m[1]][0]
            trovate.setdefault(motore, {"motore": motore, "nome": s.nome, "driver": driver.get(s.nome, "")})
    return [trovate[m] for m in SCHEDE if m in trovate]


def firma():
    """Cambia se cambiano schede, driver o ffmpeg: in quel caso le prove vanno rifatte."""
    try:
        f = os.stat(FFMPEG)
        ff = f"{f.st_size}-{int(f.st_mtime)}"
    except OSError:
        ff = FFMPEG
    return "|".join([cpu, ff] + [f"{s['nome']} {s['driver']}" for s in schede])


def ora_accensione():
    if not WINDOWS:
        return time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
    ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_uint64
    return time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000


def pc_riavviato(accensione):
    """Vero se da allora il PC è stato riacceso (2 minuti di margine per le correzioni dell'orologio)."""
    return bool(accensione) and abs(ora_accensione() - accensione) > 120


# ---------------------------------------------------------------- memoria su disco
def salva():
    comune.scrivi_sicuro(FILE, json.dumps(dati, indent=2, ensure_ascii=False))


@contextlib.contextmanager
def uso(motore, cosa):
    """Segna su disco che la scheda è in uso: se il PC si blocca, alla riapertura si sa con che cosa."""
    if motore == "processore":
        yield
        return
    chiave = object()
    with blocco:
        attive[chiave] = {"motore": motore, "cosa": cosa, "accensione": ora_accensione()}
        dati["in_uso"] = attive[chiave]
        salva()
    try:
        yield
    finally:
        with blocco:
            attive.pop(chiave, None)
            dati["in_uso"] = next(iter(attive.values()), None)
            salva()


def chiusura():
    with blocco:
        attive.clear()
        dati["in_uso"] = None
        salva()


# ---------------------------------------------------------------- prova reale
def _ff(argomenti, tempo=60):
    r = sp.run([FFMPEG, "-hide_banner", "-nostdin", "-y"] + argomenti, capture_output=True, text=True, timeout=tempo)
    if r.returncode:
        righe = [x for x in r.stderr.strip().splitlines() if x.strip()]
        raise Errore("{dettaglio}", dettaglio=righe[0][:200]) if righe else Errore("errore sconosciuto")
    return r.stderr


def prova(motore, campione, cartella):
    """Converte davvero un campione di 2 secondi, poi lo rilegge col processore e lo confronta con l'originale."""
    uscita = os.path.join(cartella, motore + ".mkv")
    try:
        inizio = time.perf_counter()
        with uso(motore, "prova"):
            _ff(["-v", "error"] + decodifica(motore) + ["-i", campione] + codifica(motore, qualita(22)[motore]) + [uscita])
        durata = time.perf_counter() - inizio
        testo = _ff(["-v", "info", "-i", uscita, "-i", campione, "-lavfi", "[0:v]format=yuv420p[a];[a][1:v]ssim", "-f", "null", "-"])
        fedele, fatti = re.search(r"SSIM .*All:([\d.]+)", testo), re.findall(r"frame=\s*(\d+)", testo)
        if not re.search(r"Video: hevc.*yuv420p10", testo):
            raise Errore("il risultato non è H.265 a 10 bit")
        if not fatti or int(fatti[-1]) != FOTOGRAMMI:
            raise Errore("il risultato è incompleto")
        if not fedele or float(fedele[1]) < SSIM_MINIMO:
            raise Errore("le immagini ottenute non sono fedeli all'originale")
        return {"ok": True, "fps": round(FOTOGRAMMI / durata, 1), "errore": ""}
    except sp.TimeoutExpired:
        return {"ok": False, "fps": 0, "errore": M("non ha risposto entro un minuto")}
    except Errore as e:
        return {"ok": False, "fps": 0, "errore": e.m}
    except OSError as e:
        return {"ok": False, "fps": 0, "errore": str(e)}


def prova_tutto():
    """Prova processore e schede. Restituisce False se una prova è già in corso."""
    if not prova_in_corso.acquire(blocking=False):
        return False
    try:
        with tempfile.TemporaryDirectory(prefix="upmix51_prova_") as t:
            campione = os.path.join(t, "campione.mkv")
            _ff(["-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=24", "-frames:v", str(FOTOGRAMMI),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", campione])
            esiti = {"processore": prova("processore", campione, t)}
            for s in schede:
                esiti[s["motore"]] = prova(s["motore"], campione, t)
        with blocco:
            dati.update(firma=firma(), processore=esiti.pop("processore"), esiti=esiti)
            for m, e in esiti.items():
                if e["ok"]:
                    dati["sospette"].pop(m, None)
            salva()
    except (Errore, OSError, sp.TimeoutExpired) as e:
        with blocco:
            dati.update(processore={"ok": False, "fps": 0, "errore": str(e)})
    finally:
        prova_in_corso.release()
    return True


def da_provare():
    return dati["firma"] != firma()


# ---------------------------------------------------------------- scelta
def scelta_automatica():
    """La scheda provata con successo, se è più veloce del processore; altrimenti il processore."""
    with blocco:
        if da_provare():
            return "processore"
        base = (dati["processore"] or {}).get("fps", 0)
        buone = [(e["fps"], s["motore"]) for s in schede if (e := dati["esiti"].get(s["motore"]))
                 and e["ok"] and e["fps"] > base and s["motore"] not in dati["sospette"]]
        return max(buone)[1] if buone else "processore"


def utilizzabile(motore):
    with blocco:
        return motore == "processore" or (not da_provare() and motore not in dati["sospette"]
                                          and bool(dati["esiti"].get(motore, {}).get("ok")))


def nome(motore):
    return cpu if motore == "processore" else next((s["nome"] for s in schede if s["motore"] == motore), "scheda video")


def riassunto():
    with blocco:
        elenco = []
        for s in schede:
            m, e = s["motore"], dati["esiti"].get(s["motore"])
            if prova_in_corso.locked():
                stato, testo = "in_prova", M("prova in corso")
            elif m in dati["sospette"]:
                stato, testo = "sospetta", dati["sospette"][m]
            elif da_provare() or not e:
                stato, testo = "da_provare", M("non ancora provata")
            elif e["ok"]:
                stato, testo = "ok", M("funziona, {n} fotogrammi al secondo nella prova", n=round(e["fps"]))
            else:
                stato, testo = "errore", M("non utilizzabile: {errore}", errore=e["errore"])
            elenco.append({"motore": m, "nome": s["nome"], "stato": stato, "testo": testo})
        return {"processore": cpu, "schede": elenco, "auto": scelta_automatica(), "in_prova": prova_in_corso.locked()}


def avvia():
    """All'apertura: riconosce l'hardware e, solo se la scelta è automatica, prova ciò che non è ancora stato provato."""
    global cpu
    letto = _registro(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString") if WINDOWS else (
        re.search(r"model name\s*:\s*(.+)", _leggi("/proc/cpuinfo")) or ["", ""])[1]
    cpu = re.sub(r"\s+", " ", re.sub(r"\((R|TM)\)|CPU|@.*", "", letto)).strip() or "Processore"
    schede[:] = trova_schede()
    try:
        letti = json.loads(FILE.read_text(encoding="utf-8"))
        dati.update({k: letti[k] for k in dati if k in letti})
    except (OSError, ValueError, TypeError):
        pass
    u = dati["in_uso"]
    if u:
        if pc_riavviato(u.get("accensione")):
            dati["sospette"][u["motore"]] = {
                "prova": M("il PC si è spento o riavviato durante la prova con questa scheda"),
                "stima": M("il PC si è spento o riavviato durante una stima con questa scheda"),
            }.get(u["cosa"], M("il PC si è spento o riavviato durante una conversione con questa scheda"))
        dati["in_uso"] = None
        salva()
    if CFG["motore"] == "auto" and da_provare() and not dati["sospette"]:
        threading.Thread(target=prova_tutto, daemon=True).start()
