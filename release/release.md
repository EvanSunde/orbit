## Orbit 0.5.0 for Arch Linux x86-64

* Orbit now searches for game saves using a bundled Ludusavi index, the selected prefix and common Linux save locations. Changed saves are backed up automatically after play. Open **More (…)** to check what was found. Existing folder overrides still apply until you choose **Use automatic detection**.
* Browse for an existing Wine prefix or Proton compatdata directory per game or as the default. Hidden directories are visible. Orbit keeps the shared prefix as the default on upgrade. Back up external prefixes before letting Proton use them.
* Exact title matches use a local index to avoid extra network requests. The library prioritizes the selected title and keeps thumbnails in place while downloads finish.
* Added opening, closing and tray transitions, reduced-motion support and filled favorite hearts.

## Install or upgrade

Quit Orbit completely with Ctrl+Q. Download the unsigned package and install it from your downloads directory.

```bash
sudo pacman -U ./orbit-launcher-0.5.0-1-x86_64.pkg.tar.zst
```

See the [setup and backup guide](https://github.com/EvanSunde/orbit/blob/v0.5.0/README.md) for dependencies, folder controls and manual restore. Save detection varies by game. Registry-only and cloud-only saves are unsupported.

All 25 automated tests passed. Qt checks used an offscreen display and the Wine prefix launch test used a simulated UMU process. A full Arch gaming session with live Proton and a GPU remains unverified.
