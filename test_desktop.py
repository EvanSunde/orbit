"""Qt integration checks. Run with QT_QPA_PLATFORM=offscreen on headless builds."""

import os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from orbit import QApplication, Desktop, QSystemTrayIcon, QIcon, Window, Orbit
    from PySide6.QtWidgets import QWidget
except ImportError:
    QApplication = None


@unittest.skipUnless(QApplication, "Qt desktop dependencies unavailable")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.core = Orbit(Path(self.temp.name))
        self.core.save(online=False)
        self.core.add("one", "Test & Play", "/bin/sleep")
        self.core.edit(1, args="1.2", favorite=True)
        self.window = QWidget()
        self.window.setWindowIcon(QIcon(str(Path(__file__).with_name("orbit.svg"))))
        self.window.show()
        self.tray = patch.object(
            QSystemTrayIcon, "isSystemTrayAvailable", return_value=True
        )
        self.available = self.tray.start()
        self.desktop = Desktop(self.app, self.window, self.core)
        self.desktop.heartbeat.stop()

    def tearDown(self):
        self.tray.stop()
        self.desktop.tray.hide()
        self.window.hide()
        self.window.deleteLater()
        self.app.processEvents()
        self.core.db.close()
        self.temp.cleanup()

    def test_menu_launch_and_drain(self):
        d = self.desktop
        d.close_window()
        self.assertFalse(self.window.isVisible())
        d.populate()
        menu = next(a.menu() for a in d.menu.actions() if a.text() == "Favorites")
        menu.actions()[0].trigger()
        self.assertIn("runtime", self.core.jobs)
        d.request_quit()
        self.assertTrue(self.core.closing)
        self.assertFalse(d.finished)
        with self.assertRaises(ValueError):
            self.core.play(1)
        d.cancel_quit()
        self.assertFalse(self.core.closing)
        d.request_quit()
        deadline = time.monotonic() + 5
        while self.core.jobs and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertFalse(self.core.jobs)
        self.assertGreaterEqual(self.core.snapshot()["sessions"][0][2], 1)
        d.populate()
        self.assertIn("Recently played", [a.text() for a in d.menu.actions()])
        d.service()
        self.assertTrue(d.finished)

    def test_visibility_and_fallback(self):
        d = self.desktop
        d.close_window()
        d.activate(QSystemTrayIcon.Trigger)
        self.assertTrue(self.window.isVisible())
        d.close_window()
        self.available.return_value = False
        d.service()
        self.assertTrue(self.window.isVisible())
        d.close_window()
        self.assertTrue(d.finished)

    def test_excluded_and_hidden(self):
        self.core.add("two", "Hidden", "/bin/false")
        self.core.edit(2, hidden=True)
        self.core.save(excluded=["/bin/sleep"])
        self.assertFalse(self.core.tray_games()[0])
        with self.assertRaises(ValueError):
            self.core.play(2)
        self.core.save(closeToTray=False)
        self.desktop.close_window()
        self.assertTrue(self.desktop.finished)

    def test_active_backup_blocks_exit(self):
        from threading import Event

        blocked = Event()
        self.core.task("runtime", "Backing up", lambda: blocked.wait(3) and None)
        self.desktop.request_quit()
        self.assertFalse(self.desktop.finished)
        blocked.set()
        deadline = time.monotonic() + 4
        while self.core.jobs and time.monotonic() < deadline:
            time.sleep(0.01)
        self.desktop.service()
        self.assertTrue(self.desktop.finished)

    def test_local_wakeup(self):
        from PySide6.QtNetwork import QLocalSocket

        name = str(self.core.base / "instance")
        d = self.desktop
        d.connect_instance(name)
        d.close_window()
        client = QLocalSocket()
        client.connectToServer(name)
        self.assertTrue(client.waitForConnected(1000))
        self.app.processEvents()
        self.assertTrue(self.window.isVisible())
        d.server.close()
