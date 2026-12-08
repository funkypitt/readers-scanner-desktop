#!/usr/bin/env python3
"""The window, driven like a user would (offscreen), with the stand-in scanner.
Run: QT_QPA_PLATFORM=offscreen python3 tests/test_ui.py [SHOTS_DIR]"""
import os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
PY = sys.executable.replace("\\", "/")
TMP = os.path.realpath(tempfile.mkdtemp(prefix="rs-ui-")).replace("\\", "/")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else TMP + "/shots"
os.makedirs(SHOTS, exist_ok=True)
LANG = os.environ.get("TEST_LANG", "fr_CH.UTF-8")
os.environ.update(READERS_SCANNER_HOME=TMP, READERS_SCANNER_DRIVER="sane", READERS_SCANNER_DIRECT="", FAKE_SCANNER=TMP + "/scanner", LANG=LANG, LC_ALL=LANG,
                  READERS_SCANNER_NAPS2=f"{PY} {HERE}/fake_naps2.py", READERS_SCANNER_SCANIMAGE=f"{PY} {HERE}/fake_scanimage.py")
if sys.platform != "win32":          # Windows runners have a desktop, and its fonts
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(HERE))
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
import faulthandler
faulthandler.enable()          # a crash in Qt says where it happened
import readers_scanner as rs
from PyQt5 import QtCore, QtWidgets, QtTest

_ = rs._
PAGES = TMP + "/pages"
subprocess.run([PY, HERE + "/make_pages.py", PAGES], check=True)
SC = os.environ["FAKE_SCANNER"]
failed, clicks = [], 0


def check(label, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + label + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failed.append(label)


def scanner(feeder=(), glass=None, flags=()):
    for f in os.listdir(SC) if os.path.isdir(SC) else []:
        p = os.path.join(SC, f)
        if f != "devices.txt":
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    os.makedirs(SC + "/feeder", exist_ok=True)
    for i, f in enumerate(feeder):
        shutil.copyfile(f"{PAGES}/{f}", f"{SC}/feeder/{i:03d}.jpg")
    if glass:
        shutil.copyfile(f"{PAGES}/{glass}", SC + "/glass.jpg")
    for f in flags:
        open(f"{SC}/{f}", "w").close()
    if not os.path.exists(SC + "/devices.txt"):
        with open(SC + "/devices.txt", "w") as f:
            f.write("escl:http://localhost:60001\tHP\tScanJet Pro 4500 fn1 (USB)\tplaten,adf scanner\n"
                    "airscan:e0:HP ScanJet Pro 4500 fn1 (USB)\teSCL\tHP ScanJet Pro 4500 fn1 (USB)\tip=127.0.0.1\n")


QtCore.qInstallMessageHandler(lambda kind, where, words: print(f"     Qt says: {words}"))
if os.environ.get("TEST_TRACE"):       # which function of the app was running when the process died
    trail = open(os.environ["TEST_TRACE"], "w", encoding="utf-8", buffering=1)

    def trace(frame, event, arg):
        if event == "call" and frame.f_code.co_filename.endswith("readers_scanner.py"):
            trail.write(f"{time.time():.3f} {frame.f_code.co_name}:{frame.f_lineno}\n")
        return None
    import threading
    sys.settrace(trace)
    threading.settrace(trace)
app = QtWidgets.QApplication(sys.argv)


def wait(cond, seconds=60):
    t0 = time.time()
    while time.time() - t0 < seconds:
        app.processEvents()
        if cond():
            app.processEvents()
            return True
        time.sleep(0.02)
    return False


def settle(ms=400):
    t0 = time.time()
    while time.time() - t0 < ms / 1000:
        app.processEvents(); time.sleep(0.01)
    # what the app's own loop does at each turn, and processEvents() alone does not
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def shot(w, name):
    settle(500)
    w.grab().save(f"{SHOTS}/{name}.png")


def click(widget):
    global clicks
    clicks += 1
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton)
    app.processEvents()


def chip(w, label):
    for i in range(w.review.folders.count()):
        b = w.review.folders.itemAt(i).widget()
        if b.text() == label:
            return b


def rows(w):
    return [(w.list.item(i).data(rs.KIND), w.list.item(i).text(), w.list.item(i).data(rs.SUB)) for i in range(w.list.count())]


def row(w, text):
    return next(w.list.item(i) for i in range(w.list.count()) if w.list.item(i).text() == text)


answers = {"text": [], "yes": True, "files": [], "save": None, "dir": None}
QtWidgets.QInputDialog.getText = staticmethod(lambda *a, **k: (answers["text"].pop(0), True) if answers["text"] else ("", False))
QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes if answers["yes"] else QtWidgets.QMessageBox.No)
QtWidgets.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (answers["files"], ""))
QtWidgets.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (answers["save"], ""))
QtWidgets.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: answers["dir"])
opened = []
from PyQt5 import QtGui
QtGui.QDesktopServices.openUrl = staticmethod(lambda url: opened.append(url.toLocalFile() or url.toString()) or True)

# ---- 1. first start ------------------------------------------------------------------------
scanner(feeder=["facture-1.jpg", "facture-2.jpg"])
w = rs.Main(); w.resize(1180, 800); w.show()
check("first start: the welcome, the folders", w.stack.currentWidget() is w.message and [r[0] for r in rows(w)] == ["all", "new"], str(rows(w)))
check("the scanner is found by itself", wait(lambda: (w.cfg.get("device") or {}).get("name", "").startswith("HP ScanJet"), 20) and w.scanner_line.text() == "HP ScanJet Pro 4500 fn1 ▾", w.scanner_line.text())
shot(w, "01-first-start")
expected = {"fr": "fra", "de": "deu", "es": "spa", "pt": "por", "ru": "rus", "en": "eng"}[LANG[:2]]
check("the text is read in the system's language unless told otherwise", w.cfg["lang"] == expected, w.cfg["lang"])
w.cfg["lang"] = "fra"; w.show_choices()          # the test's pages are French letters

# ---- 2. scan, a name, Enter -------------------------------------------------------------------
clicks = 0
click(w.scan_button)
check("scanning is said, « scan » becomes « cancel »", w.scanning and w.scan_button.text() == _("cancel"))
check("two pages arrive in the review", wait(lambda: w.stack.currentWidget() is w.review and len(w.session["pages"]) == 2, 30))
check("the name field has the keyboard", wait(lambda: w.review.name.hasFocus(), 3))
check("and asks for the document's name", w.review.name.placeholderText() == _("name this document — or leave it to its date") and w.review.name.text() == "")
w.review.name.insert("Facture d'électricité")          # typed
shot(w, "02-review")
QtTest.QTest.keyClick(w.review.name, QtCore.Qt.Key_Return); clicks += 1
check("Enter files it: the document is open, its pages shown", w.stack.currentWidget() is w.doc_view and w.current and len(w.pages.pictures) == 2)
check("a document in two actions and its name (scan, the name typed, Enter)", clicks == 2, str(clicks))
doc1 = w.current
check("it bears the name given, at once; then it is read", w.head.text() == "Facture d'électricité" and w.store.get(doc1)["named"]
      and wait(lambda: w.store.get(doc1)["ocr"] == rs.DONE, 90) and w.store.get(doc1)["name"] == "Facture d'électricité", w.head.text())
wait(lambda: all(p.image is not None for p in w.pages.pictures), 10)
shot(w, "03-document")
check("the list is on « all scans », the document chosen", w.place is None and rows(w)[0][1] == "Facture d'électricité" and w.list.currentItem().text() == "Facture d'électricité", str(rows(w)))
click(w.actions["text"])
check("its text, in paragraphs", "106,37 CHF" in w.text.toPlainText() and "Voici le décompte" in w.text.toPlainText())
shot(w, "04-text")
click(w.actions["text"])

# ---- 3. the glass, one page after the other, a new folder ----------------------------------
scanner(glass="contrat.jpg")
clicks = 0
click(w.scan_button)
check("empty feeder: the glass, by itself", wait(lambda: w.stack.currentWidget() is w.review and len(w.session["pages"]) == 1, 30))
scanner(glass="facture-2.jpg")
add = [w.review.grid.itemAt(i).widget() for i in range(w.review.grid.count())][-1]
click(add)
check("« + page »: a second page from the glass", wait(lambda: w.stack.currentWidget() is w.review and len(w.session["pages"]) == 2, 30))
w.review.name.insert("Contrat de bail")          # typed
answers["text"] = ["Logement"]
click(chip(w, "+ " + _("new folder")))
doc2 = w.current
check("a new folder made while filing: the document is in it", w.store.get(doc2)["folder"] == "Logement" and w.place == "Logement" and w.stack.currentWidget() is w.doc_view)
check("three clicks, a name and a folder name", clicks == 3, str(clicks))
wait(lambda: w.store.get(doc2)["ocr"] == rs.DONE, 60)
check("named as typed", w.store.get(doc2)["name"] == "Contrat de bail" and w.store.get(doc2)["named"], str(w.store.get(doc2)["name"]))

# ---- 4. both sides, blank backs, upside down, the review's tools ---------------------------
w.cfg["source"] = "duplex"; w.show_choices()
scanner(feeder=["upside-down.jpg", "blank.jpg", "facture-1.jpg", "blank-showthrough.jpg", "facture-2.jpg", "only-number.jpg"])
click(w.scan_button)
check("both sides: four pages, two blank backs left out", wait(lambda: w.stack.currentWidget() is w.review and w.session and len(w.session["pages"]) == 4, 60) and len(w.session["blank"]) == 2,
      str(w.session and (len(w.session["pages"]), len(w.session["blank"]))))
check("the sheet fed upside down is already upright", w.session["pages"][0]["rotation"] == 180, str([p["rotation"] for p in w.session["pages"]]))
check("the blank pages are said, and can be kept", w.review.blank.isVisible() and "2" in w.review.blank.text(), w.review.blank.text())
check("nothing left over from the screen before", len([c for c in w.review.grid_host.findChildren(QtWidgets.QWidget) if isinstance(c, (rs.Tile, rs.AddTile)) and c.isVisible()]) == 5
      and len([b for b in w.message.findChildren(QtWidgets.QPushButton) if b.isVisible()]) == 0)
wait(lambda: all(t.picture.image is not None for t in w.review.tiles.values()), 10)
shot(w, "05-review-duplex")
tiles = [w.review.grid.itemAt(i).widget() for i in range(w.review.grid.count())]
ids = [p["id"] for p in w.session["pages"]]
tiles[3].remove.emit(tiles[3].page)
check("delete a page", [p["id"] for p in w.session["pages"]] == ids[:3])
tiles = [w.review.grid.itemAt(i).widget() for i in range(w.review.grid.count())]
tiles[2].earlier.emit(tiles[2].page)
check("move a page earlier", [p["id"] for p in w.session["pages"]] == [ids[0], ids[2], ids[1]])
tiles = [w.review.grid.itemAt(i).widget() for i in range(w.review.grid.count())]
tiles[1].turn.emit(tiles[1].page)
check("turn a page", w.session["pages"][1]["rotation"] == 90)
tiles[1].turn.emit(tiles[1].page); tiles[1].turn.emit(tiles[1].page); tiles[1].turn.emit(tiles[1].page)
w._picked("look", "clean", w.look_picked)
check("the look is for every page, and remembered", all(p["look"] == "clean" for p in w.session["pages"]) and w.cfg["look"] == "clean" and _("clean") in w.review.look.text())
wait(lambda: all(t.picture.image is not None for t in w.review.tiles.values()), 15)
shot(w, "06-review-clean")

# a second window would find the pages again: closing the app does not lose a scan
s2 = rs.Main.restore_session
probe = type("P", (), {"session": None, "session_dir": w.session_dir, "store": w.store, "session_file": lambda self: os.path.join(w.session_dir, "session.json")})()
s2(probe)
check("pages not filed yet survive a restart", probe.session is not None and len(probe.session["pages"]) == 3)

# leaving the review for a document, and coming back
w.to_folders(); settle(100)
check("the scan not filed yet is a row of the list", rows(w)[0][0] == "session", str(rows(w)[:2]))
click_item = row(w, _("all scans")); w.item_clicked(click_item)
w.list.setCurrentItem(row(w, "Facture d'électricité")); settle(200)
check("a document can be looked at meanwhile", w.stack.currentWidget() is w.doc_view and w.current == doc1)
w.item_clicked(w.list.item(0))
check("and the review is back in one click", w.stack.currentWidget() is w.review and len(w.session["pages"]) == 3)
w.review.name.setText("Dossier complet")
click(chip(w, "Logement"))
doc3 = w.current
d3 = w.store.get(doc3)
check("a name typed, a click on the folder", d3["name"] == "Dossier complet" and d3["named"] and d3["folder"] == "Logement" and len(d3["pages"]) == 3)
check("the name field is empty for the next scan", w.review.name.text() == "")
wait(lambda: w.store.get(doc3)["ocr"] == rs.DONE, 90)
check("the typed name is kept after reading; the text is there", w.store.get(doc3)["name"] == "Dossier complet" and "Note de frais" in w.store.text(doc3)[0], str(w.store.text(doc3))[:120])
w.cfg["source"] = "auto"; w._picked("look", "original", w.look_picked)

# ---- 5. the list: folders, search, rename, move, delete -------------------------------------
w.to_folders(); settle(100)
check("the folders with their counts", [(r[1], r[2]) for r in rows(w)] == [(_("all scans"), "3"), ("Logement", "2"), ("+ " + _("new folder"), "")], str(rows(w)))
shot(w, "07-folders")
w.find.setText("loyer"); settle(200)
check("search finds the text of a page, in any folder", [r[1] for r in rows(w)] == ["Contrat de bail"] and "Loyer mensuel" in rows(w)[0][2], str(rows(w)))
shot(w, "08-search")
w.find.clear(); settle(100)
# the name is the field at the top of the document: a click in it, the name typed, Enter
w.open_doc(doc2); w.list.setFocus(); settle(100)
check("the name of a document is a field, and it does not take the keyboard by itself", isinstance(w.head, QtWidgets.QLineEdit) and not w.head.hasFocus() and w.head.text() == w.store.get(doc2)["name"])
click(w.head); w.head.selectAll(); QtTest.QTest.keyClicks(w.head, "Bail 2026"); QtTest.QTest.keyClick(w.head, QtCore.Qt.Key_Return); settle(100)
check("rename: a click on the name, the new one typed, Enter", w.store.get(doc2)["name"] == "Bail 2026" and w.store.get(doc2)["named"] and not w.head.hasFocus()
      and w.head.text() == "Bail 2026", str(w.store.get(doc2)["name"]))
click(w.head); w.head.selectAll(); QtTest.QTest.keyClicks(w.head, "Autre chose"); QtTest.QTest.keyClick(w, QtCore.Qt.Key_Escape); settle(100)
check("Escape: the name as it was", w.store.get(doc2)["name"] == "Bail 2026" and w.head.text() == "Bail 2026" and not w.head.hasFocus(), w.head.text())
click(w.head); w.head.selectAll(); QtTest.QTest.keyClick(w.head, QtCore.Qt.Key_Delete); QtTest.QTest.keyClick(w.head, QtCore.Qt.Key_Return); settle(100)
check("an emptied name leaves the date alone, and the field asks for a name", w.store.get(doc2)["name"] is None and not w.store.get(doc2)["named"] and w.store.get(doc2) is not None
      and w.doc_title(w.store.get(doc2)) == rs.when_label(w.store.get(doc2)["created"]) and w.head.text() == "" and w.head.placeholderText() == _("name this document"), str(w.store.get(doc2)["name"]))
shot(w, "08b-unnamed")
click(w.head); QtTest.QTest.keyClicks(w.head, "  Contrat de bail "); w.open_doc(doc1); settle(100)
check("a name typed, then another document opened: the name went to the one it was typed for", w.store.get(doc2)["name"] == "Contrat de bail"
      and w.store.get(doc1)["name"] == "Facture d'électricité" and w.head.text() == "Facture d'électricité", f"{w.store.get(doc2)['name']} / {w.head.text()}")
w.open_doc(doc2); w.rename_current(); settle(100)
check("F2 and « rename… »: the same field, the name selected", w.head.hasFocus() and w.head.selectedText() == "Contrat de bail")
shot(w, "08c-renaming")
QtTest.QTest.keyClick(w, QtCore.Qt.Key_Escape); settle(100)
w.move_docs([w.store.get(doc1)], "Logement")
check("move", w.store.get(doc1)["folder"] == "Logement" and w.store.count("Logement") == 3)
answers["text"] = ["Maison"]
w.rename_folder("Logement")
check("rename a folder: its documents follow", w.store.folder_names() == ["Maison"] and w.store.count("Maison") == 3)
answers["save"] = TMP + "/copie.pdf"
w.open_doc(doc1); w.save_copy()
check("save a copy", wait(lambda: os.path.exists(TMP + "/copie.pdf") and os.path.getsize(TMP + "/copie.pdf") > 100_000, 10))
answers["save"] = TMP + "/legere.pdf"
click(w.actions["light"])
words = lambda f: subprocess.run(["pdftotext", "-layout", f, "-"], capture_output=True, text=True).stdout
sizes = lambda f: subprocess.run(["pdfinfo", f], capture_output=True, text=True).stdout.count("Page size") and [l for l in subprocess.run(["pdfinfo", "-l", "9", f], capture_output=True, text=True).stdout.splitlines() if "size:" in l and "File" not in l]
check("a lighter copy: a third of the weight at most, and its weight said", wait(lambda: os.path.exists(TMP + "/legere.pdf") and "→" in w.status.text(), 20)
      and os.path.getsize(TMP + "/legere.pdf") < os.path.getsize(TMP + "/copie.pdf") / 3, f"{os.path.getsize(TMP + '/copie.pdf')} → {os.path.exists(TMP + '/legere.pdf') and os.path.getsize(TMP + '/legere.pdf')} · {w.status.text()}")
if shutil.which("pdftotext"):
    check("the lighter copy: the same pages, the same sheet, the same text under them", "Facture" in words(TMP + "/legere.pdf") and words(TMP + "/legere.pdf") == words(TMP + "/copie.pdf")
          and sizes(TMP + "/legere.pdf") == sizes(TMP + "/copie.pdf") and len(sizes(TMP + "/copie.pdf")) == 2, str(sizes(TMP + "/legere.pdf")))
shot(w, "08d-lighter")
answers["save"] = TMP + "/plus-legere.pdf"
check("a light copy made lighter again: said to be as light as it gets", rs.lighter_pdf(TMP + "/legere.pdf", TMP + "/plus-legere.pdf")[1] > 0.9 * os.path.getsize(TMP + "/legere.pdf")
      and rs.lighter_pdf(TMP + "/pages/contrat.jpg", TMP + "/rien.pdf") is None and not os.path.exists(TMP + "/rien.pdf"))
w.open_pdf()
check("open the PDF: a file with the document's name, for the system's viewer", wait(lambda: len(opened) == 1, 10) and os.path.basename(opened[0]) == rs.file_name_of(w.store.get(doc1)) and os.path.exists(opened[0]), str(opened))
answers["dir"] = TMP + "/images"; os.makedirs(TMP + "/images")
w.save_images([w.store.get(doc1)])
check("the pages as pictures", wait(lambda: len(os.listdir(TMP + "/images")) == 2, 10), str(os.listdir(TMP + "/images")))
w.copy_text()
check("copy the text", "Total à payer" in app.clipboard().text())
w.delete_docs([w.store.get(doc3)])
check("delete", w.store.get(doc3) is None and w.store.count() == 2 and not os.path.exists(w.store.dir(doc3)))
w.delete_folder("Maison")
check("delete a folder: its documents stay in all scans", w.store.folder_names() == [] and w.store.count() == 2 and w.place == rs.FOLDERS)

# ---- 6. add pages to a document, edit its pages ---------------------------------------------
scanner(feeder=["facture-2.jpg"])
w.edit_pages(w.store.get(doc2), scan=True)
check("add pages from the scanner: the document's pages and the new one", wait(lambda: w.stack.currentWidget() is w.review and w.session and len(w.session["pages"]) == 3, 30) and w.session["doc"] == doc2)
check("an existing document is saved, not filed again", w.review.save_row.isVisible() and not w.review.filing.isVisible())
shot(w, "09-edit-pages")
click(w.review.save)
check("saved: three pages, read again", w.current == doc2 and len(w.store.get(doc2)["pages"]) == 3 and wait(lambda: w.store.get(doc2)["ocr"] == rs.DONE and w.store.get(doc2)["rev"] == 1, 60))
check("its text follows", len(w.store.text(doc2)) == 3 and "salutations" in w.store.text(doc2)[2])
w.edit_pages(w.store.get(doc2))
w.discard_session()
check("discard while editing: the document as it was", w.session is None and len(w.store.get(doc2)["pages"]) == 3 and w.current == doc2)

# ---- 7. when things go wrong ----------------------------------------------------------------
scanner(flags=["offline"])
click(w.scan_button)
check("scanner switched off: said in plain words, with what to do", wait(lambda: not w.scanning, 40) and w.stack.currentWidget() is w.message
      and w.message.title.text() == _("the scanner is not answering — is it switched on?") and w.message.sub.text() != "", w.message.title.text())
shot(w, "10-scanner-off")
scanner(feeder=["facture-1.jpg"])
w.message_action("scan")
check("switched on again: « scan again » works", wait(lambda: w.stack.currentWidget() is w.review and len(w.session["pages"]) == 1, 40))
w.discard_session()
check("discard asks, then leaves nothing behind", w.session is None and not os.path.exists(w.session_dir))
scanner(feeder=["facture-1.jpg"] * 6); open(SC + "/slow", "w").write("0.5")
click(w.scan_button)
wait(lambda: _("page %1", 1) in w.message.title.text(), 20)
check("the pages are counted as they pass", _("page %1", 1)[:4] in w.message.title.text(), w.message.title.text())
shot(w, "11-scanning")
click(w.scan_button)
check("« cancel » stops it and comes back", wait(lambda: not w.scanning, 20) and w.session is None and w.stack.currentWidget() is w.doc_view)
scanner()
w.cfg["source"] = "feeder"
click(w.scan_button)
check("feeder chosen and empty: said, with the way out", wait(lambda: not w.scanning, 20) and w.message.title.text() == _("the feeder is empty") and "«" in w.message.sub.text())
w.cfg["source"] = "auto"

os.environ["READERS_SCANNER_NAPS2"] = "/nonexistent/naps2"
w.naps2 = rs.Naps2(rs.DATA_DIR)
click(w.scan_button)
check("no scanner that answers by itself and no NAPS2: the page that says what to do", wait(lambda: not w.scanning, 20) and w.stack.currentWidget() is w.message
      and w.message.title.text() == _("no scanner found") and "naps2.com" in w.message.sub.text() and "AirScan" in w.message.sub.text(), w.message.title.text())
shot(w, "12-naps2-missing")
w.message_action("naps2")
check("« get NAPS2 » opens naps2.com", opened[-1].startswith("https://www.naps2.com"))
answers["files"] = [PAGES + "/contrat.jpg", TMP + "/copie.pdf"]
w.message_action("import")
check("from files, without NAPS2: a picture and a two-page PDF → three pages", wait(lambda: w.stack.currentWidget() is w.review and w.session and len(w.session["pages"]) == 3, 60))
QtTest.QTest.keyClick(w.review.name, QtCore.Qt.Key_Return)
doc4 = w.current
check("filed and read like a scan; nobody named it: its date", wait(lambda: w.store.get(doc4)["ocr"] == rs.DONE, 90) and w.store.get(doc4)["name"] is None
      and "Contrat de bail" in w.store.text(doc4)[0] and w.head.text() == "" and rs.when_label(w.store.get(doc4)["created"]) in w.info.text(), w.head.text())
os.environ["READERS_SCANNER_NAPS2"] = f"{PY} {HERE}/fake_naps2.py"
scanner(glass="facture-1.jpg")
w.message_action("again")
check("NAPS2 installed meanwhile: « look again » finds it and scans", w.naps2.cmd is not None and wait(lambda: w.stack.currentWidget() is w.review and w.session and len(w.session["pages"]) == 1, 40))
w.discard_session()

# ---- 7b. a scanner that answers by itself: no NAPS2, nothing to install -------------------------
sys.path.insert(0, HERE)
import fake_escl
direct, stop_direct = fake_escl.serve(SC)
os.environ["READERS_SCANNER_DIRECT"] = direct
os.environ["READERS_SCANNER_NAPS2"] = "/nonexistent/naps2"
w.naps2 = rs.Naps2(rs.DATA_DIR)
w.cfg.pop("device", None)
t0 = time.time()
w.find_scanner()
check("found by itself, in a moment, without NAPS2", wait(lambda: (w.cfg.get("device") or {}).get("routes", [{}])[0].get("backend") == "direct", 10) and time.time() - t0 < 3
      and w.scanner_line.text() == "HP ScanJet Pro 4500 fn1 ▾" and w.naps2.cmd is None, f"{w.scanner_line.text()} {time.time() - t0:.1f} s")
# the same model in another place: remembered at an address that no longer answers
w.cfg["device"] = {"key": w.cfg["device"]["key"], "name": "HP ScanJet Pro 4500 fn1", "routes": [dict(w.cfg["device"]["routes"][0], id="http://localhost:9", url="http://localhost:9", uuid="FAKE-ELSEWHERE")]}
w.update_status()
w.find_scanner()
check("looked for again at the start: the name stays on the status line meanwhile", w.searching and w.scanner_line.text() == "HP ScanJet Pro 4500 fn1 ▾", w.scanner_line.text())
check("the scanner that answers takes the place of the one remembered elsewhere", wait(lambda: not w.searching, 10) and w.cfg["device"]["routes"][0]["url"] == direct and len(w.cfg["device"]["routes"]) == 1, str(w.cfg["device"]))
scanner(feeder=["facture-1.jpg", "facture-2.jpg"])
w.cfg["source"] = "auto"; w.show_choices()
click(w.scan_button)
check("scan: both sheets in the review", wait(lambda: w.stack.currentWidget() is w.review and w.session and len(w.session["pages"]) == 2, 30))
QtTest.QTest.keyClick(w.review.name, QtCore.Qt.Key_Return)
doc6 = w.current
check("Enter: filed and read — the same text as through NAPS2", wait(lambda: w.store.get(doc6)["ocr"] == rs.DONE, 90) and w.store.text(doc6) == w.store.text(doc1), w.head.text())
scanner(feeder=["facture-1.jpg"], flags=["jam"])
click(w.scan_button)
check("a paper jam: said as the scanner says it", wait(lambda: not w.scanning, 20) and w.message.title.text() == _("paper jam in the scanner"), w.message.title.text())
stop_direct()
os.environ["READERS_SCANNER_DIRECT"] = ""
w.find_scanner(); wait(lambda: not w.searching, 10)
check("nothing answers: what was remembered stays", (w.cfg.get("device") or {}).get("routes", [{}])[0].get("url") == direct, str(w.cfg.get("device")))
os.environ["READERS_SCANNER_NAPS2"] = f"{PY} {HERE}/fake_naps2.py"
w.naps2 = rs.Naps2(rs.DATA_DIR)
w.cfg.pop("device", None)
scanner()
w.find_scanner(); wait(lambda: not w.searching and w.cfg.get("device"), 20)

# ---- 7c. several scanners in this place: looked for at every start, one click to look again ------
SC2 = TMP + "/scanner2"; os.makedirs(SC2)
one, stop_one = fake_escl.serve(SC)
two, stop_two = fake_escl.serve(SC2, model="Brother MFC-J6955DW")
twin, stop_twin = fake_escl.serve(SC2, uuid="FAKE-TWIN")
os.environ["READERS_SCANNER_DIRECT"] = f"{one},{two}"
w.cfg["device"] = rs.found_again(None, [rs.escl_probe(one)])
rs.save_config(w.cfg)
w2 = rs.Main(); w2.resize(1180, 800); w2.show()
check("at the start, a scanner already known: looked for all the same, both found, NAPS2's ways too", wait(lambda: not w2.searching and w2.found is not None, 30) and w2.found_all
      and [n for k, u, n in w2.scanners_found()] == ["HP ScanJet Pro 4500 fn1", "Brother MFC-J6955DW"] and w2.cfg["device"]["routes"][0].get("url") == one, str(w2.scanners_found()))
w2.use_scanner(*w2.scanners_found()[1][:2])
check("the other one chosen: named on the line, kept", w2.scanner_line.text() == "Brother MFC-J6955DW ▾" and rs.load_config()["device"]["routes"][0]["url"] == two
      and [w2.scanner_in_use(k, u) for k, u, n in w2.scanners_found()] == [False, True], w2.scanner_line.text())
shot(w2, "12c-two-scanners")
stop_two()
os.environ["READERS_SCANNER_DIRECT"] = f"{one},{twin}"
click(w2.again)
check("« ↻ », one click: the one switched off is gone, another one is taken", w2.searching and w2.again.text() == "…" and wait(lambda: not w2.searching, 30) and w2.again.text() == "↻"
      and w2.scanner_line.text() == "HP ScanJet Pro 4500 fn1 ▾" and w2.cfg["device"]["routes"][0]["url"] == one, w2.scanner_line.text())
lines = w2.scanners_found()
check("two scanners of the same model: two lines, told apart by their address", len(lines) == 2 and lines[0][1] != lines[1][1] and all("·" in n for k, u, n in lines)
      and [w2.scanner_in_use(k, u) for k, u, n in lines] == [True, False], str(lines))
w2.use_scanner(*lines[1][:2])
check("the twin chosen: its address, a clean slate", w2.cfg["device"]["routes"][0]["url"] == twin and [w2.scanner_in_use(k, u) for k, u, n in lines] == [False, True], str(w2.cfg["device"]))
stop_one(); stop_twin()
os.environ["READERS_SCANNER_DIRECT"] = ""
w2.quitting = True; w2.close()
w.cfg = rs.load_config(); w.cfg.pop("device", None)
w.find_scanner(); wait(lambda: not w.searching and w.cfg.get("device"), 20)

# ---- 8. the look of the app -----------------------------------------------------------------
w.open_doc(doc1); wait(lambda: all(p.image is not None for p in w.pages.pictures), 10)
w.toggle_theme(); wait(lambda: all(p.image is not None for p in w.pages.pictures), 10)
shot(w, "13-dark")
check("Ctrl+T: black on white, then white on black, then lavender", w.theme == "DARK" and w.cfg["theme"] == "DARK" and w.cfg["dark"] is True and rs.next_theme("DARK") == "LAVANDE", w.theme)
w.toggle_theme(); settle(300)
check("a palette: the chosen row is filled with its accent", w.theme == "LAVANDE" and w.delegate.accent.name() == "#b8a4ff" and w.cfg["dark"] is True, w.delegate.accent.name())
check("a palette: the rows are cards in its tile colour, the sheet has them too", w.delegate.tiles is True and w.delegate.tile.name() == "#3b3352" and w.delegate.press.name() == "#5a4f78" and "border-radius" in w.styleSheet() and w.delegate.sizeHint(None, w.list.model().index(0, 0)).height() > 0, w.styleSheet()[:80])
shot(w, "13b-lavender")
w.set_theme("LIGHT")
check("an ink: no cards, no rounded corners, exactly as before", w.delegate.tiles is False and "border-radius" not in w.styleSheet() and rs.palette("DARK")[4:] == ("#000000", "#000000", "#000000", False))
check("an old config with « dark » alone still means the ink it said", rs.theme_of({"dark": True}) == "DARK" and rs.theme_of({"dark": False}) == "LIGHT" and rs.theme_of({}) == "LIGHT" and rs.theme_of({"theme": "NATURE"}) == "NATURE")
dlg = rs.SettingsDialog(w); dlg.show(); settle(300)
dlg.grab().save(f"{SHOTS}/14-settings.png")
dlg.look_again()
check("settings: « look again » lists the scanner", wait(lambda: dlg.again.isEnabled(), 20) and dlg.scanner.count() == 1 and "ScanJet" in dlg.scanner.currentText(), dlg.scanner.currentText())
dlg.close()

# ---- 8b. with the phone (when wsgidav is there to play the server) ----------------------------
WSGIDAV = os.environ.get("WSGIDAV") or shutil.which("wsgidav")
server = None
if WSGIDAV:
    import socket
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0)); PORT = so.getsockname()[1]
    os.makedirs(TMP + "/dav")
    with open(TMP + "/dav.yaml", "w") as f:
        f.write(f'host: 127.0.0.1\nport: {PORT}\nprovider_mapping:\n  "/": "{TMP}/dav"\nhttp_authenticator:\n  domain_controller: null\n  accept_basic: true\n'
                '  accept_digest: false\n  default_to_digest: false\nsimple_dc:\n  user_mapping:\n    "*":\n      "test":\n        password: "x"\nverbose: 1\nlogging:\n  enable: false\n')
    server = subprocess.Popen([WSGIDAV, "--config", TMP + "/dav.yaml"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _i in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), 0.2).close(); break
        except OSError:
            time.sleep(0.1)
    cfg = {"server": f"http://127.0.0.1:{PORT}", "folder": "Scans", "username": "test", "password": "x"}
    # the phone: another store, which scanned a letter into a folder this computer does not have
    phone = rs.Store(TMP + "/phone"); read = []
    pq = rs.ReadQueue(phone, rs.Reader(rs.DATA_DIR), on_done=read.append)
    pid, page = rs.new_id(), rs.new_id()[:8]
    os.makedirs(phone.dir(pid)); shutil.copyfile(PAGES + "/vertrag.jpg", phone.src_file(pid, page))
    phone.add_folder("Wohnung")
    phone.put({"id": pid, "created": rs.now_ms(), "modified": rs.now_ms(), "name": None, "named": False, "folder": "Wohnung", "lang": "deu",
               "pages": [{"id": page, "rotation": 0, "look": "original"}], "ocr": rs.PENDING, "rev": 0, "readBy": "", "remote": False, "pageCount": 0})
    pq.enqueue(pid); wait(lambda: pid in read, 240)
    rs.sync_run(phone, cfg, lambda d: phone.pdf_file(d["id"]), 20)
    before = w.store.count()
    local = w.cfg.get("local_folder", "")
    w.cfg.update(cfg, local_folder=""); w.sync()
    check("the account set: what the phone scanned is in the list, its folder too; what was scanned here went up", wait(lambda: not w.syncing and w.store.get(pid) is not None, 60)
          and "Wohnung" in w.store.folder_names() and w.store.count() == before + 1 and "↓" in w.status.text() and "↑" in w.status.text(), w.status.text())
    check("the PDFs are on the server under their dated names", sum(f.endswith(".pdf") for _r, _d, fs in os.walk(TMP + "/dav/Scans") for f in fs) == before + 1)
    check("not downloaded until it is opened", not w.store.has_pdf(pid))
    w.open_doc(pid)
    check("opened: its PDF comes down and its page shows", wait(lambda: w.store.has_pdf(pid) and len(w.pages.pictures) == 1 and w.pages.pictures[0].image is not None, 30))
    shot(w, "15-from-the-phone")
    w.find.setText("nebenkosten"); settle(500)
    check("and its words are found like the others'", w.list.count() >= 1 and any(w.list.item(i).data(QtCore.Qt.UserRole) == pid for i in range(w.list.count())),
          str([w.list.item(i).data(QtCore.Qt.UserRole) for i in range(w.list.count())]))
    w.find.setText(""); settle(300)
    phone_name = rs.title_of(w.store.get(pid))
    w.store.rename(pid, "Mietvertrag"); w.sync()
    wait(lambda: not w.syncing, 30)
    rs.sync_run(phone, cfg, lambda d: phone.pdf_file(d["id"]), 20)
    check("renamed here: the phone has the new name", phone.get(pid)["name"] == "Mietvertrag" and phone.get(pid)["named"], f"{phone_name} → {phone.get(pid)['name']}")
    # the folder on this computer (Linux: « Scans » in the documents folder, by itself)
    if sys.platform.startswith("linux"):
        check("Linux: the folder on this computer is « Scans » in the documents folder", local == TMP + "/Documents/Scans", local)
    local = local or TMP + "/Documents/Scans"

    def files(root):
        return sorted(os.path.relpath(os.path.join(r, f), root).replace("\\", "/") for r, _d, fs in os.walk(root) for f in fs if not r.replace("\\", "/").startswith(root + "/.readers-scanner"))

    # a second document from the phone, never opened here
    pid2, page2 = rs.new_id(), rs.new_id()[:8]
    os.makedirs(phone.dir(pid2)); shutil.copyfile(PAGES + "/vertrag.jpg", phone.src_file(pid2, page2))
    phone.put({"id": pid2, "created": rs.now_ms() + 120000, "modified": rs.now_ms(), "name": "Nebenkosten", "named": True, "folder": "Wohnung", "lang": "deu",
               "pages": [{"id": page2, "rotation": 0, "look": "original"}], "ocr": rs.PENDING, "rev": 0, "readBy": "", "remote": False, "pageCount": 0})
    pq.enqueue(pid2); wait(lambda: pid2 in read, 240)
    rs.sync_run(phone, cfg, lambda d: phone.pdf_file(d["id"]), 20)
    w.cfg["local_folder"] = local; w.sync()
    check("with a folder on this computer: every PDF is a file in it, named and filed as on the server — the phone's come down by themselves",
          wait(lambda: not w.syncing and not w.fetching and w.store.has_pdf(pid2) and files(local) == files(TMP + "/dav/Scans"), 60) and len(files(local)) == before + 2,
          f"{files(local)} / {files(TMP + '/dav/Scans')}")
    w.store.rename(pid2, "Nebenkosten 2026"); w.store.delete(pid); w.sync()
    check("renamed and deleted in the app: the files follow", wait(lambda: not w.syncing and files(local) == files(TMP + "/dav/Scans"), 60) and len(files(local)) == before + 1
          and any(f.endswith("Nebenkosten 2026.pdf") for f in files(local)), f"{files(local)} / {files(TMP + '/dav/Scans')}")

# ---- 8c. an error nobody caught ------------------------------------------------------------
before = sys.excepthook
sys.excepthook = rs.unexpected
QtCore.QTimer.singleShot(0, lambda: 1 / 0)
settle(300)
sys.excepthook = before
log_file = os.path.join(rs.DATA_DIR, "errors.log")
check("an error nobody caught: written down, said, and the app goes on", os.path.exists(log_file) and "ZeroDivisionError" in open(log_file, encoding="utf-8").read()
      and w.status.text() == _("an error — see errors.log") and w.isVisible(), w.status.text())
w.trouble = ""; w.update_status()

# ---- 9. leaving ------------------------------------------------------------------------------
scanner(feeder=["facture-1.jpg", "facture-2.jpg"])
click(w.scan_button)
wait(lambda: w.stack.currentWidget() is w.review and w.session and len(w.session["pages"]) == 2, 30)
QtTest.QTest.keyClick(w.review.name, QtCore.Qt.Key_Return)
doc5 = w.current
quit_called = []
QtWidgets.QApplication.quit = staticmethod(lambda: quit_called.append(1))
w.close()
check("closing right after filing: the window goes, the reading is finished first", not w.isVisible() and wait(lambda: bool(quit_called), 90) and rs.Store(rs.DATA_DIR + "/scans").get(doc5)["ocr"] == rs.DONE)
if server:
    check("and sent: its PDF is on the server before the app leaves", any(rs.file_name_of(rs.Store(rs.DATA_DIR + "/scans").get(doc5)) in fs for _r, _d, fs in os.walk(TMP + "/dav/Scans")))
    server.terminate()
else:
    print("skip the phone's part: wsgidav not found (pip install wsgidav cheroot, or WSGIDAV=…)")

print()
print("FAILED: " + ", ".join(failed) if failed else "all window tests passed")
print("screenshots in", SHOTS)
if not failed:
    shutil.rmtree(TMP, ignore_errors=True)
os._exit(1 if failed else 0)
