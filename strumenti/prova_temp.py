"""Prova che creare e togliere insieme le cartelle temporanee non dia mai errore. Uso: python prova_temp.py CARTELLA_NUOVA [SECONDI]"""
import os, sys, threading, time
base = os.path.abspath(sys.argv[1]); durata = float(sys.argv[2]) if len(sys.argv) > 2 else 10
os.makedirs(base + "/lavoro"); os.environ["UPMIX51_DATI"] = base + "/dati"
APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"); sys.path.insert(0, APP if os.path.isdir(APP) else "/app")
import comune
comune.CFG["lavoro"] = base + "/lavoro"; fine = time.time() + durata; n = 0; errori = []
def togli():
    while time.time() < fine: comune.sgombra()
def brevi():
    while time.time() < fine:
        try:
            with comune.temp_breve("stima_") as t: open(t + "/x", "w").close()
        except OSError as e: errori.append(f"breve: {e}")
for f in (togli, brevi): threading.Thread(target=f).start()
while time.time() < fine:
    n += 1
    try: open(comune.temp("0123456789") / "x", "w").close()
    except OSError as e: errori.append(f"lavoro: {e}")
    comune.pulisci("0123456789")
time.sleep(1); comune.sgombra()
print("OK  " if n > 100 and not errori else "ERRORE", "cartelle temporanee:", n, "giri,", len(errori), "errori", errori[:2])
print("OK  " if not os.path.exists(base + "/lavoro/Upmix51_temp") else "ERRORE", "nessun avanzo"); sys.exit(bool(errori))
