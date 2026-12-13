"""Build the offline index with PyYAML from the Ludusavi manifest (see README)."""

import sys, json, gzip, yaml, re
from pathlib import Path

rows = []
for title, game in yaml.load(
    Path(sys.argv[1]).read_bytes(), Loader=yaml.CSafeLoader
).items():
    steam = str(game.get("steam", {}).get("id") or "")
    gog = str(game.get("gog", {}).get("id") or "")
    rules = []
    for path, props in game.get("files", {}).items():
        if "save" not in props.get("tags", []):
            continue
        if not re.match(
            r"^<(base|home|winDocuments|winAppData|winLocalAppData|winPublic|winProgramData|xdgConfig|xdgData)>/",
            path,
        ):
            continue
        if ".." in path.split("/") or "**" in path:
            continue
        oses = {x.get("os") for x in props.get("when", [])}
        platforms = "".join(
            key
            for key, name in (("w", "windows"), ("l", "linux"))
            if not oses or None in oses or name in oses
        )
        if platforms:
            rules.append([platforms, path])
    if rules or steam or gog:
        rows.append([title, steam, gog, rules])
print(len(rows), sum(bool(r[3]) for r in rows))
Path("catalog.json.gz").write_bytes(
    gzip.compress(json.dumps(rows, separators=(",", ":")).encode(), mtime=0)
)
