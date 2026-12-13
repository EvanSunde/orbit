import fcntl, sys
from engine import Orbit, os, Path, json
from PySide6.QtCore import QObject, Slot, QUrl, QTimer
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebChannel import QWebChannel

here = Path(__file__).resolve().parent


class Bridge(QObject):
    @Slot(str, result=str)
    def call(self, payload):
        try:
            a, x = json.loads(payload)
            if a == "poll":
                return json.dumps(core.snapshot())
            if a == "config":
                core.save(**x)
                core.tick()
            elif a == "root":
                directory = QFileDialog.getExistingDirectory(
                    window, "Select a folder containing game directories"
                )
                if directory and directory not in core.cfg["roots"]:
                    core.save(roots=core.cfg["roots"] + [directory])
                    core.task("scan", "Scanning", core.scan, True)
            elif a in ("add", "exe", "art", "installer"):
                p = QFileDialog.getOpenFileName(
                    window,
                    "Choose a file",
                    "",
                    (
                        "Pictures (*.jpg *.jpeg *.png *.webp)"
                        if a == "art"
                        else "All files (*)"
                    ),
                )[0]
                if not p:
                    return ""
                if a == "add":
                    if not core.add(p, Path(p).stem, p):
                        core.notify("Already in library · check hidden games")
                elif a == "installer":
                    core.task("runtime", "Running installer", core.run, {}, [p])
                else:
                    return Path(p).as_uri() if a == "art" else p
            elif a == "open":
                folder = core.base / x
                if folder.is_dir():
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
                else:
                    core.notify("Folder does not exist yet")
            elif a == "edit":
                core.edit(x.pop("id"), **x)
            elif a == "vulkan":
                core.task("gpu", "Checking Vulkan", core.vulkan)
            elif a == "scan":
                core.task("scan", "Scanning folders", core.scan, True)
            elif a == "match":
                core.task("lookup", "Looking up Steam", core.match, *x)
            elif a == "play":
                core.task(
                    "runtime",
                    "Launching",
                    core.run,
                    next(g for g in core.games() if g["id"] == x),
                )
            elif a == "tool":
                core.task("runtime", "Prefix task", core.run, {}, x)
            elif a == "update":
                core.task("runtime", "Checking GE-Proton", core.update, *x)
            elif a == "runner":
                core.task("runtime", "Switching runner", core.select, x)
                core.save(auto=False)
            elif a == "backup":
                core.task("runtime", "Backing up prefix", core.backup)
            elif a == "restore":
                core.task("runtime", "Restoring prefix", core.restore, x)
        except Exception as e:
            core.notify(str(e))
        return ""


class Window(QWebEngineView):
    def closeEvent(self, event):
        if "runtime" in core.jobs:
            QMessageBox.information(
                self, "Orbit", "Finish the game or runtime task before closing Orbit."
            )
            event.ignore()
        else:
            super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    base = (
        Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "orbit"
    )
    base.mkdir(parents=True, exist_ok=True)
    lock = (base / "orbit.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        QMessageBox.information(None, "Orbit", "Orbit is already running.")
        sys.exit()
    core = Orbit(base)
    window = Window()
    window.setAcceptDrops(False)
    window.setWindowTitle("Orbit")
    window.setWindowIcon(QIcon(str(here / "orbit.svg")))
    window.resize(1280, 820)
    window.setMinimumSize(920, 620)
    channel = QWebChannel(window.page())
    bridge = Bridge()
    channel.registerObject("orbit", bridge)
    window.page().setWebChannel(channel)
    window.load(QUrl.fromLocalFile(str(here / "index.html")))
    timer = QTimer()
    timer.timeout.connect(core.tick)
    timer.start(4000)
    core.tick()
    window.show()
    app.exec()
