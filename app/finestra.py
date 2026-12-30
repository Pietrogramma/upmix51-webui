"""Upmix51 come programma: una finestra propria, senza browser. La grafica è disegnata da WebView2, componente di Windows,
e su Linux da Qt WebEngine, che sta nel pacchetto: vedi finestra_linux.py."""
import ctypes
import json
import os
import re
import sys
import threading
import time

WINDOWS = os.name == "nt"
if WINDOWS:
    import winreg

TESTI = {
    "it": ("C’è un lavoro in corso: chiudendo Upmix51 si interrompe.\n\nChiudere lo stesso?",
           "Per mostrare la finestra di Upmix51 serve «Microsoft Edge WebView2 Runtime», un componente gratuito di Windows che su questo PC manca.\n\n"
           "Scaricalo dal sito di Microsoft (cerca «WebView2 Runtime»), installalo e riapri Upmix51.",
           "Upmix51 non riesce a partire.", "Manca FFmpeg, che serve per convertire. Reinstalla Upmix51.",
           "In questa cartella Upmix51 non può salvare le impostazioni. Sposta tutta la cartella «Upmix51» altrove, per esempio sul Desktop o su una chiavetta, e riaprilo."),
    "en": ("A job is in progress: closing Upmix51 will stop it.\n\nClose anyway?",
           "To show its window, Upmix51 needs “Microsoft Edge WebView2 Runtime”, a free Windows component that is missing on this PC.\n\n"
           "Download it from Microsoft’s website (search for “WebView2 Runtime”), install it and open Upmix51 again.",
           "Upmix51 cannot start.", "FFmpeg, needed for converting, is missing. Please reinstall Upmix51.",
           "Upmix51 cannot save its settings in this folder. Move the whole “Upmix51” folder elsewhere, for example to the Desktop or a USB drive, and open it again."),
    "fr": ("Une tâche est en cours : fermer Upmix51 l’interrompra.\n\nFermer quand même ?",
           "Pour afficher sa fenêtre, Upmix51 a besoin de « Microsoft Edge WebView2 Runtime », un composant gratuit de Windows absent de ce PC.\n\n"
           "Téléchargez-le sur le site de Microsoft (cherchez « WebView2 Runtime »), installez-le et rouvrez Upmix51.",
           "Upmix51 ne peut pas démarrer.", "FFmpeg, nécessaire à la conversion, est introuvable. Réinstallez Upmix51.",
           "Upmix51 ne peut pas enregistrer ses réglages dans ce dossier. Déplacez tout le dossier « Upmix51 » ailleurs, par exemple sur le Bureau ou une clé USB, puis rouvrez-le."),
    "es": ("Hay un trabajo en curso: al cerrar Upmix51 se interrumpe.\n\n¿Cerrar de todos modos?",
           "Para mostrar su ventana, Upmix51 necesita «Microsoft Edge WebView2 Runtime», un componente gratuito de Windows que falta en este PC.\n\n"
           "Descárgalo del sitio de Microsoft (busca «WebView2 Runtime»), instálalo y vuelve a abrir Upmix51.",
           "Upmix51 no puede iniciarse.", "Falta FFmpeg, necesario para convertir. Vuelve a instalar Upmix51.",
           "Upmix51 no puede guardar sus ajustes en esta carpeta. Mueve toda la carpeta «Upmix51» a otro sitio, por ejemplo al Escritorio o a una memoria USB, y vuelve a abrirlo."),
    "de": ("Ein Auftrag läuft noch und wird beim Schließen von Upmix51 abgebrochen.\n\nTrotzdem schließen?",
           "Für sein Fenster benötigt Upmix51 die „Microsoft Edge WebView2 Runtime“, eine kostenlose Windows-Komponente, die auf diesem PC fehlt.\n\n"
           "Lade sie von der Microsoft-Website herunter (Suche: „WebView2 Runtime“), installiere sie und öffne Upmix51 erneut.",
           "Upmix51 kann nicht starten.", "FFmpeg, das zum Konvertieren benötigt wird, fehlt. Bitte installiere Upmix51 neu.",
           "Upmix51 kann seine Einstellungen in diesem Ordner nicht speichern. Verschiebe den ganzen Ordner „Upmix51“ woandershin, zum Beispiel auf den Desktop oder einen USB-Stick, und öffne es erneut."),
}
if WINDOWS:
    u32, k32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    LINGUA = {0x10: "it", 0x0C: "fr", 0x0A: "es", 0x07: "de"}.get(k32.GetUserDefaultUILanguage() & 0x3FF, "en")
else:
    LINGUA = next((v[:2] for k in ("LC_ALL", "LC_MESSAGES", "LANG") if (v := os.environ.get(k))), "en")
    LINGUA = LINGUA if LINGUA in TESTI else "en"
CHIUDERE, MANCA_WEBVIEW, NON_PARTE, MANCA_FFMPEG, NON_SCRIVE = TESTI[LINGUA]
ERRORE, DOMANDA = 0x10, 0x4 | 0x30 | 0x100  # sì/no, avviso, predefinito «no»
DAVANTI = 0x10000 | 0x40000


def avviso(testo, tipo=ERRORE):
    if not WINDOWS:
        import finestra_linux
        return finestra_linux.avviso(testo, tipo == DOMANDA)
    return u32.MessageBoxW(None, testo, "Upmix51", tipo | DAVANTI)


def webview2_presente():
    chiave = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for radice, base in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
                         (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(radice, rf"{base}\{chiave}") as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            pass
    return False


def cartella_scrivibile():
    """La versione portable tiene tutto nella propria cartella: se non ci si può scrivere non può funzionare."""
    casa = os.path.dirname(sys.executable)
    if not getattr(sys, "frozen", False) or not os.path.isfile(os.path.join(casa, "portatile.txt")):
        return True
    try:
        os.makedirs(os.path.join(casa, "Dati"), exist_ok=True)
        prova = os.path.join(casa, "Dati", "prova.tmp")
        with open(prova, "w"):
            pass
        os.remove(prova)
    except OSError:
        return False
    if not WINDOWS:
        return True
    # Windows segna i file estratti da uno zip scaricato, e .NET rifiuterebbe le librerie della finestra
    for d, _, file in os.walk(os.path.join(casa, "_internal")):
        for n in file:
            if n.lower().endswith(".dll"):
                try:
                    os.remove(os.path.join(d, n) + ":Zone.Identifier")
                except OSError:
                    pass  # quasi sempre: il segno non c'è
    return True


def gia_aperto():
    """Una sola copia alla volta: se è già aperto, porta davanti la sua finestra."""
    if not WINDOWS:
        import finestra_linux
        return finestra_linux.gia_aperto()
    prova = os.environ.get("UPMIX51_DATI")  # le prove, con dati propri, convivono con il programma installato
    k32.CreateMutexW(None, False, "Upmix51_aperto" + (re.sub(r"\W", "_", prova) if prova else ""))
    if ctypes.get_last_error() != 183:
        return False
    u32.FindWindowW.restype = ctypes.c_void_p
    h = ctypes.c_void_p(u32.FindWindowW(None, "Upmix51"))
    if h:
        if u32.IsIconic(h):
            u32.ShowWindow(h, 9)
        u32.SetForegroundWindow(h)
    return True


def tema_scuro():
    if not WINDOWS:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return not winreg.QueryValueEx(k, "AppsUseLightTheme")[0]
    except OSError:
        return False


class Ponte:
    """Le sole funzioni di Windows che la grafica può chiedere."""

    def _raggiungibile(self, da):
        esiste = []  # un NAS spento farebbe aspettare molto: dopo 2 secondi si parte da un'altra cartella
        t = threading.Thread(target=lambda: esiste.append(os.path.isdir(da)), daemon=True)
        t.start()
        t.join(2)
        return da if da and esiste == [True] else "" if WINDOWS else os.path.expanduser("~")

    def _chiedi(self, tipo, da, filtri=()):
        import webview
        r = webview.windows[0].create_file_dialog(tipo, directory=self._raggiungibile(da), file_types=filtri)
        return r[0] if r else ""

    def _scegli(self, tipo, percorso):
        import comune
        import upmix51
        if not percorso:
            return {}
        try:
            return {"percorso": upmix51.scegli(tipo, percorso)}
        except comune.ErrorePC as e:
            return {"errore": {"error": e.codice, "params": e.valori}}

    def scegli_lavoro(self):
        import comune
        import webview
        return self._scegli("lavoro", self._chiedi(webview.FileDialog.FOLDER, comune.CFG["lavoro"]))

    def _salva(self, da, nome, formati):
        """La finestra «Salva con nome» di Windows. Non avvisa se il file c'è già: lo chiede il programma, con più scelte."""
        if not WINDOWS:
            import finestra_linux
            return finestra_linux.salva(da, nome, formati)
        import clr
        clr.AddReference("System.Windows.Forms")
        import System.Windows.Forms as WF
        import webview
        from System import Func, Type
        finestra, scelto = webview.windows[0].native, []

        def apri():
            d = WF.SaveFileDialog()
            d.Filter = "|".join(f"{e.upper()} (*.{e})|*.{e}" for e in formati)
            d.InitialDirectory, d.FileName, d.DefaultExt = da, nome, formati[0]
            d.AddExtension, d.OverwritePrompt, d.RestoreDirectory = True, False, True
            if d.ShowDialog(finestra) == WF.DialogResult.OK:
                scelto.append(d.FileName)
        finestra.Invoke(Func[Type](apri))
        return scelto[0] if scelto else ""

    def scegli_salva(self, nome, formati):
        """Nome e cartella del nuovo file. «formati»: le estensioni possibili, la prima è quella proposta."""
        import comune
        p = self._salva(self._raggiungibile(comune.CFG["ultima_dest"]) or self._raggiungibile(comune.CFG["ultima_sorgente"]), nome, formati)
        if not p:
            return {}
        cartella, file = os.path.split(p)
        if os.path.splitext(file)[1].lower().lstrip(".") not in formati:  # es. «Live vol.2»
            file += "." + formati[0]
        r = self._scegli("dest", cartella)
        return r if "errore" in r else {"percorso": {"dest": r["percorso"], "nome": file}}

    def scegli_cartella(self, tipo):
        import comune
        import webview
        return self._scegli("audio" if tipo == "audio" else "video", self._chiedi(webview.FileDialog.FOLDER, comune.CFG["ultima_sorgente"]))

    def scegli_file(self, tipo, nome, tutti):
        """tipo: «audio» o «video»; nome e tutti sono le descrizioni dei filtri, nella lingua della pagina."""
        import audio
        import comune
        import foto
        import webview
        est = sorted(e[1:] for e in foto.ESTENSIONI) if tipo == "foto" else sorted(audio.VIDEO_EXT | (audio.AUDIO_EXT if tipo == "audio" else {"ifo"}))
        filtri = (f"{nome} ({';'.join('*.' + e for e in est)})", f"{tutti} (*.*)")
        return self._scegli("audio" if tipo == "audio" else "video", self._chiedi(webview.FileDialog.OPEN, comune.CFG["ultima_sorgente"], filtri))

    def scegli_scaletta(self, nome, tutti):
        import comune
        import webview
        return self._scegli("video", self._chiedi(webview.FileDialog.OPEN, comune.CFG["ultima_sorgente"], (f"{nome} (*.txt;*.xml)", f"{tutti} (*.*)")))

    def licenze(self):
        import aggiorna
        aggiorna.apri_licenze()

    def installa(self):
        """Chiude il programma e avvia la nuova versione già scaricata e verificata."""
        import aggiorna
        import comune
        import upmix51
        import webview
        if upmix51.al_lavoro():
            return {"errore": comune.M("C'è un lavoro in corso: aspetta che finisca.")}
        try:
            aggiorna.prepara()
        except comune.Errore as e:
            return {"errore": e.m}
        threading.Timer(0.3, webview.windows[0].destroy).start()
        return {}

    def tema(self, scuro):
        """La barra del titolo segue il tema scelto nel programma."""
        import webview
        if not WINDOWS:
            return
        h = ctypes.c_void_p(webview.windows[0].native.Handle.ToInt64())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 20, ctypes.byref(ctypes.c_int(bool(scuro))), 4)


def ricorda_posizione(finestra, file):
    """Salva grandezza, posto e schermo intero della finestra che si sta chiudendo."""
    import System.Windows.Forms as WF

    import comune
    f = finestra.native
    stato = (ctypes.c_uint * 11)(44)  # WINDOWPLACEMENT: ridotta a icona, ricorda qui se prima era a tutto schermo
    u32.GetWindowPlacement(ctypes.c_void_p(f.Handle.ToInt64()), stato)
    icona = f.WindowState == WF.FormWindowState.Minimized
    r = f.Bounds if f.WindowState == WF.FormWindowState.Normal else f.RestoreBounds
    comune.scrivi_sicuro(file, json.dumps({"intero": bool(stato[1] & 2) if icona else f.WindowState == WF.FormWindowState.Maximized,
                                           "posto": [r.X, r.Y, r.Width, r.Height]}))


def rimetti_posizione(finestra, file):
    """Riapre la finestra com'era. Se quello schermo non c'è più, resta al centro."""
    import System.Windows.Forms as WF
    from System.Drawing import Rectangle
    try:
        v = json.loads(file.read_text(encoding="utf-8"))
        x, y, w, h = (int(n) for n in v["posto"])
        intero = v["intero"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return
    f, barra = finestra.native, Rectangle(x, y, w, 40)  # la barra del titolo deve restare raggiungibile
    for s in WF.Screen.AllScreens:
        dentro = Rectangle.Intersect(s.WorkingArea, barra)
        if dentro.Width >= 200 and dentro.Height >= 20:
            f.StartPosition = WF.FormStartPosition.Manual
            f.Bounds = Rectangle(x, y, min(w, s.WorkingArea.Width), min(h, s.WorkingArea.Height))
            break
    if intero:
        f.WindowState = WF.FormWindowState.Maximized


def main():
    if gia_aperto():
        return
    if WINDOWS:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Pietrogramma.Upmix51")
    else:
        import finestra_linux
        finestra_linux.prepara()
    if not cartella_scrivibile():
        return avviso(NON_SCRIVE)
    if WINDOWS and not webview2_presente():
        return avviso(MANCA_WEBVIEW)
    import webview

    import comune
    import upmix51
    try:
        porta = upmix51.accendi(ripiega=True)
    except FileNotFoundError:
        return avviso(MANCA_FFMPEG)

    larghezza, altezza = 1280, 820
    finestra = webview.create_window("Upmix51", f"http://127.0.0.1:{porta}/?app=1", js_api=Ponte(), width=larghezza, height=altezza,
                                     min_size=(1000, 640), background_color="#15130f" if tema_scuro() else "#f4f1ec")

    def chiusura():
        if WINDOWS and u32.GetSystemMetrics(0x2000):  # Windows si sta spegnendo: non c'è tempo per le domande
            return True
        return not upmix51.al_lavoro() or avviso(CHIUDERE, DOMANDA) == 6

    posizione = comune.DATI / "finestra.json"

    def in_chiusura():
        try:
            (ricorda_posizione if WINDOWS else finestra_linux.ricorda_posizione)(finestra, posizione)
        except Exception:  # noqa: BLE001 - non deve mai impedire di chiudere
            pass
        return chiusura()
    if not WINDOWS:
        finestra.events.before_show += finestra_linux.traduci
    finestra.events.before_show += lambda: (rimetti_posizione if WINDOWS else finestra_linux.rimetti_posizione)(finestra, posizione)
    finestra.events.closing += in_chiusura

    dati = comune.DATI / "finestra"
    webview.start(gui="edgechromium" if WINDOWS else "qt", private_mode=False, storage_path=str(dati), icon=str(comune.APP / ("upmix51.ico" if WINDOWS else "upmix51.png")))
    # finestra chiusa: si lascia a WebView2 il tempo di salvare tema e lingua, poi si spegne tutto
    upmix51.prepara_chiusura()
    fine = time.time() + 4
    while (dati / "EBWebView" / "lockfile").exists() and time.time() < fine:
        time.sleep(0.1)
    upmix51.spegni()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--foto"]:  # il motore delle foto è questo stesso programma, avviato senza finestra: vedi foto.py
        import foto_motore
        sys.exit(foto_motore.main(sys.argv[2]))
    if sys.argv[1:2] == ["--voci"]:  # lo stesso per le voci: vedi voci.py
        import voci_motore
        sys.exit(voci_motore.main(sys.argv[2]))
    try:
        main()
    except Exception as e:  # senza finestra nera l'errore non si vedrebbe
        avviso(f"{NON_PARTE}\n\n{type(e).__name__}: {e}")
        os._exit(1)
    sys.exit(0)
