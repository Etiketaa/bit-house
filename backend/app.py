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


@app.get("/apps")
def apps() -> FileResponse:
    return FileResponse(DIR_FRONTEND / "apps.html")


@app.get("/manifest.json")
def manifest() -> FileResponse:
    return FileResponse(RAIZ / "manifest.json", media_type="application/manifest+json")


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
def precios_comparativos():
    """Muestra los precios comparativos de proveedores (Google Sheets + multibahia.com).
    - Lee valores de Google Sheets si están configurados
    - Si no hay datos específicos, muestra reglas por defecto
    - Retorna multiplicadores de módulos, baterías y rango de pins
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

    # Leer valores actuales de KV
    kv_cliente = get_kv()
    modulo_precio = get_kv_value(KV_MODULO_KEY) if kv_cliente else None
    bateria_mult = get_kv_value(KV_BATERIA_MULT) if kv_cliente else None
    pin_min = get_kv_value(KV_PIN_MIN) if kv_cliente else None
    pin_max = get_kv_value(KV_PIN_MAX) if kv_cliente else None
    ult_actualizacion = get_kv_value(KV_ULT_ACTUALIZACION) if kv_cliente else None

    # Usar valores por defecto si KV no tiene datos o está vacío
    modulo_final = float(modulo_precio) if modulo_precio not in (None, "") else float(MODULO_MULTIPLICADOR_POR_DEFECTO)
    bateria_final = float(bateria_mult) if bateria_mult not in (None, "") else float(MULTIPLICADOR_BATTERIA)
    pin_min_final = int(pin_min) if pin_min not in (None, "") else PIN_PRECIO_MINIMO
    pin_max_final = int(pin_max) if pin_max not in (None, "") else PIN_PRECIO_MAXIMO

    # Intentar leer keys adicionales del scraper (modulo:mult1, bateria:precio1, pin:precio1)
    modulo_scraper = None
    bateria_scraper = None
    pin_scraper = None

    if kv_cliente:
        # Buscar keys de módulos del scraper: modulo:mult1, modulo:mult2, ...
        for key in kv_cliente.keys("modulo:mult*"):
            val = get_kv_value(key)
            if val is not None:
                try:
                    modulo_scraper = float(val)
                    break
                except ValueError:
                    pass

        # Buscar keys de baterías del scraper: bateria:precio0, bateria:precio1, ...
        for key in kv_cliente.keys("bateria:precio*"):
            val = get_kv_value(key)
            if val is not None:
                try:
                    bateria_scraper = float(val)
                    break
                except ValueError:
                    pass

        # Buscar keys de pins del scraper: pin:precio0, pin:precio1, ...
        for key in kv_cliente.keys("pin:precio*"):
            val = get_kv_value(key)
            if val is not None:
                try:
                    pin_scraper = int(val)
                    break
                except ValueError:
                    pass

    # Si hay datos del scraper, usarlos; sino usar los de KV (o por defecto)
    if modulo_scraper is not None:
        modulo_final = modulo_scraper
    if bateria_scraper is not None:
        bateria_final = bateria_scraper
    if pin_scraper is not None:
        # Si hay un precio de pin específico, usarlo; ajustar rango si es necesario
        pin_min_final = pin_scraper
        pin_max_final = pin_scraper

    # Resúmenes reales extraídos por el scraper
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

