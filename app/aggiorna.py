"""Aggiornamenti: cerca una nuova versione per Windows fra quelle pubblicate dal progetto, la scarica e ne verifica l'impronta.
L'installazione parte solo quando l'utente la chiede, dopo che il programma si è chiuso."""
import hashlib
import os
import re
import subprocess as sp
import sys
import threading
import time
import urllib.request

import audio
import comune
from comune import Errore, M

PROGETTO = "https://github.com/Pietrogramma/upmix51-webui"
_prova = os.environ.get("UPMIX51_PROVE") and os.environ.get("UPMIX51_AGGIORNA")  # indirizzo finto per le prove
ELENCO = f"{_prova}/releases" if _prova else "https://api.github.com/repos/Pietrogramma/upmix51-webui/releases"
SCARICO = f"{_prova}/" if _prova else f"{PROGETTO}/releases/download/"
NOME = re.compile(r"Upmix51-Setup-(\d{1,4})\.(\d{1,4})\.(\d{1,4})\.exe")
CARTELLA = comune.DATI / "aggiornamento"
MASSIMO = 1_500_000_000
OGNI = 24 * 3600
A_MANO = comune.PORTATILE or not comune.WINDOWS  # si aggiorna scaricando il nuovo pacchetto

VERSIONE = tuple(int(x) for x in comune.VERSIONE.split("-")[0].split("."))
BETA = "-" in comune.VERSIONE  # a una beta si propone anche la definitiva con lo stesso numero
stato = {"fase": "fermo", "nuova": None, "avanzamento": 0, "messaggio": []}
_trovata, _blocco = {}, threading.Lock()
da_installare = None  # impostato dalla finestra: si avvia quando il programma si chiude


def leggi():
    return {**stato, "modo": comune.CFG["aggiornamenti"], "versione": comune.VERSIONE, "progetto": PROGETTO, "portatile": comune.PORTATILE, "a_mano": A_MANO, "docker": comune.DOCKER}


def modo(valore):
    if valore not in ("auto", "manuale"):
        raise Errore("Richiesta non valida.")
    comune.CFG["aggiornamenti"] = valore
    comune.salva()
    return leggi()


def cerca():
    if A_MANO:  # l'installer aggiornerebbe un'altra copia, non questa
        return leggi()
    with _blocco:
        if stato["fase"] in ("scarico", "pronto"):
            return leggi()
        try:
            uscite = audio.http_json(ELENCO, timeout=15)
        except (OSError, ValueError):
            raise Errore("Non riesco a controllare gli aggiornamenti: controlla la connessione e riprova.")
        migliore = None
        for u in uscite if isinstance(uscite, list) else []:
            if u.get("draft") or u.get("prerelease"):
                continue
            for a in u.get("assets") or []:
                m, impronta = NOME.fullmatch(a.get("name") or ""), re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
                if not m or not impronta or not str(a.get("browser_download_url")).startswith(SCARICO) or not 0 < (a.get("size") or 0) < MASSIMO:
                    continue  # senza impronta non si potrebbe verificare: non si propone
                v = tuple(map(int, m.groups()))
                if (v > VERSIONE or BETA and v == VERSIONE) and (not migliore or v > migliore["v"]):
                    migliore = {"v": v, "nome": a["name"], "url": a["browser_download_url"], "byte": a["size"], "sha": impronta[1]}
        _trovata.clear()
        if migliore:
            _trovata.update(migliore)
            stato.update(fase="nuova", nuova=".".join(map(str, migliore["v"])), byte=migliore["byte"], messaggio=[])
        else:
            stato.update(fase="fermo", nuova=None, messaggio=M("Nessuna versione più recente."))
        return leggi()


def _impronta(file):
    h = hashlib.sha256()
    with open(file, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def scarica():
    with _blocco:
        if stato["fase"] != "nuova":
            return leggi()
        stato.update(fase="scarico", avanzamento=0, messaggio=[])
    threading.Thread(target=_scarica, args=(dict(_trovata),), daemon=True).start()
    return leggi()


def _scarica(t):
    CARTELLA.mkdir(exist_ok=True)
    parte = CARTELLA / "scarico.parte"
    try:
        with urllib.request.urlopen(urllib.request.Request(t["url"], headers={"User-Agent": audio.UA}), timeout=30) as r, open(parte, "wb") as f:
            fatti = 0
            while b := r.read(1 << 18):
                fatti += len(b)
                if fatti > t["byte"]:
                    break
                f.write(b)
                stato["avanzamento"] = round(100 * fatti / t["byte"])
        if fatti != t["byte"] or _impronta(parte) != t["sha"]:
            raise ValueError
        os.replace(parte, CARTELLA / t["nome"])
        stato.update(fase="pronto", avanzamento=100)
    except (OSError, ValueError) as e:
        parte.unlink(missing_ok=True)
        stato.update(fase="nuova", messaggio=M("Il file scaricato non è integro: è stato tolto. Riprova.") if type(e) is ValueError else M("Scaricamento non riuscito: riprova."))


def prepara():
    """Chiamato dalla finestra quando l'utente conferma: ricontrolla il file e lo mette in attesa della chiusura."""
    global da_installare
    file = CARTELLA / _trovata.get("nome", "manca")
    if stato["fase"] != "pronto" or not file.is_file() or _impronta(file) != _trovata["sha"]:
        stato.update(fase="nuova" if _trovata else "fermo")
        raise Errore("Il file scaricato non è integro: è stato tolto. Riprova.")
    da_installare = file


def installa():
    """Ultima cosa prima di uscire. L'installer deve sopravvivere al programma, perciò esce dal gruppo di processi che Windows chiude."""
    if da_installare:
        sp.Popen([str(da_installare), "/SILENT", "/AGGIORNA=1"], creationflags=0x01000000 | sp.DETACHED_PROCESS, close_fds=True, cwd=str(CARTELLA))


def apri_licenze():
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else str(comune.APP.parent / "costruzione")
    if comune.WINDOWS:
        os.startfile(os.path.join(base, "licenze"))
    else:
        sp.Popen(["xdg-open", os.path.join(base, "licenze")], env=comune.ambiente(), start_new_session=True, stdout=sp.DEVNULL, stderr=sp.DEVNULL)


def azione(r):
    cosa = r.get("azione")
    if cosa == "modo":
        return modo(r.get("modo"))
    return {"cerca": cerca, "scarica": scarica}.get(cosa, leggi)()


def avvia():
    """Toglie gli installer già usati e, se l'utente vuole il controllo automatico, cerca una volta al giorno."""
    def ciclo():
        for f in list(CARTELLA.glob("Upmix51-Setup-*.exe")) + [CARTELLA / "scarico.parte"]:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass
        ultimo = 0
        while True:
            if not A_MANO and comune.CFG["aggiornamenti"] == "auto" and time.time() - ultimo > OGNI:
                ultimo = time.time()
                try:
                    cerca()
                except Errore:
                    pass  # senza internet si riprova domani o a mano
            time.sleep(60)
    threading.Thread(target=ciclo, daemon=True).start()
