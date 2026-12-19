#!/usr/bin/env bash
# Instalador portátil do MALUMA KITCHEN ICECREAM para Linux (sem .deb e sem root).
#
# Uso:
#   ./install-linux.sh [APP_DIR] [--prefix DIR] [--uninstall]
#
# - APP_DIR: pasta com o executável MALUMA-KITCHEN-ICECREAM (padrão: ./MALUMA-KITCHEN-ICECREAM)
# - --prefix: destino (padrão: ~/.local)
# - --uninstall: remove a instalação
set -euo pipefail

PREFIX="${HOME}/.local"
APP_SRC=""
DO_UNINSTALL=0

usage() {
  sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --uninstall) DO_UNINSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) APP_SRC="$1"; shift ;;
  esac
done

APP_DEST="${PREFIX}/opt/maluma-kitchen-icecream"
BIN_PATH="${PREFIX}/bin/maluma-kitchen-icecream"
DESKTOP_DIR="${PREFIX}/share/applications"
DESKTOP_FILE="${DESKTOP_DIR}/maluma-kitchen-icecream.desktop"
ICON_DIR="${PREFIX}/share/icons/hicolor/256x256/apps"
ICON_FILE="${ICON_DIR}/maluma-kitchen-icecream.png"

if [ "$DO_UNINSTALL" = 1 ]; then
  rm -rf "$APP_DEST" "$BIN_PATH" "$DESKTOP_FILE" "$ICON_FILE" "$DESKTOP_DIR/mimeinfo.cache"
  command -v update-desktop-database >/dev/null 2>&1 && [ -d "$DESKTOP_DIR" ] && update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
  # Remove apenas diretórios vazios pertencentes à instalação.
  rmdir "$ICON_DIR" "$DESKTOP_DIR" "$(dirname "$BIN_PATH")" "$(dirname "$APP_DEST")" 2>/dev/null || true
  echo "MALUMA KITCHEN ICECREAM removido de ${PREFIX}."
  exit 0
fi

if [ -z "$APP_SRC" ]; then
  for candidate in ./MALUMA-KITCHEN-ICECREAM ./dist/MALUMA-KITCHEN-ICECREAM ./MalumaKitchenIceCream ./dist/MalumaKitchenIceCream; do
    if [ -d "$candidate" ]; then APP_SRC="$candidate"; break; fi
  done
fi

if [ -z "$APP_SRC" ] || [ ! -d "$APP_SRC" ]; then
  echo "ERRO: pasta do app não encontrada. Passe o caminho: ./install-linux.sh /caminho/MALUMA-KITCHEN-ICECREAM" >&2
  exit 1
fi
# Executável principal dentro da pasta do app (MALUMA-KITCHEN-ICECREAM ou legado MalumaKitchenIceCream).
APP_BIN=""
for exe_name in MALUMA-KITCHEN-ICECREAM MalumaKitchenIceCream; do
  if [ -x "$APP_SRC/$exe_name" ]; then APP_BIN="$exe_name"; break; fi
done
if [ -z "$APP_BIN" ]; then
  APP_BIN="$(find "$APP_SRC" -maxdepth 1 -type f -executable ! -name "*.so" | head -n 1 | xargs -r basename)"
fi
if [ -z "$APP_BIN" ] || [ ! -x "$APP_SRC/$APP_BIN" ]; then
  echo "ERRO: $APP_SRC/MALUMA-KITCHEN-ICECREAM não é executável." >&2
  exit 1
fi

echo "Instalando em ${PREFIX} (sem root)..."
rm -rf "$APP_DEST"
mkdir -p "$APP_DEST"
cp -r "$APP_SRC"/. "$APP_DEST"/
chmod +x "$APP_DEST/$APP_BIN"

mkdir -p "$(dirname "$BIN_PATH")"
cat > "$BIN_PATH" <<EOF
#!/usr/bin/env bash
exec "${APP_DEST}/${APP_BIN}" "\$@"
EOF
chmod 755 "$BIN_PATH"

mkdir -p "$DESKTOP_DIR" "$ICON_DIR"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Name=MALUMA KITCHEN ICECREAM
Comment=Android ROM kitchen
Exec=${BIN_PATH}
Icon=maluma-kitchen-icecream
Terminal=false
Type=Application
Categories=Utility;Development;
StartupWMClass=MALUMA-KITCHEN-ICECREAM
EOF

if [ -f "assets/icons/maluma-kitchen-icecream.png" ]; then
  cp "assets/icons/maluma-kitchen-icecream.png" "$ICON_FILE"
fi

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true

echo
echo "Instalado com sucesso:"
echo "  app:     ${APP_DEST}"
echo "  comando: ${BIN_PATH}"
echo "  menu:    ${DESKTOP_FILE}"
echo
case ":${PATH}:" in
  *":${PREFIX}/bin:"*) echo "Rode: maluma-kitchen-icecream" ;;
  *) echo "Adicione ${PREFIX}/bin ao PATH ou rode: ${BIN_PATH}" ;;
esac
