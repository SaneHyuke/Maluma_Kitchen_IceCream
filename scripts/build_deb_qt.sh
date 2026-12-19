#!/usr/bin/env bash
# Empacota a saída do PyInstaller (dist/MALUMA-KITCHEN-ICECREAM) em um .deb.
set -euo pipefail

VERSION="${1:-26.1}"
ARCH="amd64"
PKG_NAME="maluma-kitchen-icecream"
DIST_DIR="dist"
APP_NAME="MALUMA-KITCHEN-ICECREAM"
APP_DIR="${DIST_DIR}/${APP_NAME}"
STAGE="build/deb-qt/${PKG_NAME}_${VERSION}_${ARCH}"

if [ ! -d "$APP_DIR" ]; then
  echo "ERROR: $APP_DIR não encontrado. Rode antes: pyinstaller --noconfirm --clean --windowed --name $APP_NAME main.py" >&2
  exit 1
fi

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" \
         "$STAGE/opt/maluma-kitchen-icecream" \
         "$STAGE/usr/share/applications" \
         "$STAGE/usr/share/icons/hicolor/256x256/apps" \
         "$STAGE/usr/share/pixmaps" \
         "$STAGE/usr/bin" \
         "$DIST_DIR"

cp -r "$APP_DIR"/* "$STAGE/opt/maluma-kitchen-icecream/"
chmod +x "$STAGE/opt/maluma-kitchen-icecream/$APP_NAME"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: SaneHyuke <sanehyuke@users.noreply.github.com>
Depends: libgtk-3-0, libgl1, libegl1, libxkbcommon-x11-0, libdbus-1-3, libfontconfig1, libglib2.0-0
Description: MALUMA KITCHEN ICECREAM - Android ROM kitchen (PySide6 desktop)
 A modern ROM kitchen for extracting, modifying and building Android firmware.
EOF

cat > "$STAGE/usr/share/applications/maluma-kitchen-icecream.desktop" <<EOF
[Desktop Entry]
Name=MALUMA KITCHEN ICECREAM
Comment=Android ROM kitchen
Exec=/usr/bin/maluma-kitchen-icecream
Icon=maluma-kitchen-icecream
Terminal=false
Type=Application
Categories=Utility;Development;
StartupWMClass=MALUMA-KITCHEN-ICECREAM
EOF

cat > "$STAGE/usr/bin/maluma-kitchen-icecream" <<EOF
#!/usr/bin/env bash
cd /opt/maluma-kitchen-icecream
exec /opt/maluma-kitchen-icecream/${APP_NAME} "\$@"
EOF
chmod 755 "$STAGE/usr/bin/maluma-kitchen-icecream"

if [ -f "assets/icons/maluma-kitchen-icecream.png" ]; then
  cp assets/icons/maluma-kitchen-icecream.png "$STAGE/usr/share/icons/hicolor/256x256/apps/maluma-kitchen-icecream.png"
  cp assets/icons/maluma-kitchen-icecream.png "$STAGE/usr/share/pixmaps/maluma-kitchen-icecream.png"
fi

dpkg-deb --build "$STAGE" "$DIST_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"
echo "Built $DIST_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"
