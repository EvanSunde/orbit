import io, os, time, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from engine import Orbit, release, install


class Library(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = Orbit(self.root / "data")
        self.addCleanup(self.app.db.close)

    def test_discovery_and_saved_edits(self):
        games = self.root / "Games"
        d = games / "Night Sky" / "bin"
        d.mkdir(parents=True)
        for f in ["NightSky.exe", "setup.exe", "crashreporter.exe", "launcher.exe"]:
            (d / f).touch()
        (games / "Other.AppImage").touch()
        self.app.save(roots=[str(games)])
        self.app.scan()
        self.assertEqual(
            {Path(g["path"]).name for g in self.app.games()},
            {"NightSky.exe", "Other.AppImage"},
        )
        self.app.edit(1, title="My edit", hidden=True)
        self.app.scan()
        other = Orbit(self.app.base)
        self.addCleanup(other.db.close)
        self.assertEqual(len(other.games()), 2)
        self.assertTrue(other.games()[0]["hidden"])
        self.assertEqual(other.games()[0]["title"], "My edit")

    def test_shared_and_isolated(self):
        runner = self.app.runners / "GE-test"
        runner.mkdir()
        proton = runner / "proton"
        proton.touch()
        proton.chmod(0o755)
        self.app.select(str(runner))
        fake = self.root / "umu-run"
        fake.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$WINEPREFIX" "$PROTONPATH" "$1" "$2"\n'
        )
        fake.chmod(0o755)
        with patch.dict(os.environ, PATH=str(self.root) + ":" + os.environ["PATH"]):
            for i in range(1, 4):
                p = self.root / f"Game {i}.exe"
                p.touch()
                g = dict(id=i, path=str(p), args='"one argument"', isolated=i == 3)
                self.app.run(g)
                lines = (self.app.base / f"logs/game-{i}.log").read_text().splitlines()
                prefix = self.app.shared if i < 3 else self.app.base / "prefixes/3"
                self.assertEqual(
                    lines, [str(prefix), str(runner), str(p), "one argument"]
                )

    def test_artwork_fallback(self):
        info = dict(
            steam="1",
            image="https://shared.akamai.steamstatic.com/header.jpg",
            shots=["https://example.org/no"],
        )

        def get(url):
            if "header.jpg" in url:
                return io.BytesIO(b"\xff\xd8image")
            raise OSError("unavailable")

        with patch("engine.fetch", side_effect=get):
            self.app.cache_media(info)
        self.assertTrue(info["art"].endswith("1-header.jpg"))
        self.assertEqual(info["shots"], [])
        self.assertFalse(info["logo"])

    def test_existing_library_art_upgrade(self):
        self.app.add("sample", "Custom name", "/game.exe")
        self.app.edit(1, steam="100", art="file:///custom.jpg", matched=True)
        self.app.save(online=True)
        with patch(
            "engine.metadata",
            return_value=dict(steam="100", title="Online name", image="", shots=[]),
        ), patch("engine.fetch", side_effect=OSError()), patch("engine.time.sleep"):
            self.app.bulk()
        game = self.app.games()[0]
        self.assertEqual(game["mediaVersion"], 1)
        self.assertEqual(game["title"], "Custom name")
        self.assertEqual(game["art"], "file:///custom.jpg")

    def test_exclusions(self):
        root = self.root / "games"
        for name in ("A", "B"):
            (root / name).mkdir(parents=True)
            (root / name / "play.exe").touch()
        self.app.save(roots=[str(root)], excluded=[str(root / "B")])
        self.app.scan()
        self.assertEqual([g["title"] for g in self.app.games()], ["A"])
        self.app.save(excluded=[])
        self.app.scan()
        self.assertEqual(len(self.app.games()), 2)

    def test_save_zip(self):
        import zipfile

        game = self.root / "Sample"
        saves = game / "Saves"
        saves.mkdir(parents=True)
        (saves / "profile").write_text("saved")
        (saves / "outside").symlink_to(self.app.base / "library.db")
        self.app.add("1", "Test", str(game / "game.exe"))
        self.app.backup_saves(1)
        with zipfile.ZipFile(
            self.app.base / "save-backups/1" / self.app.get(1)["lastBackup"]
        ) as f:
            self.assertEqual(f.namelist(), ["profile"])
            self.assertEqual(f.read("profile"), b"saved")

    def test_editions(self):
        from engine import match_choice

        items = [
            dict(title="Game", released="2001"),
            dict(title="Game", released="2023"),
        ]
        self.assertIsNone(match_choice("Game", items))
        self.assertEqual(match_choice("Game (2023)", items), items[1])

    def test_recover_failed_legacy_match_and_undo(self):
        from engine import pending

        self.app.add("sample", "Unmatched", "/sample.exe")
        self.app.edit(1, matched=True, priorSeconds=200)
        self.assertTrue(pending(self.app.get(1)))
        with patch(
            "engine.enrich",
            return_value=dict(
                title="Matched", genre="RPG, Action", steam="1", image="", shots=[]
            ),
        ), patch("engine.fetch", side_effect=OSError()):
            self.app.refresh(1, manual=True, choice=dict(steam="1"))
        self.assertEqual(self.app.get(1)["title"], "Matched")
        self.app.undo(1)
        self.assertEqual(self.app.get(1)["title"], "Unmatched")
        self.assertEqual(self.app.get(1)["priorSeconds"], 200)
        self.assertFalse(pending(self.app.get(1)))

    def test_timer(self):
        self.app.run(dict(id=1, path="/bin/sleep", args="1"))
        self.assertGreaterEqual(self.app.snapshot()["sessions"][0][2], 1)

    def test_backup_and_restore(self):
        p = self.app.shared
        p.mkdir()
        (p / "pfx").symlink_to(".")
        (p / "system.reg").write_text("old")
        self.app.backup()
        (p / "system.reg").write_text("new")
        self.app.restore(self.app.snapshot()["backups"][0])
        self.assertEqual((p / "system.reg").read_text(), "old")
        self.assertTrue((p / "pfx").is_symlink())
        self.assertEqual(len(self.app.snapshot()["backups"]), 2)

    def test_avoid_bad_release(self):
        r = dict(
            tag_name="GE-Proton9-1",
            name="Stable",
            prerelease=False,
            draft=False,
            assets=[dict(name="GE-Proton9-1-x86_64.tar.gz", digest="sha256:abc")],
        )
        with patch(
            "engine.api",
            return_value=[
                r
                | dict(
                    name="Bugged, do not use",
                    assets=[dict(name="GE-Proton9-1.tar.gz", digest="sha256:bad")],
                ),
                r,
            ],
        ):
            self.assertEqual(release()[1]["digest"], "sha256:abc")

    def test_integrity(self):
        with patch(
            "engine.fetch", return_value=io.BytesIO(b"bad")
        ), self.assertRaisesRegex(ValueError, "checksum"):
            install(
                self.app.runners,
                "test",
                dict(size=3, digest="sha256:incorrect", browser_download_url=""),
                lambda s: None,
            )
        self.assertFalse(list(self.app.runners.iterdir()))


if __name__ == "__main__":
    unittest.main()
