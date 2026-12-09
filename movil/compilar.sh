#!/usr/bin/env bash
# Compila el APK de debug. Deja el archivo en movil/bin/.
#
# Requisitos ya preparados en este equipo:
#   ~/.venvs/buildozer          buildozer, cython, cmake
#   ~/.local/opt/jdk17          JDK 17 (buildozer no acepta el 21 del sistema)
#   ~/.local/bin                autoconf, automake, libtool para libffi
set -euo pipefail
cd "$(dirname "$0")"

export JAVA_HOME="${JAVA_HOME:-$HOME/.local/opt/jdk17}"
export PATH="$HOME/.local/bin:$HOME/.venvs/buildozer/bin:$JAVA_HOME/bin:$PATH"
# buildozer decide si puede usar `pip --user` según esta variable: dentro de un
# venv el `--user` de pip falla, así que hay que avisarle que está en uno.
export VIRTUAL_ENV="$HOME/.venvs/buildozer"

./preparar.sh
exec buildozer android debug "$@"
