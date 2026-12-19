#!/usr/bin/env bash
set -euo pipefail

VERSION="${1:-26}"
ARCH="amd64"
PKG_NAME="maluma-kitchen-icecream"
DIST_DIR="dist"
STAGE="build/deb/${PKG_NAME}_${VERSION}_${ARCH}"

# Detect flet build output directory
BUILD_DIR=""
for cand in "build/linux" "build/flet/linux" "build/linux-x64" "build"; do
  if [ -d "$cand" ]; then
    # pick the one that contains files
    if [ "$(ls -A "$cand" 2>/dev/null)" ]; then
      BUILD_DIR="$cand"
      break
    fi
  fi
done

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt/maluma-kitchen-icecream" "$STAGE/usr/share/applications" "$STAGE/usr/share/icons/hicolor/256x256/apps" "$STAGE/usr/bin" "$DIST_DIR"

if [ -n "$BUILD_DIR" ] && [ -d "$BUILD_DIR" ]; then
  echo "Using build dir: $BUILD_DIR"
  cp -r "$BUILD_DIR"/* "$STAGE/opt/maluma-kitchen-icecream/"
else
  echo "WARNING: No flet linux build output found. Packaging source fallback."
  # Source fallback (requires python3 + deps on target)
  for d in core ui locales assets plugins binaries scripts; do
    if [ -d "$d" ]; then cp -r "$d" "$STAGE/opt/maluma-kitchen-icecream/"; fi
  done
  cp main.py requirements.txt pyproject.toml README.md "$STAGE/opt/maluma-kitchen-icecream/" 2>/dev/null || true
fi

# Ensure resources are present
for d in binaries locales assets plugins; do
  if [ -d "$d" ]; then
    mkdir -p "$STAGE/opt/maluma-kitchen-icecream/$d"
    cp -r "$d"/* "$STAGE/opt/maluma-kitchen-icecream/$d/" 2>/dev/null || true
  fi
done

# Detect executable
EXEC=""
for name in MalumaKitchenIceCream maluma_kitchen_icecream maluma-kitchen-icecream main; do
  if [ -f "$STAGE/opt/maluma-kitchen-icecream/$name" ]; then
    EXEC="$name"
    break
  fi
done
if [ -z "$EXEC" ]; then
  EXEC=$(find "$STAGE/opt/maluma-kitchen-icecream" -maxdepth 1 -type f -executable ! -name "*.so" | head -n 1 | xargs -r basename || true)
fi

cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Maintainer: SaneHyuke <sanehyuke@users.noreply.github.com>
Depends: libgtk-3-0, libgstreamer1.0-0, libgstreamer-plugins-base1.0-0
Description: MALUMA KITCHEN ICECREAM - Android ROM kitchen (multiplatform)
 A modern ROM kitchen inspired by CRB Kitchen, built with Python/Flet.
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
StartupWMClass=maluma_kitchen_icecream
EOF

if [ -n "$EXEC" ]; then
  chmod +x "$STAGE/opt/maluma-kitchen-icecream/$EXEC" || true
  cat > "$STAGE/usr/bin/maluma-kitchen-icecream" <<EOF
#!/usr/bin/env bash
cd /opt/maluma-kitchen-icecream
exec /opt/maluma-kitchen-icecream/${EXEC} "\$@"
EOF
else
  # Source fallback launcher
  cat > "$STAGE/usr/bin/maluma-kitchen-icecream" <<'EOF'
#!/usr/bin/env bash
cd /opt/maluma-kitchen-icecream
exec python3 main.py "$@"
EOF
fi
chmod 755 "$STAGE/usr/bin/maluma-kitchen-icecream"

if [ -f "assets/icons/maluma-kitchen-icecream.png" ]; then
  cp assets/icons/maluma-kitchen-icecream.png "$STAGE/usr/share/icons/hicolor/256x256/apps/maluma-kitchen-icecream.png"
  mkdir -p "$STAGE/usr/share/pixmaps"
  cp assets/icons/maluma-kitchen-icecream.png "$STAGE/usr/share/pixmaps/maluma-kitchen-icecream.png"
fi
# Install extra icon sizes if present
for s in 128 64 48 32; do
  if [ -f "assets/icons/maluma-kitchen-icecream-${s}.png" ]; then
    mkdir -p "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps"
    cp "assets/icons/maluma-kitchen-icecream-${s}.png" "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps/maluma-kitchen-icecream.png"
  fi
done

dpkg-deb --build "$STAGE" "$DIST_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"
echo "Built $DIST_DIR/${PKG_NAME}_${VERSION}_${ARCH}.deb"
