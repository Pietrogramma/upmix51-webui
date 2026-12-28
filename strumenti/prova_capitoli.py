"""Prove della lettura delle scalette, senza file video né internet."""
import json, os, sys, tempfile
from pathlib import Path
T = Path(tempfile.mkdtemp(prefix="upmix51_cap_")); os.environ["UPMIX51_DATI"] = str(T / "dati")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import capitoli as C, comune
falliti = 0


def ok(n, avuto, atteso):
    global falliti
    falliti += avuto != atteso; print("OK  " if avuto == atteso else "ERRORE", n, "" if avuto == atteso else f"\n   avuto  {avuto}\n   atteso {atteso}", flush=True)


def L(testo, **k):
    return [(c["t"], c["titolo"]) for c in C.leggi(testo, **k)["capitoli"]]


def errore(f):
    try: f()
    except comune.Errore as e: return str(e)
    return ""


A = [(61, "Lineage"), (400, "Medieval Overture"), (3723, "Señor Mouse")]
ok("tempo prima", L("0:01:01 Lineage\n0:06:40 Medieval Overture\n1:02:03 Señor Mouse"), A)
ok("tempo dopo", L("Lineage - 1:01\nMedieval Overture – 6:40\nSeñor Mouse 1:02:03"), A)
ok("numerati, tempo dopo", L("01. Lineage 1:01\n02. Medieval Overture 6:40\n03. Señor Mouse 1:02:03"), A)
ok("numerati, tempo prima", L("1) [1:01] Lineage\n2) [06:40] Medieval Overture\n3) [1:02:03] Señor Mouse"), A)
ok("tempo poi numero", L("1:01 1. Lineage\n6:40 2. Medieval Overture\n1:02:03 3. Señor Mouse"), A)
ok("da-a", L("1:01 - 6:39 Lineage\n6:40 - 1:02:02 Medieval Overture\n1:02:03 - 1:10:00 Señor Mouse"), A)
ok("inizio e durata", L("Lineage 1:01 (5:39)\nMedieval Overture 6:40 (55:23)\nSeñor Mouse 1:02:03 (8:00)"), A)
ok("tabulazioni", L("1\tLineage\t1:01\n2\tMedieval Overture\t6:40\n3\tSeñor Mouse\t1:02:03"), A)
ok("righe alternate, tempo prima", L("1:01\nLineage\n6:40\nMedieval Overture\n1:02:03\nSeñor Mouse"), A)
ok("righe alternate, titolo prima", L("Lineage\n1:01\nMedieval Overture\n6:40\nSeñor Mouse\n1:02:03"), A)
ok("a parole", L("Lineage 1m01s\nMedieval Overture 6 min 40 sec\nSeñor Mouse 1h 02m 03s"), A)
r = C.leggi("Tracklist:\n1:01 Lineage\n6:40 Medieval Overture\n1:02:03 Señor Mouse"); ok("intestazione saltata", ([(c["t"], c["titolo"]) for c in r["capitoli"]], r["note"][0][1]), (A, {"n": 1}))
r = C.leggi("1. Uno 4:00\n2. Due 3:30\n3. Tre 5:00"); ok("durate riconosciute", ([c["t"] for c in r["capitoli"]], r["tempi"], all(c["dubbio"] for c in r["capitoli"])), ([0, 240, 450], "durate", True))
ok("durate a richiesta", L("Uno 3:00\nDue 4:00\nTre 5:00", tempi="durate"), [(0, "Uno"), (180, "Due"), (420, "Tre")])
r = C.leggi("Uno\nDue\n3. Tre"); ok("solo titoli", ([(c["t"], c["titolo"]) for c in r["capitoli"]], r["tempi"]), ([(None, "Uno"), (None, "Due"), (None, "Tre")], "nessuno"))
ok("titoli difficili", L("0:00 5:15\n4:00 1999\n8:00 99 Luftballons\n12:00 (I Can't Get No) Satisfaction\n16:00 Song (live)\n20:00 7. Seven Days\n24:00 Don't Stop '90"),
   [(0, "5:15"), (240, "1999"), (480, "99 Luftballons"), (720, "(I Can't Get No) Satisfaction"), (960, "Song (live)"), (1200, "Seven Days"), (1440, "Don't Stop '90")])
ok("millesimi", L("0:00:00.500 A\n0:01:02,250 B"), [(.5, "A"), (62.25, "B")])
ok("OGM", L("CHAPTER01=00:01:01.000\nCHAPTER01NAME=Lineage\nCHAPTER02=00:06:40.000\nCHAPTER02NAME=Medieval Overture\nCHAPTER03=01:02:03.000\nCHAPTER03NAME=Señor Mouse"), A)
X = '<?xml version="1.0" encoding="UTF-8"?>\n<!-- <!DOCTYPE Chapters SYSTEM "matroskachapters.dtd"> -->\n<Chapters><EditionEntry>' + "".join(
    f"<ChapterAtom><ChapterTimeStart>{t}.000000000</ChapterTimeStart><ChapterDisplay><ChapterString>{n}</ChapterString><ChapterLanguage>ita</ChapterLanguage></ChapterDisplay></ChapterAtom>"
    for t, n in (("00:01:01", "Lineage"), ("00:06:40", "Medieval Overture"), ("01:02:03", "Señor Mouse"))) + "</EditionEntry></Chapters>"
ok("XML Matroska", L(X), A)
ok("XML rotto", bool(errore(lambda: C.leggi("<Chapters><ChapterAtom>"))), True)
ok("XML con entità", bool(errore(lambda: C.leggi('<!DOCTYPE a [<!ENTITY x "y">]><Chapters></Chapters>'))), True)
for nome, dati in (("u8.txt", "\ufeff1:01 Señor".encode("utf-8")), ("u16.txt", "1:01 Señor".encode("utf-16")), ("ansi.txt", "1:01 Señor".encode("cp1252"))):
    (T / nome).write_bytes(dati); comune.consenti("file", T / nome); ok("codifica " + nome, [(c["t"], c["titolo"]) for c in C.leggi_file(T / nome)["capitoli"]], [(61, "Señor")])
(T / "no.txt").write_text("1:01 X"); comune._scelti["file"].clear(); ok("file non scelto", bool(errore(lambda: C.leggi_file(T / "no.txt"))), True)
c = lambda *v, **k: errore(lambda: C.controlla([{"t": t, "titolo": "x", **k} for t in v], 100))
ok("controlli", [bool(x) for x in (c(0, 50), c(50, 50), c(60, 50), c(0, 100), c(-1), c(None), c(float("nan")), c(0, dubbio=True))], [False] + [True] * 7)
ok("titolo mancante", C.controlla([{"t": 5, "titolo": " "}], 100, "de"), [{"t": 5, "titolo": "Kapitel 1"}])
print("Prove non riuscite:", falliti)
