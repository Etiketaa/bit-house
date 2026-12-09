# App Android de Bit House

Misma idea que la web: formulario → PNG del presupuesto. La diferencia es que
acá el render corre **dentro del teléfono**, así que se puede armar y mandar un
presupuesto sin PC y sin internet.

## Qué hay en esta carpeta

| Archivo | Qué hace |
|---|---|
| `main.py` | Pantallas (formulario y resultado), lógica de conceptos y total |
| `ui.py` | Widgets con la identidad beige/pastel; los colores salen de `backend/config.py` |
| `android_share.py` | Guarda el PNG en la galería (MediaStore) y abre el selector de Android |
| `buildozer.spec` | Configuración de python-for-android |
| `preparar.sh` | Copia `backend/` y `assets/` acá antes de compilar |
| `compilar.sh` | Prepara las fuentes y compila el APK de debug |
| `icon.png` / `presplash.png` | Ícono del lanzador y pantalla de arranque |

`movil/backend` y `movil/assets` **son copias generadas** por `preparar.sh`. No se
editan a mano: se edita la versión de la raíz del proyecto y se vuelve a correr.

## Compilar

```bash
cd ~/Proyectos/bit-house/movil
./compilar.sh
```

El APK queda en `movil/bin/bithouse-1.0.0-arm64-v8a_armeabi-v7a-debug.apk`
(el nombre exacto lo imprime buildozer al final).

La primera compilación descarga SDK, NDK (~2 GB) y compila Python, Kivy y Pillow:
puede tardar 40 minutos o más. Las siguientes reusan la caché de
`movil/.buildozer/` y `~/.buildozer/`.

## Entorno que necesita el build

| Cosa | Dónde |
|---|---|
| buildozer, cython, cmake | `~/.venvs/buildozer` (`compilar.sh` lo pone en el `PATH`) |
| JDK 17 | `~/.local/opt/jdk17` (buildozer rechaza el JDK 21 del sistema) |
| autoconf, automake, libtool, m4 | `~/.local/bin` (los necesita `libffi` dentro de python-for-android) |

`compilar.sh` exporta `VIRTUAL_ENV`: sin esa variable buildozer intenta
`pip install --user` y falla dentro de un entorno virtual.

## Instalar en el teléfono

1. Pasar el APK al teléfono (cable, `adb install` o `python3 -m http.server` en la PC).
2. Al abrirlo, Android pide habilitar *instalar apps de origen desconocido*.
3. Es un APK de **debug**, firmado con la clave de debug: sirve para uso propio,
   no para Play Store.

Arquitecturas incluidas: `arm64-v8a` (teléfonos modernos) y `x86_64` (emulador).
No incluye `armeabi-v7a`: un teléfono de 32 bits no lo va a poder instalar.

## Dónde guarda las cosas

- PNG compartidos/guardados: `Pictures/Bit House` de la galería.
- Contador de números: `numero_presupuesto.json` dentro del almacenamiento
  privado de la app (`App.user_data_dir`), así sobrevive a las actualizaciones.
- Última previsualización: `presupuesto.png` en el mismo directorio privado.

El número se consume al **compartir o guardar**, igual que en la web se consume
al descargar: previsualizar no gasta número.

## Trampas

1. **No hay symlinks.** python-for-android arma el tar con `os.walk`, que no
   entra en enlaces simbólicos; por eso `preparar.sh` copia de verdad.
2. **`rsync` anida si el destino no termina en barra.** En `preparar.sh` las
   rutas van con `/` final a propósito.
3. **Pillow en el APK es la receta 11.3.0** de python-for-android, no
   necesariamente la misma versión que usa la web.
4. **Android 10+ como mínimo** (`android.minapi = 29`): es lo que permite usar
   MediaStore sin pedir permiso de almacenamiento.
5. **`backend/app.py` viaja en el APK pero no se importa**: solo se usan
   `backend.render` y `backend.presupuesto`. FastAPI no está en el APK.
