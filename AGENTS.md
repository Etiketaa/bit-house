# bit-house — Generador de presupuestos (Bit House)

Web local que genera el **presupuesto de Bit House como imagen PNG**, lista para mandar
por WhatsApp. Parte de una plantilla membrete y la reconstruye en código (Pillow), con
identidad cálida beige/pastel.

## Qué es

- App web local: completás un formulario → previsualizás el presupuesto → descargás el PNG.
- Salida única: **PNG** (WhatsApp). No genera PDF.
- Render propio en Python + Pillow. No hay build de frontend ni dependencias de Node.

## Stack

| Parte | Tecnología | Motivo |
|---|---|---|
| Backend | Python 3.12 + FastAPI + Uvicorn | mismo stack que el BitHouse Bot, sin aprender otro |
| Render | Pillow 11 | dibuja el presupuesto a 2x y exporta PNG |
| Frontend | HTML/CSS/JS plano, servido por FastAPI | sin build, sin npm, sin librerías externas |
| Fuente | Poppins 400/500/600/700 en `assets/fonts/` | identidad de marca; licencia OFL |

## Comandos

```bash
cd ~/Proyectos/bit-house
.venv/bin/pip install -r requirements.txt   # solo la primera vez
./run.sh                                    # http://localhost:8010
```

## Estructura

```
backend/
  app.py        ← FastAPI: sirve la UI y expone los endpoints de render
  config.py     ← datos de la empresa, paleta y textos fijos
  render.py     ← dibujo del presupuesto con Pillow
frontend/
  index.html    ← formulario + previsualización
  styles.css    ← estilos (mobile-first, tokens como variables CSS)
  app.js        ← lógica del formulario y llamada a la API
assets/
  fonts/        ← Poppins (.ttf)
  logo-emblema.png
tools/
  preparar_logo.py  ← regenera el emblema desde el logo original
salida/         ← PNG generados (no versionar)
```

## API

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/` | UI |
| GET | `/api/datos-empresa` | datos precargados del formulario (teléfono, responsable, etc.) |
| POST | `/api/presupuesto/previsualizar` | devuelve el PNG inline (previsualización) |
| POST | `/api/presupuesto/descargar` | devuelve el PNG como attachment y consume el número de presupuesto |
| POST | `/api/presupuesto/consumir-numero` | consume el número del PNG generado en el navegador y devuelve el siguiente |

## Reglas

- Código, nombres y comentarios en español.
- Frontend mobile-first; probar en 375, 768, 1024 y 1440 px.
- Cero estilos inline en el HTML: todo en `styles.css`.
- Cero valores mágicos: colores, espacios y radios salen de variables CSS o de la
  paleta en `backend/config.py`.
- No commitear `.venv/` ni `salida/`.
- No commitear ni pushear sin OK explícito de Franco.

## Reglas de negocio ( Bit House )

- Presupuesto válido **14 días**.
- Garantía por defecto **30 días** (pantallas/módulos); configurable por presupuesto.
- Retiro y devolución **gratis** una vez aceptado el presupuesto.
- Horario: lunes a viernes 09:00–18:00. Instagram: `@bithouse.st`.
- Zona: Ingeniero White / Bahía Blanca. Servicio puerta a puerta.
- Pago: efectivo o transferencia.

## Trampas

1. **El logo original tiene fondo negro.** `tools/preparar_logo.py` lo transparenta y
   recorta el emblema; si se regenera, hay que volver a correrlo.
2. **`render.py` no usa emojis ni símbolos Unicode**: las fuentes del sistema no los
   traen y aparecen como cuadros. Los íconos son formas dibujadas a mano.
3. El render trabaja sobre una grilla de **1024x1536** y exporta a **2x (2048x3072)**.
   Si cambiás proporciones, revisá que el pie no se corte.
4. Los números de presupuesto se consumen al **descargar**, no al previsualizar.
