import tempfile, unittest, zipfile, os
from pathlib import Path
from unittest.mock import patch
from engine import Orbit
from saves import existing_prefix


class SaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.app = Orbit(self.base / "orbit")
        self.addCleanup(self.app.db.close)
        self.app.save(online=False)
        self.game = self.base / "Hollow Knight"
        self.game.mkdir()
        self.exe = self.game / "game.exe"
        self.exe.touch()
        self.app.add(str(self.game), "Hollow Knight", str(self.exe))

    def make_prefix(self, location):
        prefix = self.base / location
        path = prefix / "drive_c/users/alice/AppData/LocalLow/Team Cherry/Hollow Knight"
        path.mkdir(parents=True)
        (prefix / "system.reg").touch()
        (path / "user1.dat").write_bytes(b"progress")
        (path / "notasave.log").touch()
        return prefix

    def test_prefix_precedence_and_paths(self):
        default = self.make_prefix("default")
        custom = self.make_prefix("compatdata/367520/pfx")
        self.assertEqual(existing_prefix(custom.parent), custom)
        self.app.save(defaultPrefix=str(default))
        self.assertTrue(next(iter(self.app.search_saves(1))).is_relative_to(default))
        self.app.edit(1, prefix=str(custom))
        files = self.app.search_saves(1)
        self.assertEqual(len(files), 1)
        self.assertTrue(next(iter(files)).is_relative_to(custom))
        self.app.edit(1, prefix="", isolated=True)
        self.assertEqual(
            self.app.prefix_for(self.app.get(1)), self.app.base / "prefixes/1"
        )
        self.assertFalse(self.app.search_saves(1))
        with self.assertRaises(ValueError):
            existing_prefix(self.game)

    def test_auto_after_exit(self):
        prefix = self.make_prefix("other prefix")
        self.app.edit(1, prefix=str(prefix))
        runner = self.app.runners / "test"
        runner.mkdir()
        (runner / "proton").touch(mode=0o755)
        self.app.select(str(runner))
        fake = self.base / "umu-run"
        fake.write_text('#!/bin/sh\nprintf "%s" "$WINEPREFIX" > used\n')
        fake.chmod(0o755)
        backups = self.app.base / "save-backups/1"
        with patch.dict(os.environ, PATH=str(self.base) + ":" + os.environ["PATH"]):
            self.app.play_session(self.app.get(1))
            self.assertEqual((self.game / "used").read_text(), str(prefix))
            with zipfile.ZipFile(backups / self.app.get(1)["lastBackup"]) as f:
                self.assertEqual(f.namelist(), ["user1.dat"])
                self.assertEqual(f.read("user1.dat"), b"progress")
            self.app.play_session(self.app.get(1))
            self.assertEqual(len(list(backups.glob("*.zip"))), 1)
            next(prefix.rglob("user1.dat")).write_bytes(b"finished")
            self.app.play_session(self.app.get(1))
            self.assertEqual(len(list(backups.glob("*.zip"))), 2)
            self.app.save(autoSaves=False)
            next(prefix.rglob("user1.dat")).write_bytes(b"other")
            self.app.play_session(self.app.get(1))
            self.assertEqual(len(list(backups.glob("*.zip"))), 2)

    def test_no_backup_after_failed_start(self):
        self.app.db.execute("INSERT INTO sessions(game,start,seconds) VALUES(1,1,1)")
        self.exe.unlink()
        with patch.object(self.app, "backup_saves") as backup:
            with self.assertRaises(ValueError):
                self.app.play_session(self.app.get(1))
            backup.assert_not_called()

    def test_reject_unsafe_override(self):
        for path in (Path.home(), self.base, Path("/")):
            self.app.edit(1, saveDir=str(path))
            with self.assertRaises(ValueError):
                self.app.search_saves(1)

    def test_native_xdg(self):
        path = self.base / "unity3d/Team Cherry/Hollow Knight"
        path.mkdir(parents=True)
        save = path / "user2.dat"
        save.touch()
        self.app.edit(1, path=str(self.game / "native"))
        with patch.dict(os.environ, XDG_CONFIG_HOME=str(self.base)):
            self.assertIn(save, self.app.search_saves(1))

    def test_store_id_wildcard(self):
        self.app.edit(1, title="Custom", steam="1245620")
        root = self.app.shared / "drive_c/users/steamuser/AppData/Roaming/EldenRing"
        for i in ("123", "456"):
            (root / i).mkdir(parents=True)
            (root / i / "ER0000.sl2").touch()
        self.app.backup_saves(1)
        with zipfile.ZipFile(
            self.app.base / "save-backups/1" / self.app.get(1)["lastBackup"]
        ) as f:
            self.assertIn("Orbit-locations.json", f.namelist())
            self.assertEqual(len(f.namelist()), 3)

    def test_ui_cache(self):
        self.assertTrue(self.app.ui_state())
        self.assertFalse(self.app.ui_state())
        self.app.edit(1, favorite=True)
        self.assertTrue(self.app.ui_state())

    def test_offline_lookup_acceleration(self):
        with patch(
            "engine.lookup", side_effect=AssertionError("unnecessary search")
        ), patch(
            "engine.steam_details",
            return_value=dict(
                title="Hollow Knight", steam="367520", image="", shots=[]
            ),
        ), patch(
            "engine.fetch", side_effect=OSError()
        ):
            self.app.refresh(1)
        self.assertEqual(self.app.get(1).get("steam"), "367520")
