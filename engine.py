from concurrent.futures import ThreadPoolExecutor
import os, re, shlex, shutil, sqlite3, json, time, hashlib, subprocess, tarfile, tempfile, threading
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode


def fetch(url):
    return urlopen(
        Request(url, headers={"User-Agent": "Orbit-Launcher/0.1"}), timeout=25
    )


def api(url):
    with fetch(url) as response:
        return json.load(response)


def normal(s):
    return "".join(x for x in s.casefold() if x.isalnum())


def release():
    for r in api(
        "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases?per_page=10"
    ):
        tag = r["tag_name"]
        if r["prerelease"] or r["draft"] or not re.fullmatch(r"GE-Proton\d+-\d+", tag):
            continue
        if re.search(
            r"bugged|broken|do not use|withdrawn|revoked", r["name"] or "", re.I
        ):
            continue
        for a in r["assets"]:
            if a["name"] in (tag + "-x86_64.tar.gz", tag + ".tar.gz") and (
                a.get("digest") or ""
            ).startswith("sha256:"):
                return tag, a
    raise ValueError("No verified stable x86-64 release found.")


def install(folder, tag, a, status):
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        archive = Path(tmp) / "download"
        h = hashlib.sha256()
        with fetch(a["browser_download_url"]) as source, archive.open("wb") as out:
            while chunk := source.read(1024**2):
                h.update(chunk)
                out.write(chunk)
                status(f'Downloading {tag} · {out.tell()*100//a["size"]}%')
        if "sha256:" + h.hexdigest() != a["digest"]:
            raise ValueError("GE-Proton checksum mismatch")
        status("Unpacking " + tag)
        with tarfile.open(archive) as t:
            t.extractall(tmp, filter="data")
        found = [p.parent for p in Path(tmp).glob("*/proton") if os.access(p, os.X_OK)]
        if len(found) != 1:
            raise ValueError("Unexpected Proton archive layout")
        found[0].rename(folder / tag)


def candidate(p):
    name = p.name.lower()
    if re.search(
        r"^(setup|install|unins|redist|vcredist|vc_redist|vc_runtime|dxsetup|dotnet|unitycrash|crash|ue4prereq|ueprereq|easyanticheat|updater|dxwebsetup|reporter|benchmark|config|wine|start_protected_game)",
        name,
    ):
        return False
    if name.endswith((".sh", ".bin")):
        return os.access(p, os.X_OK)
    if name.endswith((".exe", ".appimage", ".x86_64", ".x86")):
        return True
    if not p.suffix and p.is_file() and not p.is_symlink() and os.access(p, os.X_OK):
        try:
            with p.open("rb") as f:
                return f.read(4) == b"\x7fELF"
        except OSError:
            pass
    return False


def discover(root):
    groups = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [
            x
            for x in dirs
            if not x.startswith(".")
            and x.lower()
            not in {
                "drive_c",
                "dosdevices",
                "_commonredist",
                "redist",
                "support",
                "installer",
                "engine",
                "__installer",
                "compatdata",
                "node_modules",
                "directx",
                "prerequisites",
            }
        ]
        for name in files:
            p = Path(d) / name
            if (
                name.startswith(".")
                or not candidate(p)
                or p.is_symlink()
                or not p.is_file()
            ):
                continue
            rel = p.relative_to(root)
            key = rel.parts[0]
            title = key if len(rel.parts) > 1 else p.stem
            score = (
                (normal(title) == normal(p.stem)) * 50
                + ("shipping" in name.lower()) * 30
                - ("launcher" in name.lower()) * 15
                - len(rel.parts)
                + (p.suffix.lower() in (".exe", ".appimage", ".x86_64")) * 8
            )
            groups.setdefault(key, []).append((score, str(p), title.replace("_", " ")))
    for key, values in groups.items():
        _, path, title = max(values)
        yield str(root / key), title, path


def metadata(title, appid=""):
    base = "https://store.steampowered.com/api/"
    if not appid:
        items = api(
            base + "storesearch/?" + urlencode(dict(term=title, l="english", cc="US"))
        )["items"]
        appid = next(
            (str(i["id"]) for i in items if normal(i["name"]) == normal(title)), None
        )
        if not appid:
            return {}
    if not appid.isdigit():
        raise ValueError("Enter a numeric Steam app ID")
    item = api(base + "appdetails?appids=" + appid + "&l=english&cc=US")[appid]
    if not item["success"]:
        return {}
    data = item["data"]
    return dict(
        title=data["name"],
        steam=appid,
        genre=", ".join(x["description"] for x in data.get("genres", [])),
        description=data.get("short_description", ""),
        developer=", ".join(data.get("developers", [])),
        released=data.get("release_date", {}).get("date", ""),
        image=data.get("header_image", ""),
        shots=[x["path_thumbnail"] for x in data.get("screenshots", [])[:4]],
    )


class Orbit:
    def __init__(self, base):
        self.base = base
        for name in ("runners", "prefixes", "backups", "art", "logs"):
            (base / name).mkdir(exist_ok=True, parents=True)
        self.shared = base / "prefixes/shared"
        self.runners = base / "runners"
        self.lock = threading.RLock()
        self.db = sqlite3.connect(
            base / "library.db", check_same_thread=False, isolation_level=None
        )
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, location TEXT UNIQUE, data TEXT);
        CREATE TABLE IF NOT EXISTS prefs(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY,game INTEGER,start INTEGER,seconds INTEGER);
        """)
        self.cfg = dict(
            roots=[],
            runner="",
            auto=False,
            watch=True,
            online=False,
            setup=False,
            latest="",
            checked=0,
            backup=True,
        )
        self.cfg.update(
            {k: json.loads(v) for k, v in self.db.execute("SELECT * FROM prefs")}
        )
        self.jobs = {}
        self.messages = []
        self.playing = None
        self.scanned = 0
        self.attempt = 0
        self.gpu = ""

    def save(self, **values):
        with self.lock:
            for k, v in values.items():
                self.db.execute("REPLACE INTO prefs VALUES (?,?)", (k, json.dumps(v)))
                self.cfg[k] = v

    def notify(self, message):
        with self.lock:
            self.messages.append(message)
            with (self.base / "logs/orbit.log").open("a") as f:
                print(time.ctime(), message, file=f)

    def task(self, key, label, fn, *args):
        with self.lock:
            if key in self.jobs:
                raise ValueError("Already busy · " + self.jobs[key])
            self.jobs[key] = label

        def run():
            try:
                msg = fn(*args)
                if msg:
                    self.notify(msg)
            except Exception as e:
                self.notify(f"{label} failed · {e}")
            finally:
                with self.lock:
                    self.jobs.pop(key)
                    if key == "runtime":
                        self.playing = None

        threading.Thread(target=run, daemon=True).start()

    def games(self):
        with self.lock:
            return [
                dict(json.loads(data), id=i)
                for i, data in self.db.execute("SELECT id,data FROM games")
            ]

    def edit(self, i, **fields):
        with self.lock:
            data = json.loads(
                self.db.execute("SELECT data FROM games WHERE id=?", (i,)).fetchone()[0]
            )
            self.db.execute(
                "UPDATE games SET data=? WHERE id=?", (json.dumps(data | fields), i)
            )

    def add(self, location, title, path):
        with self.lock:
            if self.db.execute(
                "SELECT 1 FROM games WHERE location=? OR json_extract(data,'$.path')=? LIMIT 1",
                (location, path),
            ).fetchone():
                return 0
            data = dict(
                path=path,
                title=title,
                genre="",
                added=int(time.time()),
                favorite=False,
                hidden=False,
            )
            return self.db.execute(
                "INSERT OR IGNORE INTO games(location,data) VALUES (?,?)",
                (location, json.dumps(data)),
            ).rowcount

    def scan(self, manual=False):
        count = 0
        for root in self.cfg["roots"]:
            for entry in discover(Path(root)):
                count += self.add(*entry)
        if manual or count:
            return f"Scan complete · {count} new games"

    def cache_media(self, info):
        appid = info["steam"]
        base = "https://cdn.cloudflare.steamstatic.com/steam/apps/" + appid + "/"
        urls = {
            "art": base + "library_hero.jpg",
            "logo": base + "logo.png",
            "cover": base + "library_600x900.jpg",
            "header": info.pop("image"),
        }
        urls.update({f"shot{i}": url for i, url in enumerate(info.pop("shots"))})

        def download(pair):
            key, url = pair
            if not url.startswith("https://") or not url.split("/")[2].endswith(
                (".steamstatic.com", ".akamaihd.net", ".steamcontent.com")
            ):
                return ""
            file = (
                self.base
                / "art"
                / (appid + "-" + key + (".png" if key == "logo" else ".jpg"))
            )
            try:
                if not file.exists():
                    with fetch(url) as src:
                        raw = src.read(8_000_001)
                    if len(raw) > 8_000_000 or not raw.startswith(
                        (b"\xff\xd8", b"\x89PNG", b"RIFF")
                    ):
                        return ""
                    with tempfile.NamedTemporaryFile(
                        dir=file.parent, delete=False
                    ) as tmp:
                        tmp.write(raw)
                    Path(tmp.name).replace(file)
                return file.as_uri()
            except Exception:
                return ""

        with ThreadPoolExecutor(4) as pool:
            media = dict(zip(urls, pool.map(download, urls.items())))
        shots = [v for k, v in media.items() if k.startswith("shot") and v]
        info.update(
            art=media["art"] or media["header"],
            logo=media["logo"],
            cover=media["cover"] or media["header"],
            shots=shots,
            mediaVersion=1,
        )

    def match(self, g, appid=""):
        info = metadata(g["title"], appid)
        if info:
            self.cache_media(info)
        with self.lock:
            if g in self.games():
                self.edit(g["id"], matched=True, **info)
        return (
            "Matched " + info["title"]
            if info
            else "No exact match · enter a Steam app ID in game settings"
        )

    def bulk(self):
        for g in self.games():
            if not self.cfg["online"]:
                break
            if (
                (not g.get("matched") or (g.get("steam") and not g.get("mediaVersion")))
                and not g["hidden"]
                and g.get("retry", 0) < time.time()
            ):
                try:
                    if g.get("steam"):
                        info = metadata(g["title"], g["steam"])
                        updates = {"mediaVersion": 1}
                        if info:
                            self.cache_media(info)
                            updates.update(
                                {k: info[k] for k in ("logo", "shots", "cover")}
                            )
                            if (
                                not g.get("art")
                                or g["art"]
                                == (self.base / "art" / (g["steam"] + ".jpg")).as_uri()
                            ):
                                updates["art"] = info["art"] or g.get("art", "")
                        with self.lock:
                            if g in self.games():
                                self.edit(g["id"], **updates)
                    else:
                        self.match(g)
                except Exception as e:
                    self.edit(g["id"], retry=time.time() + 3600)
                    self.notify(f"Metadata for {g['title']} unavailable · {e}")
                time.sleep(1)

    def versions(self):
        folders = [
            self.runners,
            Path.home() / ".steam/root/compatibilitytools.d",
            Path.home() / ".local/share/Steam/compatibilitytools.d",
            Path.home() / ".local/share/umu/compatibilitytools",
        ]
        return sorted(
            {
                str(p.parent.resolve())
                for folder in folders
                for p in folder.glob("*/proton")
                if os.access(p, os.X_OK)
            }
        )

    def backup(self):
        if not self.shared.exists():
            raise ValueError("Initialize the shared prefix first")
        name = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns()%1000000}"
        dest = self.base / "backups" / name
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            shutil.copytree(self.shared, Path(temp) / "pfx", symlinks=True)
            (Path(temp) / "pfx").rename(dest)
        return "Backup created · " + name

    def restore(self, name):
        if not re.fullmatch(r"\d{8}-\d{6}-\d+", name):
            raise ValueError("Invalid backup")
        if self.shared.exists():
            self.backup()
        with tempfile.TemporaryDirectory(dir=self.shared.parent) as temp:
            staged = Path(temp) / "prefix"
            shutil.copytree(self.base / "backups" / name, staged, symlinks=True)
            old = self.shared.with_name("replaced-" + str(time.time_ns()))
            if self.shared.exists():
                self.shared.rename(old)
            try:
                staged.rename(self.shared)
            except Exception:
                if old.exists():
                    old.rename(self.shared)
                raise
            if old.exists():
                shutil.rmtree(old)
        return "Shared prefix restored"

    def select(self, path):
        if path not in self.versions():
            raise ValueError("Runner missing")
        if self.cfg["runner"] != path and self.cfg["backup"] and self.shared.exists():
            self.backup()
        self.save(runner=path)
        return "Using " + Path(path).name

    def update(self, download=True, initialize=False):
        self.attempt = time.time()
        tag, a = release()
        self.save(latest=tag, checked=int(time.time()))
        dest = self.runners / tag
        if not download:
            return "Recommended release · " + tag
        if not dest.exists():
            install(self.runners, tag, a, lambda s: self.jobs.update(runtime=s))
        self.select(str(dest))
        if initialize:
            return self.run({}, ["createprefix"])
        return tag + " ready"

    def run(self, g, tool=None):
        path = Path(g["path"]) if g else None
        if path and not path.is_file():
            raise ValueError("Executable missing. Check the drive or edit the path.")
        env = os.environ.copy()
        for line in g.get("env", "").splitlines():
            if not line.strip():
                continue
            k, sep, v = line.partition("=")
            if not sep or not re.fullmatch("[A-Za-z_][A-Za-z_0-9]*", k):
                raise ValueError("Use NAME=value per line")
            env[k] = v
        args = [str(path), *shlex.split(g.get("args", ""))] if path else tool
        if tool or path.suffix.lower() == ".exe":
            if not shutil.which("umu-run"):
                raise ValueError("Install umu-launcher via pacman first")
            runner = g.get("runner") or self.cfg["runner"]
            if runner not in self.versions():
                raise ValueError("Choose or download GE-Proton in Runners")
            prefix = (
                self.shared
                if not g.get("isolated")
                else self.base / "prefixes" / str(g["id"])
            )
            prefix.mkdir(exist_ok=True)
            env.update(
                WINEPREFIX=str(prefix),
                PROTONPATH=runner,
                GAMEID=g.get("umu") or "umu-default",
            )
            args = ["umu-run", *args]
        for flag, cmd in [
            ("hud", ["mangohud"]),
            ("mode", ["gamemoderun"]),
            ("scope", ["gamescope", "-f", "--"]),
        ]:
            if g.get(flag):
                args = cmd + args
        label = g.get("title", "Prefix task")
        self.jobs["runtime"] = label
        log = self.base / "logs" / ("game-" + str(g.get("id", "tools")) + ".log")
        with log.open("w") as out:
            p = subprocess.Popen(
                args,
                env=env,
                cwd=g.get("cwd") or (path.parent if path else self.base),
                stdout=out,
                stderr=subprocess.STDOUT,
            )
            start = time.monotonic()
            if g:
                with self.lock:
                    self.playing = g["id"]
                    sid = self.db.execute(
                        "INSERT INTO sessions(game,start,seconds) VALUES (?,?,0)",
                        (self.playing, int(time.time())),
                    ).lastrowid
            while True:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                if g:
                    with self.lock:
                        self.db.execute(
                            "UPDATE sessions SET seconds=? WHERE id=?",
                            (int(time.monotonic() - start), sid),
                        )
                if p.returncode is not None:
                    break
            if p.returncode:
                raise ValueError(f"Exit {p.returncode} · see {log.name}")
        return label + " finished"

    def tick(self):
        with self.lock:
            now = time.time()
            if (
                self.cfg["watch"]
                and self.cfg["roots"]
                and now - self.scanned > 60
                and "scan" not in self.jobs
            ):
                self.scanned = now
                self.task("scan", "Scanning folders", self.scan)
            if (
                self.cfg["auto"]
                and now - max(self.attempt, self.cfg["checked"]) > 86400
                and "runtime" not in self.jobs
            ):
                self.task("runtime", "Checking GE-Proton", self.update)
            if (
                self.cfg["online"]
                and "metadata" not in self.jobs
                and any(
                    (
                        not g.get("matched")
                        or (g.get("steam") and not g.get("mediaVersion"))
                    )
                    and not g["hidden"]
                    and g.get("retry", 0) < time.time()
                    for g in self.games()
                )
            ):
                self.task("metadata", "Matching games", self.bulk)

    def vulkan(self):
        result = subprocess.run(
            ["vulkaninfo", "--summary"], capture_output=True, text=True, timeout=20
        )
        (self.base / "logs/vulkan.log").write_text(result.stdout + result.stderr)
        names = re.findall(r"deviceName\s*=\s*(.+)", result.stdout)
        self.gpu = ", ".join(names) if names else "No device found · see vulkan.log"
        return self.gpu

    def snapshot(self):
        with self.lock:
            messages, self.messages = self.messages, []
            return dict(
                cfg=self.cfg.copy(),
                gpu=self.gpu,
                games=self.games(),
                versions=self.versions(),
                jobs=self.jobs.copy(),
                playing=self.playing,
                messages=messages,
                sessions=self.db.execute(
                    "SELECT game,start,seconds FROM sessions ORDER BY id DESC"
                ).fetchall(),
                tools={
                    x: bool(shutil.which(x))
                    for x in (
                        "umu-run",
                        "gamemoderun",
                        "mangohud",
                        "gamescope",
                        "vulkaninfo",
                    )
                },
                ready=(self.shared / "drive_c").exists(),
                backups=sorted(
                    [x.name for x in (self.base / "backups").glob("[0-9]*")],
                    reverse=True,
                ),
            )
