"""Prova lo zip portable: estrazione con il segno «scaricato da internet», impostazioni nella cartella, cambio di lettera del disco.
Uso: python prova_portable.py FILE.zip CARTELLA_NUOVA. Non deve essere aperto nessun altro Upmix51."""
import ctypes as C, json, os, subprocess as sp, sys, time, urllib.request, zipfile
from ctypes import wintypes as W
sys.stdout.reconfigure(encoding="utf-8"); u = C.WinDLL("user32"); z, base = map(os.path.abspath, sys.argv[1:3]); err = 0
ok = lambda n, c, d="": (globals().__setitem__("err", err + (not c)), print("OK  " if c else "ERRORE", n, "" if c else d, flush=True))
if "Upmix51.exe" in sp.run(["tasklist"], capture_output=True, text=True, errors="replace").stdout: sys.exit("Upmix51 è aperto: chiudilo prima della prova.")
MIA = os.path.join(os.environ["LOCALAPPDATA"], "Upmix51")
foto = lambda: sorted((f, os.stat(os.path.join(MIA, f)).st_mtime_ns) for f in os.listdir(MIA) if os.path.isfile(os.path.join(MIA, f))) if os.path.isdir(MIA) else []
prima = foto(); os.makedirs(base); zipfile.ZipFile(z).extractall(base); casa = base + r"\Upmix51"
for d, _, fs in os.walk(casa):
    for f in fs: open(os.path.join(d, f) + ":Zone.Identifier", "w").write("[ZoneTransfer]\nZoneId=3\n")
env = {k: v for k, v in os.environ.items() if not k.startswith("UPMIX51")}; env["UPMIX51_PROVE"] = "1"
T = C.WINFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p); u.GetWindowTextW.argtypes = [C.c_void_p, C.c_wchar_p, C.c_int]
def finestre(pid):
    v = []
    def f(h, _):
        q = W.DWORD(); u.GetWindowThreadProcessId(C.c_void_p(h), C.byref(q))
        if q.value == pid and u.IsWindowVisible(C.c_void_p(h)): b = C.create_unicode_buffer(99); k = C.create_unicode_buffer(99); u.GetWindowTextW(h, b, 99); u.GetClassNameW(C.c_void_p(h), k, 99); v.append((h, b.value, k.value))
        return 1
    u.EnumWindows(T(f), 0); return v
def api(c, corpo=None): return json.loads(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8765" + c, None if corpo is None else json.dumps(corpo).encode(), {"Content-Type": "application/json", "X-Converti": "1"}), timeout=10).read())
def apri(dove):
    p = sp.Popen([dove + r"\Upmix51.exe"], env=env, cwd="C:\\")
    for _ in range(100):
        time.sleep(.25); v = finestre(p.pid)
        if v: time.sleep(2); return p, v[0]
    p.kill(); sys.exit("ERRORE: nessuna finestra")
def chiudi(p, h): u.PostMessageW(C.c_void_p(h[0]), 0x10, 0, 0); p.wait(20)
def lettera(l, su): sp.run(["subst", l, su] if su else ["subst", l, "/d"], check=True)
libere = [c + ":" for c in "TUVWXY" if not os.path.exists(c + ":\\")][:2]
lettera(libere[0], base)
try:
    p, h = apri(libere[0] + r"\Upmix51"); ok("si apre anche se scaricata da internet", "#32770" not in h[2], h)
    d = api("/api/pc"); ok("impostazioni proprie", not d.get("lavoro"), d); i = api("/video/api/aggiorna", {"azione": "stato"}); ok("si riconosce portable", i["portatile"] is True, i); print("     versione", i["versione"])
    ok("aggiornamento da solo spento", api("/video/api/aggiorna", {"azione": "cerca"})["fase"] == "fermo")
    os.makedirs(base + r"\Lavoro"); api("/api/prove", {"tipo": "lavoro", "percorso": libere[0] + r"\Lavoro"}); chiudi(p, h)
    c = json.load(open(casa + r"\Dati\config.json", encoding="utf-8")); ok("salva in «Dati»", os.path.samefile(c["lavoro"], base + r"\Lavoro") and c["disco"] == libere[0], c); ok("parte dal processore", c["motore"] == "processore", c)
    ok("ricorda la finestra in «Dati»", os.path.isfile(casa + r"\Dati\finestra.json"))
finally: lettera(libere[0], None)
# Windows riporta un disco finto alla cartella vera: si scrive nelle impostazioni quello che resterebbe con una chiavetta
c["lavoro"] = libere[0] + r"\Lavoro"; json.dump(c, open(casa + r"\Dati\config.json", "w", encoding="utf-8")); lettera(libere[1], base)
try: p, h = apri(libere[1] + r"\Upmix51"); d = api("/api/pc"); ok("chiavetta con un'altra lettera", d["lavoro"] == libere[1] + r"\Lavoro", d); chiudi(p, h)
finally: lettera(libere[1], None)
os.rename(casa + r"\Dati", casa + r"\Dati_prima"); open(casa + r"\Dati", "w").close(); p, h = apri(casa); ok("cartella non scrivibile: avviso", h[2] == "#32770", h); chiudi(p, h)
ok("il programma installato non è toccato", foto() == prima)
print("Prove non riuscite:", err)
