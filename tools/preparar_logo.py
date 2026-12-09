"""
Prepara el emblema de Bit House a partir del logo original.

El logo original (`bithousemodelo`/`bithouselogo`) viene como JPEG sobre fondo negro
y trae el texto "BIT HOUSE" incorporado. Para el diseño del presupuesto en tonos
beige/pastel necesitamos solo el emblema (casa + B + circuitería) con fondo
transparente; el texto de marca se compone tipográficamente en el render.

Uso:
    python tools/preparar_logo.py [ruta/logo.jpg]
Salida:
    assets/logo-embblema.png
"""
from pathlib import Path
import sys

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "assets" / "logo-emblema.png"
LOGO_POR_DEFECTO = Path("/home/franco/Proyectos/whatsapp-bot-reparaciones/bithouselogo.jpeg")

# Umbral de luminancia bajo el cual un píxel se considera "fondo negro".
UMBRAL_FONDO = 45
# Umbral a partir del cual un píxel se considera "blanco de la marca".
UMBRAL_BLANCO = 170
# Los blancos del emblema (la casa) se pasan a azul de marca: sobre una pastilla
# blanca no se verían.
AZUL_MARCA = (15, 58, 99)


def transparentar_fondo(imagen: Image.Image) -> Image.Image:
    """Convierte los píxeles oscuros (fondo negro) en píxeles transparentes."""
    rgba = imagen.convert("RGBA")
    pixeles = rgba.load()
    ancho, alto = rgba.size
    for y in range(alto):
        for x in range(ancho):
            r, g, b, a = pixeles[x, y]
            luminancia = 0.299 * r + 0.587 * g + 0.114 * b
            if luminancia < UMBRAL_FONDO:
                pixeles[x, y] = (r, g, b, 0)
    return rgba


def azulear_blancos(imagen: Image.Image) -> Image.Image:
    """Pinta los blancos de la marca con el azul de Bit House."""
    pixeles = imagen.load()
    ancho, alto = imagen.size
    for y in range(alto):
        for x in range(ancho):
            r, g, b, a = pixeles[x, y]
            if a == 0:
                continue
            luminancia = 0.299 * r + 0.587 * g + 0.114 * b
            if luminancia >= UMBRAL_BLANCO:
                pixeles[x, y] = (*AZUL_MARCA, a)
    return imagen


def recortar_emblema(imagen: Image.Image) -> Image.Image:
    """Recorta el emblema: desde arriba hasta el hueco previo al texto de marca."""
    alfa = imagen.getchannel("A")
    ancho, alto = imagen.size
    perfil = [sum(1 for x in range(ancho) if alfa.getpixel((x, y)) > 0) for y in range(alto)]

    # Buscamos el primer hueco horizontal amplio después de la mitad superior.
    inicio = int(alto * 0.25)
    y = inicio
    while y < alto:
        if all(conteo == 0 for conteo in perfil[y : y + 12]):
            return imagen.crop((0, 0, ancho, y))
        y += 6
    return imagen


def main() -> None:
    origen = Path(sys.argv[1]) if len(sys.argv) > 1 else LOGO_POR_DEFECTO
    if not origen.exists():
        raise SystemExit(f"No encontré el logo en {origen}")

    imagen = Image.open(origen)
    logo = recortar_emblema(azulear_blancos(transparentar_fondo(imagen)))

    # Recorte final al contenido visible, con un margen chico.
    caja = logo.getchannel("A").getbbox()
    if caja:
        margen = 6
        x0 = max(0, caja[0] - margen)
        y0 = max(0, caja[1] - margen)
        x1 = min(logo.width, caja[2] + margen)
        y1 = min(logo.height, caja[3] + margen)
        logo = logo.crop((x0, y0, x1, y1))

    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    logo.save(SALIDA)
    print(f"Emblema guardado en {SALIDA} ({logo.width}x{logo.height})")


if __name__ == "__main__":
    main()
