"""Local save discovery using a packaged, read-only Ludusavi index."""

import gzip, json, os, re, hashlib, time, tempfile, zipfile
from functools import lru_cache
from pathlib import Path
from collections import defaultdict


def key(title):
    return "".join(c for c in title.casefold() if c.isalnum())


@lru_cache(1)
def catalog():
    by_name = defaultdict(list)
    by_id = {}
    with gzip.open(Path(__file__).with_name("catalog.json.gz"), "rt") as f:
        for title, steam, gog, rules in json.load(f):
            record = (title, steam, rules)
            by_name[key(title)].append(record)
            if steam:
                by_id["steam", steam] = record
            if gog:
                by_id["gog", gog] = record
    return by_name, by_id


def record(g):
    names, ids = catalog()
    for provider in ("steam", "gog"):
        entry = ids.get((provider, str(g.get(provider, ""))))
        if entry:
            return entry
    entries = names.get(key(g["title"]), [])
    if len(entries) == 1:
        return entries[0]


def existing_prefix(path):
    p = Path(path).expanduser()
    for root in (p, p / "pfx"):
        if (root / "drive_c").is_dir() and (root / "system.reg").is_file():
            return root.resolve()
    raise ValueError(
        "Choose an existing Wine prefix containing drive_c and system.reg, or its Proton compatdata folder."
    )


def roots(g, prefix, base):
    win = g["path"].lower().endswith(".exe")
    mapping = {"<base>": [base]}
    if win:
        drive = prefix / "drive_c"
        users = drive / "users"
        profiles = []
        if users.is_dir():
            for user in users.iterdir():
                if (
                    user.name.casefold()
                    not in {"public", "default", "all users", "default user"}
                    and user.is_dir()
                    and not user.is_symlink()
                ):
                    profiles.append(user)
        mapping.update(
            {
                "<home>": profiles,
                "<winDocuments>": [u / "Documents" for u in profiles],
                "<winAppData>": [u / "AppData/Roaming" for u in profiles],
                "<winLocalAppData>": [u / "AppData/Local" for u in profiles],
                "<winPublic>": [users / "Public"],
                "<winProgramData>": [drive / "ProgramData"],
            }
        )
    else:
        mapping.update(
            {
                "<home>": [Path.home()],
                "<xdgConfig>": [
                    Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
                ],
                "<xdgData>": [
                    Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share")
                ],
            }
        )
    return mapping


def validate_folder(path, data_dir):
    folder = Path(path).resolve()
    home = Path.home().resolve()
    if (
        not folder.is_dir()
        or home.is_relative_to(folder)
        or data_dir.resolve().is_relative_to(folder)
        or folder.is_relative_to((data_dir / "save-backups").resolve())
    ):
        raise ValueError("Choose a folder containing only this game’s save files.")


def discover(g, prefix, base):
    """Return files grouped by their source folders. Never traverse directory links."""
    found = {}

    def add(path):
        if path.is_symlink():
            return
        if path.is_file():
            found.setdefault(path.resolve(), path.parent.resolve())
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and not child.is_symlink():
                    found.setdefault(child.resolve(), path.resolve())

    if g.get("saveDir"):
        add(Path(g["saveDir"]))
        return found
    entry = record(g)
    mapping = roots(g, prefix, base)
    windows = g["path"].lower().endswith(".exe")
    if entry:
        for platforms, pattern in entry[2]:
            if ("w" if windows else "l") not in platforms:
                continue
            anchor, _, relative = pattern.partition("/")
            relative = relative.replace("<storeUserId>", "*")
            if (
                not relative
                or "<" in relative
                or relative.startswith("/")
                or ".." in relative.split("/")
            ):
                continue
            # A directory wildcard by itself must not select whole profiles or installations.
            if (
                not re.search(r"[a-zA-Z0-9]{2}", relative.split("/")[0])
                and "/" in relative
            ):
                continue
            if relative in ("*", "*.*", "."):
                continue
            for folder in mapping.get(anchor, ()):
                if not folder.is_dir():
                    continue
                for path in folder.glob(relative, case_sensitive=not windows):
                    if path.is_symlink() or not path.resolve().is_relative_to(
                        folder.resolve()
                    ):
                        continue
                    if path.is_dir() and path.name.casefold() in {
                        "documents",
                        "saved games",
                        "appdata",
                        "my games",
                        ".config",
                        ".local",
                        "desktop",
                        "games",
                    }:
                        continue
                    add(path)
    if not found:
        for folder in {base, Path(g["path"]).parent}:
            for sub in (
                "Saves",
                "saves",
                "Save",
                "save",
                "Saved/SaveGames",
                "UserData/Saves",
                "SaveData",
            ):
                add(folder / sub)
        names = {key(g["title"]), key(g.get("original", ""))} - {""}
        locations = [
            p
            for token in (
                "<winDocuments>",
                "<winAppData>",
                "<winLocalAppData>",
                "<xdgConfig>",
                "<xdgData>",
            )
            for p in mapping.get(token, ())
        ]
        for u in mapping["<home>"]:
            locations.extend(
                [u / "Documents/My Games", u / "Saved Games", u / "AppData/LocalLow"]
            )
        for folder in locations:
            if not folder.is_dir():
                continue
            for child in folder.iterdir():
                if (
                    key(child.name) not in names
                    or child.is_symlink()
                    or not child.is_dir()
                ):
                    continue
                for f in child.rglob("*"):
                    if f.suffix.lower() in {
                        ".sav",
                        ".save",
                        ".sl2",
                        ".sfs",
                        ".rpgsave",
                        ".savegame",
                    } or f.parent.name.lower() in ("saves", "savegames", "savedata"):
                        add(f)
    return found


def archive(files, destination, previous, auto):
    destination.mkdir(parents=True, exist_ok=True)
    folders = sorted(set(files.values()))
    if any(
        destination.resolve().is_relative_to(f)
        or f.is_relative_to(destination.parent.resolve())
        for f in folders
    ):
        raise ValueError("Save directory overlaps your backup location")
    labels = {folder: f"{i+1:02}-{folder.name}" for i, folder in enumerate(folders)}
    signature = hashlib.sha256()
    for file in sorted(files):
        signature.update(os.fsencode(file) + b"\x00")
        with file.open("rb") as f:
            while chunk := f.read(1024 * 1024):
                signature.update(chunk)
    digest = signature.hexdigest()
    if (
        auto
        and digest == previous.get("saveHash")
        and previous.get("lastBackup")
        and (destination / previous["lastBackup"]).is_file()
    ):
        return None
    name = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns()%1000000}.zip"
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp) / name
        with zipfile.ZipFile(stage, "w", zipfile.ZIP_DEFLATED) as out:
            for file, folder in files.items():
                rel = file.relative_to(folder)
                if len(folders) > 1:
                    rel = Path(labels[folder]) / rel
                out.write(file, rel)
            if len(folders) > 1:
                out.writestr(
                    "Orbit-locations.json",
                    json.dumps({v: str(k) for k, v in labels.items()}, indent=2),
                )
        with zipfile.ZipFile(stage) as check:
            if check.testzip():
                raise ValueError("Backup verification failed")
        stage.rename(destination / name)
    return name, digest
