# Orbit 0.2.0

Personal game launcher for x86-64 Arch Linux. Uses Python, PySide6, Qt WebEngine and SQLite. No account or server is required.

## Install

Enable the official [multilib] repository in /etc/pacman.conf for umu-launcher. Ensure the Include line under it is enabled too. Update Arch and install the local package from its download directory.

    sudo pacman -Syu
    sudo pacman -U ./orbit-launcher-0.2.0-1-x86_64.pkg.tar.zst

The package is an unsigned local build. Alternatively extract the source archive, install base-devel, enter the orbit directory and run makepkg -si as a regular user. The local PKGBUILD reads the accompanying files, so keep the folder intact. For a development run, install the dependencies listed in PKGBUILD and run python3 orbit.py. Run the offline tests with python3 -m unittest -v.

Install the appropriate Vulkan drivers for your GPU, including 32-bit support where needed. Optional packages include vulkan-tools, gamescope, mangohud, lib32-mangohud, gamemode and lib32-gamemode. Orbit only detects tools on PATH. The Vulkan check lists devices visible to vulkaninfo, which may include software renderers.

## First run

1. Open Orbit in your desktop's application menu or run orbit-launcher. Never run as root.
2. Choose Set up GE-Proton. Automatic setup downloads GE-Proton from GitHub and uses umu-run createprefix to initialize one shared environment. Allow several GB for extraction, the runtime and backups. Skip setup for native games or manual configuration.
3. For manual setup, open Settings and use Runners to check, install or select a local build. Use Prefixes to initialize. You can reopen setup from Settings.
4. Select Add folder or use the + button above the game list. Choose a directory containing one subdirectory per game. Direct executables at the top level also work. Use Add game for exceptions. The scanner ignores common helpers and selects one likely executable per game directory. Use the gear button to correct paths before playing. Launch only trusted files.
5. Enable online matching in Settings or during setup. Orbit sends titles to Steam and caches descriptions, genres, wide artwork, logos, covers and screenshots locally. Automatic matches require normalized title equality. To correct a match, enter the numeric Steam app ID in game settings and use Match on Steam. You can also choose a local image. Scanning runs every minute while open. Removing a folder stops scans and preserves library records. Hide games to remove them from view.
6. Play starts the selected executable, using UMU for .exe files. Native games need executable permissions. Use an explicit working directory, quoted arguments and one environment variable per line if needed. Optional per-game UMU IDs enable game-specific fixes. DXVK and VKD3D-Proton come from GE-Proton. Use Prefixes for additional shared Winetricks components or installers.

## Library controls

Select a game or use the arrow keys. Press Enter to play and Ctrl+K to search. The heart above the list filters favorites. Use the sliders to sort or select a genre or collection. The gear beside Play opens game settings. Expand Launch options to override defaults. Right-click a game for folder access or hiding. Select a screenshot to enlarge it, then use the arrows to browse. Esc closes the viewer or returns from Settings. Existing Steam matches fetch the new art when online matching is enabled.

## Maintenance and limitations

* Settings, database, caches, logs, runners, prefixes and backups live in $XDG_DATA_HOME/orbit (normally ~/.local/share/orbit). UMU manages its own runtime separately. Uninstalling the app with pacman -R orbit-launcher preserves user data.
* The updater checks daily while running when enabled. Update now installs the recommended release. Check for updates only queries GitHub. Orbit considers the ten most recent releases, skips prereleases and titles marked broken, and checks the x86-64 archive against the GitHub SHA-256 digest. This does not guarantee game compatibility. Selecting an older global runner disables automatic updates. Update system packages including UMU through pacman.
* Backups are full directory copies preserving symlinks. They exclude external saves, isolated prefixes and game directories outside the shared prefix. Old runners and backups stay on disk. Review them periodically. Restoring makes a safety copy first. Select the previous runner separately when rolling back. Avoid changing the shared prefix with other tools while Orbit is using it.
* One game or runtime operation can run at once. A shared prefix saves space but games can affect each other's settings and files. Isolation separates Wine state, not Linux permissions. Use a separate prefix for incompatible games. Switching runner versions on a shared prefix can migrate it. Back up before per-game changes.
* Time measures the launched process, including initialization and launchers. Detached processes may undercount. Sessions are saved every five seconds and on exit. Daily totals use the session start date. Close the game before exiting Orbit.
* No store account import, controller interface, cloud saves or AUR publication in this version. The included Lucide icons are covered by LICENSE-lucide.
