"""Datos de la empresa, paleta de color y textos fijos del presupuesto."""

from pathlib import Path
import os as _os

# --- Rutas -------------------------------------------------------------------
RAIZ = Path(__file__).resolve().parent.parent

DIR_FUENTES = RAIZ / "assets" / "fonts"
RUTA_EMBLEMA = RAIZ / "assets" / "logo-emblema.png"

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

# --- Conexión a Redis --------------------------------------------------------
# La URL completa (con password) se lee SOLO de variables de entorno:
# REDIS_URL se configura en el dashboard de Vercel o en un .env local.
# Nunca guardar credenciales en el código.
_REDIS_URL = _os.environ.get("REDIS_URL")

try:
    import redis as _redis
    _kv_client = _redis.from_url(_REDIS_URL, decode_responses=True) if _REDIS_URL else None
    if _kv_client is not None:
        _kv_client.ping()
except Exception:
    _kv_client = None

# Nombres de keys en KV
_KV_MODULO_KEY = "bit_house:modulo_precio"
_KV_BATERIA_MULT = "bit_house:bateria_multiplicador"
_KV_PIN_MIN = "bit_house:pin_minimo"
_KV_PIN_MAX = "bit_house:pin_maximo"

# --- Rutas de salida ---------------------------------------------------------
# En Vercel el filesystem es efímero: usar /tmp. Localmente se usa la carpeta salida/.
_salida_configurada = _os.environ.get("BIT_HOUSE_SALIDA")
if _salida_configurada:
    DIR_SALIDA = Path(_salida_configurada)
elif _os.environ.get("VERCEL"):
    DIR_SALIDA = Path("/tmp/bit-house-salida")
else:
    DIR_SALIDA = RAIZ / "salida"


# --- Funciones de KV (Redis) -----------------------------------------------
def get_kv():
    """Retorna el cliente KV (Redis) o None si no está disponible."""
    return _kv_client


def set_kv(key: str, value) -> None:
    """Guarda un value en KV bajo la key indicada."""
    if _kv_client is not None:
        try:
            _kv_client.set(key, value)
        except Exception:
            pass


def get_kv_value(key: str):
    """Obtiene un value de KV por key."""
    if _kv_client is not None:
        try:
            return _kv_client.get(key)
        except Exception:
            return None
    return None


def incr_kv(key: str, amount: int = 1) -> int:
    """Incrementa un contador en KV."""
    if _kv_client is not None:
        try:
            return _kv_client.incrby(key, amount)
        except Exception:
            return 0
    return 0


def del_kv(key: str) -> None:
    """Borra una key de KV."""
    if _kv_client is not None:
        try:
            _kv_client.delete(key)
        except Exception:
            pass


# --- Propiedades derivadas de las reglas de negocio ---
# Estos son los valores por defecto que uso si no hay nada guardado en KV
MODULO_MULTIPLICADOR_POR_DEFECTO = 2.5  # promedio entre 2.3 y 2.7
MULTIPLICADOR_BATTERIA = 2.0
PIN_PRECIO_MINIMO = 25000
PIN_PRECIO_MAXIMO = 35000

# Keys para KV (strings usadas en Redis)
KV_MODULO_KEY = "bit_house:modulo_precio"
KV_BATERIA_MULT = "bit_house:bateria_multiplicador"
KV_PIN_MIN = "bit_house:pin_minimo"
KV_PIN_MAX = "bit_house:pin_maximo"
KV_ULT_ACTUALIZACION = "bit_house:ult_actualizacion"
