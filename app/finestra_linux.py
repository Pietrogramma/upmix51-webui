"""Le parti della finestra che su Linux si fanno in un altro modo. Usa Qt, incluso nel pacchetto."""
import base64
import json
import os
import socket
import sys
import threading

_ascolto = None


def prepara():
    """Prima di aprire la finestra: regole di sicurezza e nome del programma per la barra delle applicazioni."""
    os.environ.setdefault("QT_API", "pyside6")
    casa = os.path.dirname(sys.executable)
    if getattr(sys, "frozen", False) and os.path.isfile(os.path.join(casa, "portatile.txt")):  # portable: Qt non lasci nulla nel PC
        for k, nome in (("XDG_DATA_HOME", "finestra"), ("XDG_CACHE_HOME", "finestra/cache")):
            os.environ["UPMIX51_" + k] = os.environ.get(k, "")  # ai programmi esterni si rimettono: vedi comune.ambiente
            os.environ[k] = os.path.join(casa, "Dati", nome)
    # la finestra mostra solo le pagine di questo programma. Dove il sistema vieta l'isolamento di Chromium ai programmi
    # senza un permesso apposito (Ubuntu 24.04 e simili), o si è amministratori, senza questa riga non si aprirebbe
    if os.geteuid() == 0 or not _isolamento_permesso():
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.setDesktopFileName("upmix51")
    QGuiApplication.setApplicationName("Upmix51")


def _isolamento_permesso():
    for file, vietato in (("/proc/sys/kernel/apparmor_restrict_unprivileged_userns", "1"), ("/proc/sys/kernel/unprivileged_userns_clone", "0"),
                          ("/proc/sys/user/max_user_namespaces", "0")):
        try:
            with open(file) as f:
                if f.read().strip() == vietato:
                    return False
        except OSError:
            pass
    return True


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(sys.argv[:1])


def avviso(testo, domanda=False):
    from PySide6.QtWidgets import QMessageBox
    app = _app()  # va tenuta viva finché l'avviso è aperto
    d = QMessageBox(QMessageBox.Icon.Warning if domanda else QMessageBox.Icon.Critical, "Upmix51", testo)
    if domanda:
        d.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        d.setDefaultButton(QMessageBox.StandardButton.No)
    r = d.exec()
    del app
    return 6 if r == QMessageBox.StandardButton.Yes else 7  # gli stessi numeri di Windows


def gia_aperto():
    """Una sola copia alla volta: se è già aperto, gli chiede di mostrarsi."""
    global _ascolto
    nome = "\0upmix51-" + str(os.getuid()) + "-" + os.environ.get("UPMIX51_DATI", "")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.bind(nome[:100])
    except OSError:
        try:
            s.connect(nome[:100])
        except OSError:
            pass
        s.close()
        return True
    s.listen(4)
    _ascolto = s

    def ciclo():
        while True:
            s.accept()[0].close()
            import webview
            if webview.windows and webview.windows[0].native:  # potrebbe essere ancora in apertura
                nel_disegno(_davanti)
    threading.Thread(target=ciclo, daemon=True).start()
    return False


def _davanti():
    import webview
    f = webview.windows[0].native
    if f.isMinimized():
        f.showMaximized() if f.windowState() & _qt().WindowState.WindowMaximized else f.showNormal()
    f.raise_()
    f.activateWindow()


def _qt():
    from PySide6.QtCore import Qt
    return Qt


def traduci():
    """Le finestre «Apri» e «Salva» di Qt nella lingua del sistema."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    app = _app()
    t = QTranslator(app)
    if t.load(QLocale.system(), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(t)


def nel_disegno(funzione):
    """Esegue una funzione nel processo della finestra, l'unico che può toccarla, e ne aspetta il risultato."""
    from PySide6.QtCore import QObject, Signal, Slot
    esito = []

    class Esegui(QObject):
        segnale = Signal()

        @Slot()
        def fai(self):
            esito.append(funzione())
    e = Esegui()
    e.moveToThread(_app().thread())
    e.segnale.connect(e.fai, _qt().ConnectionType.BlockingQueuedConnection)
    e.segnale.emit()
    return esito[0] if esito else None


def salva(da, nome, formati):
    """«Salva con nome». Non avvisa se il file c'è già: lo chiede il programma, con più scelte."""
    def apri():
        import webview
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog(webview.windows[0].native, "", da)
        d.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        d.setOption(QFileDialog.Option.DontConfirmOverwrite, True)
        d.setNameFilters([f"{e.upper()} (*.{e})" for e in formati])
        d.selectFile(nome)
        if not d.exec():
            return ""
        scelto = d.selectedFiles()[0]
        if os.path.splitext(scelto)[1].lower().lstrip(".") not in formati:  # vale il formato indicato nell'elenco
            scelto += "." + formati[max(0, d.nameFilters().index(d.selectedNameFilter()))]
        return scelto
    return nel_disegno(apri) or ""


def ricorda_posizione(finestra, file):
    import comune
    comune.scrivi_sicuro(file, json.dumps({"qt": base64.b64encode(bytes(finestra.native.saveGeometry())).decode()}))


def rimetti_posizione(finestra, file):
    """Riapre la finestra com'era. Ci pensa Qt a riportarla su uno schermo che c'è ancora."""
    from PySide6.QtCore import QByteArray, QTimer
    try:
        v = base64.b64decode(json.loads(file.read_text(encoding="utf-8"))["qt"])
    except (OSError, ValueError, KeyError, TypeError):
        return
    f = finestra.native
    f.restoreGeometry(QByteArray(v))
    if f.windowState() & _qt().WindowState.WindowMaximized:  # la libreria la mostra in finestra: si rimette subito dopo
        QTimer.singleShot(0, f.showMaximized)
