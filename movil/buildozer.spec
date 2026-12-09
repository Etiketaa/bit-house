[app]

# Nombre que se ve debajo del ícono en el lanzador.
title = Bit House

package.name = bithouse
package.domain = com.francoparedes

# El árbol que se empaqueta es esta carpeta. `preparar.sh` copia acá `backend/`
# y `assets/` desde la raíz del proyecto, porque python-for-android no sigue
# enlaces simbólicos al armar el tar del APK.
source.dir = .
source.include_exts = py,png,jpg,jpeg,ttf,json
source.exclude_dirs = bin,.buildozer,__pycache__,salida

version = 1.0.0

# Pillow dibuja el presupuesto; Kivy y pyjnius (MediaStore + Intent) vienen
# como dependencias automáticas de Kivy.
requirements = python3,kivy,pillow

icon.filename = %(source.dir)s/icon.png
presplash.filename = %(source.dir)s/presplash.png
presplash.color = #F4EDE1

orientation = portrait
fullscreen = 0

# Android 10 o superior: permite guardar en la galería con MediaStore sin
# pedir permisos de almacenamiento.
android.api = 34
android.minapi = 29
android.accept_sdk_license = True
android.private_storage = True

# arm64-v8a cubre el teléfono de Franco; x86_64 permite probar en emulador.
android.archs = arm64-v8a, x86_64

[buildozer]
log_level = 2
warn_on_root = 0
