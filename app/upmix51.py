"""Upmix51 per PC: audio 5.1 e video H.265 in un solo programma, senza Docker.
Audio alla radice del sito, video sotto /video/. Licenza MIT, vedi LICENSE."""
import os
import shutil
import signal
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

import comune
import aggiorna
import audio
import foto
import hardware
import video
import voci


class Pagina(audio.Handler, video.Pagina):
    server_version = f"Upmix51/{comune.VERSIONE}"

    def stato_pc(self):
        try:
            comune.cartella_lavoro()
            return {"lavoro": comune.CFG["lavoro"], "errore": None, "docker": comune.DOCKER}
        except comune.ErrorePC as e:
            return {"lavoro": comune.CFG["lavoro"], "errore": {"error": e.codice, "params": e.valori}}

    def do_GET(self):
        if not comune.host_ammesso(self.headers.get("Host")):
            return self._err("path_forbidden", status=403)
        if not self._auth():
            return
        u = urlparse(self.path)
        if u.path == "/video":
            self.send_response(301)
            self.send_header("Location", "/video/")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if u.path.startswith("/video/"):
            self.path = self.path[len("/video"):]
            return video.Pagina.do_GET(self)
        if u.path.startswith("/api/foto/") and u.path[10:] in foto.GET:
            return self.gestisci(lambda: foto.GET[u.path[10:]](dict(parse_qsl(u.query))))
        if u.path.startswith("/api/voci/") and u.path[10:] in voci.GET:
            return self.gestisci(lambda: voci.GET[u.path[10:]](dict(parse_qsl(u.query))))
        if u.path == "/api/pc":
            return self._json(self.stato_pc())
        return audio.Handler.do_GET(self)

    def do_POST(self):
        if not comune.host_ammesso(self.headers.get("Host")) or not comune.origine_ammessa(self.headers):
            return self._err("path_forbidden", status=403)
        if not self._auth():
            return
        if self.path.startswith("/video/"):
            self.path = self.path[len("/video"):]
            return video.Pagina.do_POST(self)
        if self.path.startswith("/api/foto/") and self.path[10:] in foto.POST:
            if self.headers.get("X-Converti") != "1":
                return self._err("path_forbidden", status=403)
            r = self._body()
            return self.gestisci(lambda: foto.POST[self.path[10:]](r if isinstance(r, dict) else {}))
        if self.path.startswith("/api/voci/") and self.path[10:] in voci.POST:
            if self.headers.get("X-Converti") != "1":
                return self._err("path_forbidden", status=403)
            r = self._body()
            return self.gestisci(lambda: voci.POST[self.path[10:]](r if isinstance(r, dict) else {}))
        if comune.DOCKER and self.path.startswith("/api/docker/"):
            import contenitore
            if self.headers.get("X-Converti") != "1" or self.path[12:] not in contenitore.POST:
                return self._err("path_forbidden", status=403)
            r = self._body()
            return self.gestisci(lambda: contenitore.POST[self.path[12:]](r if isinstance(r, dict) else {}))
        if self.path == "/api/prove" and os.environ.get("UPMIX51_PROVE"):  # le prove automatiche non hanno la finestra di Windows
            b = self._body()
            try:
                return self._json({"percorso": scegli(b["tipo"], b["percorso"])})
            except comune.ErrorePC as e:
                return self._err(e.codice, e.valori)
        return audio.Handler.do_POST(self)


def scegli(tipo, percorso):
    """Quello che l'utente ha scelto nella finestra di Windows: «lavoro», «audio», «video» o «dest»."""
    if tipo == "lavoro":
        if al_lavoro():
            raise comune.ErrorePC("busy", "C'è un lavoro in corso: aspetta che finisca.")
        comune.imposta_lavoro(percorso)
        with video.novita:
            video.novita.notify_all()
        return comune.CFG["lavoro"]
    if tipo == "audio":
        voci.ferma()
        comune.pulisci("sessione")
        comune.stato_sessione["attiva"] = True
    return comune.consenti("dest" if tipo == "dest" else "file", percorso)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # su Windows evita che due copie usino la stessa porta


def accendi(ripiega=False):
    """Accende tutto e restituisce la porta. Con «ripiega», se la porta è occupata ne usa un'altra libera."""
    for p in (comune.FFMPEG, comune.FFPROBE):
        if not shutil.which(p):
            raise FileNotFoundError(p)
    try:
        if comune.DOCKER:
            import contenitore
            srv = Server(("0.0.0.0", contenitore.PORTA), Pagina)
        else:
            srv = Server(("127.0.0.1", comune.CFG["porta"]), Pagina)
    except OSError:
        if not ripiega:
            raise
        srv = Server(("127.0.0.1", 0), Pagina)
    comune.lega_processi()
    hardware.avvia()
    audio.avvia()
    video.avvia()
    foto.avvia()
    voci.avvia()
    aggiorna.avvia()
    threading.Thread(target=comune.pulisci_avanzi, daemon=True).start()  # a parte: la destinazione potrebbe essere un NAS spento
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def al_lavoro():
    with audio.JOB_LOCK:
        if any(j["state"] in ("queued", "running") for j in audio.JOBS.values()):
            return True
    if foto.al_lavoro() or voci.al_lavoro():
        return True
    with video.blocco:
        return any(l["stato"] in ("attesa", *video.IN_CORSO) for l in video.lavori)


def prepara_chiusura():
    """Chiusura voluta: ferma i lavori, toglie i file temporanei e fa sì che al prossimo avvio non sembri un blocco del PC."""
    in_copia = video.chiusura()
    hardware.chiusura()
    audio.chiusura()
    foto.chiusura()
    voci.chiusura()
    fine = time.time() + 4
    while time.time() < fine and (video.processi or foto.al_lavoro() or voci.al_lavoro() or any(j["state"] == "running" for j in list(audio.JOBS.values()))):
        time.sleep(0.1)
    comune.pulisci_avanzi(in_copia)


def spegni():
    prepara_chiusura()
    try:
        aggiorna.installa()
    except OSError:
        pass  # resta la versione attuale
    os._exit(0)  # Windows chiude anche ffmpeg, vedi comune.lega_processi


def main():
    """Accende la parte che lavora, senza finestra: per la versione Docker e per le prove. Con la finestra parte finestra.py."""
    if comune.DOCKER:
        import contenitore
        contenitore.prepara()
        signal.signal(signal.SIGTERM, lambda *_: spegni())  # «docker stop»
    print(f"Upmix51 è acceso sulla porta {accendi()}", flush=True)
    threading.Event().wait()


if __name__ == "__main__":
    main()
