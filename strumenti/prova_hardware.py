"""Prove di riconoscimento e ripiego SENZA usare nessuna scheda video: le schede sono finte e i guasti simulati."""
import json, os, sys, tempfile, threading, time
from pathlib import Path
T = Path(tempfile.mkdtemp(prefix="upmix51_hw_")); os.environ["UPMIX51_DATI"] = str(T / "dati"); (T / "dati").mkdir(); (T / "src").mkdir(); (T / "out").mkdir(); (T / "lavoro").mkdir()
(T / "dati/config.json").write_text(json.dumps({"motore": "processore", "lavoro": str(T / "lavoro")}), encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import comune, hardware as H, audio, video as V
falliti = 0


def ok(n, c, d=""):
    global falliti
    falliti += not c; print("OK  " if c else "ERRORE", n, "" if c else str(d)[:500], flush=True)


H.avvia(); print("Trovate:", H.cpu, H.schede)
ok("con «processore» nessuna prova da sola", H.da_provare() and not H.prova_in_corso.locked() and not H.dati["esiti"])
ok("scheda mai provata: non utilizzabile", not H.utilizzabile("nvenc") and H.scelta_automatica() == "processore")
vera = H.codifica
CPU = lambda q, *x: ["-c:v", "libx265", "-preset", "ultrafast", "-crf", q, "-pix_fmt", "yuv420p10le", *x]
FINTE = {"nvenc": lambda q: ["-c:v", "codificatore_inesistente"], "qsv": lambda q: CPU("51", "-vf", "negate"), "amf": lambda q: CPU("20")}
H.codifica = lambda m, q: FINTE[m](q) if m in FINTE else vera(m, q)
H.decodifica = lambda m: []
H.schede[:] = [{"motore": m, "nome": "Finta " + m, "driver": "1"} for m in H.SCHEDE]
t = time.time(); H.prova_tutto(); e = H.dati["esiti"]; print("prova in", round(time.time() - t, 1), "s;", H.dati["processore"], e)
ok("processore provato", H.dati["processore"]["ok"]); ok("errore del codificatore", not e["nvenc"]["ok"])
ok("immagini rovinate riconosciute", not e["qsv"]["ok"] and "fedeli" in comune.testo(e["qsv"]["errore"]), e["qsv"]); ok("scheda buona scelta", H.scelta_automatica() == "amf")
ok("nessuna scheda segnata in uso", H.dati["in_uso"] is None)
H.schede[2]["driver"] = "2"; ok("driver cambiato: da riprovare", H.da_provare() and H.scelta_automatica() == "processore"); H.schede[2]["driver"] = "1"
# conversione vera, con la scheda finta che fallisce a metà
comune.sp.run([comune.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=6", "-f", "lavfi", "-i", "sine=d=6", "-c:v", "libx264", "-c:a", "ac3", str(T / "src/a.mkv")])
comune.consenti("file", T / "src/a.mkv"); comune.consenti("dest", T / "out"); threading.Thread(target=V.ciclo, daemon=True).start()
i = V.analizza(T / "src/a.mkv")["audio"][0]["indice"]


def lavoro(aspetta=True):
    ident = V.accoda({"percorso": str(T / "src/a.mkv"), "dest": str(T / "out"), "motore": "auto", "motore_cq": "amf", "cq": 24, "se_esiste": "nuovo", "audio": [{"indice": i, "modo": "copia"}]})["id"]
    l = next(x for x in V.lavori if x["id"] == ident)
    fine = time.time() + 60
    while aspetta and l["stato"] in ("attesa", *V.IN_CORSO) and time.time() < fine: time.sleep(.1)
    return l


l = lavoro(); ok("scheda che funziona: resta sulla scheda", l["stato"] == "fatto" and l["scelte"]["motore"] == "amf" and "errore (" not in comune.testo(l["messaggio"]), l)
FINTE["amf"] = lambda q: CPU("20", "-frames:v", "40", "-bsf:v", "inesistente")
l = lavoro(); ok("errore: rifatto col processore", l["stato"] == "fatto" and l["scelte"] ["motore"] == "processore" and "convertito con il processore" in comune.testo(l["messaggio"]), l)
ok("qualità equivalente (24 AMD = 22 x265)", l["scelte"]["cq"] == 22, l["scelte"]); print("    ", comune.testo(l["messaggio"]))
V.FERMO = 1; FINTE["amf"] = lambda q: CPU("20", "-vf", "realtime=speed=0.0001")
l = lavoro(); ok("scheda ferma: rifatto col processore", l["stato"] == "fatto" and "non risponde" in comune.testo(l["messaggio"]), l)
ok("nessun file incompleto rimasto", not [x for x in (T / "lavoro").rglob("*") if x.suffix != ".log" and x.is_file()] and len(list((T / "out").iterdir())) == 3, list((T / "out").iterdir()))
# blocco del PC durante la conversione: si simula ciò che resta su disco
gemello = json.loads(json.dumps(l)); gemello.update(id="x", stato="conversione", accensione=H.ora_accensione() - 5000, scelte={**l["scelte"], "motore": "amf", "cq": 24}); attesa = json.loads(json.dumps(gemello)); attesa.update(id="y", stato="attesa", sorgente=str(T / "src/b.mkv"))
V.CODA.write_text(json.dumps([gemello, attesa]), encoding="utf-8")
H.dati["in_uso"] = {"motore": "amf", "cosa": "conversione", "accensione": H.ora_accensione() - 5000}; H.salva()
H.trova_schede, finte = (lambda: finte), [dict(s) for s in H.schede]; H.avvia()
ok("dopo il blocco la scheda è sospetta", "amf" in H.dati["sospette"] and H.scelta_automatica() == "processore" and not H.utilizzabile("amf"), H.dati)
with V.blocco:
    V.lavori.clear(); V.carica_coda(); x, y = V.lavori; print("    ", comune.testo(x["messaggio"]))
    ok("lavoro interrotto, si può riprovare", x["stato"] == "errore" and x["riprova"] and "si è spento" in comune.testo(x["messaggio"]), x)
    ok("lavoro in attesa passato al processore", y["scelte"]["motore"] == "processore" and y["scelte"]["cq"] == 22, y["scelte"]); V.lavori.remove(y)
V.riprova("x"); fine = time.time() + 60
while x["stato"] in ("attesa", *V.IN_CORSO) and time.time() < fine: time.sleep(.1)
ok("riprovato col processore", x["stato"] == "fatto" and x["scelte"]["motore"] == "processore", x)
H.dati["in_uso"] = {"motore": "amf", "cosa": "conversione", "accensione": H.ora_accensione()}; H.dati["sospette"] = {}; H.salva(); H.avvia()
ok("programma chiuso senza riavvio: nessun sospetto", not H.dati["sospette"])
print("Prove non riuscite:", falliti, "| cartella:", T)
