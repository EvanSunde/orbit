## Orbit 0.4.0 for Arch Linux

* Right-click the tray icon to launch a recent game, favorite or any game in your library. Tray launches use your game settings and record playtime.
* Close to tray is enabled by default when a tray host is detected. Click the icon or launch Orbit again to return. Change this in Settings → Desktop. Without a tray, closing requests an exit.
* Press Ctrl+Q or choose Quit Orbit to exit. Orbit waits for active games and tasks, saves session time and closes. Cancel a pending quit from the tray or window.

### Installation

Quit the previous version first. Enable multilib. Download the unsigned Arch package and SHA256SUMS, then run these commands from the download directory.

```sh
sha256sum --check --ignore-missing SHA256SUMS
sudo pacman -Syu
sudo pacman -U ./orbit-launcher-0.4.0-1-x86_64.pkg.tar.zst
```

All 17 automated tests passed. Tray availability was simulated in headless Qt. The full application also passed shutdown and second-launch checks. Native tray presentation depends on your desktop environment.
