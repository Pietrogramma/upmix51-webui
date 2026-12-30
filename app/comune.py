"""Parti comuni alle sezioni audio e video: percorsi, configurazione, cartelle, avvio di ffmpeg."""
import ctypes
import hashlib
import ipaddress
import json
import mmap
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path, PureWindowsPath
from urllib.parse import urlparse

VERSIONE = "1.11.1"
for _uscita in (sys.stdout, sys.stderr):  # Windows userebbe cp1252, che non conosce tutti i caratteri dei nomi dei file
    if hasattr(_uscita, "reconfigure"):
        _uscita.reconfigure(encoding="utf-8", errors="backslashreplace")
WINDOWS = os.name == "nt"
DOCKER = bool(os.environ.get("UPMIX51_DOCKER"))  # si usa dal browser: vedi contenitore.py
APP = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent)
# versione portable: accanto al programma c'è «portatile.txt» e le impostazioni restano nella stessa cartella, in «Dati»
CASA = Path(sys.executable).parent
PORTATILE = bool(getattr(sys, "frozen", False)) and (CASA / "portatile.txt").is_file()
DATI = Path(os.environ.get("UPMIX51_DATI") or (CASA / "Dati" if PORTATILE else
            Path(os.environ["LOCALAPPDATA"]) / "Upmix51" if WINDOWS else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Upmix51"))
CONFIG = DATI / "config.json"
DATI.mkdir(parents=True, exist_ok=True)
blocco = threading.RLock()


# ---------------------------------------------------------------- messaggi traducibili
# Un messaggio è un elenco di frasi [testo italiano con {segnaposto}, valori]: la pagina lo mostra nella lingua scelta.
# Un valore può essere a sua volta un messaggio, oppure {"elenco": [messaggi]}.
def M(frase, **valori):
    return [[frase, valori]]


def testo(m):
    """Il messaggio in italiano, per i registri e le prove."""
    if isinstance(m, dict):
        return "; ".join(testo(x) for x in m["elenco"])
    if not isinstance(m, list):
        return str(m)
    return " ".join(re.sub(r"\{(\w+)\}", lambda k: testo(v[k[1]]), f) for f, v in m)


class Errore(Exception):
    """Errore da mostrare all'utente, traducibile."""

    def __init__(self, frase, **valori):
        self.m = frase if isinstance(frase, list) else M(frase, **valori)
        super().__init__(testo(self.m))


class ErrorePC(Errore):
    """Errore su cartelle e file: la parte audio lo traduce dal codice, la parte video dalla frase."""

    def __init__(self, codice, frase, **valori):
        super().__init__(frase, **valori)
        self.codice, self.valori = codice, valori


def _programma(nome):
    """ffmpeg distribuito insieme al programma; in mancanza, quello installato nel PC."""
    for base in (APP / "ffmpeg", Path(sys.executable).parent / "ffmpeg", APP.parent / "ffmpeg"):
        f = base / (f"{nome}.exe" if WINDOWS else nome)
        if f.is_file():
            return str(f)
    return shutil.which(nome) or nome


FFMPEG, FFPROBE = _programma("ffmpeg"), _programma("ffprobe")


def ambiente():
    """Le variabili di sistema com'erano prima che PyInstaller indicasse le librerie del programma (solo Linux)."""
    e = dict(os.environ)
    prima = e.pop("LD_LIBRARY_PATH_ORIG", None)
    e.pop("LD_LIBRARY_PATH", None)
    for k in ("XDG_DATA_HOME", "XDG_CACHE_HOME"):  # cambiate da finestra_linux.prepara nella versione portable
        if "UPMIX51_" + k in e:
            e.pop(k, None)
            if v := e.pop("UPMIX51_" + k):
                e[k] = v
    return {**e, "LD_LIBRARY_PATH": prima} if prima else e


class sp:
    """subprocess con le regole giuste: testo UTF-8, priorità bassa e, su Windows, nessuna finestra nera."""
    PIPE, DEVNULL, TimeoutExpired = subprocess.PIPE, subprocess.DEVNULL, subprocess.TimeoutExpired
    list2cmdline = staticmethod(subprocess.list2cmdline)

    @staticmethod
    def _opzioni(k):
        if k.get("text"):
            k.setdefault("encoding", "utf-8")
            k.setdefault("errors", "replace")
        k.setdefault("stdin", subprocess.DEVNULL)
        if WINDOWS:
            k["creationflags"] = k.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        elif getattr(sys, "frozen", False):  # PyInstaller indica le proprie librerie: ai programmi esterni non vanno passate
            k.setdefault("env", ambiente())
        return k

    @staticmethod
    def _comando(cmd):
        return cmd if WINDOWS else ["nice", "-n", "10"] + [str(x) for x in cmd]

    @staticmethod
    def run(cmd, **k):
        return subprocess.run(sp._comando(cmd), **sp._opzioni(k))

    @staticmethod
    def Popen(cmd, **k):
        return subprocess.Popen(sp._comando(cmd), **sp._opzioni(k))


# ---------------------------------------------------------------- percorsi
def vero(percorso):
    """Percorso reale. «G:» da solo indicherebbe la cartella corrente di quel disco: diventa «G:\\»."""
    if not WINDOWS:
        return os.path.realpath(str(percorso))
    p = str(percorso)
    p = os.path.realpath(p + "\\" if re.fullmatch(r"[A-Za-z]:", p) else p)
    return p if re.fullmatch(r"[A-Za-z]:\\", p) else p.rstrip("\\")


def uguali(a, b):
    return os.path.normcase(a).rstrip(os.sep) == os.path.normcase(b).rstrip(os.sep)


def dentro(percorso, radice):
    """Vero se il percorso è la cartella indicata o sta al suo interno (Windows non distingue le maiuscole)."""
    return uguali(percorso, radice) or os.path.normcase(percorso).startswith(os.path.normcase(radice).rstrip(os.sep) + os.sep)


RETE = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "davfs", "ceph", "fuse.sshfs", "fuse.rclone", "fuse.gvfsd-fuse", "fuse.davfs2"}


def _tipo_disco(percorso):
    """Linux: il file system su cui sta una cartella."""
    p, meglio, tipo = vero(percorso), "", ""
    with open("/proc/self/mounts", encoding="utf-8", errors="surrogateescape") as f:
        for riga in f:
            punto, t = riga.split(" ")[1:3]
            punto = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), punto)
            if len(punto) >= len(meglio) and dentro(p, punto):
                meglio, tipo = punto, t
    return tipo


def disco_locale(percorso):
    if DOCKER:
        return True  # la cartella la decide chi avvia il contenitore, che da dentro non ne vede il tipo
    if not WINDOWS:
        return _tipo_disco(percorso) not in RETE
    unita = PureWindowsPath(vero(percorso)).drive
    # 2 = rimovibile, 3 = disco fisso, 4 = unità di rete
    return bool(re.fullmatch(r"[A-Za-z]:", unita)) and ctypes.windll.kernel32.GetDriveTypeW(unita + "\\") in (2, 3)


# nomi che Windows non accetta, o che scriverebbero altrove («:» crea un flusso nascosto)
NOME_VIETATO = re.compile(r'[<>:"/\\|?*\x00-\x1f]|[ .]$|^(con|prn|aux|nul|com\d|lpt\d)(\.|$)', re.I)


# ---------------------------------------------------------------- configurazione
def scrivi_sicuro(file, testo):
    """Scrive tutto e lo manda davvero sul disco: resta leggibile anche se il PC si blocca subito dopo."""
    tmp = file.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(testo)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, file)


def salva():
    scrivi_sicuro(CONFIG, json.dumps(CFG, indent=2, ensure_ascii=False))


def _carica():
    # l'installer lascia questo file accanto al programma se si sceglie «usa solo il processore»
    prudente = getattr(sys, "frozen", False) and (Path(sys.executable).parent / "solo_processore.txt").exists()
    cfg = {"porta": 8765, "motore": os.environ.get("UPMIX51_MOTORE", "processore" if prudente else "auto"),
           "lavoro": "", "ultima_sorgente": "", "ultima_dest": "", "aggiornamenti": "auto", "disco": ""}
    if CONFIG.exists():
        letta = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        if "cartelle" in letta:  # versioni fino alla 1.6: la cartella di lavoro non l'aveva scelta l'utente
            letta.pop("lavoro", None)
        cfg.update({k: v for k, v in letta.items() if k in cfg})
    if PORTATILE:  # su un altro PC la chiavetta può avere un'altra lettera
        prima, cfg["disco"] = cfg["disco"], CASA.drive
        for k in ("lavoro", "ultima_sorgente", "ultima_dest"):
            if prima and prima != CASA.drive and cfg[k].upper().startswith(prima.upper() + "\\"):
                cfg[k] = CASA.drive + cfg[k][len(prima):]
    return cfg


CFG = _carica()


# ---------------------------------------------------------------- cartella di lavoro
# Tutto quello che il programma crea sta in <cartella di lavoro>\\Upmix51_temp: una cartella per ogni lavoro,
# più «sessione» per anteprime e copertine. Alla fine di ogni lavoro si toglie.
TEMP = "Upmix51_temp"
MIE = re.compile(r"[0-9a-f]{10}|sessione|stima_.+")  # le sole voci che il programma può cancellare
stato_sessione = {"attiva": False}
blocco_temp = threading.Lock()  # chi crea una cartella e chi toglie Upmix51_temp vuota non devono incrociarsi


def cartella_lavoro():
    p = CFG["lavoro"]
    if not p:
        raise ErrorePC("lavoro_manca", "Scegli prima la cartella di lavoro.")
    if not os.path.isdir(p):
        raise ErrorePC("lavoro_assente", "La cartella di lavoro non esiste più: {percorso}", percorso=p)
    if not disco_locale(p):
        raise ErrorePC("lavoro_rete", "La cartella di lavoro deve stare su un disco di questo PC, non in rete.")
    return Path(p)


def imposta_lavoro(percorso):
    p = vero(percorso)
    if not (PureWindowsPath(p) if WINDOWS else Path(p)).is_absolute() or not os.path.isdir(p):
        raise ErrorePC("lavoro_assente", "La cartella di lavoro non esiste più: {percorso}", percorso=p)
    if not disco_locale(p):
        raise ErrorePC("lavoro_rete", "La cartella di lavoro deve stare su un disco di questo PC, non in rete.")
    try:
        with tempfile.TemporaryFile(dir=p):
            pass
    except OSError:
        raise ErrorePC("lavoro_scrittura", "In questa cartella non si può scrivere: {percorso}", percorso=p)
    pulisci_avanzi()
    with blocco:
        CFG["lavoro"] = p
        salva()


def temp(*parti):
    d = cartella_lavoro().joinpath(TEMP, *parti)
    with blocco_temp:
        d.mkdir(parents=True, exist_ok=True)
    return d


def temp_breve(prefisso):
    """Cartella temporanea che sparisce da sola, da usare con «with»."""
    d = cartella_lavoro() / TEMP
    with blocco_temp:
        d.mkdir(parents=True, exist_ok=True)
        return tempfile.TemporaryDirectory(prefix=prefisso, dir=d)


def _togli(d):
    """Cancella una cartella creata dal programma e, se c'era una copia a metà nella destinazione, anche quella."""
    segno = d / "in_arrivo.txt"
    if segno.is_file():
        p = Path(segno.read_text(encoding="utf-8"))
        if p.name.endswith(f".{d.name}.parziale"):
            try:
                p.unlink(missing_ok=True)
            except OSError:
                return  # destinazione non raggiungibile: si riprova al prossimo avvio
    shutil.rmtree(d, ignore_errors=True)


def sgombra():
    """Toglie Upmix51_temp quando è vuota."""
    try:
        with blocco_temp:
            (Path(CFG["lavoro"]) / TEMP).rmdir()
    except OSError:
        pass


def pulisci(nome):
    if CFG["lavoro"] and MIE.fullmatch(nome):
        _togli(Path(CFG["lavoro"]) / TEMP / nome)
        sgombra()


def pulisci_avanzi(tranne=()):
    """Toglie quello che è rimasto da una chiusura improvvisa. Tocca solo voci create dal programma."""
    if not CFG["lavoro"]:
        return
    try:
        voci = [e.name for e in os.scandir(Path(CFG["lavoro"]) / TEMP) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return
    for n in voci:
        if n not in tranne:
            pulisci(n)


# ---------------------------------------------------------------- file e cartelle scelti dall'utente
# Il programma apre solo ciò che l'utente ha scelto nella finestra di Windows.
_scelti = {"file": set(), "dest": set()}


def consenti(tipo, percorso):
    p = vero(percorso)
    _scelti[tipo].add(os.path.normcase(p))
    with blocco:
        CFG["ultima_dest" if tipo == "dest" else "ultima_sorgente"] = p if tipo == "dest" or os.path.isdir(p) else os.path.dirname(p)
        salva()
    return p


def scelto(percorso):
    """Un file o una cartella scelti dall'utente, oppure un file che sta in una cartella scelta."""
    p = vero(percorso) if percorso else ""
    n = os.path.normcase(p)
    if not (n in _scelti["file"] or os.path.dirname(n) in _scelti["file"]) or not os.path.exists(p):
        raise ErrorePC("file_scegli", "Il file non è più disponibile: sceglilo di nuovo.")
    return Path(p)


def file_in(cartella, estensioni):
    """I file utilizzabili di una cartella scelta, senza guardare nelle sottocartelle."""
    try:
        with os.scandir(cartella) as it:
            v = [e.path for e in it if not e.name.startswith((".", "$")) and Path(e.name).suffix.lower() in estensioni and e.is_file()]
    except OSError:
        v = []
    if not v:
        raise ErrorePC("cartella_vuota", "In questa cartella non ci sono file da convertire.")
    return sorted(v, key=str.lower)


def scelta_dest(percorso):
    p = vero(percorso) if percorso else ""
    if os.path.normcase(p) not in _scelti["dest"] or not os.path.isdir(p):
        raise ErrorePC("dest_assente", "La cartella di destinazione non è raggiungibile.")
    return Path(p)


# ---------------------------------------------------------------- consegna del file finito
class Annullato(Exception):
    pass


def impronta(file):
    """Dimensione e data di un file che c'è già, oppure None: serve a riconoscere proprio quello che l'utente ha visto."""
    try:
        s = os.stat(file)
        return [s.st_size, s.st_mtime_ns] if os.path.isfile(file) else None
    except OSError:
        return None


def se_esiste(r, dest, nome, sorgente):
    """Se il nome è occupato decide l'utente. Restituisce (domanda per la pagina, impronta del file da sostituire)."""
    c_e = impronta(dest / nome)
    if not c_e or r.get("se_esiste") == "nuovo":
        return None, None
    if r.get("se_esiste") == "sovrascrivi":
        return None, c_e
    return {"esiste": nome, "originale": os.path.normcase(dest / nome) == os.path.normcase(sorgente)}, None


sorgenti_in_uso = []  # funzioni: dato un lavoro, i file che servono ancora agli altri


def _rinomina(da, cartella, base, est, sostituisci=None, ident=None):
    """Dà al file il suo nome definitivo. Se esiste già aggiunge un numero. Sostituisce solo il file che l'utente ha detto
    di sovrascrivere, se nel frattempo non è cambiato e non serve a un altro lavoro."""
    n = 1
    primo = cartella / f"{base}{est}"
    if sostituisci and impronta(primo) == sostituisci and not any(
            os.path.normcase(primo) == os.path.normcase(x) for f in sorgenti_in_uso for x in f(ident)):
        os.replace(da, primo)
        return primo
    while True:
        finale = cartella / (f"{base}{est}" if n == 1 else f"{base}_{n}{est}")
        n += 1
        if os.path.lexists(finale):
            continue
        try:
            if not WINDOWS:  # qui rename cancellerebbe un file comparso nel frattempo: prima si occupa il nome, poi si sostituisce il segnaposto
                os.close(os.open(finale, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666))
                try:
                    os.replace(da, finale)
                except OSError:
                    os.unlink(finale)
                    raise
                return finale
            os.rename(da, finale)  # su Windows fallisce se il file esiste
            return finale
        except FileExistsError:
            continue


def salva_risultato(file, base):
    """Lascia nella cartella di lavoro, in vista, un file che non è stato possibile consegnare."""
    file = Path(file)
    return _rinomina(file, cartella_lavoro(), base, file.suffix)


def consegna(file, dest, base, ident, avanza=lambda parte: None, fermo=lambda: False, sostituisci=None):
    """Porta il file finito nella destinazione. Su un altro disco o in rete: copia con nome provvisorio, rilettura,
    confronto SHA-256 e solo allora il nome definitivo. Restituisce il percorso e se è stata fatta una copia."""
    file, dest = Path(file), Path(dest)
    if not dest.is_dir():
        raise ErrorePC("dest_assente", "La cartella di destinazione non è raggiungibile.")
    if os.stat(file).st_dev == os.stat(dest).st_dev:
        try:
            return _rinomina(file, dest, base, file.suffix, sostituisci, ident), False
        except OSError:
            pass  # stesso disco visto per altra via: si copia
    byte = file.stat().st_size
    if shutil.disk_usage(dest).free < byte + 1024 ** 3:
        raise ErrorePC("dest_spazio", "Nella cartella di destinazione non c'è abbastanza spazio.")
    provvisorio = dest / f"{base}.{ident}.parziale"  # estensione sconosciuta: Emby e simili non lo vedono
    segno = temp(ident) / "in_arrivo.txt"
    segno.write_text(str(provvisorio), encoding="utf-8")
    fatti, finito = [0], False

    def passo(n):
        fatti[0] += n
        avanza(min(1.0, fatti[0] / byte / 2))
        if fermo():
            raise Annullato
    try:
        somma = hashlib.sha256()
        with open(file, "rb") as da, open(provvisorio, "xb") as a:
            while pezzo := da.read(4 << 20):
                a.write(pezzo)
                somma.update(pezzo)
                passo(len(pezzo))
            a.flush()
            os.fsync(a.fileno())
        if impronta_da_disco(provvisorio, passo) != somma.hexdigest():
            raise ErrorePC("copia_diversa", "La copia non è identica all'originale.")
        finale = _rinomina(provvisorio, dest, base, file.suffix, sostituisci, ident)
        finito = True
        return finale, True
    finally:
        if not finito:
            try:
                provvisorio.unlink(missing_ok=True)
            except OSError:
                pass  # ci pensa _togli, ora o al prossimo avvio


def impronta_da_disco(percorso, avanza):
    """SHA-256 riletto davvero dal disco o dal NAS, senza passare dalla memoria di Windows."""
    if not WINDOWS:
        somma = hashlib.sha256()
        with open(percorso, "rb", buffering=0) as f:
            os.fsync(f.fileno())
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)  # toglie dalla memoria quello che è appena stato scritto
            while pezzo := f.read(4 << 20):
                somma.update(pezzo)
                avanza(len(pezzo))
        return somma.hexdigest()
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = ctypes.c_void_p
    k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                              ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    # lettura, condivisa in lettura, file esistente, NO_BUFFERING + SEQUENTIAL_SCAN
    h = k.CreateFileW(str(percorso), 0x80000000, 1, None, 3, 0x20000000 | 0x08000000, None)
    if h in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    dim, somma, letti = 4 << 20, hashlib.sha256(), ctypes.c_uint32()
    pagina = mmap.mmap(-1, dim)  # memoria allineata, richiesta da NO_BUFFERING
    punt = (ctypes.c_char * dim).from_buffer(pagina)
    try:
        while True:
            if not k.ReadFile(h, punt, dim, ctypes.byref(letti), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if not letti.value:
                return somma.hexdigest()
            with memoryview(pagina) as vista:
                somma.update(vista[:letti.value])
            avanza(letti.value)
            if letti.value < dim:  # ultimo pezzo: oltre, NO_BUFFERING darebbe errore
                return somma.hexdigest()
    finally:
        k.CloseHandle(h)
        del punt
        pagina.close()

# ---------------------------------------------------------------- sicurezza della pagina
def host_ammesso(host):
    """Accetta solo indirizzi di casa: blocca i siti esterni che provano a usare questa pagina."""
    try:
        h = urlparse("//" + (host or "")).hostname or ""
    except ValueError:
        return False
    if h.lower() in ("localhost", socket.gethostname().lower()):
        return True
    if DOCKER:
        import contenitore
        # i nomi usati in casa, non quelli dei siti; altri si aggiungono con HOSTS. Con la password un sito esterno non può entrare comunque
        if "." not in h and h or h.lower().endswith((".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain", ".fritz.box")) \
                or h.lower() in contenitore.NOMI_DI_CASA or os.environ.get("PASSWORD"):
            return True
    try:
        return ipaddress.ip_address(h).is_private
    except ValueError:
        return False


def origine_ammessa(intestazioni):
    """Un comando inviato dal browser deve partire da questa pagina, non da un altro sito."""
    o = intestazioni.get("Origin")
    return not o or urlparse(o).netloc.lower() == (intestazioni.get("Host") or "").lower()


_guardiano = None


def lega_processi():
    """Fa in modo che ffmpeg si chiuda quando questo programma termina, in qualunque modo."""
    global _guardiano
    if not WINDOWS:
        try:
            os.setpgid(0, 0)
        except OSError:
            pass  # è già a capo del suo gruppo
        # un piccolo processo a parte aspetta la fine del programma, poi chiude quelli del suo gruppo
        _guardiano = subprocess.Popen(["/bin/sh", "-c", f"read _; sleep 1; kill -TERM -{os.getpgrp()} 2>/dev/null; sleep 3; kill -KILL -{os.getpgrp()} 2>/dev/null"],
                                      stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gruppo = k.CreateJobObjectW(None, None)
    dati = ctypes.create_string_buffer(144)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION a 64 bit
    ctypes.c_uint32.from_buffer(dati, 16).value = 0x2800  # KILL_ON_JOB_CLOSE; BREAKAWAY_OK, che serve solo ad aggiorna.installa
    return bool(gruppo and k.SetInformationJobObject(gruppo, 9, dati, 144) and k.AssignProcessToJobObject(gruppo, k.GetCurrentProcess()))
