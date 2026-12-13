import fcntl, sys, signal, shutil, hashlib
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QSystemTrayIcon, QMenu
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
            elif a == "search":
                core.task("lookup", "Finding editions", core.refresh, x[0], x[1], True)
            elif a == "pick":
                i, n = x
                item = (
                    core.get(i)["candidates"][n] if isinstance(n, int) else {"steam": n}
                )
                core.task("lookup", "Loading artwork", core.refresh, i, "", True, item)
            elif a == "undo":
                core.undo(x)
            elif a == "exclude":
                folder = QFileDialog.getExistingDirectory(
                    window, "Exclude folder from Orbit"
                )
                if folder:
                    core.save(excluded=sorted(set(core.cfg["excluded"] + [folder])))
            elif a in ("saves", "chooseSaves", "saveBackup"):
                folder = core.save_folder(core.get(x))
                if a == "chooseSaves" or not folder or not folder.is_dir():
                    path = QFileDialog.getExistingDirectory(
                        window, "Select this game's save folder"
                    )
                    if not path:
                        return ""
                    core.edit(x, saveDir=path)
                    folder = core.save_folder(core.get(x))
                if a == "saveBackup":
                    core.task("runtime", "Backing up saves", core.backup_saves, x)
                elif a == "saves":
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
                else:
                    core.notify("Saved location · " + str(folder))
            elif a == "play":
                core.play(x)
            elif a == "quit":
                window.desktop.request_quit()
            elif a == "cancelQuit":
                window.desktop.cancel_quit()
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
        if not hasattr(self, "desktop") or self.desktop.finished:
            return super().closeEvent(event)
        event.ignore()
        self.desktop.close_window()


class Desktop(QObject):
    """Keep the library, tray and active session in one application lifetime."""

    def __init__(self, app, window, core):
        super().__init__(window)
        self.app, self.window, self.core = app, window, core
        window.desktop = self
        app.setQuitOnLastWindowClosed(False)
        self.tray = QSystemTrayIcon(window.windowIcon(), self)
        self.menu = QMenu(window)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.activate)
        self.tray.messageClicked.connect(self.restore)
        self.menu.aboutToShow.connect(self.populate)
        self.signature = None
        self.exit_signal = False
        self.finished = False
        self.was_hidden = False
        self.quit_key = QShortcut(QKeySequence("Ctrl+Q"), window)
        self.quit_key.activated.connect(self.request_quit)
        self.heartbeat = QTimer(self)
        self.heartbeat.timeout.connect(self.service)
        self.heartbeat.start(250)
        self.service()

    def activate(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.restore()

    def restore(self):
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def close_window(self):
        if (
            self.core.tray_available
            and QSystemTrayIcon.isSystemTrayAvailable()
            and self.core.cfg["closeToTray"]
        ):
            self.window.hide()
            if not self.was_hidden:
                self.was_hidden = True
                self.tray.showMessage(
                    "Orbit is in the tray",
                    "Right-click to launch a game or quit Orbit.",
                )
        else:
            self.request_quit()

    def request_quit(self):
        self.core.set_closing(True)
        if self.core.jobs:
            if self.core.tray_available and not self.window.isVisible():
                self.tray.showMessage(
                    "Orbit will quit when idle", "You can cancel from the tray menu."
                )
            else:
                self.restore()
        self.service()

    def cancel_quit(self):
        self.core.set_closing(False)
        self.service()

    def launch(self, i):
        try:
            g = self.core.get(i)
            if (
                g["path"].lower().endswith(".exe")
                and not self.core.jobs.get("runtime")
                and (
                    not shutil.which("umu-run")
                    or (g.get("runner") or self.core.cfg["runner"])
                    not in self.core.versions()
                )
            ):
                self.restore()
                self.window.page().runJavaScript(
                    f"if(typeof state!=='undefined' && state){{if(dialog.open)dialog.close();choose({i});setup()}}"
                )
                self.core.notify("Choose a Proton runner before playing " + g["title"])
                return
            self.core.play(i)
            self.core.save(selected=i)
            if not self.window.isVisible():
                self.tray.showMessage("Launching", g["title"])
        except Exception as e:
            self.core.notify(str(e))
            self.restore()

    def populate(self):
        games, recent = self.core.tray_games()
        status = self.core.jobs.get("runtime", "")
        closing = self.core.closing
        signature = (games, recent, status, closing, self.window.isVisible())
        if self.signature == signature:
            return
        self.signature = signature
        menu = self.menu
        for action in menu.actions():
            if action.menu():
                action.menu().deleteLater()
        menu.clear()
        menu.addAction("Open Orbit", self.restore)
        if self.window.isVisible():
            menu.addAction("Hide window", self.window.hide)
        if status:
            menu.addAction(
                ("Playing · " if self.core.playing else "") + status.replace("&", "&&")
            ).setEnabled(False)
        menu.addSeparator()

        def add(parent, row):
            i, title, _ = row
            item = parent.addAction(title.replace("&", "&&"))
            item.setEnabled(not status and not closing)
            item.triggered.connect(
                lambda checked=False, game_id=i: self.launch(game_id)
            )

        if games:
            by_id = {row[0]: row for row in games}
            quick = [by_id[i] for i in recent if i in by_id][:5]
            if quick:
                menu.addAction("Recently played").setEnabled(False)
                for row in quick:
                    add(menu, row)
                menu.addSeparator()
            else:
                menu.addAction("Quick launch").setEnabled(False)
                for row in sorted(games, key=lambda row: not row[2])[:5]:
                    add(menu, row)
                menu.addSeparator()
            favorites = [row for row in games if row[2]]
            if favorites:
                sub = menu.addMenu("Favorites")
                for row in favorites:
                    add(sub, row)
            sub = menu.addMenu("All games")
            for row in games:
                add(sub, row)
        else:
            menu.addAction("Add games in Orbit…", self.restore)
        menu.addSeparator()
        if closing:
            menu.addAction("Cancel pending quit", self.cancel_quit)
        else:
            menu.addAction(
                "Quit after current task" if status else "Quit Orbit", self.request_quit
            )

    def service(self):
        if self.finished:
            return
        if self.exit_signal:
            self.exit_signal = False
            self.core.set_closing(True)
        if self.core.closing and not self.core.jobs:
            self.finished = True
            self.heartbeat.stop()
            self.tray.hide()
            self.app.exit(0)
            return
        available = QSystemTrayIcon.isSystemTrayAvailable()
        if self.core.tray_available != available:
            self.core.tray_available = available
            if available:
                self.populate()
                self.tray.show()
            else:
                self.tray.hide()
                if not self.window.isVisible():
                    self.restore()
        if not available:
            self.core.launch_error = None
            return
        status = self.core.jobs.get("runtime", "")
        tooltip = (
            "Orbit"
            + (" · " + status if status else "")
            + (" · Quit pending" if self.core.closing else "")
        )
        if tooltip != self.tray.toolTip():
            self.tray.setToolTip(tooltip)
        revision = (self.core.tray_revision, self.window.isVisible())
        if not self.menu.isVisible() and revision != getattr(self, "seen", None):
            self.seen = revision
            self.populate()
        if self.core.launch_error:
            error, self.core.launch_error = self.core.launch_error, None
            if not self.window.isVisible():
                self.tray.showMessage("Orbit", error, QSystemTrayIcon.Warning)
                self.restore()
                self.core.notify(error)

    def connect_instance(self, name):
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(name)
        if not self.server.listen(name):
            return

        def wake():
            while self.server.hasPendingConnections():
                self.server.nextPendingConnection().deleteLater()
                self.restore()

        self.server.newConnection.connect(wake)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    base = (
        Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "orbit"
    )
    base.mkdir(parents=True, exist_ok=True)
    socket_name = (
        "orbit-" + hashlib.sha256(str(base.resolve()).encode()).hexdigest()[:24]
    )
    lock = (base / "orbit.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        client = QLocalSocket()
        client.connectToServer(socket_name)
        if not client.waitForConnected(1000):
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
    from controller import Gamepad

    try:
        pad = Gamepad()

        def read_pad():
            action = pad.read(
                window.isActiveWindow()
                and not core.playing
                and not QApplication.activeModalWidget()
            )
            if action:
                window.page().runJavaScript(
                    "window.orbitPad?.(" + json.dumps(action) + ")"
                )

        pad_timer = QTimer()
        pad_timer.timeout.connect(read_pad)
        pad_timer.start(30)
    except OSError as e:
        core.notify(str(e))
    desktop = Desktop(app, window, core)
    desktop.connect_instance(socket_name)

    def quit_signal(*_):
        desktop.exit_signal = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, quit_signal)
    window.show()
    app.exec()
    timer.stop()
    core.set_closing(True)
    if not core.jobs:
        core.db.close()
    desktop.server.close()
