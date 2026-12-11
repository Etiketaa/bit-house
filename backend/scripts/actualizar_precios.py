"""Actualización de precios de repuestos desde multibahia.com y Google Sheets.

Credenciales (ver .env.example):
    MULTIBHI_USUARIO, MULTIBHI_CLAVE, MULTIBHI_URL
    GOOGLE_SHEETS_URL, GOOGLE_CREDENTIALS_JSON
    REDIS_URL

multibahia.com es ASP.NET WebForms: el catálogo se carga con el PageMethod
``ArmarCatalogo``, que devuelve HTML con las tarjetas de productos y precios.
"""
from __future__ import annotations

import json
import logging
import os
import re
import statistics
import time
from pathlib import Path

from backend.config import (
    KV_MODULO_KEY,
    KV_BATERIA_MULT,
    KV_PIN_MIN,
    KV_PIN_MAX,
    KV_ULT_ACTUALIZACION,
    MODULO_MULTIPLICADOR_POR_DEFECTO,
    MULTIPLICADOR_BATTERIA,
    PIN_PRECIO_MINIMO,
    PIN_PRECIO_MAXIMO,
    get_kv,
    get_kv_value,
    incr_kv,
    del_kv,
    set_kv,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("actualizar_precios")

URL_BASE = os.environ.get("MULTIBHI_URL", "https://multibahia.com").rstrip("/")
USUARIO = os.environ.get("MULTIBHI_USUARIO", "")
CLAVE = os.environ.get("MULTIBHI_CLAVE", "")
SHEETS_URL = os.environ.get("GOOGLE_SHEETS_URL", "")
SHEETS_CREDENCIALES = os.environ.get("GOOGLE_CREDENTIALS_JSON", "")

PREFIJO_KV = "bit_house:proveedores:multibahia"

# Categorías reales del árbol de multibahia.com
CATEGORIAS = {
    "modulos": 143,   # MODULOS / PANTALLAS (633 artículos)
    "baterias": 147,  # BATERIAS (165 artículos)
}
FILTRO_CATEGORIA = (
    " and Articulos.Codigo in "
    "(select CodArt from Articulos_Categ_Web where NroCat={})"
)


# ------------------------------
# Reglas de negocio (compatibilidad)
# ------------------------------
def aplicar_multiplicador_modulo(precio_base: float, modelo: str = "") -> float:
    modelo_lower = modelo.lower() if modelo else ""
    if any(k in modelo_lower for k in ["base", "standard", "entrada", "economy"]):
        mult = 2.3
    elif any(k in modelo_lower for k in ["pro", "premium", "alto", "max", "professional"]):
        mult = 2.7
    else:
        mult = MODULO_MULTIPLICADOR_POR_DEFECTO
    return round(precio_base * mult, 2)


def aplicar_multiplicador_bateria(precio_base: float) -> float:
    return round(precio_base * MULTIPLICADOR_BATTERIA, 2)


def aplicar_precio_pin(precio_base: float | None = None) -> int:
    if precio_base is None:
        return (PIN_PRECIO_MINIMO + PIN_PRECIO_MAXIMO) // 2
    return max(PIN_PRECIO_MINIMO, min(PIN_PRECIO_MAXIMO, round(precio_base)))


# ------------------------------
# multibahia.com
# ------------------------------
def iniciar_sesion():
    """Hace login en multibahia.com y devuelve una Session autenticada."""
    import requests
    from bs4 import BeautifulSoup

    if not USUARIO or not CLAVE:
        raise RuntimeError("Faltan MULTIBHI_USUARIO y MULTIBHI_CLAVE")

    sesion = requests.Session()
    sesion.headers.update({"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})

    respuesta = sesion.get(f"{URL_BASE}/login.aspx", timeout=30)
    respuesta.raise_for_status()
    sopa = BeautifulSoup(respuesta.text, "html.parser")

    def oculto(nombre: str) -> str:
        campo = sopa.find("input", {"name": nombre})
        return campo.get("value", "") if campo else ""

    datos = {
        "__EVENTTARGET": "",
        "__EVENTARGUMENT": "",
        "__VIEWSTATE": oculto("__VIEWSTATE"),
        "__VIEWSTATEGENERATOR": oculto("__VIEWSTATEGENERATOR"),
        "__EVENTVALIDATION": oculto("__EVENTVALIDATION"),
        "ctl00$ContentPlaceHolder$txtNomUsu": USUARIO,
        "ctl00$ContentPlaceHolder$txtPasUsu": CLAVE,
        "ctl00$ContentPlaceHolder$btnLogin": "Aceptar",
    }
    respuesta = sesion.post(f"{URL_BASE}/login.aspx", data=datos, timeout=30)
    respuesta.raise_for_status()
    if "txtNomUsu" in respuesta.text:
        raise RuntimeError("multibahia rechazó el login (usuario o clave incorrectos)")
    logger.info("Login en multibahia OK")
    return sesion


def consultar_catalogo(sesion, filtro_sql: str, pagina: int = 0):
    """Llama al PageMethod ArmarCatalogo y devuelve el HTML parseado."""
    from bs4 import BeautifulSoup

    carga = {
        "qStr": f"pag={pagina}",
        "ComoVe": "c",
        "nCli": "743",
        "nLis": "0",
        "Provin": "1",
        "cIVA": "7",
        "tBus": filtro_sql,
        "rol": "C",
    }
    respuesta = sesion.post(
        f"{URL_BASE}/Catalogo.aspx/ArmarCatalogo",
        data=json.dumps(carga),
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=60,
    )
    respuesta.raise_for_status()
    return BeautifulSoup(respuesta.json()["d"], "html.parser")


def parsear_precio(texto: str) -> float:
    """Convierte '15,000.00' o '15.000,00' a float.

    Algunos productos traen dos precios pegados en el mismo nodo; se toma el primero.
    """
    texto = re.sub(r"^[^\d]+", "", (texto or "").strip())
    if not texto:
        return 0.0

    # El primer separador define el formato: "," -> 15,000.00 (inglés),
    # "." -> 15.000,00 (argentino). Así un precio pegado a otro no se traga
    # al segundo (ej. "3,850.003,080.00" -> "3,850.00").
    separador = next((caracter for caracter in texto if caracter in ",."), None)
    if separador == ",":
        patrones = (r"\d{1,3}(?:,\d{3})*\.\d{2}", r"\d+\.\d{2}", r"\d+")
    elif separador == ".":
        patrones = (r"\d{1,3}(?:\.\d{3})*,\d{2}", r"\d+,\d{2}", r"\d+")
    else:
        patrones = (r"\d+",)

    limpio = ""
    for patron in patrones:
        coincidencia = re.match(patron, texto)
        if coincidencia:
            limpio = coincidencia.group(0)
            break
    if not limpio:
        return 0.0
    if "," in limpio and "." in limpio:
        if limpio.rfind(",") > limpio.rfind("."):
            return float(limpio.replace(".", "").replace(",", "."))
        return float(limpio.replace(",", ""))
    if "," in limpio:
        return float(limpio.replace(",", ".") if len(limpio.split(",")[-1]) == 2
                     else limpio.replace(",", ""))
    if "." in limpio:
        return float(limpio.replace(".", "") if len(limpio.split(".")[-1]) == 3
                     else limpio)
    return float(limpio)


def extraer_productos(sesion, id_categoria: int) -> list[dict]:
    """Recorre todas las páginas de una categoría y extrae nombre, código y precios."""
    from bs4 import BeautifulSoup

    filtro = FILTRO_CATEGORIA.format(id_categoria)
    productos: list[dict] = []
    pagina = 0

    while True:
        sopa = consultar_catalogo(sesion, filtro, pagina)
        tarjetas = sopa.select(".card.bordecat")
        if not tarjetas:
            break

        for tarjeta in tarjetas:
            parrafo = tarjeta.select_one(".card-header p")
            if parrafo is None:
                continue

            clon = BeautifulSoup(str(parrafo), "html.parser")
            insignia = clon.select_one(".badge")
            codigo = insignia.get_text(strip=True) if insignia else ""
            if insignia:
                insignia.decompose()
            nombre = clon.get_text(" ", strip=True)

            etiqueta_precio = (
                tarjeta.find("label", id=f"pre{codigo}") if codigo else None
            ) or tarjeta.select_one("label[id^='pre']")
            if etiqueta_precio is None:
                continue

            texto = tarjeta.get_text(" ", strip=True)
            coincide = re.search(r"sin impuestos nacionales:\s*\$\s*([\d,.]+)", texto)
            try:
                sin_impuestos = parsear_precio(coincide.group(1)) if coincide else None
                precio = parsear_precio(etiqueta_precio.get_text(strip=True))
            except (TypeError, ValueError):
                logger.warning(f"Precio no reconocido en {codigo}: se omite el producto")
                continue

            productos.append({
                "nombre": nombre,
                "codigo": codigo,
                "precio": precio,
                "precio_sin_impuestos": sin_impuestos,
            })

        paginas = [int(numero) for numero in re.findall(r"cambiarPagina\((\d+)\)", str(sopa))]
        ultima = max(paginas) if paginas else 0
        if pagina >= ultima:
            break
        pagina += 1

    logger.info(f"Categoría {id_categoria}: {len(productos)} productos extraídos")
    return productos


def resumir_precios(productos: list[dict]) -> dict | None:
    """Estadísticas de precios de una lista de productos."""
    precios = sorted(p["precio"] for p in productos if p.get("precio", 0) > 0)
    if not precios:
        return None
    return {
        "cantidad": len(precios),
        "minimo": precios[0],
        "mediana": round(statistics.median(precios), 2),
        "promedio": round(statistics.mean(precios), 2),
        "maximo": precios[-1],
    }


# ------------------------------
# Google Sheets (opcional)
# ------------------------------
AMBITO_SHEETS = ["https://www.googleapis.com/auth/spreadsheets.readonly"]


def ruta_token_oauth() -> Path:
    ruta = os.environ.get(
        "GOOGLE_TOKEN_PATH",
        Path.home() / ".config" / "bit-house" / "google_token.json",
    )
    return Path(ruta).expanduser()


def credenciales_oauth():
    """Carga (y renueva) el token OAuth generado por tools/autorizar_sheets.py."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    texto = os.environ.get("GOOGLE_TOKEN_JSON")
    if not texto and ruta_token_oauth().exists():
        texto = ruta_token_oauth().read_text(encoding="utf-8")
    if not texto:
        return None

    datos = json.loads(texto)
    if isinstance(datos, dict) and "installed" in datos:
        return None  # es un client_secret, no un token

    credenciales = Credentials.from_authorized_user_info(datos, AMBITO_SHEETS)
    if credenciales.expired and credenciales.refresh_token:
        credenciales.refresh(Request())
        destino = ruta_token_oauth()
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(credenciales.to_json(), encoding="utf-8")
        os.chmod(destino, 0o600)
    return credenciales if credenciales.valid else None


def leer_desde_google_sheets(url: str = "", credenciales_json: str = "") -> list[dict]:
    """Lee el Sheets con service account o con el token OAuth del usuario."""
    url = url or SHEETS_URL
    if not url:
        logger.info("Google Sheets sin URL: se omite")
        return []
    coincidencia = re.search(r"/d/([a-zA-Z0-9_-]+)", url)
    if not coincidencia:
        logger.error("URL de Google Sheets inválida")
        return []
    try:
        import gspread

        credenciales_json = credenciales_json or SHEETS_CREDENCIALES
        if credenciales_json:
            from gspread.service_account import service_account_from_dict
            credenciales = service_account_from_dict(json.loads(credenciales_json))
        else:
            credenciales = credenciales_oauth()

        if credenciales is None:
            logger.info("Google Sheets sin credenciales: corré tools/autorizar_sheets.py")
            return []

        cliente = gspread.authorize(credenciales)
        hoja = cliente.open_by_key(coincidencia.group(1)).sheet1
        return hoja.get_all_records()
    except Exception as error:
        logger.error(f"Error al leer Google Sheets: {error}")
        return []


# ------------------------------
# Punto de entrada
# ------------------------------
def actualizar_precios_diario() -> dict:
    """Scrapea multibahia, lee el Sheets si hay y guarda los resúmenes en KV."""
    logger.info("=== Iniciando actualización de precios ===")
    resultado: dict = {"rubros": {}, "fuentes": {}, "errores": []}

    try:
        sesion = iniciar_sesion()
        for rubro, id_categoria in CATEGORIAS.items():
            productos = extraer_productos(sesion, id_categoria)
            resumen = resumir_precios(productos)
            if resumen:
                resultado["rubros"][rubro] = resumen
                set_kv(f"{PREFIJO_KV}:{rubro}", json.dumps(resumen))
                set_kv(f"{PREFIJO_KV}:{rubro}:productos", json.dumps(productos))
            else:
                resultado["errores"].append(f"Sin precios para {rubro}")
        resultado["fuentes"]["multibahia"] = True
    except Exception as error:
        logger.exception("Error al scrapear multibahia")
        resultado["errores"].append(f"multibahia: {error}")

    filas = leer_desde_google_sheets()
    if filas:
        resultado["fuentes"]["sheet"] = len(filas)
        set_kv(f"{PREFIJO_KV}:sheet", json.dumps(filas))

    set_kv(KV_ULT_ACTUALIZACION, int(time.time()))
    resultado["ult_actualizacion"] = int(time.time())
    logger.info(f"Actualización finalizada: {resultado}")
    return resultado


if __name__ == "__main__":
    print(json.dumps(actualizar_precios_diario(), ensure_ascii=False, indent=2))
