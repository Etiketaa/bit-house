"""
Guardar el presupuesto en la galería de Android y compartirlo.

En escritorio (para probar la interfaz) guarda el PNG en ~/Descargas y no abre
ningún selector. En Android usa MediaStore, así no hacen falta permisos de
almacenamiento en Android 10 o superior.
"""

from __future__ import annotations

from pathlib import Path

try:  # En escritorio no existen los módulos de Android.
    from jnius import autoclass  # noqa: F401
    from android import mActivity  # noqa: F401

    ANDROID = True
except Exception:  # noqa: BLE001 - cualquier falla de import equivale a "no es Android"
    ANDROID = False

_ultima_ruta = ""


def _carpeta_descargas() -> Path:
    for nombre in ("Descargas", "Downloads"):
        destino = Path.home() / nombre
        if destino.exists():
            return destino
    destino = Path.home() / "Descargas"
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def guardar_en_galeria(png: bytes, nombre: str) -> str:
    """Guarda el PNG y devuelve el URI para compartirlo."""
    global _ultima_ruta

    if not ANDROID:
        destino = _carpeta_descargas() / nombre
        destino.write_bytes(png)
        _ultima_ruta = str(destino)
        return destino.as_uri()

    VERSION = autoclass("android.os.Build$VERSION")
    if VERSION.SDK_INT < 29:
        raise RuntimeError("Hace falta Android 10 o superior para guardar la imagen.")

    ContentValues = autoclass("android.content.ContentValues")
    MediaStore = autoclass("android.provider.MediaStore$Images$Media")
    # Las claves de ContentValues no son strings libres: MediaProvider rechaza
    # cualquier columna que no exista ("Invalid column MIME_TYPE"). Se usan las
    # constantes de MediaStore, que traen el nombre real de cada columna.
    Columnas = autoclass("android.provider.MediaStore$MediaColumns")
    # Los enteros hay que pasarlos como Integer de Java: con un int de Python,
    # pyjnius no elige entre las sobrecargas numéricas de put() y falla.
    Entero = autoclass("java.lang.Integer")
    resolver = mActivity.getContentResolver()

    valores = ContentValues()
    valores.put(Columnas.DISPLAY_NAME, nombre)
    valores.put(Columnas.MIME_TYPE, "image/png")
    valores.put(Columnas.RELATIVE_PATH, "Pictures/Bit House")
    valores.put(Columnas.IS_PENDING, Entero(1))

    uri = resolver.insert(MediaStore.EXTERNAL_CONTENT_URI, valores)
    if uri is None:
        raise RuntimeError("Android no permitió crear la imagen en la galería.")

    salida = resolver.openOutputStream(uri)
    try:
        try:
            salida.write(png)
        except TypeError:  # pyjnius antiguo no acepta bytes directos
            salida.write(bytearray(png))
        salida.flush()
    finally:
        salida.close()

    # Recién ahora la imagen es visible para el resto de las apps.
    pendiente = ContentValues()
    pendiente.put(Columnas.IS_PENDING, Entero(0))
    resolver.update(uri, pendiente, None, None)
    _ultima_ruta = str(uri)
    return str(uri)


def compartir(uri: str, nombre: str) -> None:
    """Abre el selector de Android con la imagen adjunta."""
    if not ANDROID:
        return

    from android.runnable import run_on_ui_thread

    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    ClipData = autoclass("android.content.ClipData")
    resolver = mActivity.getContentResolver()

    def lanzar() -> None:
        intent = Intent(Intent.ACTION_SEND)
        intent.setType("image/png")
        intent.putExtra(Intent.EXTRA_STREAM, Uri.parse(uri))
        # Desde Android 10 el permiso de lectura se otorga por ClipData; sin
        # esto WhatsApp abre pero no encuentra la imagen.
        intent.setClipData(ClipData.newUri(resolver, nombre, Uri.parse(uri)))
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        mActivity.startActivity(Intent.createChooser(intent, f"Compartir {nombre}"))

    run_on_ui_thread(lanzar)()


def texto_compartir() -> str:
    if ANDROID:
        return "Elegí WhatsApp en la lista para mandarlo."
    return f"Guardado en {_ultima_ruta} (en Android se abre el selector)."


def texto_guardar() -> str:
    if ANDROID:
        return "Guardado en la galería: Pictures/Bit House."
    return f"Guardado en {_ultima_ruta}"
