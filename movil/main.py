"""
App Android de Bit House.

Arma el mismo presupuesto en PNG que la versión web, pero sin PC: el render
(Pillow) corre dentro del teléfono y el resultado se guarda en la galería o se
comparte por el selector de Android.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
from datetime import date
from pathlib import Path

# En el APK el árbol queda en la raíz de la app (backend/, assets/, ui.py…).
# En escritorio, `backend/` está en la carpeta padre del proyecto.
RAIZ_APP = os.path.dirname(os.path.abspath(__file__))
RAIZ_PROYECTO = os.path.dirname(RAIZ_APP)
for _ruta in (RAIZ_APP, RAIZ_PROYECTO):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen, ScreenManager, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

import android_share
import ui
from backend import presupuesto, render


def fecha_de_hoy() -> str:
    hoy = date.today()
    return f"{hoy.day:02d}/{hoy.month:02d}/{hoy.year}"


class FilaConcepto(ui.Columna):
    """Un concepto del presupuesto: detalle, precio y botón para quitarlo."""

    def __init__(self, al_quitar, al_cambiar, **kw) -> None:
        super().__init__(spacing=ui.ESPACIO_CHICO, **kw)

        self.concepto = ui.Campo("Concepto", sugerencia="Cambio de módulo")
        self.precio = ui.Campo("Precio", numerico=True, sugerencia="45000")

        quitar = ui.Boton(
            "Quitar",
            variante="suave",
            alto=ui.ALTO_ENTRADA,
            size_hint_x=None,
            width=dp(84),
        )
        quitar.bind(on_release=lambda *_: al_quitar(self))

        # El botón se alinea con la entrada del precio, no con su etiqueta.
        columna_quitar = ui.Columna(spacing=dp(4))
        columna_quitar.add_widget(ui.Texto("", "micro", "tenue", alto_fijo=ui.ALTO_ETIQUETA))
        columna_quitar.add_widget(quitar)

        fila = ui.Fila()
        fila.add_widget(self.precio)
        fila.add_widget(columna_quitar)

        self.add_widget(self.concepto)
        self.add_widget(fila)

        self.precio.entrada.entrada.bind(text=lambda *_: al_cambiar())


class PantallaFormulario(Screen):
    def __init__(self, app: "AppBitHouse", **kw) -> None:
        super().__init__(name="formulario", **kw)
        self.app = app
        self.filas: list[FilaConcepto] = []
        self.total_editado = False
        self._actualizando_total = False

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        contenido = ui.Columna(padding=[ui.MARGEN, ui.MARGEN, ui.MARGEN, ui.MARGEN + dp(8)])
        scroll.add_widget(contenido)

        contenido.add_widget(self._encabezado())
        contenido.add_widget(self._tarjeta_presupuesto())
        contenido.add_widget(self._tarjeta_cliente())
        contenido.add_widget(self._tarjeta_equipo())
        contenido.add_widget(self._tarjeta_conceptos())
        contenido.add_widget(self._tarjeta_cierre())

        self.mensaje = ui.Texto("", "chico", "tenue")
        self.mensaje.halign = "center"
        contenido.add_widget(self.mensaje)

        self.boton_generar = ui.Boton("Generar presupuesto")
        self.boton_generar.bind(on_release=lambda *_: self.generar())
        contenido.add_widget(self.boton_generar)

        pie = ui.Texto("Bit House · servicio técnico", "micro", "tenue")
        pie.halign = "center"
        contenido.add_widget(pie)

        self.add_widget(scroll)

        self.agregar_concepto()
        self._cargar_inicial()

    # --- Construcción de la interfaz ---
    def _encabezado(self) -> BoxLayout:
        fila = ui.Fila(spacing=ui.ESPACIO)
        fila.add_widget(ui.Emblema())
        textos = ui.Columna(spacing=0)
        textos.add_widget(ui.Texto("Bit House", "titulo", "tinta", "semibold"))
        textos.add_widget(ui.Texto("Presupuesto de reparación", "chico", "tenue"))
        fila.add_widget(textos)
        return fila

    def _tarjeta_presupuesto(self) -> ui.Tarjeta:
        tarjeta = ui.Tarjeta()
        self.numero = ui.Campo("Número", sugerencia="BH-0001")
        self.validez = ui.Campo("Válido por (días)", numerico=True, sugerencia="14")
        fila = ui.Fila()
        self.numero.size_hint_x = 1.6
        self.validez.size_hint_x = 1
        fila.add_widget(self.numero)
        fila.add_widget(self.validez)
        tarjeta.add_widget(fila)

        self.fecha = ui.Campo("Fecha", sugerencia="dd/mm/aaaa")
        tarjeta.add_widget(self.fecha)
        return tarjeta

    def _tarjeta_cliente(self) -> ui.Tarjeta:
        tarjeta = ui.Tarjeta()
        tarjeta.add_widget(ui.Texto("Cliente", "subtitulo", "tinta", "semibold"))
        self.cliente_nombre = ui.Campo("Nombre y apellido")
        self.cliente_telefono = ui.Campo("Teléfono", teclado="tel", sugerencia="291 555 1234")
        self.cliente_direccion = ui.Campo("Dirección")
        for campo in (self.cliente_nombre, self.cliente_telefono, self.cliente_direccion):
            tarjeta.add_widget(campo)
        return tarjeta

    def _tarjeta_equipo(self) -> ui.Tarjeta:
        tarjeta = ui.Tarjeta()
        tarjeta.add_widget(ui.Texto("Equipo", "subtitulo", "tinta", "semibold"))
        self.equipo_nombre = ui.Campo("Marca y modelo", sugerencia="Samsung Galaxy A54")
        self.equipo_falla = ui.Campo("Falla reportada", multilinea=True, sugerencia="Qué le pasa al equipo")
        tarjeta.add_widget(self.equipo_nombre)
        tarjeta.add_widget(self.equipo_falla)
        return tarjeta

    def _tarjeta_conceptos(self) -> ui.Tarjeta:
        tarjeta = ui.Tarjeta()
        tarjeta.add_widget(ui.Texto("Conceptos del trabajo", "subtitulo", "tinta", "semibold"))
        self.contenedor_conceptos = ui.Columna()
        tarjeta.add_widget(self.contenedor_conceptos)
        boton = ui.Boton("+ Agregar concepto", variante="suave", alto=ui.ALTO_BOTON_CHICO)
        boton.bind(on_release=lambda *_: self.agregar_concepto())
        tarjeta.add_widget(boton)
        return tarjeta

    def _tarjeta_cierre(self) -> ui.Tarjeta:
        tarjeta = ui.Tarjeta()
        tarjeta.add_widget(ui.Texto("Cierre", "subtitulo", "tinta", "semibold"))
        self.total = ui.Campo("Total a cobrar", numerico=True, sugerencia="0")
        tarjeta.add_widget(self.total)

        self.tiempo = ui.Campo("Tiempo estimado (hs)", numerico=True, sugerencia="24")
        self.garantia = ui.Campo("Garantía (días)", numerico=True, sugerencia="30")
        fila = ui.Fila()
        fila.add_widget(self.tiempo)
        fila.add_widget(self.garantia)
        tarjeta.add_widget(fila)

        self.observaciones = ui.Campo(
            "Observaciones", multilinea=True, sugerencia="Opcional: detalles del equipo o del trabajo"
        )
        tarjeta.add_widget(self.observaciones)
        return tarjeta

    # --- Datos ---
    def _cargar_inicial(self) -> None:
        self.numero.entrada.entrada.text = self.app.contador.siguiente()
        self.fecha.entrada.entrada.text = fecha_de_hoy()
        self.validez.entrada.entrada.text = str(self.app.validez_dias)
        self.garantia.entrada.entrada.text = str(self.app.garantia_dias)
        self.total.entrada.entrada.bind(text=self._marcar_total_editado)

    def agregar_concepto(self) -> None:
        fila = FilaConcepto(
            al_quitar=self.quitar_concepto,
            al_cambiar=self._recalcular_total,
        )
        self.filas.append(fila)
        self._rearmar_conceptos()
        self._recalcular_total()

    def quitar_concepto(self, fila: FilaConcepto) -> None:
        if fila not in self.filas:
            return
        self.filas.remove(fila)
        self._rearmar_conceptos()
        self._recalcular_total()

    def _rearmar_conceptos(self) -> None:
        """Vuelve a armar la lista con un separador entre concepto y concepto.

        Es más simple que rastrear cuál separador corresponde a cuál fila
        cuando se quita una del medio.
        """
        for hijo in list(self.contenedor_conceptos.children):
            self.contenedor_conceptos.remove_widget(hijo)
        for indice, fila in enumerate(self.filas):
            if indice:
                self.contenedor_conceptos.add_widget(ui.Separador())
            self.contenedor_conceptos.add_widget(fila)

    def _valor_total_calculado(self) -> float:
        return sum(
            presupuesto.a_numero(fila.precio.entrada.entrada.text) for fila in self.filas
        )

    def _recalcular_total(self) -> None:
        if self.total_editado:
            return
        total = self._valor_total_calculado()
        self._escribir_total(f"{total:.0f}" if total > 0 else "")

    def _escribir_total(self, texto: str) -> None:
        self._actualizando_total = True
        self.total.entrada.entrada.text = texto
        self._actualizando_total = False
        self.total_editado = False

    def _marcar_total_editado(self, *_args) -> None:
        if not self._actualizando_total:
            self.total_editado = True

    def leer_formulario(self) -> dict:
        return {
            "numero": self.numero.entrada.entrada.text,
            "fecha": self.fecha.entrada.entrada.text,
            "validez_dias": self.validez.entrada.entrada.text,
            "cliente": {
                "nombre": self.cliente_nombre.entrada.entrada.text,
                "telefono": self.cliente_telefono.entrada.entrada.text,
                "direccion": self.cliente_direccion.entrada.entrada.text,
            },
            "equipo": {
                "nombre": self.equipo_nombre.entrada.entrada.text,
                "falla": self.equipo_falla.entrada.entrada.text,
            },
            "items": [
                {
                    "concepto": fila.concepto.entrada.entrada.text,
                    "precio": fila.precio.entrada.entrada.text,
                }
                for fila in self.filas
            ],
            "total": self.total.entrada.entrada.text,
            "tiempo_horas": self.tiempo.entrada.entrada.text,
            "garantia_dias": self.garantia.entrada.entrada.text,
            "observaciones": self.observaciones.entrada.entrada.text,
        }

    # --- Acciones ---
    def escribir_mensaje(self, texto: str, tono: str = "tenue") -> None:
        self.mensaje.text = texto
        self.mensaje.color = ui.color(tono)

    def generar(self) -> None:
        # Bajar el teclado antes de renderizar: si no, queda tapando el aviso.
        Window.release_all_keyboards()
        crudo = self.leer_formulario()
        # Debug: print number of items and concepts
        n_items = len(crudo.get("items", []))
        n_filas = len(self.app.filas) if hasattr(self.app, 'filas') else 0
        # Build items from filas
        items_from_filas = [
            {"concepto": f.concepto.entrada.entrada.text, "precio": f.precio.entrada.entrada.text}
            for f in self.app.filas
        ]
        crudo["items"] = items_from_filas
        datos = presupuesto.normalizar(crudo, self.app.contador.siguiente())
        error = presupuesto.validar(datos)
        if error:
            self.escribir_mensaje(error, "acento")
            return

        self.escribir_mensaje("Generando el presupuesto...", "tenue")
        self.boton_generar.disabled = True
        threading.Thread(target=self._renderizar, args=(datos,), daemon=True).start()

    def _renderizar(self, datos: dict) -> None:
        try:
            png = render.generar_png(datos)
        except Exception as exc:  # noqa: BLE001 - se muestra el error en pantalla
            traceback.print_exc()  # queda en logcat para diagnosticar en el teléfono
            Clock.schedule_once(lambda *_: self._fallo(f"No pude generar la imagen: {exc}"))
            return
        Clock.schedule_once(lambda *_: self._mostrar_resultado(datos, png))

    def _fallo(self, texto: str) -> None:
        self.boton_generar.disabled = False
        self.escribir_mensaje(texto, "acento")

    def _mostrar_resultado(self, datos: dict, png: bytes) -> None:
        self.boton_generar.disabled = False
        self.escribir_mensaje("", "tenue")
        self.app.mostrar_resultado(datos, png)


class PantallaResultado(Screen):
    def __init__(self, app: "AppBitHouse", **kw) -> None:
        super().__init__(name="resultado", **kw)
        self.app = app
        self.png: bytes | None = None
        self.datos: dict = {}

        raiz = BoxLayout(orientation="vertical")

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        contenido = ui.Columna(padding=[ui.MARGEN, ui.MARGEN, ui.MARGEN, ui.MARGEN])
        self.titulo = ui.Texto("Presupuesto listo", "titulo", "tinta", "semibold")
        contenido.add_widget(self.titulo)
        contenido.add_widget(ui.Texto("Revisá la imagen y compartila.", "chico", "tenue"))
        self.imagen = ui.ImagenPresupuesto()
        contenido.add_widget(self.imagen)
        scroll.add_widget(contenido)
        raiz.add_widget(scroll)

        barra = ui.Columna(padding=[ui.MARGEN, ui.ESPACIO, ui.MARGEN, ui.MARGEN])
        self.mensaje = ui.Texto("", "chico", "tenue")
        self.mensaje.halign = "center"
        barra.add_widget(self.mensaje)

        self.boton_compartir = ui.Boton("Compartir")
        self.boton_compartir.bind(on_release=lambda *_: self.compartir())
        barra.add_widget(self.boton_compartir)

        self.boton_galeria = ui.Boton("Guardar en galería", variante="secundario")
        self.boton_galeria.bind(on_release=lambda *_: self.guardar())
        barra.add_widget(self.boton_galeria)

        volver = ui.Boton("Volver a editar", variante="suave")
        volver.bind(on_release=lambda *_: self.app.volver_al_formulario())
        barra.add_widget(volver)

        raiz.add_widget(barra)
        self.add_widget(raiz)

    def mostrar(self, datos: dict, png: bytes) -> None:
        self.datos = datos
        self.png = png
        self.titulo.text = f"Presupuesto {datos['numero']}"
        self.mensaje.text = ""
        ruta = self.app.ruta_trabajo / "presupuesto.png"
        ruta.write_bytes(png)
        self.imagen.source = str(ruta)
        self.imagen.reload()
        self.app.sm.current = "resultado"
        self.mensaje.text = "Tocá «Compartir» para mandarlo por WhatsApp."

    def _nombre_archivo(self) -> str:
        return f"{self.datos.get('numero') or 'presupuesto'}.png"

    def compartir(self) -> None:
        if not self.png:
            return
        try:
            uri = android_share.guardar_en_galeria(self.png, self._nombre_archivo())
            android_share.compartir(uri, self._nombre_archivo())
            self.app.contador.consumir(str(self.datos.get("numero", "")))
            self.mensaje.text = android_share.texto_compartir()
        except Exception as exc:  # noqa: BLE001 - se muestra el error en pantalla
            traceback.print_exc()  # queda en logcat para diagnosticar en el teléfono
            self.mensaje.text = f"No pude compartir: {exc}"

    def guardar(self) -> None:
        if not self.png:
            return
        try:
            android_share.guardar_en_galeria(self.png, self._nombre_archivo())
            self.app.contador.consumir(str(self.datos.get("numero", "")))
            self.mensaje.text = android_share.texto_guardar()
        except Exception as exc:  # noqa: BLE001 - se muestra el error en pantalla
            traceback.print_exc()  # queda en logcat para diagnosticar en el teléfono
            self.mensaje.text = f"No pude guardar: {exc}"


class AppBitHouse(App):
    title = "Bit House · Presupuestos"

    def build(self) -> ScreenManager:
        Window.clearcolor = ui.color("fondo")
        Window.softinput_mode = "below_target"
        ui.registrar_fuentes()

        self.validez_dias = 14
        self.garantia_dias = 30
        self.contador = presupuesto.Contador(Path(self.user_data_dir) / "numero_presupuesto.json")
        self.ruta_trabajo = Path(self.user_data_dir)
        self.ruta_trabajo.mkdir(parents=True, exist_ok=True)

        self.sm = ScreenManager(transition=SlideTransition(duration=0.2))
        self.formulario = PantallaFormulario(self)
        self.resultado = PantallaResultado(self)
        self.sm.add_widget(self.formulario)
        self.sm.add_widget(self.resultado)

        Window.bind(on_keyboard=self._tecla_atras)
        return self.sm

    def mostrar_resultado(self, datos: dict, png: bytes) -> None:
        self.resultado.mostrar(datos, png)

    def volver_al_formulario(self) -> None:
        self.sm.transition.direction = "right"
        self.sm.current = "formulario"
        self.formulario.numero.entrada.entrada.text = self.contador.siguiente()

    def _campo_con_foco(self) -> bool:
        """True si hay un campo de texto enfocado (o sea, el teclado está abierto)."""
        for widget in self.formulario.walk():
            entrada = getattr(widget, "entrada", None)
            if isinstance(entrada, TextInput) and entrada.focus:
                return True
        return False

    def _tecla_atras(self, _ventana, tecla, *_args) -> bool:
        if tecla != 27:
            return False
        # En Android el botón atrás debe bajar el teclado, no cerrar la app.
        if self._campo_con_foco():
            Window.release_all_keyboards()
            return True
        if self.sm.current == "resultado":
            self.volver_al_formulario()
            return True
        return False

    def on_pause(self) -> bool:
        return True


if __name__ == "__main__":
    AppBitHouse().run()
