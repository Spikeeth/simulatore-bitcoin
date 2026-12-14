#!/bin/sh
# Segna una versione nuova: chi ha la pagina aperta vede "Aggiorna". Uso: sh scripts/rilascio.sh
cd "$(dirname "$0")/.." || exit 1
V=$(date -u +%Y%m%d%H%M)
sed -i "s/<meta name=\"app-version\" content=\"[^\"]*\">/<meta name=\"app-version\" content=\"$V\">/; s/app\.js?v=[^\"]*\"/app.js?v=$V\"/" index.html
sed -i "s/\"v\":\"[0-9]*\"/\"v\":\"$V\"/" version.json
echo "Versione $V"
