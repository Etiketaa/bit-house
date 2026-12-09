"""
Normalización, validación y numeración de presupuestos.

Vive acá y no en la API porque la comparten las dos entradas del sistema:
la API web (`backend/app.py`) y la app Android (`movil/main.py`). Si un
cambio de reglas se hace de un solo lado, los dos lados se desincronizan.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from . import config

RUTA_CONTADOR_POR_DEFECTO = config.DIR_SALIDA / "numero_presupuesto.json"


def a_numero(valor: float | int | str | None) -> float:
    """Acepta 45000, "45000", "$ 45.000" y "45.000,50"."""
    if valor is None or valor == "":
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip().replace("$", "").replace(" ", "")
    if not texto:
        return 0.0
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif texto.count(".") > 1:
        texto = texto.replace(".", "")
    try:
        return float(texto)
    except ValueError:
        return 0.0


def a_entero(valor: int | str | None, defecto: int) -> int:
    """Acepta "30", "30.0" o vacío, y cae al valor por defecto."""
    if valor in (None, ""):
        return defecto
    try:
        return int(float(str(valor).strip().replace(",", ".")))
    except ValueError:
        return defecto


def normalizar(crudo: dict, numero_sugerido: str | None = None) -> dict:
    """Convierte lo que llega del formulario en el dict que consume el render."""
    cliente = crudo.get("cliente") or {}
    equipo = crudo.get("equipo") or {}

    items = [
        {"concepto": str(item.get("concepto", "")).strip(), "precio": a_numero(item.get("precio"))}
        for item in crudo.get("items") or []
        if str(item.get("concepto", "")).strip()
    ]

    total = crudo.get("total")
    if total in (None, ""):
        total = sum(item["precio"] for item in items)
    else:
        total = a_numero(total)

    fecha = str(crudo.get("fecha", "")).strip() or date.today().strftime("%d/%m/%Y")
    numero = str(crudo.get("numero", "")).strip() or numero_sugerido or "BH-0001"

    horas = crudo.get("tiempo_horas")
    try:
        horas = int(float(str(horas))) if horas not in (None, "") else None
    except (TypeError, ValueError):
        horas = None

    return {
        "numero": numero,
        "fecha": fecha,
        "cliente": {
            "nombre": str(cliente.get("nombre", "")).strip(),
            "telefono": str(cliente.get("telefono", "")).strip(),
            "direccion": str(cliente.get("direccion", "")).strip(),
        },
        "equipo": {
            "nombre": str(equipo.get("nombre", "")).strip(),
            "falla": str(equipo.get("falla", "")).strip(),
        },
        "items": items,
        "total": total,
        "tiempo_horas": horas,
        "garantia_dias": a_entero(crudo.get("garantia_dias"), config.GARANTIA_DIAS_POR_DEFECTO),
        "observaciones": str(crudo.get("observaciones", "")).strip(),
        "validez_dias": a_entero(crudo.get("validez_dias"), config.VALIDEZ_DIAS),
    }


def validar(datos: dict) -> str | None:
    """Devuelve el primer problema del presupuesto, o None si está completo."""
    if not datos["cliente"]["nombre"]:
        return "El nombre del cliente es obligatorio."
    if not datos["items"]:
        return "Cargá al menos un concepto del trabajo."
    return None


class Contador:
    """Numera los presupuestos en un archivo JSON, en el directorio que se indique."""

    def __init__(self, ruta: Path | None = None) -> None:
        self.ruta = Path(ruta) if ruta else RUTA_CONTADOR_POR_DEFECTO

    def ultimo(self) -> int:
        if not self.ruta.exists():
            return 0
        try:
            return int(json.loads(self.ruta.read_text(encoding="utf-8")).get("ultimo", 0))
        except (json.JSONDecodeError, ValueError, TypeError, OSError):
            return 0

    def siguiente(self) -> str:
        return f"BH-{self.ultimo() + 1:04d}"

    def consumir(self, numero: str) -> None:
        """Avanza el contador si el número usado es mayor al guardado."""
        digitos = re.findall(r"\d+", numero or "")
        if not digitos:
            return
        valor = int(digitos[-1])
        if valor <= self.ultimo():
            return
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps({"ultimo": valor}, indent=2), encoding="utf-8")
