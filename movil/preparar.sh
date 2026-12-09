#!/usr/bin/env bash
# Copia `backend/` y `assets/` al árbol que empaqueta buildozer.
#
# python-for-android arma el tar del APK con os.walk, que no entra en los
# enlaces simbólicos: si `movil/backend` fuera un symlink, el APK saldría sin
# el motor de render. Por eso se copia de verdad antes de compilar.
set -euo pipefail
cd "$(dirname "$0")"

rm -rf backend assets
mkdir -p backend assets
# Las barras finales importan: sin ellas rsync anida la carpeta adentro.
rsync -a --exclude '__pycache__' --exclude 'salida' ../backend/ backend/
rsync -a ../assets/ assets/
find backend assets -name '__pycache__' -prune -exec rm -rf {} +

echo "Fuentes listas: $(find backend assets -type f | wc -l) archivos."
