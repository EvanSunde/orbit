## Orbit 0.3.0 for Arch Linux

* Automatic GOG and Steam matching, cached artwork, parallel lookups and edition suggestions with dates. Choose a result, undo a match or start a new search.
* Open a save directory and make a local ZIP backup from the game page. Confirm the detected location or choose your own under More.
* Exclude folders, edit multiple genres and enter playtime accumulated outside Orbit.
* Live playtime, SDL controller navigation, button feedback and reduced-motion support.

**Upgrading from 0.2.0** — Close Orbit first. Existing offline preferences are preserved. If artwork is missing, enable online matching in Settings. Fresh installs send game titles to GOG and Steam by default. You can turn this off before adding folders.

### Installation

Enable multilib. Download the unsigned Arch package and SHA256SUMS. Run in the download directory.

```sh
sha256sum --check --ignore-missing SHA256SUMS
sudo pacman -Syu
sudo pacman -U ./orbit-launcher-0.3.0-1-x86_64.pkg.tar.zst
```

Tested with 12 automated tests, Qt desktop checks and virtual SDL input. Physical controller and Windows game execution on Arch hardware remain unverified.
