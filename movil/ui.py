"""
Widgets de la app móvil, con la identidad visual de Bit House.

Los colores salen siempre de `backend.config.PALETA` y las medidas de las
constantes de este módulo: nada de literales sueltos en las pantallas.
"""

from __future__ import annotations

from kivy.core.text import LabelBase
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import ButtonBehavior
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput

from backend import config

PALETA = config.PALETA

# --- Tokens ------------------------------------------------------------------
MARGEN = dp(16)
ESPACIO = dp(10)
ESPACIO_CHICO = dp(6)
RADIO = dp(12)
RADIO_TARJETA = dp(18)
ALTO_BOTON = dp(50)
ALTO_ENTRADA = dp(46)
ALTO_ENTRADA_MULTI = dp(96)
ALTO_BOTON_CHICO = dp(38)
ALTO_ETIQUETA = dp(16)

FUENTES = {
    "regular": "Poppins",
    "medium": "PoppinsMedium",
    "semibold": "PoppinsSemibold",
    "bold": "PoppinsBold",
}

TIPOS = {
    "micro": sp(10),
    "chico": sp(12),
    "normal": sp(14),
    "subtitulo": sp(16),
    "titulo": sp(20),
    "total": sp(26),
}


def color(clave: str, alfa: float = 1.0) -> tuple[float, float, float, float]:
    """Convierte un color hex de la paleta en la tupla RGBA que usa Kivy."""
    valor = PALETA[clave].lstrip("#")
    rojo, verde, azul = (int(valor[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return (rojo, verde, azul, alfa)


def registrar_fuentes() -> None:
    """Registra Poppins con sus cuatro pesos para usarla por nombre."""
    for peso, archivo in {
        "Poppins": "Poppins-Regular.ttf",
        "PoppinsMedium": "Poppins-Medium.ttf",
        "PoppinsSemibold": "Poppins-SemiBold.ttf",
        "PoppinsBold": "Poppins-Bold.ttf",
    }.items():
        LabelBase.register(name=peso, fn_regular=str(config.DIR_FUENTES / archivo))


# --- Widgets -----------------------------------------------------------------
class Texto(Label):
    """Label que se ajusta solo al ancho disponible y a su alto real."""

    def __init__(self, texto: str = "", tipo: str = "normal", tono: str = "texto",
                 peso: str = "regular", alto_fijo: float | None = None, **kw) -> None:
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "middle")
        super().__init__(
            text=texto,
            font_name=FUENTES[peso],
            font_size=TIPOS[tipo],
            color=color(tono),
            size_hint_y=None,
            **kw,
        )
        self._alto_fijo = alto_fijo
        self.bind(width=self._ajustar_ancho)
        if alto_fijo is not None:
            self.height = alto_fijo
        else:
            self.bind(texture_size=self._ajustar_alto)
        self._ajustar_ancho()

    def _ajustar_ancho(self, *_args) -> None:
        self.text_size = (self.width, None)

    def _ajustar_alto(self, *_args) -> None:
        alto = self.texture_size[1]
        if abs(self.height - alto) > 0.5:
            self.height = alto


class Columna(BoxLayout):
    """BoxLayout vertical que crece con su contenido (para meter en un ScrollView)."""

    def __init__(self, **kw) -> None:
        kw.setdefault("orientation", "vertical")
        kw.setdefault("spacing", ESPACIO)
        super().__init__(size_hint_y=None, **kw)
        self.bind(minimum_height=self.setter("height"))


class Fila(BoxLayout):
    """Fila horizontal que toma el alto de su hijo más alto."""

    def __init__(self, **kw) -> None:
        kw.setdefault("orientation", "horizontal")
        kw.setdefault("spacing", ESPACIO)
        super().__init__(size_hint_y=None, **kw)
        self.bind(minimum_height=self.setter("height"))


class Tarjeta(BoxLayout):
    """Bloque blanco redondeado que agrupa campos."""

    def __init__(self, **kw) -> None:
        super().__init__(
            orientation="vertical",
            spacing=ESPACIO,
            padding=[MARGEN, dp(14), MARGEN, dp(14)],
            size_hint_y=None,
            **kw,
        )
        with self.canvas.before:
            Color(*color("superficie"))
            self._fondo = RoundedRectangle(radius=[RADIO_TARJETA])
        self.bind(pos=self._acomodar, size=self._acomodar, minimum_height=self._ajustar_alto)
        self._ajustar_alto()

    def _acomodar(self, *_args) -> None:
        self._fondo.pos = self.pos
        self._fondo.size = self.size

    def _ajustar_alto(self, *_args) -> None:
        alto = self.minimum_height
        if abs(self.height - alto) > 0.5:
            self.height = alto


class Separador(BoxLayout):
    """Línea fina para separar conceptos."""

    def __init__(self, **kw) -> None:
        super().__init__(size_hint_y=None, height=dp(1), **kw)
        with self.canvas.before:
            Color(*color("borde"))
            self._linea = Rectangle()
        self.bind(pos=self._acomodar, size=self._acomodar)

    def _acomodar(self, *_args) -> None:
        self._linea.pos = self.pos
        self._linea.size = self.size


class Entrada(BoxLayout):
    """Caja redondeada con un TextInput transparente adentro."""

    def __init__(self, multilinea: bool = False, numerico: bool = False,
                 teclado: str | None = None, sugerencia: str = "", **kw) -> None:
        alto = ALTO_ENTRADA_MULTI if multilinea else ALTO_ENTRADA
        super().__init__(size_hint_y=None, height=alto, padding=[dp(6), dp(4), dp(6), dp(4)], **kw)
        with self.canvas.before:
            Color(*color("fondo"))
            self._fondo = RoundedRectangle(radius=[RADIO])
        self.bind(pos=self._acomodar, size=self._acomodar)

        # `teclado` pide un teclado específico (por ejemplo el telefónico) sin
        # filtrar caracteres: el teléfono se escribe con espacios.
        tipo_teclado = teclado or ("number" if numerico else "text")
        filtro = "float" if numerico and teclado is None else None

        self.entrada = TextInput(
            multiline=multilinea,
            input_type="text" if multilinea else tipo_teclado,
            input_filter=filtro,
            hint_text=sugerencia,
            font_name=FUENTES["regular"],
            font_size=TIPOS["normal"],
            foreground_color=color("tinta"),
            hint_text_color=color("tenue"),
            cursor_color=color("acento"),
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            padding=[dp(8), dp(10)],
            write_tab=False,
        )
        self.add_widget(self.entrada)

    def _acomodar(self, *_args) -> None:
        self._fondo.pos = self.pos
        self._fondo.size = self.size


class Campo(Columna):
    """Etiqueta chica arriba, entrada abajo."""

    def __init__(self, etiqueta: str, multilinea: bool = False, numerico: bool = False,
                 teclado: str | None = None, sugerencia: str = "", **kw) -> None:
        super().__init__(spacing=dp(4), **kw)
        self.etiqueta = Texto(etiqueta.upper(), "micro", "tenue", "medium", alto_fijo=ALTO_ETIQUETA)
        self.entrada = Entrada(
            multilinea=multilinea, numerico=numerico, teclado=teclado, sugerencia=sugerencia
        )
        self.add_widget(self.etiqueta)
        self.add_widget(self.entrada)


class Boton(ButtonBehavior, BoxLayout):
    """Botón plano con esquinas redondeadas y respuesta al toque."""

    def __init__(self, texto: str, variante: str = "primario", alto: float | None = None,
                 **kw) -> None:
        super().__init__(size_hint_y=None, height=alto or ALTO_BOTON, **kw)
        relleno, tinta = {
            "primario": ("acento", "blanco"),
            "secundario": ("fondo_oscuro", "tinta"),
            "suave": ("acento_claro", "acento"),
        }[variante]
        self._tono = color(relleno)
        with self.canvas.before:
            self._color = Color(*self._tono)
            self._fondo = RoundedRectangle(radius=[RADIO])
        self.bind(pos=self._acomodar, size=self._acomodar, state=self._pintar)

        self.etiqueta = Label(
            text=texto,
            font_name=FUENTES["semibold"],
            font_size=TIPOS["normal"],
            color=color(tinta),
            halign="center",
            valign="middle",
        )
        self.bind(size=self._ajustar_etiqueta)
        self.add_widget(self.etiqueta)

    def _acomodar(self, *_args) -> None:
        self._fondo.pos = self.pos
        self._fondo.size = self.size

    def _ajustar_etiqueta(self, *_args) -> None:
        self.etiqueta.text_size = self.size

    def _pintar(self, *_args) -> None:
        if self.state == "down":
            self._color.rgba = [canal * 0.85 for canal in self._tono[:3]] + [1.0]
        else:
            self._color.rgba = self._tono


class Emblema(Image):
    def __init__(self, **kw) -> None:
        super().__init__(
            source=str(config.RUTA_EMBLEMA),
            size_hint=(None, None),
            size=(dp(42), dp(45)),
            allow_stretch=True,
            keep_ratio=True,
            **kw,
        )


class ImagenPresupuesto(Image):
    """La vista previa del PNG, escalada al ancho disponible."""

    def __init__(self, **kw) -> None:
        super().__init__(allow_stretch=True, keep_ratio=True, size_hint_y=None, **kw)
        self.bind(texture=self._ajustar, width=self._ajustar)

    def _ajustar(self, *_args) -> None:
        if not self.texture or not self.texture.width or not self.width:
            return
        alto = self.width * self.texture.height / self.texture.width
        if abs(self.height - alto) > 0.5:
            self.height = alto
