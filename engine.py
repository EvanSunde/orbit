import saves
from concurrent.futures import ThreadPoolExecutor
import os, re, shlex, shutil, sqlite3, json, time, hashlib, subprocess, tarfile, tempfile, threading
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode


def fetch(url):
    return urlopen(
        Request(url, headers={"User-Agent": "Orbit-Launcher/0.5"}),
        timeout=8 if "github" not in url else 25,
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


def discover(root, folders=(), stopping=lambda: False):
    if excluded(root, folders):
        return
    groups = {}
    for d, dirs, files in os.walk(root):
        if stopping():
            return
        dirs[:] = [
            x
            for x in dirs
            if not excluded(Path(d) / x, folders)
            and not x.startswith(".")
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


import html
from difflib import SequenceMatcher
from functools import lru_cache


def clean_title(title):
    return re.sub(
        r"(?i)\s+(?:v\d+\..*|win64 shipping|x64|x86)$",
        "",
        re.sub(r"[._]+", " ", re.sub(r"\s*[\[(](?:19|20)\d\d[\])]", "", title)),
    ).strip()


def year(text):
    m = re.search(r"\b(?:19|20)\d{2}\b", text or "")
    return m.group() if m else ""


def gog_search(q):
    data = api(
        "https://catalog.gog.com/v1/catalog?"
        + urlencode(
            dict(
                query=q, limit=12, countryCode="US", locale="en-US", currencyCode="USD"
            )
        )
    )
    result = []
    for p in data["products"]:
        if p.get("productType") != "game":
            continue
        result.append(
            dict(
                title=p["title"],
                gog=str(p["id"]),
                released=p.get("releaseDate") or "",
                developer=", ".join(p.get("developers", [])),
                genre=", ".join(t["name"] for t in p.get("genres", [])),
                image=p.get("coverHorizontal") or "",
                sources=dict(
                    art=p.get("galaxyBackgroundImage") or "",
                    cover=p.get("coverVertical") or "",
                    logo=p.get("logo") or "",
                ),
                shots=[
                    u.replace("_{formatter}", "") for u in p.get("screenshots", [])[:4]
                ],
            )
        )
    return result


def steam_search(q):
    data = api(
        "https://store.steampowered.com/api/storesearch/?"
        + urlencode(dict(term=q, l="english", cc="US"))
    )
    return [
        dict(title=x["name"], steam=str(x["id"]))
        for x in data["items"]
        if x.get("type") == "app"
    ]


def lookup(q):
    items = []
    errors = []
    with ThreadPoolExecutor(2) as pool:
        for job in [pool.submit(f, q) for f in (gog_search, steam_search)]:
            try:
                items.extend(job.result())
            except Exception as e:
                errors.append(e)
    if len(errors) == 2:
        raise errors[0]
    return sorted(
        items,
        key=lambda x: SequenceMatcher(None, normal(q), normal(x["title"])).ratio(),
        reverse=True,
    )[:10]


def match_choice(title, items):
    q = normal(clean_title(title))
    exact = [x for x in items if normal(x["title"]) == q]
    # Never silently pick between different releases.
    if year(title) and year(title) not in q:
        exact = [x for x in exact if year(x.get("released")) == year(title)]
    if len(exact) == 1:
        return exact[0]
    if (
        len(exact) == 2
        and sum(bool(x.get("gog")) for x in exact) == 1
        and len({year(x.get("released")) for x in exact}) == 1
        and year(exact[0].get("released"))
    ):
        return next(x for x in exact if x.get("gog"))


@lru_cache(maxsize=128)
def steam_details(appid):
    return metadata("", appid)


def enrich(item):
    if item.get("steam"):
        return dict(steam_details(item["steam"]))
    info = item.copy()
    try:
        desc = api(
            "https://api.gog.com/products/" + item["gog"] + "?expand=description"
        )["description"]
        text = html.unescape(
            re.sub("<[^>]+>", " ", desc.get("lead") or desc.get("full") or "")
        )
        text = " ".join(text.split())
        if len(text) > 340:
            end = text.rfind(". ", 120, 340)
            text = text[: end + 1] if end > 0 else text[:335].rsplit(" ", 1)[0] + "…"
        info["description"] = text
    except Exception:
        pass
    return info


META = (
    "title",
    "steam",
    "gog",
    "genre",
    "description",
    "developer",
    "released",
    "art",
    "cover",
    "logo",
    "shots",
    "mediaVersion",
)


def fields(g):
    return {k: g.get(k, [] if k == "shots" else "") for k in META}


def excluded(path, folders):
    return any(Path(path).is_relative_to(folder) for folder in folders)


def pending(g):
    if (
        g.get("looking")
        or g.get("hidden")
        or g.get("paused")
        or g.get("retry", 0) > time.time()
    ):
        return False
    if g.get("steam") or g.get("gog"):
        return not g.get("mediaVersion") or not g.get("art")
    return not g.get("reviewed")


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
            closeToTray=True,
            defaultPrefix="",
            autoSaves=True,
            online=True,
            excluded=[],
            setup=False,
            latest="",
            checked=0,
            backup=True,
        )
        self.cfg.update(
            {k: json.loads(v) for k, v in self.db.execute("SELECT * FROM prefs")}
        )
        self.jobs = {}
        self.closing = False
        self.tray_available = False
        self.tray_revision = 0
        self.launch_error = None
        self.messages = []
        self.playing = None
        self.scanned = 0
        self.attempt = 0
        self.gpu = ""
        for g in self.games():
            if g.get("looking"):
                self.edit(g["id"], looking=False)

    def set_closing(self, value):
        with self.lock:
            self.closing = value
            self.tray_revision += 1

    def play(self, i):
        g = self.get(i)
        if g["hidden"] or excluded(g["path"], self.cfg["excluded"]):
            raise ValueError("Game is no longer in the library")
        self.task("runtime", "Launching", self.play_session, g)

    def tray_games(self):
        with self.lock:
            games = [
                g
                for g in self.games()
                if not g["hidden"] and not excluded(g["path"], self.cfg["excluded"])
            ]
            recent = [
                r[0]
                for r in self.db.execute(
                    "SELECT game FROM sessions GROUP BY game ORDER BY MAX(id) DESC"
                )
            ]
        from collections import Counter

        counts = Counter(g["title"] for g in games)
        rows = []
        for g in sorted(games, key=lambda g: g["title"].casefold()):
            title = g["title"]
            if counts[title] > 1:
                title += (
                    " · "
                    + (year(g.get("released")) or str(g["id"]))
                    + " · "
                    + Path(g["path"]).parent.name
                )
            rows.append((g["id"], title, g["favorite"]))
        return rows, recent

    def save(self, **values):
        with self.lock:
            if "defaultPrefix" in values and "runtime" in self.jobs:
                raise ValueError(
                    "Wait for the current task before changing the prefix."
                )
            if "excluded" in values:
                self.tray_revision += 1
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
            if self.closing:
                raise ValueError("Quit pending. Cancel quit to start another task.")
            self.tray_revision += 1
            if key in self.jobs:
                raise ValueError("Already busy · " + self.jobs[key])
            self.jobs[key] = label

        def run():
            try:
                msg = fn(*args)
                if msg:
                    self.notify(msg)
            except Exception as e:
                if key == "runtime":
                    self.launch_error = f"{label} failed · {e}"
                self.notify(f"{label} failed · {e}")
            finally:
                with self.lock:
                    self.jobs.pop(key)
                    self.tray_revision += 1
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
            if fields.keys() & {"prefix", "isolated", "path", "saveDir"}:
                if self.playing == i:
                    raise ValueError("Finish playing before changing game settings.")
                fields.update(saveLocations=[], saveCount=None)
            if fields.keys() & {"favorite", "title", "hidden", "path", "released"}:
                self.tray_revision += 1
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
            self.tray_revision += 1
            return self.db.execute(
                "INSERT OR IGNORE INTO games(location,data) VALUES (?,?)",
                (location, json.dumps(data)),
            ).rowcount

    def scan(self, manual=False):
        count = 0
        for root in self.cfg["roots"]:
            for entry in discover(
                Path(root), self.cfg["excluded"], lambda: self.closing
            ):
                if self.closing:
                    break
                count += self.add(*entry)
        if count and "scan" in self.jobs and self.cfg["online"]:
            self.tick()
        if manual or count:
            return f"Scan complete · {count} new games"

    def cache_media(self, info, preview=None):
        appid = info.get("steam") or "gog-" + info["gog"]
        base = "https://cdn.cloudflare.steamstatic.com/steam/apps/" + appid + "/"
        urls = {
            "art": base + "library_hero.jpg",
            "logo": base + "logo.png",
            "cover": base + "library_600x900.jpg",
            "header": info.pop("image"),
        }
        urls.update(info.get("sources", {}))
        urls.update({f"shot{i}": url for i, url in enumerate(info.pop("shots"))})

        def download(pair):
            key, url = pair
            if not url.startswith("https://") or not url.split("/")[2].endswith(
                (
                    ".steamstatic.com",
                    ".akamaihd.net",
                    ".steamcontent.com",
                    ".gog-statics.com",
                )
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
                if preview and key in ("art", "cover", "logo"):
                    preview(key, file.as_uri())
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

    def get(self, i):
        with self.lock:
            return dict(
                json.loads(
                    self.db.execute(
                        "SELECT data FROM games WHERE id=?", (i,)
                    ).fetchone()[0]
                ),
                id=i,
            )

    def refresh(self, i, query="", manual=False, choice=None):
        g = self.get(i)
        stamp = str(time.time_ns())
        self.edit(i, stamp=stamp, looking=True)

        def put(**changes):
            with self.lock:
                if self.get(i).get("stamp") == stamp:
                    self.edit(i, **changes)

        try:
            title = query or g.get("original") or g["title"]
            upgrade = not manual and (g.get("steam") or g.get("gog"))
            if not manual and not upgrade and not g.get("paused"):
                entry = saves.record({"title": clean_title(title)})
                if (
                    entry
                    and entry[1]
                    and not (
                        year(title) and year(title) not in normal(clean_title(title))
                    )
                ):
                    try:
                        fast = steam_details(entry[1])
                        if fast and normal(fast["title"]) == normal(clean_title(title)):
                            choice = {"steam": entry[1]}
                    except Exception:
                        pass
            if choice is None and not upgrade:
                items = lookup(clean_title(title))
                put(candidates=items, searchTerm=title)
                # Steam's search endpoint omits release dates.
                exact = [
                    x for x in items if normal(x["title"]) == normal(clean_title(title))
                ]

                def details(item):
                    try:
                        d = steam_details(item["steam"])
                        return item | {
                            k: d.get(k, "") for k in ("released", "developer", "genre")
                        }
                    except Exception:
                        return item

                targets = [
                    x
                    for x in (items if manual or not exact else exact)
                    if x.get("steam")
                ][:5]
                with ThreadPoolExecutor(3) as pool:
                    for old, new in zip(targets, pool.map(details, targets)):
                        items[items.index(old)] = new
                put(candidates=items, reviewed=True, retry=0)
                if manual:
                    return
                choice = match_choice(title, items)
                if not choice:
                    return
            if upgrade:
                choice = {"steam": g["steam"]} if g.get("steam") else g["gogSource"]
            info = enrich(choice)
            if not info:
                raise ValueError("No details for this edition")
            source = choice if choice.get("gog") else None
            if not upgrade:
                saved = fields(g) | {"gogSource": g.get("gogSource")}
                text = fields(info)
                text["shots"] = []
                if not manual:
                    if g.get("art"):
                        text["art"] = g["art"]
                    if g.get("genre"):
                        text["genre"] = g["genre"]
                put(
                    **text,
                    gogSource=source,
                    previous=saved,
                    original=g.get("original", g["title"]),
                    reviewed=True,
                    paused=False,
                    matched=True,
                )
            custom = (
                not manual
                and g.get("art")
                and not g["art"].startswith((self.base / "art").as_uri() + "/")
            )

            def preview(key, value):
                if custom and key == "art":
                    return
                if value and (not upgrade or not g.get(key)):
                    put(**{key: value})

            self.cache_media(info, preview)
            updates = {
                k: info[k]
                for k in ("art", "logo", "shots", "cover", "mediaVersion")
                if not upgrade or not g.get(k) or k == "mediaVersion"
            }
            if custom:
                updates.pop("art", None)
            put(**updates, retry=0 if info["art"] else time.time() + 1800)
            if manual:
                return "Matched " + info["title"]
        except Exception as e:
            put(retry=time.time() + 300, reviewed=False)
            if manual:
                raise
            self.notify(f"Lookup for {g['title']} failed · {e}")
        finally:
            put(looking=False)

    def undo(self, i):
        old = self.get(i).get("previous")
        if old:
            self.edit(i, **old, previous=None, stamp="", looking=False, paused=True)

    def bulk(self):
        def worker(g):
            if (
                not self.closing
                and self.cfg["online"]
                and pending(self.get(g["id"]))
                and not excluded(g["path"], self.cfg["excluded"])
            ):
                self.refresh(g["id"])

        saves.catalog()
        queue = {g["id"]: g for g in self.games() if pending(g)}

        def next_game():
            while queue and self.cfg["online"] and not self.closing:
                with self.lock:
                    if not queue:
                        return
                    selected = self.cfg.get("selected")
                    g = queue.pop(selected if selected in queue else next(iter(queue)))
                worker(g)

        with ThreadPoolExecutor(4) as pool:
            jobs = [pool.submit(next_game) for _ in range(min(4, len(queue)))]
            for job in jobs:
                job.result()

    def prefix_for(self, g):
        if g.get("prefix"):
            return saves.existing_prefix(g["prefix"])
        if g.get("isolated"):
            return self.base / "prefixes" / str(g["id"])
        if self.cfg["defaultPrefix"]:
            return saves.existing_prefix(self.cfg["defaultPrefix"])
        return self.shared

    def save_files(self, g):
        with self.lock:
            row = self.db.execute(
                "SELECT location FROM games WHERE id=?", (g["id"],)
            ).fetchone()
        base = Path(row[0]) if row and Path(row[0]).is_dir() else Path(g["path"]).parent
        prefix = (
            self.prefix_for(g)
            if not g.get("saveDir") and g["path"].lower().endswith(".exe")
            else self.shared
        )
        if g.get("saveDir"):
            saves.validate_folder(g["saveDir"], self.base)
        return saves.discover(g, prefix, base)

    def search_saves(self, i, quiet=False):
        files = self.save_files(self.get(i))
        locations = sorted({str(p) for p in files.values()})
        g = self.get(i)
        if g.get("saveLocations") != locations or g.get("saveCount") != len(files):
            self.edit(i, saveLocations=locations, saveCount=len(files))
        if not quiet:
            return files

    def backup_saves(self, i, auto=False):
        files = self.search_saves(i)
        if not files:
            if auto:
                return
            raise ValueError(
                "No saves detected. Try again after saving in-game or select a folder under More."
            )
        dest = self.base / "save-backups" / str(i)
        result = saves.archive(files, dest, self.get(i), auto)
        if not result:
            return
        name, digest = result
        self.edit(i, lastBackup=name, saveHash=digest)
        return f"Backed up {len(files)} save files · {name}"

    def play_session(self, g):
        try:
            return self.run(g)
        finally:
            with self.lock:
                launched = self.playing == g["id"]
                self.playing = None
                self.tray_revision += 1
            if self.cfg["autoSaves"] and g.get("autoSaves", True) and launched:
                self.jobs["runtime"] = "Checking saves · " + g["title"]
                try:
                    msg = self.backup_saves(g["id"], True)
                    if msg:
                        self.notify(msg)
                except Exception as e:
                    self.notify(f"Save backup failed · {e}")

    def ui_state(self, force=False):
        """Avoid querying and serializing a whole library on idle UI ticks."""
        with self.lock:
            revision = (
                self.db.total_changes,
                tuple(self.jobs.items()),
                self.playing,
                self.tray_available,
                self.closing,
                self.gpu,
                int(time.monotonic() / 20),
            )
            if (
                not force
                and not self.messages
                and revision == getattr(self, "_revision", None)
            ):
                return ""
            self._revision = revision
            snapshot = self.snapshot()
        for game in snapshot["games"]:
            for k in ("previous", "gogSource", "stamp", "saveHash"):
                if k == "previous":
                    game[k] = bool(game.get(k))
                else:
                    game.pop(k, None)
            if game.get("candidates"):
                game["candidates"] = [
                    {
                        k: c[k]
                        for k in (
                            "title",
                            "steam",
                            "gog",
                            "released",
                            "developer",
                            "genre",
                        )
                        if k in c
                    }
                    for c in game["candidates"]
                ]
        return json.dumps(snapshot)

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
            prefix = self.prefix_for(g)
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
                    self.tray_revision += 1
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
            if self.closing:
                return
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
                    pending(g) and not excluded(g["path"], self.cfg["excluded"])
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
                managedPrefix=str(self.shared),
                cfg=self.cfg.copy(),
                closing=self.closing,
                tray=self.tray_available,
                gpu=self.gpu,
                games=[
                    dict(g, excluded=excluded(g["path"], self.cfg["excluded"]))
                    for g in self.games()
                ],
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
