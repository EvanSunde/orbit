# Orbit 0.5.0

Personal game launcher for x86-64 Arch Linux. Uses Python, PySide6, Qt WebEngine and SQLite. No account or server is required.

## Install

Enable the official [multilib] repository in /etc/pacman.conf for umu-launcher. Ensure the Include line under it is enabled too. Update Arch and install the local package from its download directory.

    sudo pacman -Syu
    sudo pacman -U ./orbit-launcher-0.5.0-1-x86_64.pkg.tar.zst

The package is an unsigned local build. Alternatively extract the source archive, install base-devel, enter the orbit directory and run makepkg -si as a regular user. The local PKGBUILD reads the accompanying files, so keep the folder intact. For a development run, install the dependencies listed in PKGBUILD and run python3 orbit.py. Run the offline tests with python3 -m unittest -v.

Install the appropriate Vulkan drivers for your GPU, including 32-bit support where needed. Optional packages include vulkan-tools, gamescope, mangohud, lib32-mangohud, gamemode and lib32-gamemode. Orbit only detects tools on PATH. The Vulkan check lists devices visible to vulkaninfo, which may include software renderers.

## First run

1. Open Orbit in your desktop's application menu or run orbit-launcher. Never run as root.
2. Choose Set up GE-Proton. Automatic setup downloads GE-Proton from GitHub and uses umu-run createprefix to initialize one shared environment. Allow several GB for extraction, the runtime and backups. Skip setup for native games or manual configuration.
3. For manual setup, open Settings and use Runners to check, install or select a local build. Use Prefixes to initialize. You can reopen setup from Settings.
4. Select Add folder or use the + button above the game list. Choose a directory containing one subdirectory per game. Direct executables at the top level also work. Use Add game for exceptions. The scanner ignores common helpers and selects one likely executable per game directory. Use the gear button to correct paths before playing. Launch only trusted files.
5. Automatic matching is on by default for fresh installs. Orbit checks its local index for a unique title first. It sends app IDs or game titles to Steam and GOG, retrieves details and caches artwork locally. It prioritizes the selected game when a download slot opens. Disable online matching before adding folders to stay offline. A saved off setting is preserved on upgrade. Manual search still contacts both catalogs. Use Settings to exclude folders from scans and hide existing entries under them. Removing an exclusion brings those entries back.
6. Play starts the selected executable, using UMU for .exe files. Native games need executable permissions. Use an explicit working directory, quoted arguments and one environment variable per line if needed. Optional per-game UMU IDs enable game-specific fixes. DXVK and VKD3D-Proton come from GE-Proton. Use Prefixes for additional shared Winetricks components or installers.

## Library controls

Select a game or use the arrow keys. Press Enter to play and Ctrl+K to search. The heart above the list filters favorites. Use the sliders to sort or select a genre or collection. The gear beside Play opens game settings. Expand Launch options to override defaults. Right-click a game for folder access or hiding. Select a screenshot to enlarge it, then use the arrows to browse. Esc closes the viewer or returns from Settings. Existing Steam matches fetch the new art when online matching is enabled.

## Desktop and system tray

Close hides Orbit if your desktop has a system tray. Click the tray icon or launch Orbit again to return to your library. Right-click for recent games, favorites, all games and Quit. Games started here use the same runner, launch options and playtime tracking. Hidden and excluded games stay out of the menu.

Settings → Desktop lets you disable closing to the tray. Without a tray host, closing requests a normal exit. On GNOME, an AppIndicator extension may be needed for tray support.

Press Ctrl+Q or choose Quit Orbit for a full exit. Orbit stops scheduling new work, waits for active games, backups and other tasks, and saves the final session time. Use Cancel quit in the window or tray to stay open. SIGTERM and SIGINT also request a clean exit. Forced termination and desktop logout deadlines can interrupt this process. Before updating, quit Orbit fully.

## Matching and saves

* Select Match game to search or review alternatives, including different release years. Use the release date, developer and store ID to distinguish editions. Store dates can reflect PC ports. Add a year in parentheses to a game folder name to narrow matching. Start over searches again from the original title. Undo match restores the previous metadata and pauses automatic matching for that game. Choose a new match to resume. For a precise Steam match, enter the numeric app ID in Game settings.
* Enter multiple genres separated by commas. Hours played outside Orbit is an optional starting balance for total playtime. It has no effect on dated sessions. Store account history is not imported.
* An SDL-compatible gamepad controls the focused launcher. Use the stick or D-pad up and down to select games, left and right to move between actions, A to activate, B to return, X for favorites, Y for game settings and Start for preferences. Text entry and native folder pickers can require a keyboard or mouse.

## Wine prefixes

Orbit uses one shared prefix by default. Choose Settings → Prefixes → Choose existing prefix to change the default for Windows games and prefix tools. To change just one game, use the gear beside Play → Wine prefix → Browse… → Save changes. Select an existing folder containing drive_c and system.reg, or select a Proton compatdata directory containing pfx. Hidden folders are visible. Choosing Isolated creates a separate prefix on launch. Default follows the global choice.

Back up external prefixes separately before switching. Proton can migrate the prefix on first use. Avoid running other launchers against the same prefix at the same time. Orbit's shared prefix backup and restore controls only affect its own shared prefix.

## Automatic save backups

Orbit searches the selected game's active Wine prefix or Linux profile and installation directory. It checks known save paths using the Steam ID, GOG ID or a unique title, then tries common save folders if no files match. After a game launched by Orbit exits, Orbit searches again. If it finds new or changed saves, it writes and verifies a local ZIP under $XDG_DATA_HOME/orbit/save-backups/<game ID> (usually ~/.local/share/orbit/save-backups/). Automatic backups are enabled by default. Use Settings → Game saves or the game settings gear to turn them off.

* The folder beside Play opens the first detected location. The archive button backs up immediately. More (…) lists detected folders, file count, backup location when available and a manual search. A previously chosen folder overrides automatic detection. Select Use automatic detection to remove that override.
* Verify the detected files before relying on them. Coverage varies by edition and platform. Registry-only saves, cloud-only data and symlinked files are excluded. Games that detach from the launched process may keep writing after Orbit checks. Backups remain on the same disk until you move them.
* Restore manually with the game closed. Preserve your current files first. Extract a single-location ZIP to the game's save folder. For multiple locations, Orbit-locations.json in the ZIP maps the numbered directories to the original paths.

## Maintenance and limitations

* Settings, database, caches, logs, runners, prefixes and backups live in $XDG_DATA_HOME/orbit (normally ~/.local/share/orbit). UMU manages its own runtime separately. Uninstalling the app with pacman -R orbit-launcher preserves user data.
* The updater checks daily while running when enabled. Update now installs the recommended release. Check for updates only queries GitHub. Orbit considers the ten most recent releases, skips prereleases and titles marked broken, and checks the x86-64 archive against the GitHub SHA-256 digest. This does not guarantee game compatibility. Selecting an older global runner disables automatic updates. Update system packages including UMU through pacman.
* Orbit shared prefix backups are full directory copies preserving symlinks. They exclude external saves, isolated prefixes and game directories outside the shared prefix. Old runners and backups stay on disk. Review them periodically. Restoring makes a safety copy first. Select the previous runner separately when rolling back. Avoid changing the shared prefix with other tools while Orbit is using it.
* One game or runtime operation can run at once. A shared prefix saves space but games can affect each other's settings and files. Isolation separates Wine state, not Linux permissions. Use a separate prefix for incompatible games. Switching runner versions on a shared prefix can migrate it. Back up before per-game changes.
* Time measures the launched process, including initialization and launchers. Detached processes may undercount. Sessions are saved every five seconds and on exit. Daily totals use the session start date. Close the game before exiting Orbit.
* No store account import, cloud saves or AUR publication in this version. The included Lucide icons are covered by LICENSE-lucide.

## Catalog credits

The bundled catalog.json.gz uses a subset of the [Ludusavi manifest](https://github.com/mtkennerly/ludusavi-manifest), © Matthew T. Kennerly (MIT, see LICENSE-ludusavi), with data from [PCGamingWiki](https://www.pcgamingwiki.com/) and Steam. It includes 51,618 title records, of which 12,192 have at least one selected file rule. These counts describe the index, not verified support for every game.

To rebuild from the [source manifest](https://raw.githubusercontent.com/mtkennerly/ludusavi-manifest/59bf5bbaf6345d9fdb0d61ebafe8cf93fee26973/data/manifest.yaml), install python-yaml and run `python3 tools/catalog.py /path/to/manifest.yaml` from the repository root. The installed launcher does not require PyYAML.
