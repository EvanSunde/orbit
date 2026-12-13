Orbit 0.2.0 brings a searchable game library, optional Steam artwork, playtime tracking, and shared or per-game Proton prefixes to Arch Linux.

### Install on x86-64 Arch Linux

Enable the multilib repository for umu-launcher. Download the unsigned package and SHA256SUMS from Assets, then run these commands in the download directory.

```sh
sha256sum --check --ignore-missing SHA256SUMS
sudo pacman -Syu
sudo pacman -U ./orbit-launcher-0.2.0-1-x86_64.pkg.tar.zst
```

Open Orbit from the application menu or run `orbit-launcher`. GE-Proton downloads separately during optional setup.

Eight automated tests passed. Running Windows games on Arch hardware remains unverified.
