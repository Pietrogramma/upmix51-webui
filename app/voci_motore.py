"""Mette le voci di una traccia 5.1 (il canale centrale) sugli altri canali di un'altra traccia 5.1 dello stesso film.
È un processo a parte (vedi voci.py): riceve un file JSON con le istruzioni e scrive l'avanzamento in un altro file.

«confronta» misura di quanto le due tracce sono sfasate, punto per punto, e prepara la mappa; «crea» scrive la traccia nuova."""
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import comune

HZ = 8000                 # basta per misurare lo sfasamento: un campione è 0,125 ms
FINESTRA, PASSO = 8 * HZ, HZ * 5 // 2
TOLLERA = 6 * HZ // 1000  # sotto i 6 ms di differenza non si taglia: non si sente
SALTO = .6                # quanto «costa» un cambio di ritardo: evita di inseguire i casi isolati
SALTO_MIX, TOLLERA_MIX = 2.5, 12 * HZ // 1000  # con un missaggio diverso i suoni sono spostati uno per uno: si segue l'insieme, con meno tagli
FL, FR, FC, SL, SR = range(5)
LATI = (FL, FR, SL, SR)


class Fermo(Exception):
    pass


class Problema(Exception):
    """Un esito previsto, che voci.py traduce per l'utente."""


def veloce(n):
    """La prima misura comoda per la trasformata di Fourier, da n in su."""
    m = n
    while True:
        r = m
        for p in (2, 3, 5):
            while r % p == 0:
                r //= p
        if r == 1:
            return m
        m += 1


def canali(disposizione):
    """Da dove si prendono FL FR FC SL SR in una traccia 5.1 o 7.1."""
    if disposizione.startswith("7.1"):
        return "FL", "FR", "FC", "0.7*SL+0.7*BL", "0.7*SR+0.7*BR"
    return ("FL", "FR", "FC", "SL", "SR") if "side" in disposizione else ("FL", "FR", "FC", "BL", "BR")


def sorgente(i, traccia):
    """Opzioni di lettura: il Dolby Digital si legge con la dinamica intera, senza la compressione per l'ascolto notturno."""
    return [f"-drc_scale:a:{t['indice']}", "0"] if (t := i[traccia])["codec"] in ("ac3", "eac3") else []


# ---------------------------------------------------------------- confronto
def leggi(i, avanza):
    """Le due tracce, ridotte a 5 canali ciascuna, in un file provvisorio."""
    def ramo(t, nome):
        c = "|".join(f"c{n}={x}" for n, x in enumerate(canali(t["disposizione"])))
        return f"[0:a:{t['indice']}]aresample={HZ}:async=1:first_pts=0,pan=5.0|{c},aformat=sample_fmts=s16[{nome}]"
    filtro = f"{ramo(i['voce'], 'a')};{ramo(i['base'], 'b')};[a][b]amerge=inputs=2[m]"
    cmd = [i["ffmpeg"], "-hide_banner", "-loglevel", "error", "-nostdin", *sorgente(i, "voce"), *sorgente(i, "base"), "-i", i["src"],
           "-filter_complex", filtro, "-map", "[m]", "-f", "s16le", "-"]
    file, tutti, fatti = os.path.join(i["cartella"], "campioni.raw"), max(1, i["durata"] * HZ * 20), 0
    q = comune.sp.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    errori = []
    t = threading.Thread(target=lambda: errori.extend(q.stderr.read().decode("utf-8", "replace").splitlines()[-5:]), daemon=True)
    t.start()
    try:
        with open(file, "wb") as f:
            while b := q.stdout.read(4 << 20):
                f.write(b)
                fatti += len(b)
                avanza(min(1, fatti / tutti))
    finally:
        q.kill() if sys.exc_info()[0] else None
        q.wait()
    t.join(2)
    if q.returncode or fatti < 60 * HZ * 20:
        raise RuntimeError(" ".join(errori) or "audio troppo corto")
    x = np.memmap(file, "<i2", "r")
    return x[:len(x) // 10 * 10].reshape(-1, 10)


def pezzo(x, inizio, lungo, quali):
    """Un tratto dei canali richiesti, con silenzio dove la traccia non arriva."""
    r = np.zeros((len(quali), lungo), "f4")
    a, b = max(0, inizio), min(len(x), inizio + lungo)
    if b > a:
        r[:, a - inizio:b - inizio] = np.asarray(x[a:b])[:, quali].T
    return r


def somiglianze(x, inizio, lungo, quali, massimo, base=0):
    """Per ogni canale, quanto le due tracce si somigliano a ogni sfasamento fra base-massimo e base+massimo."""
    n = veloce(lungo + massimo)
    v, w = pezzo(x, inizio + base, lungo, quali), pezzo(x, inizio, lungo, [q + 5 for q in quali])
    e = np.linalg.norm(v, axis=1) * np.linalg.norm(w, axis=1)
    g = np.fft.irfft(np.fft.rfft(v, n, axis=1) * np.conj(np.fft.rfft(w, n, axis=1)), n, axis=1)
    g = np.concatenate([g[:, -massimo:], g[:, :massimo + 1]], 1)
    g[e < 2e5] = 0  # silenzio
    return (g / (e[:, None] + 1)).astype("f4"), float(np.sqrt((v[[k for k, q in enumerate(quali) if q != FC]] ** 2).mean())), float(np.sqrt((w[[k for k, q in enumerate(quali) if q != FC]] ** 2).mean()))


def sondaggio(x):
    """Prima occhiata in 24 punti del film: di quanto sono spostate le tracce in generale, e se hanno polarità opposta."""
    lungo, massimo = 20 * HZ, 5 * HZ
    punti = np.linspace(0, max(0, len(x) - lungo), 26)[1:-1].astype(int)
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as p:
        ris = list(p.map(lambda a: somiglianze(x, int(a), lungo, list(LATI), massimo)[0].mean(0), punti))
    picchi = [(int(np.abs(g).argmax()) - massimo, float(g[np.abs(g).argmax()])) for g in ris]
    buoni = [(d, s) for d, s in picchi if abs(s) > .12]
    if len(buoni) < 6:
        raise Problema("diverse")
    d = np.array([b[0] for b in buoni])
    centro = int(np.median(d))
    vicini = np.abs(d - centro) < HZ
    if vicini.mean() < .6:
        raise Problema("montaggio")  # scene diverse o velocità diversa (per esempio 24 e 25 fotogrammi al secondo)
    polarita = 1 if sum(s for (_, s), v in zip(buoni, vicini) if v) > 0 else -1
    return centro, polarita, int(min(HZ, max(HZ * 3 // 10, np.abs(d[vicini] - centro).max() + HZ // 5)))


def percorso(E, salto=SALTO, vicino=4):
    """Il ritardo più credibile lungo tutto il film: può scivolare liberamente di poco, saltare solo se ne vale la pena."""
    N, K = E.shape
    meglio, indietro = E[0].copy(), np.zeros((N, K), "i2")
    costo = .004 * np.abs(np.arange(-vicino, vicino + 1), dtype="f4")
    for t in range(1, N):
        v = np.lib.stride_tricks.sliding_window_view(np.pad(meglio, vicino, constant_values=-1e9), 2 * vicino + 1) - costo
        o = v.argmax(1)
        q, da = v[np.arange(K), o], np.arange(K) + o - vicino
        z = int(meglio.argmax())
        s = meglio[z] - salto > q
        indietro[t] = np.where(s, z, da)
        meglio = np.where(s, meglio[z] - salto, q) + E[t]
    P = np.zeros(N, int)
    P[-1] = meglio.argmax()
    for t in range(N - 1, 0, -1):
        P[t - 1] = indietro[t, P[t]]
    return P


def tratti(d, s, tollera=TOLLERA):
    """Divide il film nel minor numero di tratti con un solo ritardo ciascuno. Restituisce [(prima finestra, ritardo)]."""
    buone = s > .15
    if buone.any() and np.ptp(np.percentile(d[buone], [1, 99])) <= 8 * HZ // 1000:
        return [(0, round(float(np.percentile(d[buone], [1, 99]).mean())))]  # differenze che non si sentono: niente tagli
    ris, inizio, lo, hi = [], 0, None, None
    for t in np.where(buone)[0]:
        a, b = (d[t], d[t]) if lo is None else (min(lo, d[t]), max(hi, d[t]))
        if b - a > tollera:
            ris.append([inizio, (lo + hi) / 2, int(t)])
            inizio, a, b = int(t), d[t], d[t]
        lo, hi = a, b
    ris.append([inizio, ((lo or 0) + (hi or 0)) / 2, len(d)])
    fermi = []
    for a, r, b in ris:  # un'escursione breve e poco sicura non merita due tagli
        if fermi and b - a < 8 and s[a:b].max(initial=0) < .3:
            continue
        if fermi and abs(fermi[-1][1] - r) < tollera / 2:
            continue
        fermi.append((a, round(float(r))))
    return fermi


def punto_di_taglio(x, t0, t1, r0, r1, pol):
    """Il momento in cui il ritardo passa da r0 a r1, spostato nella pausa più vicina delle voci. Restituisce campione e livello in dB."""
    mezzo, passo = HZ // 2, HZ // 4
    a0, a1 = max(0, t0 - 5 * HZ), min(len(x) - mezzo, t1 + 5 * HZ)
    punti = np.arange(a0, max(a0 + passo, a1), passo)

    def simile(a, r):
        v, w = pezzo(x, a + r, mezzo, [FL, FR, FC, SL, SR]), pezzo(x, a, mezzo, [5, 6, 7, 8, 9])
        return pol * float((v * w).sum()) / (float(np.linalg.norm(v) * np.linalg.norm(w)) + 1e4)
    diff = np.array([simile(int(a), r0) - simile(int(a), r1) for a in punti])
    qui = int(punti[0] + passo * np.r_[0, np.cumsum(diff)].argmax() + passo // 2)
    largo = 3 * HZ if abs(r0 - r1) < HZ // 80 else HZ * 7 // 10
    prove = np.arange(max(HZ // 10, qui - largo), min(len(x) - HZ // 10, qui + largo), HZ // 100)
    if not len(prove):
        return qui, -20.0
    l = HZ // 40
    liv = [max(float(np.sqrt((pezzo(x, int(p) + r - l, 2 * l, [FC]) ** 2).mean())) for r in (r0, r1)) for p in prove]
    k = int(np.argmin(liv))
    return int(prove[k]), 20 * float(np.log10(liv[k] / 32768 + 1e-6))


def senza(Y, U, W):
    """Toglie da uno spettro ciò che si spiega con altri due, frequenza per frequenza."""
    uu, ww, uw = (np.abs(U) ** 2).mean(0) + 1, (np.abs(W) ** 2).mean(0) + 1, (U * W.conj()).mean(0)
    yu, yw = (Y * U.conj()).mean(0), (Y * W.conj()).mean(0)
    d = uu * ww * 1.001 - np.abs(uw) ** 2
    return Y - (yu * ww - yw * uw.conj()) / d * U - (yw * uu - yu * uw) / d * W


def voci_altrove(x, t, ritardo, secondi=10, parte=.15, livello=-26, diverso=.7):
    """Se la voce di base esce anche dai canali laterali nei secondi da t. Ciò che c'è anche nell'altra traccia, di lato o al centro, è musica o effetti e non conta.
    «parte» è quanta parte del suono di quel canale è voce: sotto un decimo la copre il resto. «livello» è quanto è forte rispetto al centrale, in dB.
    «diverso» è quanta parte del centrale deve mancare nell'altra traccia: una voce cambia con la lingua, gli effetti restano."""
    lungo, f = secondi * HZ, np.fft.rfftfreq(512, 1 / HZ)
    parlato = (f > 300) & (f < 3500)
    w = np.hanning(512).astype("f4")

    def S(y):
        k = np.arange(0, lungo - 512, 256)[:, None] + np.arange(512)
        return np.fft.rfft(y[k] * w, axis=1)
    v, b = pezzo(x, t + ritardo, lungo, range(5)), pezzo(x, t, lungo, [5, 6, 7, 8, 9])
    if 10 * np.log10((b[FC] ** 2).mean() / 32768 ** 2 + 1e-9) < -44:
        return False
    centro, doppiato = S(b[FC]), S(v[FC])
    tutto = (np.abs(centro) ** 2).mean(0)[parlato].sum() + 1
    for c in LATI:
        I = S(v[c])
        R, C = senza(S(b[c]), I, doppiato), senza(centro, I, doppiato)
        if (np.abs(C) ** 2).mean(0)[parlato].sum() < diverso * tutto:
            continue
        p = np.abs((R * C.conj()).mean(0)) ** 2 / ((np.abs(C) ** 2).mean(0) + 1)
        if (p / ((np.abs(R) ** 2).mean(0) + 1))[parlato].mean() > parte and 10 * np.log10((p[parlato].sum() + 1) / tutto) > livello:
            return True
    return False


def tratti_voce(x, trovati, ritardo_a, parte=.08):
    """Dove la voce in altra lingua esce anche dalle altre casse, in campioni: i pezzi da 10 secondi trovati si rifiniscono con finestre più corte e più sensibili."""
    ris, passo, lungo = [], HZ * 5 // 2, 5 * HZ
    for a, b in raggruppa(trovati, 1, 0):
        prove = np.arange(max(0, (a * 10 - 20) * HZ), min(len(x) - lungo, (b * 10 + 30) * HZ), passo)
        with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as p:
            si = [int(q) for q, s in zip(prove, p.map(lambda q: voci_altrove(x, int(q), ritardo_a(q), 5, parte, -28, .55), prove)) if s]
        q0, q1 = a * 10 * HZ, (b + 1) * 10 * HZ
        dentro = [q for q in si if q + lungo > q0 and q < q1]
        if dentro:
            q0, q1 = dentro[0], dentro[-1] + lungo
        while v := [q for q in si if q < q0 <= q + lungo + 5 * HZ]:  # la voce comincia prima o finisce dopo
            q0 = min(v)
        while v := [q for q in si if q - 5 * HZ <= q1 < q + lungo]:
            q1 = max(v) + lungo
        q0, q1 = max(0, q0 - HZ), min(len(x), q1 + HZ)
        if ris and q0 - ris[-1][1] < 5 * HZ:
            ris[-1][1] = max(ris[-1][1], q1)
        else:
            ris.append([q0, q1])
    return ris


def stessa_forma(x, t, ritardo):
    """Quanto spicca, nei 20 secondi da t, il ritardo atteso quando tutte le frequenze contano allo stesso modo.
    Riconosce lo stesso suono anche se nelle due tracce ha volumi ed equilibri diversi: sotto 6 è caso, sopra 9 è lo stesso suono."""
    lungo, gioco = 20 * HZ, HZ // 20
    n = veloce(lungo + HZ)
    X = np.fft.rfft(pezzo(x, t + ritardo, lungo, range(5)), n, axis=1) * np.conj(np.fft.rfft(pezzo(x, t, lungo, range(5, 10)), n, axis=1))
    g = np.fft.irfft(X / (np.abs(X) + 1), n, axis=1)
    return float((np.abs(np.concatenate([g[:, -gioco:], g[:, :gioco]], 1)).max(1) / (g.std(1) + 1e-9)).max())


def tratti_diversi(x, bassa, forte, ritardo_a, pol):
    """Dove le due tracce per almeno 20 secondi non hanno quasi niente in comune (altra musica, altro montaggio), in campioni.
    I bordi si spostano fin dove le tracce sono di nuovo uguali: lì il passaggio dall'una all'altra non si sente."""
    ris, mezzo, passo, fine = [], HZ // 2, HZ // 4, len(x)
    for a, b in raggruppa(np.where(bassa)[0], 1, 0, 6, 4):
        if bassa[a:b + 1].sum() < .8 * max(1, forte[a:b + 1].sum()) or (b - a) * PASSO + FINESTRA < 20 * HZ:
            continue
        i0, i1 = a * PASSO, b * PASSO + FINESTRA
        if np.median([stessa_forma(x, int(q), ritardo_a(q)) for q in np.arange(i0, max(i0 + 1, i1 - 20 * HZ + 1), 10 * HZ)]) > 7.5:
            continue  # è lo stesso suono, solo dosato in modo diverso

        def uguali(da, al):
            punti = np.arange(max(0, da), max(0, min(fine - mezzo, al)), passo)
            si = []
            for q in punti:
                v, w = pezzo(x, int(q) + ritardo_a(q), mezzo, [FL, FR, SL, SR]), pezzo(x, int(q), mezzo, [5, 6, 8, 9])
                si.append(pol * float((v * w).sum()) / (float(np.linalg.norm(v) * np.linalg.norm(w)) + 1e4) > .5)
            return [int(q) for k, q in enumerate(punti) if all(si[k:k + 4]) and k + 4 <= len(si)]  # uguali per più di un secondo
        prima, dopo = uguali(a * PASSO - 20 * HZ, a * PASSO + FINESTRA), uguali(b * PASSO, b * PASSO + FINESTRA + 20 * HZ)
        q0 = prima[-1] + 3 * passo + mezzo if prima else max(0, a * PASSO - 20 * HZ)
        q1 = dopo[0] if dopo else min(fine, b * PASSO + FINESTRA + 20 * HZ)
        if a * PASSO < 20 * HZ and not prima:
            q0 = 0
        if ris and q0 - ris[-1][1] < 5 * HZ:
            ris[-1][1] = max(q1, ris[-1][1])
        elif q1 > q0:
            ris.append([q0, q1])
    return ris


def raggruppa(dove, passo, lungo, minimo=1, vuoti=1):
    """Da un elenco di finestre a intervalli [secondo iniziale, secondo finale]."""
    g = []
    for t in dove:
        if g and t - g[-1][1] <= vuoti + 1:
            g[-1][1] = int(t)
            g[-1][2] += 1
        else:
            g.append([int(t), int(t), 1])
    return [(round(a * passo), round(b * passo + lungo)) for a, b, n in g if n >= minimo]


def cerca_voci(x, ritardo_a, stato, parte=.15):
    """I pezzi da 10 secondi in cui la voce di base esce anche dalle altre casse. Le finestre si sovrappongono a metà: così non sfugge una frase a cavallo di due pezzi."""
    mezzi, trovati = max(0, len(x) // (5 * HZ) - 1), set()
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as p:
        for k, si in enumerate(p.map(lambda k: voci_altrove(x, k * 5 * HZ, ritardo_a(k * 5 * HZ), 10, parte), range(mezzi))):
            if si:
                trovati |= {k // 2, (k + 1) // 2}
            if k % 40 == 0:
                stato("controllo", 84 + 15 * k / max(1, mezzi))
    return sorted(trovati)


def spicca(x, t, lungo, quali, centro, gioco):
    """Per ogni canale, quanto spicca ogni ritardo entro «gioco» da «centro» quando tutte le frequenze contano allo stesso modo: sotto 6 è caso, sopra 9 è lo stesso suono."""
    n = veloce(lungo + gioco)
    X = np.fft.rfft(pezzo(x, t + centro, lungo, quali), n, axis=1) * np.conj(np.fft.rfft(pezzo(x, t, lungo, [q + 5 for q in quali]), n, axis=1))
    g = np.fft.irfft(X / (np.abs(X) + 1), n, axis=1)
    s = g.std(1, keepdims=True) + 1e-9
    return (np.concatenate([g[:, -gioco:], g[:, :gioco + 1]], 1) / s).astype("f4")


def altro_missaggio(x, stato, parti=(.3, .2)):
    """Stesso film ma suono rifatto (restauri, nuove versioni): il ritardo si riconosce solo dai suoni rimasti in comune, e può scivolare o cambiare di poco.
    Restituisce la mappa, oppure None se le tracce non hanno abbastanza in comune."""
    lungo, gioco, vicino = 20 * HZ, 20 * HZ, HZ * 35 // 100
    punti = np.arange(0, len(x) - lungo, max(10 * HZ, len(x) // 280))
    fatti, mani = [0], max(2, (os.cpu_count() or 2) // 2)

    def una(t):
        g = spicca(x, int(t), lungo, range(5), 0, gioco)
        k = np.abs(g).argmax(1)
        z = g[np.arange(5), k]
        c = int(np.abs(z).argmax())
        fatti[0] += 1
        if fatti[0] % 10 == 0:
            stato("misura", 80 + 2 * fatti[0] / len(punti))
        return int(k[c]) - gioco, float(z[c])
    with ThreadPoolExecutor(mani) as p:
        d, z = map(np.array, zip(*p.map(una, punti)))
    chiari = np.abs(z) > 9
    if chiari.sum() < 8:
        return None
    centro = int(max(d[chiari], key=lambda q: (np.abs(d[chiari] - q) < vicino).sum()))
    centro = int(np.median(d[chiari & (np.abs(d - centro) < vicino)]))
    vicini = chiari & (np.abs(d - centro) < vicino)
    if vicini.mean() < .3 or vicini.sum() < .6 * chiari.sum() or any(vicini[q].sum() < 2 for q in np.array_split(np.arange(len(d)), 5)):
        return None  # troppo poco in comune, o una parte del film senza conferma
    pol = 1 if z[vicini].sum() > 0 else -1
    # il ritardo passo per passo: finestre corte, e la strada più credibile lungo tutto il film
    M = min(HZ, int(np.abs(d[vicini] - centro).max()) + HZ // 5)
    N = max(1, (len(x) - FINESTRA) // PASSO + 1)
    E = np.zeros((N, 2 * M + 1), "f4")
    peso = 1 - .1 * np.abs(np.arange(-(HZ // 1000), HZ // 1000 + 1, dtype="f4")) / (HZ // 1000)  # tollera 1 ms, ma il massimo resta al centro

    def fine_(t):
        g = pol * spicca(x, t * PASSO, FINESTRA, range(5), centro, M)
        g = np.maximum(np.maximum(g.max(0), (g[FL] + g[FR]) / 2 ** .5), (g[SL] + g[SR]) / 2 ** .5)
        E[t] = np.clip(((np.lib.stride_tricks.sliding_window_view(np.pad(g, HZ // 1000), 2 * (HZ // 1000) + 1) * peso).max(1) - 6) / 12, 0, 1.5)
        if t % 50 == 0:
            stato("misura", 82 + 2 * t / N)
    with ThreadPoolExecutor(mani) as p:
        list(p.map(fine_, range(N)))
    P = percorso(E, SALTO_MIX)
    s, d = E[np.arange(N), P], P - M + centro
    del E
    seg, rumorosi = [], []
    for k, (t, r) in enumerate(tratti(d, s, TOLLERA_MIX)):
        if not k:
            seg.append((0, r))
            continue
        q, liv = punto_di_taglio(x, max(0, t - 1) * PASSO + FINESTRA // 2, t * PASSO + FINESTRA // 2, seg[-1][1], r, pol)
        q = max(q, seg[-1][0] + HZ // 10)
        seg.append((q, r))
        if liv > -34:
            rumorosi.append((max(0, q // HZ - 3), q // HZ + 4))
    ritardo_a = lambda t: next(r for q, r in reversed(seg) if q <= t)
    liv = np.array([[np.sqrt((pezzo(x, int(t) + (ritardo_a(t) if c < 5 else 0), lungo, [c]) ** 2).mean()) for c in (FC, FC + 5)] for t in punti])
    forti = (liv > 200).all(1)
    g = float(np.median(20 * np.log10(liv[forti, 1] / liv[forti, 0]))) if forti.any() else 0.0
    fuori = tratti_voce(x, cerca_voci(x, ritardo_a, stato, parti[0]), ritardo_a, parti[1])  # se gli effetti non si riconoscono bene serve più certezza
    fine = len(x) / HZ
    return {"polarita": pol, "guadagno": round(float(np.clip(g, -6, 6)), 1) if abs(g) >= 1 else 0.0, "durata": round(fine, 3), "tratti": [[round(q / HZ, 4), round(1000 * r / HZ, 3)] for q, r in seg],
            "affidabile": round(100 * float(vicini.mean())), "missaggio": True, "interi": [[round(a / HZ, 3), round(b / HZ, 3)] for a, b in fuori],
            "critici": [{"tipo": t, "da": int(a), "a": int(min(b, fine))} for t, a, b in sorted(
                [("voci", a / HZ, b / HZ) for a, b in fuori] + [("taglio", a, b) for a, b in rumorosi if not any(u <= a * HZ and b * HZ <= v for u, v in fuori)], key=lambda c: c[1])]}


def precisione(x, mappe):
    """Per ogni mappa, in quanti punti presi lungo il film il ritardo è giusto entro 10 ms. Il ritardo vero si misura da capo, solo sui lati: è lo stesso per tutte.
    None se i punti chiari sono troppo pochi per giudicare."""
    centro = int(np.median([r for m in mappe for _, r in m["tratti"]]) * HZ / 1000)
    punti = np.linspace(20, max(21, len(x) / HZ - 60), 150)

    def una(t):
        g = spicca(x, int(t * HZ), 4 * HZ, [FL, FR, SL, SR], centro, HZ).sum(0)
        g = np.abs(g)
        k = g.argmax()
        return 1000 * (k - HZ + centro) / HZ, g[k] / (g.std() + 1e-9)
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as p:
        d, z = map(np.array, zip(*p.map(una, punti)))
    chiari = z > 9
    if chiari.sum() < 25:
        return None
    return [float((np.abs(d - [next(r for q, r in reversed(m["tratti"]) if q <= t) for t in punti])[chiari] <= 10).mean()) for m in mappe]


def confronta(i, stato):
    x, visto = leggi(i, lambda q: stato("lettura", 45 * q)), [0]

    def avanti(n, q):  # la barra non torna mai indietro
        visto[0] = max(visto[0], q)
        stato(n, visto[0])
    try:
        ris = stesso_suono(x, avanti)
    except Problema:
        if ris := altro_missaggio(x, avanti):
            return ris
        raise
    if ris["affidabile"] >= 90 and len(ris["tratti"]) <= 60:
        return ris
    # risultato dubbio: si prova anche l'altra strada e si tiene quella che segue meglio il film
    altra = altro_missaggio(x, avanti, (.15, .08))
    if not altra or not (voti := precisione(x, [ris, altra])) or voti[1] < voti[0] + .05:
        return ris
    diverse = [c for c in ris["critici"] if c["tipo"] == "diverse"]
    altra["missaggio"] = False
    tutti = sorted(altra["interi"] + [[float(c["da"]), float(c["a"])] for c in diverse])
    altra["interi"] = []
    for a, b in tutti:
        if altra["interi"] and a - altra["interi"][-1][1] < 5:
            altra["interi"][-1][1] = max(altra["interi"][-1][1], b)
        else:
            altra["interi"].append([a, b])
    altra["critici"] = sorted([c for c in altra["critici"] if not any(d["da"] - 5 <= c["da"] and c["a"] <= d["a"] + 5 for d in diverse)] + diverse, key=lambda c: c["da"])
    return altra


def stesso_suono(x, stato):
    stato("misura", 45)
    base, pol, M = sondaggio(x)
    N = max(1, (len(x) - FINESTRA) // PASSO + 1)
    L, R, C = (np.zeros((N, 2 * M + 1), "f2") for _ in range(3))
    lv, lb = np.zeros(N), np.zeros(N)
    fatti = [0]

    def una(t):
        g, lv[t], lb[t] = somiglianze(x, t * PASSO, FINESTRA, [FL, FR, FC, SL, SR], M, base)
        L[t], R[t], C[t] = pol * (g[FL] + g[SL]) / 2, pol * (g[FR] + g[SR]) / 2, pol * g[FC]
        fatti[0] += 1
        if fatti[0] % 20 == 0:
            stato("misura", 45 + 35 * fatti[0] / N)
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as p:
        list(p.map(una, range(N)))
    # quando sinistra e destra non sono d'accordo decide il centrale, cioè il canale delle voci; conta poco se nessun lato lo conferma
    E = np.maximum(L, R).astype("f4")
    for t in range(N):
        E[t] = np.lib.stride_tricks.sliding_window_view(np.pad(E[t], HZ // 1000), 2 * (HZ // 1000) + 1).max(1)
    c = np.maximum(C.astype("f4"), 0)
    E = np.maximum((L.astype("f4") + R) / 2 + .5 * c + 2.5 * np.minimum(c, np.maximum(E, 0)), 0)
    del c
    P = percorso(E)
    del E
    n = np.arange(N)
    s = np.max([L[n, P], R[n, P], C[n, P]], 0).astype("f4")
    d = P - M + base
    forte = lb > 60
    affidabile = float((s[forte] > .2).mean()) if forte.any() else 0
    if affidabile < .5:
        raise Problema("diverse")
    stato("misura", 82)
    seg, rumorosi = [], []
    for k, (t, r) in enumerate(tratti(d, s)):
        if not k:
            seg.append((0, r))
            continue
        mezzo = FINESTRA // 2
        q, liv = punto_di_taglio(x, max(0, t - 1) * PASSO + mezzo, t * PASSO + mezzo, seg[-1][1], r, pol)
        q = max(q, seg[-1][0] + HZ // 10)
        seg.append((q, r))
        if liv > -40:
            rumorosi.append((max(0, q // HZ - 3), q // HZ + 4))
    ritardo_a = lambda t: next(r for q, r in reversed(seg) if q <= t)
    diversi = tratti_diversi(x, (s < .15) & forte, forte, ritardo_a, pol)
    trovati = cerca_voci(x, ritardo_a, stato)
    fuori = tratti_voce(x, trovati, ritardo_a)
    critici = [("taglio", a, b) for a, b in rumorosi] \
        + [("incerto", a, b) for a, b in raggruppa(np.where((s < .12) & forte)[0], PASSO / HZ, 8, 8)]
    # in questi tratti si usa solo la traccia delle voci: gli altri dubbi che cadono lì dentro non contano più
    dentro = lambda c, tratti: any(c[1] >= a / HZ - 10 and c[2] <= b / HZ + 10 for a, b in tratti)
    critici = [c for c in critici if not dentro(c, diversi) and (c[0] == "taglio" or not dentro(c, fuori))] \
        + [("diverse", a / HZ, b / HZ) for a, b in diversi] + [c for a, b in fuori if not dentro(c := ("voci", a / HZ, b / HZ), diversi)]
    interi = []
    for a, b in sorted(diversi + fuori):
        if interi and a - interi[-1][1] < 5 * HZ:
            interi[-1][1] = max(interi[-1][1], b)
        else:
            interi.append([a, b])
    sicure = (s > .5) & (lv > 60)
    g = float(np.median(20 * np.log10(lb[sicure] / lv[sicure]))) if sicure.any() else 0.0
    fine = len(x) / HZ
    return {"polarita": pol, "guadagno": round(float(np.clip(g, -9, 9)), 1) if abs(g) >= 1 else 0.0, "durata": round(fine, 3),
            "tratti": [[round(q / HZ, 4), round(1000 * r / HZ, 3)] for q, r in seg], "affidabile": round(100 * affidabile),
            "interi": [[round(a / HZ, 3), round(b / HZ, 3)] for a, b in interi],
            "critici": [{"tipo": t, "da": int(a), "a": int(min(b, fine))} for t, a, b in sorted(critici, key=lambda c: c[1])]}


# ---------------------------------------------------------------- creazione della traccia
def ammorbidisci(y):
    """I rari picchi oltre il massimo si arrotondano invece di essere tagliati di netto."""
    a = np.abs(y)
    k = a > .9
    if k.any():
        y[k] = np.sign(y[k]) * (.9 + .099 * np.tanh((a[k] - .9) / .099))
    return y


NOMI = {"5.1": "FL FR FC LFE BL BR", "5.1(side)": "FL FR FC LFE SL SR", "7.1": "FL FR FC LFE BL BR SL SR"}


def dagli_altri(voce, base):
    """Per ogni canale della traccia di base, tranne il centrale, da dove si prende nella traccia delle voci."""
    v, b = NOMI[voce].split(), NOMI[base].split()
    ris = []
    for n in b:
        if n == "FC":
            continue
        lato = n[-1]
        if n in ("FL", "FR", "LFE") or n in v and len(v) == len(b):
            ris.append(n)
        elif len(b) == 6:
            ris.append(f"0.7*S{lato}+0.7*B{lato}" if len(v) == 8 else next(k for k in ("S" + lato, "B" + lato) if k in v))
        else:  # da 5.1 a 7.1: le casse in più restano mute
            ris.append(next(k for k in ("S" + lato, "B" + lato) if k in v) if n[0] == "S" else "0*FC")
    return ris


class Lettore:
    """La traccia delle voci, letta in ordine (un canale o più); si può tornare indietro di poco."""

    def __init__(self, uscita, inizio, quanti=1):
        self.uscita, self.da, self.dati, self.finito, self.quanti = uscita, inizio, np.zeros((0, quanti), "f4"), False, quanti

    def prendi(self, a, b, tieni):
        """I campioni fra a e b. Prima di «tieni» non si tornerà più."""
        while self.da + len(self.dati) < b and not self.finito:
            q = self.uscita.read((1 << 18) // self.quanti * self.quanti * 4)
            if not q:
                self.finito = True
            else:
                self.dati = np.concatenate([self.dati, np.frombuffer(q[:len(q) // (4 * self.quanti) * 4 * self.quanti], "<f4").reshape(-1, self.quanti)])
        r = np.zeros((b - a, self.quanti), "f4")
        i, f = max(a, self.da), min(b, self.da + len(self.dati))
        if f > i:
            r[i - a:f - a] = self.dati[i - self.da:f - self.da]
        via = min(tieni - self.da, len(self.dati))
        if via > 1 << 20:
            self.da, self.dati = self.da + via, self.dati[via:].copy()
        return r


def crea(i, stato):
    m, hz, disp = i["mappa"], i["hz"], i["base"]["disposizione"]
    da, lungo = float(i.get("da") or 0), i.get("lungo")
    # oltre la fine si dà silenzio: è la traccia di base a decidere quando il film è finito
    fine = min(m["durata"], da + lungo) if lungo else m["durata"] + 5
    forza = m["polarita"] * 10 ** ((m["guadagno"] + float(i.get("volume") or 0)) / 20)
    seg = [(round(t * hz), round(r * hz / 1000)) for t, r in m["tratti"]]
    presto = max(0.0, da + min(0, min(r for _, r in seg)) / hz - 2)
    voce, base = i["voce"], i["base"]
    salta = lambda s: ["-ss", f"{s:.6f}"] if s else []
    nomi = NOMI[disp].split()
    # in alcuni tratti si passa per intero alla traccia delle voci, con una dissolvenza di un secondo dove le due sono ancora uguali
    diversi = [(round(a * hz), round(b * hz)) for a, b in m.get("interi") or [] if b + 1 > da and a - 1 < fine]
    altri = dagli_altri(voce["disposizione"], disp) if diversi else []
    quanti, n = 1 + len(altri), len(nomi) - 1
    leggo = comune.sp.Popen([i["ffmpeg"], "-hide_banner", "-loglevel", "error", "-nostdin", *sorgente(i, "voce"), *salta(presto), "-i", i["src"], "-map", f"0:a:{voce['indice']}",
                             "-af", f"aresample={hz}:async=1:first_pts=0,pan={quanti}C|" + "|".join(f"c{k}={c}" for k, c in enumerate(["FC", *altri])), "-f", "f32le", "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    filtro = f"[0:a:{base['indice']}]aresample={hz}:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts={disp}[b];"
    lati = [k for k, c in enumerate(nomi) if c != "FC"]
    if diversi:  # dal programma arrivano: voci, altri canali già dosati, quanto lasciare della traccia di base
        filtro += f"[1:a]asplit=2[p][q];[b]pan={n}C|" + "|".join(f"c{k}=c{c}" for k, c in enumerate(lati)) + f"[l];[q]pan={n}C|" + "|".join(f"c{k}=c{quanti}" for k in range(n)) + "[g];" \
            f"[l][g]amultiply[lg];[p]pan={quanti}C|" + "|".join(f"c{k}=c{k}" for k in range(quanti)) + "[v];[lg][v]amerge=inputs=2"
        da_dove = [f"c{n}" if c == "FC" else f"c{lati.index(k)}+c{n + 1 + lati.index(k)}" for k, c in enumerate(nomi)]
    else:
        filtro += "[b][1:a]amerge=inputs=2"
        da_dove = [f"c{len(nomi) if c == 'FC' else k}" for k, c in enumerate(nomi)]
    filtro += f",pan={disp}|" + "|".join(f"c{k}={c}" for k, c in enumerate(da_dove))
    if i["formato"] == "ac3" and disp == "7.1":  # il Dolby Digital arriva a 5.1
        filtro += ",pan=5.1(side)|c0=c0|c1=c1|c2=c2|c3=c3|c4=0.7*c4+0.7*c6|c5=0.7*c5+0.7*c7"
    filtro += "[m]"
    codec = ["-c:a", "ac3", "-b:a", "640k"] if i["formato"] == "ac3" else ["-c:a", "flac", "-sample_fmt", "s32", "-bits_per_raw_sample", "24"]
    with open(os.path.join(i["cartella"], "errori.txt"), "wb") as registro:
        scrivo = comune.sp.Popen([i["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", *sorgente(i, "base"), *salta(da), *(["-t", f"{fine - da:.6f}"] if lungo else []), "-i", i["src"],
                                  "-f", "f32le", "-ar", str(hz), "-ch_layout", f"{quanti + 1}C" if diversi else "mono", "-i", "pipe:0", "-filter_complex", filtro, "-map", "[m]", *codec, i["out"]],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=registro)
    try:
        voci, sfuma = Lettore(leggo.stdout, round(presto * hz), quanti), hz // 100
        a, ultimo, minimo = round(da * hz), round(fine * hz), min(r for _, r in seg)
        inizio = a
        while a < ultimo:
            b = min(ultimo, a + 10 * hz)
            y = np.zeros((b - a, quanti), "f4")
            for k, (q, r) in enumerate(seg):  # ogni tratto entra e esce con una dissolvenza di 20 ms
                dopo = seg[k + 1][0] if k + 1 < len(seg) else ultimo + hz
                p0, p1 = max(a, q - sfuma if k else 0), min(b, dopo + sfuma)
                if p1 <= p0:
                    continue
                peso = np.ones(p1 - p0, "f4")
                n = np.arange(p0, p1)
                if k:
                    peso *= np.clip((n - (q - sfuma)) / (2 * sfuma), 0, 1)
                if k + 1 < len(seg):
                    peso *= np.clip(((dopo + sfuma) - n) / (2 * sfuma), 0, 1)
                y[p0 - a:p1 - a] += voci.prendi(p0 + r, p1 + r, a + minimo - hz) * peso[:, None]
            try:
                y[:, 0] *= forza
                if diversi:
                    n, w = np.arange(a, b), np.zeros(b - a, "f4")
                    for q0, q1 in diversi:  # una traccia che comincia o finisce diversa non ha dissolvenza
                        entra = np.clip((n - q0 + hz) / hz, 0, 1) if q0 else 1
                        w = np.maximum(w, np.minimum(entra, np.clip((q1 + hz - n) / hz, 0, 1)))
                    y[:, 1:] *= m["polarita"] * 10 ** (m["guadagno"] / 20) * w[:, None]
                    y = np.concatenate([ammorbidisci(y), (1 - w)[:, None]], 1)
                else:
                    y = ammorbidisci(y)
                scrivo.stdin.write(y.astype("<f4").tobytes())
            except OSError:
                break  # l'errore vero lo dice ffmpeg, qui sotto
            a = b
            stato("traccia", min(100, 100 * (a - inizio) / (ultimo - inizio)))
        try:
            scrivo.stdin.close()
        except OSError:
            pass
        scrivo.wait()
    finally:
        for q in (leggo, scrivo):
            if q.poll() is None:
                q.kill()
                q.wait()
    if scrivo.returncode:
        with open(os.path.join(i["cartella"], "errori.txt"), encoding="utf-8", errors="replace") as f:
            raise RuntimeError(f.read().strip()[-300:] or "ffmpeg")
    return {}


def main(istruzioni):
    with open(istruzioni, encoding="utf-8") as f:
        i = json.load(f)
    ultimo, ferma = [0.0], os.path.join(i["cartella"], "ferma")

    def scrivi(k):
        try:
            with open(i["stato"] + ".tmp", "w", encoding="utf-8") as f:
                json.dump(k, f)
            os.replace(i["stato"] + ".tmp", i["stato"])
            return True
        except OSError:
            return False  # il programma lo stava leggendo: si riprova

    def stato(fase, quanto):
        if os.path.exists(ferma):
            raise Fermo
        if time.time() - ultimo[0] > .3:
            ultimo[0] = time.time()
            scrivi({"fase": fase, "avanzamento": round(float(quanto), 1)})
    try:
        esito = {"fine": True, **(confronta if i["op"] == "confronta" else crea)(i, stato)}
    except Fermo:
        return 2
    except Problema as e:
        esito = {"problema": str(e)}
    except MemoryError:
        esito = {"errore": "memoria"}
    except Exception as e:  # noqa: BLE001
        esito = {"errore": f"{type(e).__name__}: {e}"[:300]}
    for _ in range(50):  # l'esito deve arrivare
        if scrivi(esito):
            break
        time.sleep(.1)
    return 0 if "fine" in esito else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
