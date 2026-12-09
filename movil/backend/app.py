"""API del generador de presupuestos de Bit House."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, presupuesto, render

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
