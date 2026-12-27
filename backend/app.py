"""API del generador de presupuestos de Bit House."""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, presupuesto, render, scripts

RAIZ = Path(__file__).resolve().parent.parent
DIR_FRONTEND = RAIZ / "frontend"
DIR_SALIDA = config.DIR_SALIDA
CONTADOR = presupuesto.Contador()

app = FastAPI(title="Bit House · Generador de presupuestos", version="1.0.0")


# --- Modelos -----------------------------------------------------------------
class Cliente(BaseModel):
    nombre: str = ""
    telefono: str = ""
    direccion: str = ""


class Equipo(BaseModel):
    nombre: str = ""
    falla: str = ""


class Item(BaseModel):
    concepto: str = ""
    precio: float | str = 0


class Presupuesto(BaseModel):
    numero: str = ""
    fecha: str = ""
    cliente: Cliente = Field(default_factory=Cliente)
    equipo: Equipo = Field(default_factory=Equipo)
    items: list[Item] = Field(default_factory=list)
    total: float | str | None = None
    tiempo_horas: int | None = None
    garantia_dias: int = config.GARANTIA_DIAS_POR_DEFECTO
    observaciones: str = ""
    validez_dias: int = config.VALIDEZ_DIAS


class Solicitud(BaseModel):
    presupuesto: Presupuesto


class SolicitudNumero(BaseModel):
    numero: str


# --- Utilidades --------------------------------------------------------------
def siguiente_numero() -> str:
    return CONTADOR.siguiente()


def _normalizar(presupuesto_crudo: Presupuesto) -> dict:
    datos = presupuesto.normalizar(presupuesto_crudo.model_dump(), siguiente_numero())
    return datos


# --- Rutas -------------------------------------------------------------------
@app.get("/")
def index() -> FileResponse:
    return FileResponse(DIR_FRONTEND / "index.html")


@app.api_route("/manifest.json", methods=["GET", "HEAD"])
def manifest() -> FileResponse:
    return FileResponse(RAIZ / "manifest.json", media_type="application/manifest+json")


@app.api_route("/sw.js", methods=["GET", "HEAD"])
def service_worker() -> FileResponse:
    return FileResponse(DIR_FRONTEND / "sw.js", media_type="application/javascript")


@app.get("/calculadora")
def calculadora() -> FileResponse:
    return FileResponse(DIR_FRONTEND / "public.html")


@app.get("/api/datos-empresa")
def datos_empresa() -> dict:
    return {
        "empresa": config.EMPRESA,
        "numero_sugerido": siguiente_numero(),
        "validez_dias": config.VALIDEZ_DIAS,
        "garantia_dias": config.GARANTIA_DIAS_POR_DEFECTO,
        "aclaraciones": config.ACLARACIONES,
    }


@app.post("/api/presupuesto/previsualizar")
def previsualizar(solicitud: Solicitud) -> Response:
    datos = _normalizar(solicitud.presupuesto)
    error = presupuesto.validar(datos)
    if error:
        raise HTTPException(status_code=400, detail=error)

    contenido = render.generar_png(datos)
    return Response(
        content=contenido,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/presupuesto/descargar")
def descargar(solicitud: Solicitud) -> Response:
    datos = _normalizar(solicitud.presupuesto)
    error = presupuesto.validar(datos)
    if error:
        raise HTTPException(status_code=400, detail=error)

    contenido = render.generar_png(datos)
    render.guardar_png(datos, DIR_SALIDA / f"{datos['numero']}.png")
    CONTADOR.consumir(datos["numero"])

    nombre_archivo = f"{datos['numero']}.png"
    return Response(
        content=contenido,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{nombre_archivo}"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/api/presupuesto/consumir-numero")
def consumir_numero(solicitud: SolicitudNumero) -> dict:
    """Confirma el número usado por el PNG que se genera en el navegador."""
    CONTADOR.consumir(solicitud.numero)
    return {"numero_sugerido": siguiente_numero()}


app.mount("/assets", StaticFiles(directory=RAIZ / "assets"), name="assets")
app.mount("/static", StaticFiles(directory=DIR_FRONTEND), name="static")
app.mount("/data", StaticFiles(directory=DIR_FRONTEND / "data"), name="data")

# --- Endpoint: Actualizar precios automatizados ---
@app.post("/api/actualizar-presupuestos")
def actualizar_presupuestos():
    """Trigger manual o programado para actualizar precios de repuestos.
    - Lee Google Sheet y/web scrapping
    - Aplica reglas de negocio (módulos, baterías, pins)
    - Guarda en Vercel KV/Redis
    - Retorna estado de la operación
    """
    import sys
    try:
        from backend.scripts.actualizar_precios import actualizar_precios_diario
        resultado = actualizar_precios_diario()
        if resultado.get("errores"):
            raise RuntimeError("; ".join(resultado["errores"]))
        return {"status": "ok", "mensaje": "Actualización de precios completada", "resultado": resultado}
    except Exception as e:
        # Loguear error a stderr para que Vercel lo capture en los logs
        print(f"ERROR actualizar-presupuestos: {e}", file=sys.stderr)
        import traceback
        print(traceback.format_exc(), file=sys.stderr)
        raise HTTPException(status_code=500, detail=f"Error al actualizar precios: {str(e)}")


def _norm_busqueda(s: str) -> str:
    import unicodedata
    base = ''.join(c for c in unicodedata.normalize('NFD', str(s or '').lower()) if unicodedata.category(c) != 'Mn')
    return ''.join(ch for ch in base if ch.isalnum())


def _parsear_precio_valor(valor) -> float:
    if valor is None:
        return 0
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    if not texto:
        return 0
    limpio = re.sub(r"[^0-9,.-]", "", texto)
    if not limpio:
        return 0
    if "," in limpio and "." in limpio:
        if limpio.rfind(",") > limpio.rfind("."):
            limpio = limpio.replace(".", "").replace(",", ".")
        else:
            limpio = limpio.replace(",", "")
    elif "," in limpio:
        partes = limpio.split(",")
        limpio = limpio.replace(",", ".") if len(partes[-1]) in (1, 2) else limpio.replace(",", "")
    elif "." in limpio:
        partes = limpio.split(".")
        if len(partes[-1]) == 3:
            limpio = limpio.replace(".", "")
    try:
        return float(limpio)
    except ValueError:
        return 0


def _leer_json_kv(key: str):
    from backend.config import get_kv_value
    crudo = get_kv_value(key)
    if not crudo:
        return None
    try:
        return json.loads(crudo)
    except (TypeError, ValueError):
        return None


def _cargar_productos_multibahia() -> list[dict]:
    items = []
    for rubro, categoria in (("modulos", "Pantallas"), ("baterias", "Baterías")):
        data = _leer_json_kv(f"bit_house:proveedores:multibahia:{rubro}:productos")
        if not isinstance(data, list):
            continue
        for p in data:
            if not isinstance(p, dict):
                continue
            nombre = str(p.get("nombre") or p.get("model") or "").strip()
            precio = _parsear_precio_valor(p.get("precio") or p.get("price"))
            if not nombre or precio <= 0:
                continue
            items.append({
                "model": nombre,
                "part": str(p.get("codigo") or ("Módulo" if rubro == "modulos" else "Batería")).strip(),
                "category": categoria,
                "price": precio,
                "stock": True,
                "observation": str(p.get("observation") or ""),
            })
    return items


def _cargar_items_sheet() -> list[dict]:
    filas = _leer_json_kv("bit_house:proveedores:multibahia:sheet")
    if not isinstance(filas, list):
        return []

    def pick(fila: dict, *nombres: str) -> str:
        claves = {_norm_busqueda(k): k for k in fila.keys()}
        for nombre in nombres:
            k = claves.get(_norm_busqueda(nombre))
            if k is not None:
                return str(fila.get(k) or "").strip()
        return ""

    items = []
    for fila in filas:
        if not isinstance(fila, dict):
            continue
        modelo = pick(fila, "Modelo", "Equipo", "Nombre")
        repuesto = pick(fila, "Repuesto", "Parte", "Categoria", "Categoría", "Tipo")
        if not modelo and not repuesto:
            continue

        precio_m = _parsear_precio_valor(pick(fila, "Precio Marmes", "Marmes", "Precio"))
        precio_b = _parsear_precio_valor(pick(fila, "Precio Multibahia", "Multibahia"))
        stock_m_txt = pick(fila, "Stock Marmes")
        stock_b_txt = pick(fila, "Stock Multibahia")
        stock_m = not _norm_busqueda(stock_m_txt).startswith(("agot", "sin", "no"))
        stock_b = not _norm_busqueda(stock_b_txt).startswith(("agot", "sin", "no"))
        review = pick(fila, "Revisar", "Observacion", "Observación")
        copia = "copia" in _norm_busqueda(repuesto) or "copia" in _norm_busqueda(review)

        if precio_m > 0:
            items.append({
                "model": modelo, "part": repuesto or "Repuesto", "category": "Marmes",
                "price": precio_m, "stock": stock_m, "observation": review,
                "provider": "marmes", "copy": copia,
            })
        if precio_b > 0:
            items.append({
                "model": modelo, "part": repuesto or "Repuesto", "category": "Multibahia",
                "price": precio_b, "stock": stock_b, "observation": review,
                "provider": "multibahia", "copy": copia,
            })
    return items


def _items_estaticos(nombre_archivo: str) -> list[dict]:
    ruta = DIR_FRONTEND / "data" / nombre_archivo
    if not ruta.exists():
        return []
    try:
        data = json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = data.get("items", []) if isinstance(data, dict) else []
    return [i for i in items if isinstance(i, dict)]


def _combinar_catalogo(sheet_items: list[dict], multi_items: list[dict], marmes_estatico: list[dict], multi_estatico: list[dict]) -> dict:
    marmes = [i for i in sheet_items if i.get("provider") == "marmes"]
    multi = [i for i in sheet_items if i.get("provider") == "multibahia"]

    if not marmes:
        marmes = marmes_estatico
    if not multi:
        vistos = set()
        merged = []
        for i in multi_items + multi_estatico:
            key = (_norm_busqueda(i.get("model")), _norm_busqueda(i.get("part")), int(_parsear_precio_valor(i.get("price"))))
            if key in vistos:
                continue
            vistos.add(key)
            merged.append(i)
        multi = merged

    def limpiar(items: list[dict], proveedor: str) -> list[dict]:
        salida = []
        for i in items:
            modelo = str(i.get("model") or "").strip()
            repuesto = str(i.get("part") or "Repuesto").strip()
            precio = _parsear_precio_valor(i.get("price"))
            if not modelo or precio <= 0:
                continue
            salida.append({
                "model": modelo,
                "part": repuesto,
                "category": str(i.get("category") or ("Pantallas" if "modul" in _norm_busqueda(repuesto) else "Repuestos")),
                "price": precio,
                "stock": bool(i.get("stock", True)),
                "observation": str(i.get("observation") or i.get("review") or ""),
                "provider": proveedor,
            })
        return salida

    return {"marmes": limpiar(marmes, "marmes"), "multibahia": limpiar(multi, "multibahia")}


@app.get("/api/catalogo")
def catalogo() -> dict:
    """Catálogo completo para la app (sheet/KV + scrapeo multibahia + fallback estático)."""
    from backend.config import get_kv_value, KV_ULT_ACTUALIZACION
    sheet = _cargar_items_sheet()
    multi_scrape = _cargar_productos_multibahia()
    marmes_estatico = _items_estaticos("marmes.json")
    multi_estatico = _items_estaticos("multibahia.json")
    combinado = _combinar_catalogo(sheet, multi_scrape, marmes_estatico, multi_estatico)

    actualizado = get_kv_value(KV_ULT_ACTUALIZACION)
    return {
        "updated": actualizado,
        "marmes": {"updated": actualizado, "items": combinado["marmes"]},
        "multibahia": {"updated": actualizado, "items": combinado["multibahia"]},
        "counts": {"marmes": len(combinado["marmes"]), "multibahia": len(combinado["multibahia"])},
        "fuentes": {"sheet": bool(sheet), "multibahia_scrape": bool(multi_scrape)},
    }


# --- Endpoint: Precios comparativos de proveedores ---
@app.get("/api/precios-comparativos")
def precios_comparativos(q: str = "", source: str = ""):
    """Precios comparativos (catálogo real + reglas de negocio)."""
    from backend.config import (
        KV_MODULO_KEY, KV_BATERIA_MULT, KV_PIN_MIN, KV_PIN_MAX, KV_ULT_ACTUALIZACION,
        MODULO_MULTIPLICADOR_POR_DEFECTO, MULTIPLICADOR_BATTERIA, PIN_PRECIO_MINIMO, PIN_PRECIO_MAXIMO,
        get_kv,
    )

    if q:
        q_norm = _norm_busqueda(q)
        cat = catalogo()
        items = []
        for proveedor, bloque in (("marmes", cat["marmes"]), ("multibahia", cat["multibahia"])):
            for it in bloque.get("items", []):
                hay = _norm_busqueda(f"{it.get('model','')} {it.get('part','')} {it.get('observation','')}")
                if q_norm and q_norm not in hay:
                    continue
                items.append({
                    "model": it.get("model", ""),
                    "part": it.get("part", ""),
                    "price": it.get("price", 0),
                    "stock": it.get("stock", True),
                    "provider": proveedor,
                    "observation": it.get("observation", ""),
                })
        return {"updated": cat.get("updated"), "items": items, "warnings": []}

    if source in ("marmes", "multibahia"):
        cat = catalogo()
        return {"updated": cat.get("updated"), "items": cat[source].get("items", []), "warnings": []}

    kv_cliente = get_kv()
    modulo_precio = get_kv_value(KV_MODULO_KEY) if kv_cliente else None
    bateria_mult = get_kv_value(KV_BATERIA_MULT) if kv_cliente else None
    pin_min = get_kv_value(KV_PIN_MIN) if kv_cliente else None
    pin_max = get_kv_value(KV_PIN_MAX) if kv_cliente else None
    ult_actualizacion = get_kv_value(KV_ULT_ACTUALIZACION) if kv_cliente else None

    modulo_final = float(modulo_precio) if modulo_precio not in (None, "") else float(MODULO_MULTIPLICADOR_POR_DEFECTO)
    bateria_final = float(bateria_mult) if bateria_mult not in (None, "") else float(MULTIPLICADOR_BATTERIA)
    pin_min_final = int(pin_min) if pin_min not in (None, "") else PIN_PRECIO_MINIMO
    pin_max_final = int(pin_max) if pin_max not in (None, "") else PIN_PRECIO_MAXIMO

    proveedores = {}
    for rubro in ("modulos", "baterias"):
        resumen = _leer_json_kv(f"bit_house:proveedores:multibahia:{rubro}")
        if isinstance(resumen, dict):
            proveedores.setdefault("multibahia", {})[rubro] = resumen
    filas_sheet = _leer_json_kv("bit_house:proveedores:multibahia:sheet")
    if isinstance(filas_sheet, list):
        proveedores["sheet"] = {"filas": len(filas_sheet)}

    return {
        "updated": int(ult_actualizacion) if ult_actualizacion else None,
        "reglas": {
            "modulo": {"multiplicador": modulo_final, "default": MODULO_MULTIPLICADOR_POR_DEFECTO},
            "bateria": {"multiplicador": bateria_final, "default": MULTIPLICADOR_BATTERIA},
            "pin_carga": {"min": pin_min_final, "max": pin_max_final, "default_min": PIN_PRECIO_MINIMO, "default_max": PIN_PRECIO_MAXIMO},
        },
        "proveedores": proveedores,
        "fuente": "multibahia" if proveedores.get("multibahia") else ("sheet" if proveedores.get("sheet") else "manual"),
    }
