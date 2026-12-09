"""Datos de la empresa, paleta de color y textos fijos del presupuesto."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# --- Rutas -------------------------------------------------------------------
DIR_FUENTES = RAIZ / "assets" / "fonts"
RUTA_EMBLEMA = RAIZ / "assets" / "logo-emblema.png"

# En Vercel el filesystem es efímero: usar /tmp. Localmente se usa la carpeta salida/.
import os as _os
_raiz_salida = _os.environ.get("BIT_HOUSE_SALIDA")
if _raiz_salida:
    DIR_SALIDA = Path(_raiz_salida)
elif _os.environ.get("VERCEL"):
    DIR_SALIDA = Path("/tmp/bit-house-salida")
else:
    DIR_SALIDA = RAIZ / "salida"

# --- Medidas del lienzo (grilla base; el render exporta a 2x) -----------------
ANCHO_BASE = 1024
ALTO_MINIMO_BASE = 1440
ESCALA_EXPORT = 2

# --- Paleta ------------------------------------------------------------------
# Identidad cálida: fondo beige, superficies blancas, acento azul de marca.
PALETA = {
    "fondo": "#F4EDE1",
    "fondo_oscuro": "#EDE3D3",
    "superficie": "#FFFFFF",
    "borde": "#E6DBC8",
    "tinta": "#24211D",
    "texto": "#5E574D",
    "tenue": "#8E8474",
    "acento": "#1B4F8A",
    "acento_claro": "#E4EDF8",
    "pastel": "#F1E8D8",
    "blanco": "#FFFFFF",
}

# --- Datos de la empresa -----------------------------------------------------
EMPRESA = {
    "nombre": "Bit House",
    "subtitulo": "SERVICIO TÉCNICO ESPECIALIZADO",
    "telefono": "291 527 5183",
    "responsable": "Franco Paredes",
    "direccion": "Belgrano 3529",
    "ciudad": "Ingeniero White / Bahía Blanca",
    "instagram": "@bithouse.st",
    "horario": "Lunes a viernes · 09:00 a 18:00",
    "slogan": "Reparamos · Retiramos · Devolvemos",
}

# --- Reglas de negocio -------------------------------------------------------
VALIDEZ_DIAS = 14
GARANTIA_DIAS_POR_DEFECTO = 30

ACLARACIONES = [
    "El precio informado corresponde únicamente al trabajo cotizado.",
    "Los trabajos adicionales que surjan durante el diagnóstico se informan "
    "y se autorizan con el cliente antes de realizarlos.",
    "Retiro y devolución gratuitos una vez aceptado el presupuesto.",
    "Presupuesto válido por 14 días. Pago en efectivo o transferencia bancaria.",
]
