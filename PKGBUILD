pkgname=orbit-launcher
pkgver=0.5.0
pkgrel=1
pkgdesc="Personal game library and GE-Proton launcher"
arch=('x86_64')
license=('LicenseRef-Personal')
depends=('python' 'pyside6' 'qt6-webengine' 'qt6-webchannel' 'qt6-svg' 'umu-launcher' 'sdl2-compat')
optdepends=('gamemode: GameMode support' 'gamescope: fullscreen compositor' 'mangohud: performance overlay' 'vulkan-tools: Vulkan diagnostics')
# Keep the included icons together in the source checkout.
source=(orbit.py controller.py engine.py saves.py catalog.json.gz app.js index.html space.js style.css orbit.svg orbit-launcher orbit-launcher.desktop LICENSE-lucide LICENSE-ludusavi)
sha256sums=()
for file in "${source[@]}"; do sha256sums+=('SKIP'); done
package() {
  local app="$pkgdir/usr/share/$pkgname"
  install -dm755 "$app/icons"
  install -m644 orbit.py controller.py engine.py saves.py catalog.json.gz app.js index.html space.js style.css orbit.svg "$app/"
  install -m644 "$startdir"/icons/*.svg "$app/icons/"
  install -Dm755 orbit-launcher "$pkgdir/usr/bin/orbit-launcher"
  install -Dm644 orbit-launcher.desktop "$pkgdir/usr/share/applications/orbit-launcher.desktop"
  install -Dm644 orbit.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/orbit-launcher.svg"
  install -Dm644 LICENSE-lucide "$pkgdir/usr/share/licenses/$pkgname/LICENSE-lucide"
  install -Dm644 LICENSE-ludusavi "$pkgdir/usr/share/licenses/$pkgname/LICENSE-ludusavi"
}
