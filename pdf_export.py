"""Arztbericht als echte PDF-Datei, ohne Druckdialog.

Die Desktop-App öffnet den Bericht dafür in einem unsichtbaren Fenster und lässt ihn vom System als PDF
„drucken“ (Mac: WebKit-Druck mit Ziel Datei, A4, Druck-CSS wie beim normalen Drucken). Das funktioniert auch,
wenn der Bericht vom Handy aus angefordert wird – das Fenster läuft immer am Rechner.

Ohne Fenster (Entwicklung mit `python app.py`) bzw. auf Systemen ohne Umsetzung ist `available()` falsch;
die Seite bietet dann wie bisher den Druckdialog an.
"""
import os
import sys
import tempfile
import threading
import time

BASE_URL = {"url": None}   # von desktop.py gesetzt: http://127.0.0.1:<port>
_LOCK = threading.Lock()   # immer nur ein PDF gleichzeitig
A4 = (595.28, 841.89)      # Punkt
MARGIN = 40                # ≈ 14 mm


def available():
    return BASE_URL["url"] is not None and sys.platform == "darwin"


def render(path, timeout=60):
    """PDF-Bytes der Seite `path` (z. B. „/bericht?pdf=1“)."""
    import webview
    with _LOCK:
        win = webview.create_window("PDF", BASE_URL["url"] + path, hidden=True, width=820, height=1100)
        fd, out = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)
        try:
            if not win.events.loaded.wait(timeout):
                raise TimeoutError("Bericht lädt nicht")
            t0 = time.time()
            while time.time() - t0 < 20 and not win.evaluate_js("window.DD_READY === true"):
                time.sleep(.2)
            time.sleep(.3)   # letzte Graphen zeichnen
            _mac_print(win, out, timeout)
            with open(out, "rb") as f:
                data = f.read()
            if not data.startswith(b"%PDF"):
                raise RuntimeError("keine PDF entstanden")
            return data
        finally:
            try:
                win.destroy()
            except Exception:   # noqa: BLE001
                pass
            try:
                os.unlink(out)
            except OSError:
                pass


_DELEGATE = {}


def _delegate_class():
    if "cls" not in _DELEGATE:
        import AppKit
        import objc

        class DDPdfDelegate(AppKit.NSObject):
            def printOperationDidRun_success_contextInfo_(self, op, ok, ctx):
                self.ok = bool(ok)
                self.done.set()
            printOperationDidRun_success_contextInfo_ = objc.selector(
                printOperationDidRun_success_contextInfo_, signature=b"v@:@Z^v")

        _DELEGATE["cls"] = DDPdfDelegate
    return _DELEGATE["cls"]


def _mac_print(win, out, timeout):
    import AppKit
    import Foundation
    from PyObjCTools import AppHelper
    from webview.platforms import cocoa

    delegate = _delegate_class().alloc().init()
    delegate.done, delegate.ok = threading.Event(), False
    err = []

    def go():   # muss im Hauptthread laufen
        try:
            bv = cocoa.BrowserView.instances[win.uid]
            wv = bv.webview
            info = AppKit.NSPrintInfo.sharedPrintInfo().copy()
            info.setPaperSize_(Foundation.NSMakeSize(*A4))
            info.setOrientation_(AppKit.NSPaperOrientationPortrait)
            for side in ("Top", "Bottom", "Left", "Right"):
                getattr(info, f"set{side}Margin_")(MARGIN)
            info.setHorizontalPagination_(AppKit.NSFitPagination)
            info.setVerticalPagination_(AppKit.NSAutoPagination)
            info.setHorizontallyCentered_(False)
            info.setVerticallyCentered_(False)
            info.setJobDisposition_(AppKit.NSPrintSaveJob)
            info.dictionary()[AppKit.NSPrintJobSavingURL] = Foundation.NSURL.fileURLWithPath_(out)
            make = getattr(wv, "printOperationWithPrintInfo_", None) or wv._printOperationWithPrintInfo_
            op = make(info)
            op.setShowsPrintPanel_(False)
            op.setShowsProgressPanel_(False)
            op.view().setFrame_(Foundation.NSMakeRect(0, 0, A4[0], A4[1]))
            op.runOperationModalForWindow_delegate_didRunSelector_contextInfo_(
                bv.window, delegate, b"printOperationDidRun:success:contextInfo:", None)
        except Exception as e:   # noqa: BLE001
            err.append(e)
            delegate.done.set()

    AppHelper.callAfter(go)
    if not delegate.done.wait(timeout):
        raise TimeoutError("PDF wurde nicht fertig")
    if err:
        raise err[0]
    if not delegate.ok:
        raise RuntimeError("PDF-Druck abgebrochen")
