"""
Render del presupuesto de Bit House en PNG.

El presupuesto se dibuja sobre una grilla base de 1024 px de ancho (alto variable,
mínimo 1536) y se exporta al doble (2048 px de ancho) para que se vea nítido al
mandarlo por WhatsApp. Todo el diseño sale de `config.PALETA` y `config.EMPRESA`.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import config

ESCALA = config.ESCALA_EXPORT
ANCHO_BASE = config.ANCHO_BASE
ANCHO_PX = ANCHO_BASE * ESCALA

MARGEN = 56
ESPACIO_CABECERA = 28
ESPACIO_BLOQUE = 28
RADIO = 22
RADIO_CHIP = 16

RUTAS_FUENTE = {
    "regular": config.DIR_FUENTES / "Poppins-Regular.ttf",
    "medium": config.DIR_FUENTES / "Poppins-Medium.ttf",
    "semibold": config.DIR_FUENTES / "Poppins-SemiBold.ttf",
    "bold": config.DIR_FUENTES / "Poppins-Bold.ttf",
}


# --- Utilidades de dibujo ----------------------------------------------------
@lru_cache(maxsize=64)
def fuente(peso: str, tamano_base: int) -> ImageFont.FreeTypeFont:
    """Carga una fuente de marca escalada al tamaño de exportación."""
    return ImageFont.truetype(str(RUTAS_FUENTE[peso]), int(round(tamano_base * ESCALA)))


def _escala(valor: float) -> int:
    return int(round(valor * ESCALA))


def caja(x: float, y: float, ancho: float, alto: float) -> tuple[int, int, int, int]:
    return (_escala(x), _escala(y), _escala(x + ancho), _escala(y + alto))


def ancho_texto(texto: str, tipografia: ImageFont.FreeTypeFont) -> float:
    """Ancho del texto en unidades de la grilla base."""
    return tipografia.getlength(texto) / ESCALA


def alto_linea(tipografia: ImageFont.FreeTypeFont) -> float:
    ascendente, descendente = tipografia.getmetrics()
    return (ascendente + descendente) / ESCALA


def escribir(
    dibujo: ImageDraw.ImageDraw,
    x: float,
    y: float,
    texto: str,
    tipografia: ImageFont.FreeTypeFont,
    color: str,
    ancla: str = "lt",
) -> None:
    """Escribe texto en coordenadas de la grilla base."""
    dibujo.text(
        (_escala(x), _escala(y)),
        texto,
        font=tipografia,
        fill=color,
        anchor=ancla,
    )


def escribir_con_espaciado(
    dibujo: ImageDraw.ImageDraw,
    x: float,
    y: float,
    texto: str,
    tipografia: ImageFont.FreeTypeFont,
    color: str,
    espaciado: float = 1.4,
    ancla: str = "lt",
) -> None:
    """Escribe texto letter-spacing (para las etiquetas en mayúscula)."""
    if ancla == "rt":
        x -= ancho_texto(texto, tipografia) + espaciado * max(len(texto) - 1, 0)
    cursor = x
    for caracter in texto:
        escribir(dibujo, cursor, y, caracter, tipografia, color)
        cursor += ancho_texto(caracter, tipografia) + espaciado


def envolver(texto: str, tipografia: ImageFont.FreeTypeFont, ancho_max: float) -> list[str]:
    """Parte un texto en líneas que entran en el ancho indicado."""
    lineas: list[str] = []
    for parrafo in texto.split("\n"):
        palabras = parrafo.split()
        if not palabras:
            lineas.append("")
            continue
        actual = palabras[0]
        for palabra in palabras[1:]:
            tentativa = f"{actual} {palabra}"
            if ancho_texto(tentativa, tipografia) <= ancho_max:
                actual = tentativa
            else:
                lineas.append(actual)
                actual = palabra
        lineas.append(actual)
    return lineas


def recortar(texto: str, tipografia: ImageFont.FreeTypeFont, ancho_max: float) -> str:
    """Recorta un texto largo con puntos suspensivos."""
    if ancho_texto(texto, tipografia) <= ancho_max:
        return texto
    Ellipsis = "…"
    parcial = ""
    for palabra in texto.split():
        tentativa = f"{parcial} {palabra}".strip()
        if ancho_texto(tentativa + Ellipsis, tipografia) <= ancho_max:
            parcial = tentativa
        else:
            break
    return f"{parcial}{Ellipsis}" if parcial else Ellipsis


def rectangulo(
    dibujo: ImageDraw.ImageDraw,
    x: float,
    y: float,
    ancho: float,
    alto: float,
    radio: float,
    relleno: str | None = None,
    borde: str | None = None,
    grosor: float = 1,
) -> None:
    dibujo.rounded_rectangle(
        caja(x, y, ancho, alto),
        radius=_escala(radio),
        fill=relleno,
        outline=borde,
        width=_escala(grosor),
    )


def ajustar_fuente(
    texto: str,
    peso: str,
    tamano_inicial: int,
    ancho_max: float,
    tamano_minimo: int = 20,
) -> ImageFont.FreeTypeFont:
    """Baja el tamaño de fuente hasta que el texto entre en el ancho dado."""
    tamano = tamano_inicial
    while tamano > tamano_minimo:
        tipografia = fuente(peso, tamano)
        if ancho_texto(texto, tipografia) <= ancho_max:
            return tipografia
        tamano -= 2
    return fuente(peso, tamano_minimo)


# --- Formato de números ------------------------------------------------------
def formatear_precio(valor: float | int | str | None) -> str:
    """Formatea un importe a pesos argentinos: $ 45.000 o $ 45.000,50."""
    try:
        numero = float(valor or 0)
    except (TypeError, ValueError):
        numero = 0
    entero = int(round(abs(numero)))
    centavos = int(round((abs(numero) - entero) * 100))
    texto = f"{entero:,}".replace(",", ".")
    if centavos:
        texto += f",{centavos:02d}"
    return f"$ {texto}"


def _numeros(valor: float) -> float:
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


# --- Layout ------------------------------------------------------------------
def calcular_layout(datos: dict) -> dict:
    """Calcula todas las coordenadas del presupuesto (grilla base)."""
    items = [item for item in datos.get("items", []) if str(item.get("concepto", "")).strip()]
    textos = config.ACLARACIONES

    tipografia_aclaracion = fuente("regular", 16)

    ancho_observacion = ANCHO_BASE - MARGEN * 2 - 30
    lineas_observacion = 0
    if datos.get("observaciones"):
        lineas_observacion = len(envolver(datos["observaciones"], tipografia_aclaracion, ancho_observacion))

    lineas_falla = 0
    if datos.get("equipo", {}).get("falla"):
        tipografia_falla = fuente("regular", 17)
        lineas_falla = len(
            envolver(datos["equipo"]["falla"], tipografia_falla, ANCHO_BASE - MARGEN * 2)
        )

    lineas_aclaracion = sum(
        len(envolver(texto, tipografia_aclaracion, ANCHO_BASE - MARGEN * 2 - 30)) for texto in textos
    )
    alto_tabla = 46 + len(items) * 46 + 58
    alto_observaciones = lineas_observacion * 26 if lineas_observacion else 0

    y = MARGEN
    layout: dict = {}

    layout["y_cabecera"] = y
    y += 118 + ESPACIO_CABECERA

    layout["y_titulo"] = y
    y += 76 + ESPACIO_CABECERA

    layout["y_datos"] = y
    y += 196 + ESPACIO_BLOQUE

    layout["y_detalle_titulo"] = y
    y += 34
    layout["y_falla"] = y
    if lineas_falla:
        y += lineas_falla * 25 + 12
    layout["y_tabla"] = y
    y += alto_tabla + ESPACIO_BLOQUE

    layout["y_tarjetas"] = y
    y += 124 + ESPACIO_BLOQUE

    layout["y_aclaraciones_titulo"] = y
    y += 32
    layout["y_aclaraciones"] = y
    y += lineas_aclaracion * 26 + ESPACIO_BLOQUE

    layout["y_observaciones"] = y if lineas_observacion else None
    if lineas_observacion:
        y += alto_observaciones + ESPACIO_BLOQUE

    alto_pie = 156
    layout["alto"] = max(config.ALTO_MINIMO_BASE, y + alto_pie)
    layout["alto_pie"] = alto_pie
    layout["y_pie"] = layout["alto"] - alto_pie

    layout["lineas_observacion"] = lineas_observacion
    layout["lineas_aclaracion"] = lineas_aclaracion
    layout["items"] = items
    return layout


# --- Dibujo ------------------------------------------------------------------
def _dibujar_cabecera(imagen: Image.Image, dibujo: ImageDraw.ImageDraw, datos: dict) -> None:
    paleta = config.PALETA
    y = MARGEN

    # Pastilla con el emblema y la marca.
    rectangulo(
        dibujo,
        MARGEN,
        y,
        252,
        118,
        RADIO,
        relleno=paleta["superficie"],
        borde=paleta["borde"],
    )

    emblema = Image.open(config.RUTA_EMBLEMA).convert("RGBA")
    alto_emblema = 80
    ancho_emblema = int(emblema.width * (alto_emblema / emblema.height))
    emblema = emblema.resize((_escala(ancho_emblema), _escala(alto_emblema)), Image.LANCZOS)
    imagen.paste(emblema, (_escala(MARGEN + 22), _escala(y + 19)), emblema)

    x_texto = MARGEN + 22 + ancho_emblema + 16
    escribir(
        dibujo,
        x_texto,
        y + 30,
        "BIT HOUSE",
        fuente("bold", 27),
        paleta["acento"],
    )
    escribir_con_espaciado(
        dibujo,
        x_texto,
        y + 64,
        "SERVICIO TÉCNICO",
        fuente("semibold", 11),
        paleta["tenue"],
        espaciado=0.8,
    )
    escribir_con_espaciado(
        dibujo,
        x_texto,
        y + 82,
        "ESPECIALIZADO",
        fuente("semibold", 11),
        paleta["tenue"],
        espaciado=0.8,
    )

    # Número, fecha y chip de validez.
    x_derecha = ANCHO_BASE - MARGEN
    escribir_con_espaciado(
        dibujo,
        x_derecha,
        y + 8,
        "PRESUPUESTO N°",
        fuente("semibold", 12),
        paleta["tenue"],
        espaciado=1.6,
        ancla="rt",
    )
    escribir(
        dibujo,
        x_derecha,
        y + 28,
        datos.get("numero", "BH-0001"),
        fuente("bold", 30),
        paleta["acento"],
        ancla="rt",
    )
    escribir(
        dibujo,
        x_derecha,
        y + 66,
        datos.get("fecha", ""),
        fuente("medium", 15),
        paleta["texto"],
        ancla="rt",
    )

    texto_chip = f"Válido por {datos.get('validez_dias', config.VALIDEZ_DIAS)} días"
    tipografia_chip = fuente("semibold", 12.5)
    ancho_chip = ancho_texto(texto_chip, tipografia_chip) + 28
    rectangulo(
        dibujo,
        x_derecha - ancho_chip,
        y + 90,
        ancho_chip,
        28,
        RADIO_CHIP,
        relleno=paleta["acento_claro"],
    )
    escribir(
        dibujo,
        x_derecha - 14,
        y + 96,
        texto_chip,
        tipografia_chip,
        paleta["acento"],
        ancla="rt",
    )


def _dibujar_titulo(dibujo: ImageDraw.ImageDraw, layout: dict) -> None:
    paleta = config.PALETA
    y = layout["y_titulo"]
    escribir(dibujo, MARGEN, y, "PRESUPUESTO", fuente("bold", 56), paleta["tinta"])
    rectangulo(dibujo, MARGEN, y + 80, 84, 7, 4, relleno=paleta["acento"])
    escribir(
        dibujo,
        ANCHO_BASE - MARGEN,
        y + 22,
        config.EMPRESA["slogan"],
        fuente("medium", 16),
        paleta["tenue"],
        ancla="rt",
    )


def _dibujar_datos(dibujo: ImageDraw.ImageDraw, datos: dict, layout: dict) -> None:
    paleta = config.PALETA
    y = layout["y_datos"]

    # Ficha del cliente.
    ancho_ficha = 552
    rectangulo(
        dibujo,
        MARGEN,
        y,
        ancho_ficha,
        196,
        RADIO,
        relleno=paleta["superficie"],
        borde=paleta["borde"],
    )

    campos = [
        ("CLIENTE", datos.get("cliente", {}).get("nombre", "")),
        ("TELÉFONO", datos.get("cliente", {}).get("telefono", "")),
        ("DIRECCIÓN", datos.get("cliente", {}).get("direccion", "")),
        ("EQUIPO", datos.get("equipo", {}).get("nombre", "")),
    ]

    tipografia_valor = fuente("medium", 20)
    tipografia_etiqueta = fuente("semibold", 12)
    ancho_valor = ancho_ficha - 24 - 24 - 116

    for indice, (etiqueta, valor) in enumerate(campos):
        fila_y = y + 26 + indice * 42
        escribir_con_espaciado(
            dibujo,
            MARGEN + 24,
            fila_y + 4,
            etiqueta,
            tipografia_etiqueta,
            paleta["tenue"],
            espaciado=1.4,
        )
        escribir(
            dibujo,
            MARGEN + 24 + 116,
            fila_y,
            recortar(str(valor or "—"), tipografia_valor, ancho_valor),
            tipografia_valor,
            paleta["tinta"],
        )

    # Precio total.
    x_total = MARGEN + ancho_ficha + 24
    ancho_total = ANCHO_BASE - MARGEN - x_total
    rectangulo(
        dibujo,
        x_total,
        y,
        ancho_total,
        196,
        RADIO,
        relleno=paleta["acento"],
    )
    escribir_con_espaciado(
        dibujo,
        x_total + 24,
        y + 28,
        "PRECIO TOTAL",
        fuente("semibold", 12.5),
        "#A9C6E8",
        espaciado=1.6,
    )

    monto = formatear_precio(datos.get("total", 0))
    tipografia_monto = ajustar_fuente(monto, "bold", 44, ancho_total - 48, tamano_minimo=26)
    escribir(
        dibujo,
        x_total + 24,
        y + 62,
        monto,
        tipografia_monto,
        paleta["blanco"],
    )
    escribir(
        dibujo,
        x_total + 24,
        y + 132,
        "Retiro y devolución sin cargo",
        fuente("medium", 13),
        "#C9DAF0",
    )


def _dibujar_detalle(dibujo: ImageDraw.ImageDraw, datos: dict, layout: dict) -> None:
    paleta = config.PALETA
    y = layout["y_detalle_titulo"]

    escribir(dibujo, MARGEN, y, "DETALLE DEL TRABAJO", fuente("bold", 24), paleta["tinta"])

    y_falla = layout["y_falla"]
    falla = datos.get("equipo", {}).get("falla", "")
    if falla:
        tipografia_falla = fuente("regular", 17)
        lineas = envolver(falla, tipografia_falla, ANCHO_BASE - MARGEN * 2)
        escribir(dibujo, MARGEN, y_falla, "Falla reportada:", fuente("semibold", 17), paleta["texto"])
        ancho_etiqueta = ancho_texto("Falla reportada: ", fuente("semibold", 17)) + 8
        for indice, linea in enumerate(lineas):
            escribir(
                dibujo,
                MARGEN + (ancho_etiqueta if indice == 0 else 0),
                y_falla + indice * 25,
                linea,
                tipografia_falla,
                paleta["texto"],
            )

    y_tabla = layout["y_tabla"]
    ancho_tabla = ANCHO_BASE - MARGEN * 2
    x_precio = ANCHO_BASE - MARGEN - 24

    # Encabezado.
    rectangulo(
        dibujo,
        MARGEN,
        y_tabla,
        ancho_tabla,
        46,
        14,
        relleno=paleta["pastel"],
    )
    escribir_con_espaciado(
        dibujo,
        MARGEN + 24,
        y_tabla + 16,
        "CONCEPTO",
        fuente("semibold", 12),
        paleta["tenue"],
        espaciado=1.4,
    )
    escribir_con_espaciado(
        dibujo,
        x_precio,
        y_tabla + 16,
        "PRECIO",
        fuente("semibold", 12),
        paleta["tenue"],
        espaciado=1.4,
        ancla="rt",
    )

    # Filas.
    tipografia_item = fuente("medium", 18)
    tipografia_precio = fuente("medium", 18)
    for indice, item in enumerate(layout["items"]):
        fila_y = y_tabla + 46 + indice * 46
        if indice % 2 == 1:
            rectangulo(
                dibujo,
                MARGEN,
                fila_y,
                ancho_tabla,
                46,
                0,
                relleno="#FBF8F3",
            )
        concepto = str(item.get("concepto", "")).strip()
        escribir(
            dibujo,
            MARGEN + 24,
            fila_y + 14,
            recortar(concepto, tipografia_item, ancho_tabla - 48 - 150),
            tipografia_item,
            paleta["tinta"],
        )
        escribir(
            dibujo,
            x_precio,
            fila_y + 14,
            formatear_precio(item.get("precio", 0)),
            tipografia_precio,
            paleta["tinta"],
            ancla="rt",
        )
        dibujo.line(
            [
                (_escala(MARGEN), _escala(fila_y + 46)),
                (_escala(ANCHO_BASE - MARGEN), _escala(fila_y + 46)),
            ],
            fill=paleta["borde"],
            width=_escala(1),
        )

    # Total.
    y_total = y_tabla + 46 + len(layout["items"]) * 46
    rectangulo(
        dibujo,
        MARGEN,
        y_total,
        ancho_tabla,
        58,
        14,
        relleno=paleta["acento_claro"],
    )
    escribir(dibujo, MARGEN + 24, y_total + 18, "TOTAL", fuente("bold", 18), paleta["acento"])
    escribir(
        dibujo,
        x_precio,
        y_total + 14,
        formatear_precio(datos.get("total", 0)),
        fuente("bold", 24),
        paleta["acento"],
        ancla="rt",
    )


def _dibujar_tarjetas(dibujo: ImageDraw.ImageDraw, datos: dict, layout: dict) -> None:
    paleta = config.PALETA
    y = layout["y_tarjetas"]
    ancho_tarjeta = (ANCHO_BASE - MARGEN * 2 - 24) / 2

    tiempo = datos.get("tiempo_horas")
    horas = f"{int(tiempo)} hs" if tiempo else "A convenir"
    garantia = int(datos.get("garantia_dias") or config.GARANTIA_DIAS_POR_DEFECTO)

    tarjetas = [
        ("TIEMPO ESTIMADO", horas, "tiempo aproximado de reparación"),
        ("GARANTÍA", f"{garantia} días", "sobre el trabajo realizado"),
    ]

    for indice, (etiqueta, valor, detalle) in enumerate(tarjetas):
        x = MARGEN + indice * (ancho_tarjeta + 24)
        rectangulo(
            dibujo,
            x,
            y,
            ancho_tarjeta,
            124,
            RADIO,
            relleno=paleta["superficie"],
            borde=paleta["borde"],
        )
        escribir_con_espaciado(
            dibujo,
            x + 24,
            y + 24,
            etiqueta,
            fuente("semibold", 12),
            paleta["tenue"],
            espaciado=1.4,
        )
        escribir(dibujo, x + 24, y + 48, valor, fuente("bold", 30), paleta["tinta"])
        escribir(dibujo, x + 24, y + 90, detalle, fuente("regular", 13.5), paleta["texto"])


def _dibujar_aclaraciones(dibujo: ImageDraw.ImageDraw, datos: dict, layout: dict) -> None:
    paleta = config.PALETA
    y = layout["y_aclaraciones_titulo"]
    escribir(dibujo, MARGEN, y, "ACLARACIONES", fuente("bold", 20), paleta["tinta"])
    dibujo.line(
        [
            (_escala(MARGEN), _escala(y + 32)),
            (_escala(ANCHO_BASE - MARGEN), _escala(y + 32)),
        ],
        fill=paleta["borde"],
        width=_escala(1),
    )

    tipografia = fuente("regular", 16)
    ancho_texto_max = ANCHO_BASE - MARGEN * 2 - 30
    y_actual = layout["y_aclaraciones"]
    for texto in config.ACLARACIONES:
        lineas = envolver(texto, tipografia, ancho_texto_max)
        for indice, linea in enumerate(lineas):
            if indice == 0:
                dibujo.ellipse(
                    caja(MARGEN + 2, y_actual + 7, 7, 7),
                    fill=paleta["acento"],
                )
            escribir(dibujo, MARGEN + 24, y_actual, linea, tipografia, paleta["texto"])
            y_actual += 26

    observaciones = datos.get("observaciones", "")
    if observaciones and layout["y_observaciones"] is not None:
        y_observaciones = layout["y_observaciones"]
        escribir_con_espaciado(
            dibujo,
            MARGEN,
            y_observaciones + 3,
            "OBSERVACIONES",
            fuente("semibold", 12),
            paleta["tenue"],
            espaciado=1.4,
        )
        lineas = envolver(observaciones, tipografia, ANCHO_BASE - MARGEN * 2 - 150)
        for indice, linea in enumerate(lineas):
            escribir(
                dibujo,
                MARGEN + 150,
                y_observaciones + indice * 26,
                linea,
                tipografia,
                paleta["texto"],
            )


def _dibujar_pie(dibujo: ImageDraw.ImageDraw, layout: dict) -> None:
    paleta = config.PALETA
    y = layout["y_pie"]
    alto = layout["alto_pie"]

    dibujo.rectangle(caja(0, y, ANCHO_BASE, alto), fill=paleta["acento"])

    escribir_con_espaciado(
        dibujo,
        MARGEN,
        y + 26,
        f"{config.EMPRESA['nombre'].upper()} · SERVICIO TÉCNICO PUERTA A PUERTA",
        fuente("bold", 14),
        paleta["blanco"],
        espaciado=1.4,
    )
    escribir(
        dibujo,
        MARGEN,
        y + 56,
        f"{config.EMPRESA['telefono']} · {config.EMPRESA['responsable']} · "
        f"{config.EMPRESA['direccion']}",
        fuente("medium", 15),
        "#D5E3F4",
    )
    escribir(
        dibujo,
        MARGEN,
        y + 84,
        f"{config.EMPRESA['ciudad']} · {config.EMPRESA['horario']} · "
        f"{config.EMPRESA['instagram']}",
        fuente("medium", 14),
        "#B7CEE9",
    )
    escribir(
        dibujo,
        ANCHO_BASE - MARGEN,
        y + 84,
        "Tu teléfono, otra vez en tus manos.",
        fuente("medium", 15),
        paleta["blanco"],
        ancla="rt",
    )


def dibujar(datos: dict) -> Image.Image:
    """Dibuja el presupuesto completo y devuelve la imagen."""
    layout = calcular_layout(datos)
    alto_px = _escala(layout["alto"])

    imagen = Image.new("RGB", (ANCHO_PX, alto_px), config.PALETA["fondo"])
    dibujo = ImageDraw.Draw(imagen)

    _dibujar_cabecera(imagen, dibujo, datos)
    _dibujar_titulo(dibujo, layout)
    _dibujar_datos(dibujo, datos, layout)
    _dibujar_detalle(dibujo, datos, layout)
    _dibujar_tarjetas(dibujo, datos, layout)
    _dibujar_aclaraciones(dibujo, datos, layout)
    _dibujar_pie(dibujo, layout)

    return imagen


def generar_png(datos: dict) -> bytes:
    """Devuelve el presupuesto como bytes PNG."""
    buffer = io.BytesIO()
    dibujar(datos).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def guardar_png(datos: dict, ruta: Path) -> Path:
    """Guarda el presupuesto como PNG en disco."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    dibujar(datos).save(ruta, format="PNG", optimize=True)
    return ruta
