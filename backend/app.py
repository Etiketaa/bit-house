"""API del generador de presupuestos de Bit House."""

from __future__ import annotations

import json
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


# --- Endpoint: Precios comparativos de proveedores ---
@app.get("/api/precios-comparativos")
def precios_comparativos(q: str = "", source: str = ""):
    """Muestra los precios comparativos de proveedores (Google Sheets + multibahia.com).
    - Con query param `q`: busca y retorna items combinados (para live search)
    - Con query param `source`: retorna items de un proveedor específico (marmes|multibahia)
    - Sin params: retorna reglas de negocio y resúmenes
    """
    from backend.config import (
        get_kv,
        get_kv_value,
        KV_MODULO_KEY,
        KV_BATERIA_MULT,
        KV_PIN_MIN,
        KV_PIN_MAX,
        KV_ULT_ACTUALIZACION,
        MODULO_MULTIPLICADOR_POR_DEFECTO,
        MULTIPLICADOR_BATTERIA,
        PIN_PRECIO_MINIMO,
        PIN_PRECIO_MAXIMO,
    )

    kv = get_kv()
    kv_cliente = get_kv()

    # Helper: normalizar texto para búsqueda
    def norm(s: str) -> str:
        import unicodedata
        return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn').replace(' ', '').replace('-', '')

    # Helper: cargar items de un proveedor desde KV
    def load_items(provider: str):
        if provider == "marmes":
            crudo = get_kv_value("bit_house:proveedores:multibahia:modulos")  # marmes usa key modulos
        else:
            crudo = get_kv_value(f"bit_house:proveedores:multibahia:{'modulos' if provider == 'multibahia' else 'baterias'}")
        if crudo:
            try:
                return json.loads(crudo)
            except (TypeError, ValueError):
                pass
        return []

    # Helper: combinar items de marmes + multibahia
    def combine_items(marmes_items, multi_items):
        from collections import defaultdict
        combined = defaultdict(lambda: {
            "model": "", "part": "", "marmes": 0, "multi": 0,
            "stockM": False, "stockB": False, "review": "", "copy": False
        })
        for item in marmes_items:
            key = norm(f"{item.get('nombre','')} {item.get('codigo','')}")
            combined[key].update({
                "model": item.get('nombre', ''),
                "part": item.get('codigo', '') or 'Módulo',
                "marmes": item.get('precio', 0) or 0,
                "stockM": item.get('precio', 0) > 0,
                "review": "",
                "copy": False
            })
        for item in multi_items:
            key = norm(f"{item.get('nombre','')} {item.get('codigo','')}")
            combined[key].update({
                "model": item.get('nombre', '') or combined[key]["model"],
                "part": item.get('codigo', '') or 'Multibahia',
                "multi": item.get('precio', 0) or 0,
                "stockB": item.get('precio', 0) > 0,
                "copy": combined[key]["copy"] or "copia" in (item.get('nombre','').lower())
            })
        return list(combined.values())

    # --- LIVE SEARCH con query `q` ---
    if q:
        q_norm = norm(q)
        # Cargar desde KV
        marmes_items = load_items("marmes")
        multi_items = load_items("multibahia")

        # Filtrar
        def matches(item):
            if not q_norm:
                return True
            hay = norm(f"{item.get('model','')} {item.get('part','')} {item.get('review','')}")
            return q_norm in hay

        marmes_filtered = [i for i in marmes_items if matches(i)]
        multi_filtered = [i for i in multi_items if matches(i)]

        items = combine_items(marmes_filtered, multi_filtered)

        return {
            "updated": None,
            "items": items,
            "warnings": []
        }

    # --- SOURCE SPECIFIC ---
    if source in ("marmes", "multibahia"):
        items = load_items(source)
        return {
            "updated": None,
            "items": items,
            "warnings": []
        }

    # --- DEFAULT: reglas de negocio ---
    modulo_precio = get_kv_value(KV_MODULO_KEY) if kv_cliente else None
    bateria_mult = get_kv_value(KV_BATERIA_MULT) if kv_cliente else None
    pin_min = get_kv_value(KV_PIN_MIN) if kv_cliente else None
    pin_max = get_kv_value(KV_PIN_MAX) if kv_cliente else None
    ult_actualizacion = get_kv_value(KV_ULT_ACTUALIZACION) if kv_cliente else None

    modulo_final = float(modulo_precio) if modulo_precio not in (None, "") else float(MODULO_MULTIPLICADOR_POR_DEFECTO)
    bateria_final = float(bateria_mult) if bateria_mult not in (None, "") else float(MULTIPLICADOR_BATTERIA)
    pin_min_final = int(pin_min) if pin_min not in (None, "") else PIN_PRECIO_MINIMO
    pin_max_final = int(pin_max) if pin_max not in (None, "") else PIN_PRECIO_MAXIMO

    modulo_scraper = None
    bateria_scraper = None
    pin_scraper = None

    if kv_cliente:
        for key in kv_cliente.keys("modulo:mult*"):
            val = get_kv_value(key)
            if val is not None:
                try:
                    modulo_scraper = float(val)
                    break
                except ValueError:
                    pass
        for key in kv_cliente.keys("bateria:precio*"):
            val = get_kv_value(key)
            if val is not None:
                try:
                    bateria_scraper = float(val)
                    break
                except ValueError:
                    pass
        for key in kv_cliente.keys("pin:precio*"):
            val = get_kv_value(key)
            if val is not None:
                try:
                    pin_scraper = int(val)
                    break
                except ValueError:
                    pass

    if modulo_scraper is not None:
        modulo_final = modulo_scraper
    if bateria_scraper is not None:
        bateria_final = bateria_scraper
    if pin_scraper is not None:
        pin_min_final = pin_scraper
        pin_max_final = pin_scraper

    proveedores: dict = {}
    if kv_cliente:
        for rubro in ("modulos", "baterias"):
            crudo = get_kv_value(f"bit_house:proveedores:multibahia:{rubro}")
            if crudo:
                try:
                    proveedores.setdefault("multibahia", {})[rubro] = json.loads(crudo)
                except (TypeError, ValueError):
                    pass
        filas_sheet = get_kv_value("bit_house:proveedores:multibahia:sheet")
        if filas_sheet:
            try:
                proveedores["sheet"] = json.loads(filas_sheet)
            except (TypeError, ValueError):
                pass

    return {
        "modulo_precio": modulo_final,
        "bateria_multiplicador": bateria_final,
        "pin_minimo": pin_min_final,
        "pin_maximo": pin_max_final,
        "ult_actualizacion": int(ult_actualizacion) if ult_actualizacion else None,
        "proveedores": proveedores,
        "fuente_datos": (
            "multibahia" if proveedores.get("multibahia")
            else "kvmigrado" if modulo_precio is not None
            else "defecto"
        ),
        "reglas_negocio": {
            "multiplicador_modulo": modulo_final,
            "multiplicador_bateria": bateria_final,
            "rango_pines": f"${pin_min_final:,} - ${pin_max_final:,}",
            "validez_dias": 14,
        },
    }

