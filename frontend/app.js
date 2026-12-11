/* Generador de presupuestos · Bit House */

const formulario = document.querySelector("#formulario");
const contenedorItems = document.querySelector("#items");
const botonAgregar = document.querySelector("#agregar-item");
const botonPrevisualizar = document.querySelector("#previsualizar");
const botonDescargar = document.querySelector("#descargar");
const mensaje = document.querySelector("#mensaje");
const vistaImagen = document.querySelector("#vista-imagen");
const vistaVacia = document.querySelector("#vista-vacia");

const campoTotal = document.querySelector("#total");
const estado = { totalEditado: false };

/* --- Utilidades --- */
function escribirMensaje(texto, tipo = "") {
  mensaje.textContent = texto;
  mensaje.className = `mensaje${tipo ? ` mensaje--${tipo}` : ""}`;
}

function fechaDeHoy() {
  const hoy = new Date();
  const dia = String(hoy.getDate()).padStart(2, "0");
  const mes = String(hoy.getMonth() + 1).padStart(2, "0");
  return `${dia}/${mes}/${hoy.getFullYear()}`;
}

function valor(id) {
  return document.querySelector(`#${id}`).value.trim();
}

function crearFilaItem(concepto = "", precio = "") {
  const fila = document.createElement("div");
  fila.className = "item";

  const campoConcepto = document.createElement("div");
  campoConcepto.className = "item__campo";
  const etiquetaConcepto = document.createElement("label");
  etiquetaConcepto.className = "item__etiqueta";
  etiquetaConcepto.textContent = "Concepto";
  const inputConcepto = document.createElement("input");
  inputConcepto.type = "text";
  inputConcepto.value = concepto;
  inputConcepto.placeholder = "Cambio de módulo";
  inputConcepto.dataset.campo = "concepto";
  const idConcepto = `item-concepto-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
  inputConcepto.id = idConcepto;
  etiquetaConcepto.htmlFor = idConcepto;
  campoConcepto.append(etiquetaConcepto, inputConcepto);

  const campoPrecio = document.createElement("div");
  campoPrecio.className = "item__campo item__precio";
  const etiquetaPrecio = document.createElement("label");
  etiquetaPrecio.className = "item__etiqueta";
  etiquetaPrecio.textContent = "Precio";
  const inputPrecio = document.createElement("input");
  inputPrecio.type = "number";
  inputPrecio.step = "0.01";
  inputPrecio.min = "0";
  inputPrecio.value = precio;
  inputPrecio.placeholder = "45000";
  inputPrecio.dataset.campo = "precio";
  const idPrecio = `item-precio-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
  inputPrecio.id = idPrecio;
  etiquetaPrecio.htmlFor = idPrecio;
  campoPrecio.append(etiquetaPrecio, inputPrecio);

  const botonQuitar = document.createElement("button");
  botonQuitar.type = "button";
  botonQuitar.className = "item__quitar";
  botonQuitar.textContent = "×";
  botonQuitar.title = "Quitar concepto";
  botonQuitar.addEventListener("click", () => {
    fila.remove();
    recalcularTotal();
  });

  fila.append(campoConcepto, campoPrecio, botonQuitar);
  return fila;
}

function recalcularTotal() {
  if (estado.totalEditado) return;
  const total = [...contenedorItems.querySelectorAll("input[data-campo='precio']")].reduce(
    (suma, input) => suma + (parseFloat(input.value) || 0),
    0
  );
  campoTotal.value = total > 0 ? String(total) : "";
}

function leerItems() {
  return [...contenedorItems.querySelectorAll(".item")]
    .map((fila) => ({
      concepto: fila.querySelector("input[data-campo='concepto']").value.trim(),
      precio: parseFloat(fila.querySelector("input[data-campo='precio']").value) || 0,
    }))
    .filter((item) => item.concepto !== "");
}

function leerPresupuesto() {
  const tiempo = parseInt(valor("tiempo"), 10);
  return {
    numero: valor("numero"),
    fecha: valor("fecha"),
    cliente: {
      nombre: valor("cliente-nombre"),
      telefono: valor("cliente-telefono"),
      direccion: valor("cliente-direccion"),
    },
    equipo: {
      nombre: valor("equipo-nombre"),
      falla: valor("equipo-falla"),
    },
    items: leerItems(),
    total: parseFloat(campoTotal.value) || 0,
    tiempo_horas: Number.isNaN(tiempo) ? null : tiempo,
    garantia_dias: parseInt(valor("garantia"), 10) || 30,
    observaciones: valor("observaciones"),
    validez_dias: parseInt(valor("validez"), 10) || 14,
  };
}

/* --- Llamadas --- */
async function cargarDatosEmpresa() {
  try {
    const respuesta = await fetch("/api/datos-empresa");
    const datos = await respuesta.json();
    document.querySelector("#numero").value = datos.numero_sugerido;
    document.querySelector("#fecha").value = fechaDeHoy();
    document.querySelector("#validez").value = datos.validez_dias;
    document.querySelector("#garantia").value = datos.garantia_dias;
  } catch (error) {
    escribirMensaje("No pude cargar los datos de la empresa.", "error");
  }
}

async function pedirPNG(url) {
  const respuesta = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ presupuesto: leerPresupuesto() }),
  });

  if (!respuesta.ok) {
    let detalle = "No pude generar el presupuesto.";
    try {
      const cuerpo = await respuesta.json();
      if (cuerpo.detail) detalle = cuerpo.detail;
    } catch (error) {
      /* la respuesta no era JSON */
    }
    throw new Error(detalle);
  }

  return respuesta.blob();
}

async function previsualizar(evento) {
  evento.preventDefault();
  botonPrevisualizar.disabled = true;
  escribirMensaje("Generando la vista previa...");
  try {
    const items = leerItems();
    if (items.length === 0) {
      escribirMensaje("Seguramente olvidaste agregar un concepto. Tocá + Agregar concepto.", "acento");
      botonPrevisualizar.disabled = false;
      return;
    }
  } catch (e) {
    // ignore
  }
  try {
    const blob = await pedirPNG("/api/presupuesto/previsualizar");
    const url = URL.createObjectURL(blob);
    vistaImagen.src = url;
    vistaImagen.hidden = false;
    vistaVacia.hidden = true;
    escribirMensaje("Listo. Revisá la vista previa y descargala.", "exito");
  } catch (error) {
    escribirMensaje(error.message, "error");
  } finally {
    botonPrevisualizar.disabled = false;
  }
}

async function descargar() {
  botonDescargar.disabled = true;
  escribirMensaje("Generando el PNG...");
  try {
    const items = leerItems();
    if (items.length === 0) {
      escribirMensaje("Seguramente olvidaste agregar un concepto. Tocá + Agregar concepto.", "acento");
      botonDescargar.disabled = false;
      return;
    }
  } catch (e) {
    // ignore
  }
  try {
    const blob = await pedirPNG("/api/presupuesto/descargar");
    const url = URL.createObjectURL(blob);
    const enlace = document.createElement("a");
    enlace.href = url;
    enlace.download = `${valor("numero") || "presupuesto"}.png`;
    document.body.appendChild(enlace);
    enlace.click();
    enlace.remove();
    URL.revokeObjectURL(url);
    escribirMensaje("PNG descargado.", "exito");
    await cargarDatosEmpresa();
  } catch (error) {
    escribirMensaje(error.message, "error");
  } finally {
    botonDescargar.disabled = false;
  }
}

/* --- Eventos --- */
botonAgregar.addEventListener("click", () => {
  const fila = crearFilaItem();
  contenedorItems.appendChild(fila);
  fila.querySelector("input").focus();
});

contenedorItems.addEventListener("input", (evento) => {
  if (evento.target.dataset.campo === "precio") recalcularTotal();
});

campoTotal.addEventListener("input", () => {
  estado.totalEditado = true;
});

formulario.addEventListener("submit", previsualizar);
botonDescargar.addEventListener("click", descargar);

/* --- Arranque --- */
contenedorItems.appendChild(crearFilaItem());
recalcularTotal();
cargarDatosEmpresa();
