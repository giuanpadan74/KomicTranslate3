#!/usr/bin/env bash
# Crea il .dmg di KomicTranslate3 dal .app generato da PyInstaller.
# Uso: ./installer/builddmg.sh [versione] [suffisso-architettura]
# Es.:  ./installer/builddmg.sh 3.0.2 -intel  ->  kt-3.0.2-mac-intel.dmg
# Richiede macOS. Usa create-dmg (brew) se presente, altrimenti hdiutil (stdlib).
set -euo pipefail

cd "$(dirname "$0")/.."
VERSION="${1:-3.0.2}"
SUFFIX="${2:-}"
APP="dist/Comic Translate.app"
DMG="dist/kt-${VERSION}-mac${SUFFIX}.dmg"

if [ ! -d "$APP" ]; then
    echo "ERRORE: $APP non trovato. Esegui prima: pyinstaller installer/ct-mac.spec" >&2
    exit 1
fi

rm -f "$DMG"

if command -v create-dmg >/dev/null 2>&1; then
    echo "Creazione DMG con create-dmg..."
    create-dmg \
        --volname "Comic Translate ${VERSION}" \
        --volicon "resources/icons/icon.icns" \
        --window-pos 200 120 \
        --window-size 640 480 \
        --icon-size 128 \
        --icon "Comic Translate.app" 180 170 \
        --app-drop-link 460 170 \
        --hide-extension "Comic Translate.app" \
        --no-internet-enable \
        "$DMG" "$APP"
else
    echo "create-dmg non trovato: uso hdiutil (nativo macOS)..."
    STAGE="$(mktemp -d)"
    cp -R "$APP" "$STAGE/"
    ln -s /Applications "$STAGE/Applications"
    hdiutil create -volname "Comic Translate ${VERSION}" \
        -srcfolder "$STAGE" -ov -format UDZO "$DMG"
    rm -rf "$STAGE"
fi

echo "DMG pronto: $DMG"
ls -lh "$DMG"
