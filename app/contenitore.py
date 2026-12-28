"""Versione Docker: il programma si usa dal browser e vede solo le cartelle indicate in ROOTS.
Qui c'è quello che nelle altre versioni fanno le finestre di Windows o di Linux: scegliere file e cartelle."""
import os
import re
from pathlib import Path

import comune
from comune import Errore

PORTA = int(os.environ.get("PORT") or 8765)
NOMI_DI_CASA = tuple(x.strip().lower() for x in os.environ.get("HOSTS", "").split(",") if x.strip())


def _radici():
    """ROOTS=Nome=/cartella;Altro=/cartella2:out - solo quelle con «:out» si possono scrivere."""
    r = {}
    for pezzo in os.environ.get("ROOTS", "").split(";"):
        nome, _, p = pezzo.strip().partition("=")
        m = re.fullmatch(r"(/.*?)(:out|:ro)?", p.strip())
        if nome.strip() and m:
            r[nome.strip()] = (comune.vero(m[1]), m[2] == ":out")
    return r


RADICI = _radici()


def prepara():
    """La cartella di lavoro non si chiede: è quella indicata in WORK, o una dentro le impostazioni."""
    p = Path(os.environ.get("WORK") or comune.DATI / "lavoro")
    p.mkdir(parents=True, exist_ok=True)
    comune.imposta_lavoro(str(p))


def _in_radice(p, scrivere):
    for r, si in RADICI.values():
        if comune.dentro(p, r) and (si or not scrivere):
            return True
    return False


def _controlla(percorso, scrivere=False):
    p = comune.vero(str(percorso or ""))  # segue anche i collegamenti: non si esce dalle cartelle permesse
    if not _in_radice(p, scrivere):
        if scrivere and _in_radice(p, False):
            raise Errore("Questa cartella è protetta: scegline una in cui si può scrivere.")
        raise Errore("Questa cartella non è fra quelle disponibili.")
    return p


def _estensioni(cosa, tipo):
    import audio
    import foto
    if cosa == "scaletta":
        return {".txt", ".xml"}
    if tipo == "foto":
        return set(foto.ESTENSIONI)
    return {"." + e for e in audio.VIDEO_EXT | (audio.AUDIO_EXT if tipo == "audio" else {"ifo"})}


def sfoglia(r):
    """Il contenuto di una cartella; senza percorso, le cartelle di partenza."""
    cosa, scrivere = r.get("cosa"), r.get("cosa") == "salva"
    if not r.get("percorso"):
        return {"percorso": "", "su": None, "file": [], "cartelle": [{"nome": n, "percorso": p} for n, (p, si) in RADICI.items() if (si or not scrivere) and os.path.isdir(p)]}
    p = _controlla(r["percorso"], scrivere)
    if not os.path.isdir(p):
        p = os.path.dirname(p)
        _controlla(p, scrivere)
    est, cartelle, file = _estensioni(cosa, r.get("tipo")), [], []
    try:
        with os.scandir(p) as it:
            for e in it:
                if e.name.startswith((".", "$")) or e.name in ("lost+found", "@eaDir"):
                    continue
                try:
                    if e.is_dir():
                        cartelle.append(e)
                    elif os.path.splitext(e.name)[1].lower() in est and e.is_file():
                        file.append(e)
                except OSError:
                    pass
    except OSError:
        raise Errore("Questa cartella non si può leggere.")
    radice = any(comune.uguali(p, x) for x, _ in RADICI.values())

    def voci(v):
        return [{"nome": e.name, "percorso": e.path} for e in sorted(v, key=lambda e: [int(x) if x.isdecimal() else x for x in re.split(r"(\d+)", e.name.lower())])]
    return {"percorso": p, "su": "" if radice else os.path.dirname(p), "cartelle": voci(cartelle), "file": voci(file)}


def nuova_cartella(r):
    p, nome = _controlla(r.get("percorso"), True), str(r.get("nome") or "").strip()
    if not nome or len(nome.encode()) > 200 or nome.startswith(".") or comune.NOME_VIETATO.search(nome):
        raise Errore("Questo nome non si può usare per una cartella.")
    try:
        os.mkdir(os.path.join(p, nome))
    except FileExistsError:
        pass
    except OSError:
        raise Errore("In questa cartella non si può scrivere: {percorso}", percorso=p)
    return {"percorso": os.path.join(p, nome)}


def scegli(r):
    """La scelta finita: come le funzioni «scegli_…» di finestra.py."""
    import upmix51
    if r.get("cosa") != "salva":
        return {"percorso": upmix51.scegli("audio" if r.get("tipo") == "audio" else "video", _controlla(r.get("percorso")))}
    formati, nome = [str(x) for x in r.get("formati") or []], str(r.get("nome") or "").strip()
    if not nome or not formati or comune.NOME_VIETATO.search(nome):
        raise Errore("Questo nome non si può usare per un file.")
    if os.path.splitext(nome)[1].lower().lstrip(".") not in formati:
        nome += "." + formati[0]
    p = _controlla(r.get("percorso"), True)
    if not os.access(p, os.W_OK):
        raise Errore("In questa cartella non si può scrivere: {percorso}", percorso=p)
    return {"percorso": {"dest": upmix51.scegli("dest", p), "nome": nome}}


def partenza(r):
    """Da dove aprire la finestra di scelta: l'ultima cartella usata, se c'è ancora."""
    ultima = comune.CFG["ultima_dest" if r.get("cosa") == "salva" else "ultima_sorgente"]
    try:
        return sfoglia({**r, "percorso": ultima if ultima and os.path.isdir(ultima) else ""})
    except Errore:
        return sfoglia({**r, "percorso": ""})


POST = {"partenza": partenza, "sfoglia": sfoglia, "nuova_cartella": nuova_cartella, "scegli": scegli}
