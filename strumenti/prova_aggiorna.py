"""Prove degli aggiornamenti con un sito finto sul PC. Non avvia nessun installer."""
import hashlib, http.server, json, os, subprocess, sys, tempfile, threading, time
from pathlib import Path
APP = str(Path(__file__).resolve().parent.parent / "app"); sys.path.insert(0, APP); SI = subprocess.CREATE_NO_WINDOW
if len(sys.argv) > 1:  # copia che finge di essere il programma che si chiude
    os.environ["UPMIX51_DATI"] = sys.argv[2]; import aggiorna, comune
    print(comune.lega_processi()); vero = subprocess.Popen; aggiorna.da_installare = Path("finto.exe"); aggiorna.CARTELLA.mkdir(exist_ok=True)
    def P(a, **k):
        if sys.argv[1] == "dentro": k["creationflags"] = 0
        print(a[1:]); p = vero(["ping", "-n", "8", "127.0.0.1"], stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **k); print(p.pid, flush=True)
    aggiorna.sp.Popen = P; aggiorna.installa(); os._exit(0)
T = tempfile.mkdtemp(prefix="upmix51_agg_"); DATI = os.urandom(700_000); SHA = hashlib.sha256(DATI).hexdigest(); uscite, corpo, falliti = [], [DATI], 0


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = json.dumps(uscite).encode() if self.path == "/releases" else corpo[0]
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); U = f"http://127.0.0.1:{srv.server_port}"
os.environ.update(UPMIX51_DATI=T, UPMIX51_PROVE="1", UPMIX51_AGGIORNA=U); import aggiorna as A, comune


def ok(n, c, d=""):
    global falliti
    falliti += not c; print("OK  " if c else "ERRORE", n, "" if c else d, flush=True)


def file(v, **k): return {"name": f"Upmix51-Setup-{v}.exe", "size": len(DATI), "digest": "sha256:" + SHA, "browser_download_url": f"{U}/f", **k}
def uscita(*a, **k): return {"assets": list(a), **k}
def prova(nome, atteso, *u): uscite[:] = u; r = A.cerca(); ok(nome, r["nuova"] == atteso, r)
prova("nessuna versione pubblicata", None); STESSA = A.comune.VERSIONE.split("-")[0]; prova("stessa versione: solo a una beta si propone la definitiva", STESSA if A.BETA else None, uscita(file(STESSA))); prova("più vecchia", None, uscita(file("1.7.9")))
prova("bozza e anteprima ignorate", None, uscita(file("9.0.0"), draft=True), uscita(file("9.0.0"), prerelease=True))
prova("senza impronta ignorata", None, uscita(file("9.0.0", digest=None))); prova("da un altro sito ignorata", None, uscita(file("9.0.0", browser_download_url="https://esempio.test/x.exe")))
prova("altri file ignorati", None, uscita(file("9", name="docker.zip"), file("9", name="Upmix51-Setup-9.0.0.exe.bat")))
prova("sceglie la più nuova", "8.10.0", uscita(file("8.9.0")), uscita(file("8.10.0")), uscita(file("8.8.9")))


def scarica():
    A.scarica()
    while A.stato["fase"] == "scarico": time.sleep(.02)
    return A.stato["fase"], [f.name for f in A.CARTELLA.iterdir()]


corpo[0] = DATI[:-1] + b"x"; r = scarica(); ok("file alterato rifiutato e tolto", r == ("nuova", []) and "integro" in A.stato["messaggio"][0][0], (r, A.stato))
corpo[0] = DATI[:1000]; r = scarica(); ok("file incompleto rifiutato", r == ("nuova", []), r); corpo[0] = DATI + b"ancora"; r = scarica(); ok("file troppo lungo rifiutato", r == ("nuova", []), r)
corpo[0] = DATI; r = scarica(); ok("file giusto", r == ("pronto", ["Upmix51-Setup-8.10.0.exe"]), r)
A.prepara(); ok("pronto per la chiusura", A.da_installare and A.da_installare.name == "Upmix51-Setup-8.10.0.exe")
A.da_installare.write_bytes(b"cambiato"); A.da_installare = None
try: A.prepara(); ok("cambiato dopo lo scaricamento", False)
except comune.Errore: ok("cambiato dopo lo scaricamento: rifiutato", A.da_installare is None and A.stato["fase"] == "nuova")
ok("scelta salvata", A.modo("manuale")["modo"] == "manuale" and json.loads(comune.CONFIG.read_text(encoding="utf-8"))["aggiornamenti"] == "manuale")
A.stato.update(fase="fermo"); srv.shutdown(); srv.server_close()
try: A.cerca(); ok("senza rete", False)
except comune.Errore: ok("senza rete: lo dice", True)
for modo, atteso in (("dentro", False), ("fuori", True)):
    o = subprocess.run([sys.executable, __file__, modo, tempfile.mkdtemp(prefix="upmix51_agg_")], capture_output=True, text=True, errors="replace", creationflags=SI).stdout.split("\n"); time.sleep(.6)
    vivo = o[2].strip() in subprocess.run(["tasklist", "/FI", f"PID eq {o[2].strip()}", "/NH"], capture_output=True, text=True, errors="replace", creationflags=SI).stdout
    ok("l'installer sopravvive alla chiusura" if atteso else "gli altri programmi si chiudono con lui", o[0] == "True" and vivo == atteso and o[1] == "['/SILENT', '/AGGIORNA=1']", (o, vivo))
print("Prove non riuscite:", falliti)
