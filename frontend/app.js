/* Bit House · App completa con IndexedDB, catálogo repuestos, tramos, labor, ajustes, backup, PWA */

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];

const money = n => new Intl.NumberFormat('es-AR', { style: 'currency', currency: 'ARS', maximumFractionDigits: 0 }).format(Number(n) || 0);
const normalize = s => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, '');

// ============ DEFAULTS ============
const defaultLabor = [
  ['Revisión / diagnóstico', 10000, false],
  ['Flasheo / hard reset', 15000, false],
  ['Cuenta Google (FRP)', 25000, false],
  ['Configuración y backup', 30000, false],
  ['Pin soldado micro USB', 30000, true],
  ['Pin soldado tipo C', 40000, true],
  ['Micrófono', 30000, true],
  ['Botón', 18000, true],
  ['Cambio de vidrio solo', 33000, true],
  ['SMD o reflow', 22000, false],
  ['Cambio de IC', 48000, true],
  ['Equipo mojado (lavado)', 30000, false],
  ['Reparación de placa', 60000, false],
  ['Limpieza preventiva', 18000, false]
].map((x, i) => ({ id: i + 1, name: x[0], price: x[1], part: x[2] }));

const defaultSettings = {
  csv: { comparativa: '', marmes: '', multibahia: '' },
  tiers: [
    { max: 37999, mult: 2.7 },
    { max: 49000, mult: 2.5 },
    { max: 70000, mult: 2.3 },
    { max: Infinity, mult: 2.0 }
  ],
  labor: defaultLabor,
  partsUpdated: ''
};

const demoParts = [
  { model: 'Samsung A21S', part: 'Módulo', marmes: 42000, multi: 45000, stockM: true, stockB: true, review: '', copy: false },
  { model: 'Samsung A54', part: 'Módulo', marmes: 68000, multi: 72000, stockM: true, stockB: true, review: '', copy: false },
  { model: 'Moto G9 Power', part: 'Batería', marmes: 18000, multi: 16500, stockM: false, stockB: true, review: '', copy: false },
  { model: 'iPhone 11', part: 'Placa de carga', marmes: 39000, multi: 35000, stockM: true, stockB: true, review: 'Verificar variante', copy: false },
  { model: 'Samsung A21S', part: 'Placa de carga COPIA', marmes: 12000, multi: 13500, stockM: true, stockB: true, review: '', copy: true }
];

// ============ STATE ============
let settings = JSON.parse(localStorage.getItem('bh-settings') || 'null') || defaultSettings;
let parts = [];
let works = [];
let quote = {
  number: 'BH-0001',
  date: new Date().toLocaleDateString('es-AR'),
  clientName: '',
  clientPhone: '',
  clientAddress: '',
  device: '',
  failure: '',
  warranty: 30,
  time: '',
  notes: ''
};
let liveSearchTimer;
let detectedOffers = [];

// ============ TOAST ============
function toast(t) {
  const e = $('#toast');
  e.textContent = t;
  e.classList.add('show');
  setTimeout(() => e.classList.remove('show'), 2500);
}

// ============ INDEXED DB ============
function db() {
  return new Promise((res, rej) => {
    const r = indexedDB.open('bit-house', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('quotes', { keyPath: 'id', autoIncrement: true });
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

function buildPayload() {
  syncQuote();
  return {
    presupuesto: {
      numero: quote.number || '',
      fecha: quote.date || new Date().toLocaleDateString('es-AR'),
      cliente: {
        nombre: quote.clientName || '',
        telefono: quote.clientPhone || '',
        direccion: quote.clientAddress || ''
      },
      equipo: {
        nombre: quote.device || '',
        falla: quote.failure || ''
      },
      items: works
        .filter(w => String(w.name || '').trim())
        .map(w => ({ concepto: String(w.name || '').trim(), precio: Number(w.price) || 0 })),
      total: total(),
      tiempo_horas: quote.time === '' || quote.time === null || quote.time === undefined ? null : Number(quote.time),
      garantia_dias: Number(quote.warranty) || 0,
      observaciones: quote.notes || '',
      validez_dias: 14
    }
  };
}

function validarAntesDeGenerar() {
  syncQuote();
  if (!String(quote.clientName || '').trim()) return 'CARGÁ EL NOMBRE DEL CLIENTE';
  const items = works.filter(w => String(w.name || '').trim());
  if (!items.length) return 'AGREGÁ AL MENOS UN TRABAJO';
  return '';
}

async function guardarEnHistorial(numeroFinal) {
  const d = await db();
  const tx = d.transaction('quotes', 'readwrite');
  tx.objectStore('quotes').add({
    ...quote,
    number: numeroFinal || quote.number,
    works: JSON.parse(JSON.stringify(works)),
    total: total(),
    savedAt: new Date().toISOString()
  });
  return new Promise((res, rej) => {
    tx.oncomplete = () => { renderHistory(); res(); };
    tx.onerror = () => rej(tx.error);
  });
}

async function refrescarNumero() {
  const numero = await numeroParaNuevoPresupuesto();
  if (!numero) return false;
  quote.number = numero;
  quote.date = new Date().toLocaleDateString('es-AR');
  const badge = $('#quoteNumber');
  if (badge) badge.textContent = quote.number;
  return true;
}

async function saveQuote() {
  const error = validarAntesDeGenerar();
  if (error) { toast(error); return; }

  const btn = $('#saveBtn');
  if (btn) { btn.disabled = true; btn.textContent = 'GENERANDO PNG…'; }
  try {
    const payload = buildPayload();
    const r = await fetch('/api/presupuesto/descargar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!r.ok) {
      let detalle = 'NO SE PUDO GENERAR EL PRESUPUESTO';
      try {
        const err = await r.json();
        detalle = err.detail || detalle;
      } catch (_) {}
      throw new Error(detalle);
    }

    const blob = await r.blob();
    const nombre = `${quote.number}.png`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);

    await guardarEnHistorial(quote.number);
    toast(`PRESUPUESTO ${quote.number} GUARDADO Y DESCARGADO`);

    // Nuevo presupuesto con número correlativo siguiente
    works = [];
    ['clientName', 'clientPhone', 'clientAddress', 'device', 'failure', 'notes'].forEach(k => { quote[k] = ''; });
    quote.time = '';
    quote.warranty = 30;
    await refrescarNumero();
    fillQuote();
    goToStep(1);
  } catch (e) {
    console.error('saveQuote', e);
    toast(e.message || 'ERROR AL GUARDAR EL PRESUPUESTO');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'GUARDAR Y DESCARGAR PNG'; }
  }
}

async function allQuotes() {
  const d = await db();
  return new Promise(r => {
    const q = d.transaction('quotes').objectStore('quotes').getAll();
    q.onsuccess = () => r(q.result.reverse());
  });
}

// ============ CALCULOS ============
function total() {
  return works.reduce((a, w) => a + (Number(w.price) || 0), 0);
}

async function numeroParaNuevoPresupuesto() {
  try {
    const r = await fetch('/api/datos-empresa', { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d.numero_sugerido) throw new Error('Falta el número sugerido');
    return d.numero_sugerido;
  } catch (_) {
    toast('NO SE PUDO OBTENER EL PRÓXIMO NÚMERO');
    return '';
  }
}

async function consumirNumero(numero) {
  const r = await fetch('/api/presupuesto/consumir-numero', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ numero })
  });
  if (!r.ok) throw new Error('HTTP ' + r.status);
}

function reglaPrecio(cost) {
  const t = settings.tiers.find(x => cost <= Number(x.max));
  const mult = Number(t?.mult || 2);
  const venta = Math.ceil((Number(cost) || 0) * mult / 100) * 100;
  return { mult, venta, max: t?.max ?? Infinity };
}

function tierPrice(cost) {
  return reglaPrecio(cost).venta;
}

function esModulo(part) {
  return normalize(part).includes('modulo');
}

// ============ TRABAJOS ============
function addWork(w = { name: '', price: 0, kind: 'manual', partCost: 0 }) {
  works.push(w);
  renderWorks();
  renderPreview();
}

function renderWorks() {
  const box = $('#workList');
  box.innerHTML = '';
  works.forEach((w, i) => {
    const row = document.createElement('div');
    row.className = 'work-row';
    row.innerHTML = `
      <label>Concepto<input data-i="${i}" data-k="name" value="${w.name || ''}" placeholder="Cambio de módulo"></label>
      <label>Precio<input data-i="${i}" data-k="price" type="number" value="${w.price || 0}"></label>
      <button type="button" class="remove" data-remove="${i}" aria-label="Eliminar trabajo">×</button>
    `;
    box.append(row);
  });
  if (!works.length) box.innerHTML = '<div class="empty">Todavía no hay trabajos. Agregá uno o buscá un repuesto.</div>';

  box.querySelectorAll('input').forEach(e => {
    e.oninput = () => {
      works[e.dataset.i][e.dataset.k] = e.dataset.k === 'price' ? Number(e.value) : e.value;
      renderPreview();
    };
  });
  box.querySelectorAll('[data-remove]').forEach(e => {
    e.onclick = () => { works.splice(e.dataset.remove, 1); renderWorks(); renderPreview(); };
  });
}

// ============ PREVIEW ============
function syncQuote() {
  quote = {
    ...quote,
    clientName: $('#clientName').value,
    clientPhone: $('#clientPhone').value,
    clientAddress: $('#clientAddress').value,
    device: $('#device').value,
    failure: $('#failure').value,
    warranty: $('#warranty').value,
    time: $('#time').value,
    notes: $('#notes').value
  };
}

function renderPreview() {
  syncQuote();
  $('#totalPill').textContent = money(total());
  if (currentStep === 4) renderReviewSummary();
  $('#preview').innerHTML = `
    <div class="preview-sheet">
      <div class="sheet-head">
        <div>
          <div class="sheet-brand">⬡ Bit House</div>
          <small>Servicio técnico · Bahía Blanca</small>
        </div>
        <div class="sheet-meta"><b>${quote.number}</b><br>${quote.date}</div>
      </div>
      <div class="sheet-client">
        <b>${quote.clientName || 'Cliente sin nombre'}</b>${quote.clientPhone ? ' · ' + quote.clientPhone : ''}
        ${quote.clientAddress ? '<br>' + quote.clientAddress : ''}
        <br><b>${quote.device || 'Equipo a confirmar'}</b>${quote.failure ? ' · ' + quote.failure : ''}
      </div>
      <table class="sheet-table">
        <tbody>
          ${works.length
            ? works.map(w => `<tr><td>${w.name || 'Trabajo sin nombre'}</td><td>${money(w.price)}</td></tr>`).join('')
            : '<tr><td colspan="2" style="color:#718096">Agregá trabajos para ver el detalle</td></tr>'}
        </tbody>
      </table>
      <div class="sheet-total">${money(total())}</div>
      <small>Garantía: ${quote.warranty || 0} días · ${quote.notes || 'Presupuesto sujeto a revisión del equipo.'}</small>
    </div>
  `;
}

// ============ REPUESTOS ============
function snapshotParts(m, b) {
  return [
    ...(m.items || []).map(x => ({
      model: x.model, part: x.part || x.category,
      marmes: x.price || 0, multi: 0,
      stockM: x.stock !== false, stockB: false,
      review: x.observation || '', copy: /copia/i.test(x.model || x.observation || '')
    })),
    ...(b.items || []).map(x => ({
      model: x.model, part: x.part || 'Multibahia',
      marmes: 0, multi: x.price || 0,
      stockM: false, stockB: x.stock !== false,
      review: x.review || '', copy: x.copy || /copia/i.test(x.model || '')
    }))
  ];
}

async function loadCatalog() {
  $('#partsStatus').textContent = 'CARGANDO CATÁLOGO…';
  try {
    // Prioridad: catálogo vivo del backend (Sheets/KV/scrape) con fallback a JSON estático.
    let data = null;
    try {
      const r = await fetch('/api/catalogo', { cache: 'no-store' });
      if (r.ok) data = await r.json();
    } catch (_) {}

    let m = { items: [] };
    let b = { items: [] };
    if (data && (data.marmes || data.multibahia)) {
      m = data.marmes || { items: [] };
      b = data.multibahia || { items: [] };
    } else {
      [m, b] = await Promise.all([
        fetch('/data/marmes.json', { cache: 'no-store' }).then(r => r.json()).catch(() => ({ items: [] })),
        fetch('/data/multibahia.json', { cache: 'no-store' }).then(r => r.json()).catch(() => ({ items: [] }))
      ]);
    }

    parts = snapshotParts(m, b);
    const total = parts.length;
    const fuente = data?.fuentes?.sheet ? 'SHEET' : (data?.fuentes?.multibahia_scrape ? 'MULTIBAHIA' : 'LOCAL');
    $('#partsStatus').textContent = total ? `${total} PRODUCTOS DISPONIBLES · ${fuente}` : 'SIN PRODUCTOS CARGADOS';
    renderParts();
  } catch (e) {
    parts = demoParts;
    $('#partsStatus').textContent = 'SIN CONEXIÓN · DATOS DEMO';
    renderParts();
  }
}

function renderParts() {
  populateBrandFilter();
  applyPartsFilters();
  renderDeviceDetection();
}

async function buscarEnCatalogoCompleto(texto) {
  const q = String(texto || '').trim();
  const status = $('#catalogSearchStatus');
  if (q.length < 2) {
    if (status) status.textContent = 'ESCRIBÍ UN MODELO';
    toast('ESCRIBÍ AL MENOS 2 LETRAS');
    return;
  }
  if (status) status.textContent = 'BUSCANDO…';
  try {
    const r = await fetch(`/api/precios-comparativos?q=${encodeURIComponent(q)}`, { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const data = await r.json();
    const items = Array.isArray(data.items) ? data.items : [];

    // Convertir respuesta (por proveedor) al formato interno y mergear.
    const porModelo = new Map();
    items.forEach(it => {
      const model = String(it.model || '').trim();
      const part = String(it.part || 'Repuesto').trim();
      if (!model) return;
      const key = normalize(model) + '|' + normalize(part);
      if (!porModelo.has(key)) {
        porModelo.set(key, { model, part, marmes: 0, multi: 0, stockM: false, stockB: false, review: it.observation || '', copy: /copia/i.test((it.observation || '') + ' ' + part) });
      }
      const obj = porModelo.get(key);
      const price = Number(it.price || 0);
      if (it.provider === 'marmes' && price > 0) { obj.marmes = obj.marmes ? Math.min(obj.marmes, price) : price; obj.stockM = !!it.stock; }
      if (it.provider === 'multibahia' && price > 0) { obj.multi = obj.multi ? Math.min(obj.multi, price) : price; obj.stockB = !!it.stock; }
      // si viene sin provider pero con campos price/model/part, ignorar
    });

    const nuevos = [...porModelo.values()];
    if (!nuevos.length) {
      if (status) status.textContent = 'SIN RESULTADOS';
      toast('NO SE ENCONTRÓ ESE MODELO EN EL CATÁLOGO COMPLETO');
      renderDeviceDetection();
      return;
    }

    // Merge sin duplicar (modelo+repuesto+precios)
    const firma = p => [normalize(p.model), normalize(p.part), p.marmes || 0, p.multi || 0].join('|');
    const existentes = new Set(parts.map(firma));
    let agregados = 0;
    nuevos.forEach(n => {
      const f = firma(n);
      if (existentes.has(f)) return;
      existentes.add(f);
      parts.push(n);
      agregados++;
    });

    const modelos = [...new Set(nuevos.map(n => n.model))];
    if (status) status.textContent = `${nuevos.length} RESULTADOS`;
    $('#partsStatus').textContent = `${parts.length} PRODUCTOS DISPONIBLES · BÚSQUEDA`;
    renderParts();

    // Si hay un modelo único o el mejor coincide, seleccionarlo.
    if (modelos.length === 1) {
      $('#device').value = modelos[0];
      renderDeviceDetection();
      renderPreview();
    } else {
      renderDeviceDetection();
    }
    toast(agregados ? `SE CARGARON ${agregados} REPUESTOS DEL CATÁLOGO` : 'MODELO ENCONTRADO EN CATÁLOGO');
  } catch (e) {
    console.error('buscarEnCatalogoCompleto', e);
    if (status) status.textContent = 'ERROR';
    toast('NO SE PUDO BUSCAR EN EL CATÁLOGO COMPLETO');
  }
}

// ============ DETECTOR DE MODELO ============
function palabrasModelo(text) {
  return String(text || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, ' ').trim().split(/\s+/).filter(Boolean);
}

function extraerModeloId(modelo) {
  // Saca el ID real del modelo: "MODULO XIAOMI REDMI 13C / POCO M6 ..." -> "XIAOMI REDMI 13C"
  let base = String(modelo || '');
  base = base.replace(/\s*-\s*WUZIP\s+(GOLD|BLACK|SILVER)\s*\([^)]*\)/gi, '');
  base = base.replace(/\s*-\s*REPART\s+[^-]+/gi, '');
  base = base.replace(/\s*-\s*R-TECH\s+[^-]+/gi, '');
  base = base.replace(/\s*\([^)]*\)/g, '');
  base = base.replace(/\s*S\/MARCO\s*/gi, '');
  base = base.replace(/\s*C\/MARCO\s*/gi, '');
  base = base.replace(/^MODULO\s+/i, '');
  const partes = base.split('/').map(p => p.trim()).filter(Boolean);
  const principal = partes[0] || base;
  return principal.replace(/\s+/g, ' ').trim();
}

function detectModels(text) {
  const q = normalize(text);
  if (q.length < 2) return [];

  const modelos = [...new Set(parts.map(p => p.model))];
  const cache = modelos.map(m => {
    const id = extraerModeloId(m);
    const tokens = id.split(/\s+/).map(t => normalize(t)).filter(t => t.length >= 2);
    return { model: m, id, tokens };
  });

  return cache.map(({ model, id, tokens }) => {
    const nm = normalize(model);
    const idNorm = normalize(id);
    let score = 0;

    if (nm === q) score = 100;
    else if (nm.startsWith(q)) score = 85;
    else if (idNorm === q) score = 100;
    else if (idNorm.startsWith(q)) score = 90;
    else if (q.startsWith(nm) && q.length >= Math.max(3, nm.length - 2)) score = 80;
    else if (q.startsWith(idNorm) && q.length >= Math.max(3, idNorm.length - 2)) score = 85;
    else {
      // Coincidencia por tokens del ID real
      const coinciden = tokens.filter(t => q.includes(t) || t.includes(q));
      if (coinciden.length) {
        score = 35 + coinciden.length * 25;
        // Bonus si todos los tokens de la query están en el modelo
        const queryTokens = q.split(/\s+/).filter(t => t.length >= 2);
        if (queryTokens.length && queryTokens.every(qt => tokens.some(mt => mt.includes(qt) || qt.includes(mt)))) {
          score += 30;
        }
      }
    }
    // Corto queries genéricos ("13", "pro") que matchean basura
    if (q.length <= 3 && !tokens.some(t => t.startsWith(q))) score = 0;
    return { model, score };
  }).filter(x => x.score >= 60).sort((a, b) => b.score - a.score).slice(0, 8);
}

function ofertasParaModelo(model) {
  const grupo = new Map();
  parts.filter(p => p.model === model).forEach(p => {
    const key = normalize(p.part);
    if (!grupo.has(key)) grupo.set(key, { model: p.model, part: p.part, marmes: null, multi: null, review: p.review || '', copy: !!p.copy });
    const g = grupo.get(key);
    if (p.marmes && (p.stockM || !g.marmes)) g.marmes = { price: p.marmes, stock: !!p.stockM, name: 'MARMES' };
    if (p.multi && (p.stockB || !g.multi)) g.multi = { price: p.multi, stock: !!p.stockB, name: 'MULTIBAHIA' };
    if (p.review) g.review = p.review;
    if (p.copy) g.copy = true;
  });
  return [...grupo.values()].map(g => {
    const candidatos = [g.marmes, g.multi].filter(x => x && x.price > 0);
    const conStock = candidatos.filter(x => x.stock);
    const mejor = (conStock.length ? conStock : candidatos).slice().sort((a, b) => a.price - b.price)[0] || null;
    const mejorProveedor = mejor ? mejor.name : '';
    return {
      ...g,
      proveedor: mejorProveedor,
      costo: mejor?.price || 0,
      hayStock: !!(conStock.length),
      esModulo: esModulo(g.part)
    };
  }).sort((a, b) => {
    if (a.esModulo !== b.esModulo) return a.esModulo ? -1 : 1;
    return a.part.localeCompare(b.part, 'es');
  });
}

let filtroRepuestoDetectado = 'modulo';

function renderDeviceDetection() {
  const cajaSugerencias = $('#modelSuggestions');
  const cajaDetectado = $('#modelDetected');
  const cajaFiltros = $('#detectedFilters');
  if (!cajaSugerencias || !cajaDetectado) return;

  const texto = $('#device').value.trim();
  const candidatos = detectModels(texto);
  detectedOffers = [];

  cajaSugerencias.innerHTML = candidatos.length
    ? candidatos.map(c => `<button class="model-chip" type="button" data-model="${c.model}">${c.model}</button>`).join('')
    : '';
  cajaSugerencias.hidden = !candidatos.length;

  const mejorPuntaje = candidatos[0]?.score || 0;
  const ganadores = candidatos.filter(c => c.score === mejorPuntaje);
  const elegido = ganadores.length === 1 ? ganadores[0] : candidatos[0] || null;
  if (!elegido || mejorPuntaje < 55) {
    cajaDetectado.hidden = true;
    return;
  }

  detectedOffers = ofertasParaModelo(elegido.model);
  $('#detectedModelName').textContent = elegido.model;

  const hayModulos = detectedOffers.some(o => o.esModulo);
  if (hayModulos && filtroRepuestoDetectado !== 'todos' && filtroRepuestoDetectado !== 'bateria') filtroRepuestoDetectado = 'modulo';
  if (!hayModulos && filtroRepuestoDetectado === 'modulo') filtroRepuestoDetectado = 'todos';

  const filtros = [
    { id: 'modulo', label: 'MÓDULOS' },
    { id: 'bateria', label: 'BATERÍAS' },
    { id: 'todos', label: 'TODOS' }
  ].filter(f => f.id === 'todos' || (f.id === 'modulo' ? hayModulos : detectedOffers.some(o => normalize(o.part).includes(f.id))));

  cajaFiltros.innerHTML = filtros.map(f => `
    <button type="button" class="filter-chip ${filtroRepuestoDetectado === f.id ? 'active' : ''}" data-filter="${f.id}">${f.label}</button>
  `).join('');

  const visibles = detectedOffers.filter(o => {
    if (filtroRepuestoDetectado === 'modulo') return o.esModulo;
    if (filtroRepuestoDetectado === 'bateria') return normalize(o.part).includes('bateria');
    return true;
  });

  $('#detectedParts').innerHTML = visibles.length
    ? visibles.map((o) => {
        const i = detectedOffers.indexOf(o);
        const proveedores = [
          { key: 'marmes', label: 'MARMES', data: o.marmes },
          { key: 'multi', label: 'MULTIBAHIA', data: o.multi }
        ].filter(p => p.data && p.data.price > 0);
        const mejor = o.costo;
        return `
        <article class="detected-part ${o.esModulo ? 'es-modulo' : ''}">
          <div class="detected-part-head">
            <span class="detected-part-name">${o.part}</span>
            <span class="detected-sale">${o.costo ? money(tierPrice(o.costo)) : '—'}</span>
          </div>
          <div class="detected-suppliers">
            ${proveedores.length ? proveedores.map(p => {
              const calc = reglaPrecio(p.data.price);
              const recomendado = o.proveedor === p.label && p.data.stock && p.data.price === mejor;
              return `
                <div class="supplier ${recomendado ? 'recomendado' : ''} ${!p.data.stock ? 'sin-stock' : ''}">
                  <div class="supplier-main">
                    <span class="supplier-name">${p.label}</span>
                    <b class="supplier-cost">${money(p.data.price)}</b>
                    <small class="supplier-stock">${p.data.stock ? 'STOCK' : 'SIN STOCK'}</small>
                  </div>
                  <div class="supplier-calc">COSTO ${money(p.data.price)} × ${calc.mult} = <strong>${money(calc.venta)}</strong></div>
                  <button class="btn-use" type="button" data-oferta="${i}" data-prov="${p.key}">USAR ESTE PRECIO</button>
                </div>
              `;
            }).join('') : '<div class="supplier sin-stock"><div class="supplier-main"><span class="supplier-name">SIN PRECIOS CARGADOS</span></div></div>'}
          </div>
          <div class="detected-foot">
            <span class="badge ${!o.hayStock || o.copy || o.review ? 'warn' : ''}">${!o.hayStock ? 'SIN STOCK' : o.copy ? '⚠ COPIA' : o.review || (o.proveedor ? 'MÁS BARATO: ' + o.proveedor : 'DISPONIBLE')}</span>
            ${o.costo ? `<button class="btn btn-primary detected-add" type="button" data-oferta="${i}" data-prov="best">AGREGAR ${money(tierPrice(o.costo))}</button>` : ''}
          </div>
        </article>
      `;
      }).join('')
    : '<div class="empty">NO HAY REPUESTOS PARA ESTE FILTRO.</div>';
  cajaDetectado.hidden = false;

  $$('.model-chip').forEach(b => b.onclick = () => {
    $('#device').value = b.dataset.model;
    filtroRepuestoDetectado = 'modulo';
    renderDeviceDetection();
    renderPreview();
  });
  $$('.filter-chip').forEach(b => b.onclick = () => {
    filtroRepuestoDetectado = b.dataset.filter;
    renderDeviceDetection();
  });
  $$('.detected-add, .btn-use').forEach(b => b.onclick = () => {
    const o = detectedOffers[Number(b.dataset.oferta)];
    if (!o) return;
    let costo = o.costo;
    let proveedor = o.proveedor;
    if (b.dataset.prov === 'marmes' && o.marmes) { costo = o.marmes.price; proveedor = 'MARMES'; }
    if (b.dataset.prov === 'multi' && o.multi) { costo = o.multi.price; proveedor = 'MULTIBAHIA'; }
    if (!costo) { toast('ESE PROVEEDOR NO TIENE PRECIO'); return; }
    const calc = reglaPrecio(costo);
    addWork({ name: `${o.part} · ${o.model} (${proveedor})`, price: calc.venta, kind: 'part', partCost: costo });
    toast(`${o.part} AGREGADO · ${money(calc.venta)} (${proveedor} x${calc.mult})`);
  });
}

// ============ CSV PARSER ============
function parseCSV(text) {
  const rows = text.trim().split(/\r?\n/).map(line =>
    line.split(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/).map(x => x.replace(/^"|"$/g, '').trim())
  );
  return rows;
}

async function fetchPartsFromCSV() {
  if (!settings.csv.comparativa && !settings.csv.marmes && !settings.csv.multibahia) {
    parts = demoParts;
    $('#partsStatus').textContent = 'Datos demo · configurá tus CSV en Ajustes';
    renderParts();
    return;
  }
  try {
    const [a, m, b] = await Promise.all([
      settings.csv.comparativa ? fetch(settings.csv.comparativa).then(r => r.text()) : Promise.resolve(''),
      settings.csv.marmes ? fetch(settings.csv.marmes).then(r => r.text()) : Promise.resolve(''),
      settings.csv.multibahia ? fetch(settings.csv.multibahia).then(r => r.text()) : Promise.resolve('')
    ]);
    const ar = parseCSV(a), head = ar[2] || [];
    const idx = k => head.findIndex(x => normalize(x).includes(normalize(k)));
    parts = ar.slice(3).filter(r => r.length > 2).map(r => ({
      model: r[idx('Modelo')] || '', part: r[idx('Repuesto')] || '',
      marmes: Number((r[idx('Precio Marmes')] || '').replace(/[^0-9]/g, '')) || 0,
      multi: Number((r[idx('Precio Multibahia')] || '').replace(/[^0-9]/g, '')) || 0,
      stockM: !normalize(r[idx('Stock Marmes')]).includes('agot') && !normalize(r[idx('Stock Marmes')]).includes('sin'),
      stockB: !normalize(r[idx('Stock Multibahia')]).includes('agot') && !normalize(r[idx('Stock Multibahia')]).includes('sin'),
      review: r[idx('Revisar')] || '', copy: normalize(r[idx('Repuesto')]).includes('copia')
    }));
    settings.partsUpdated = new Date().toLocaleString('es-AR');
    localStorage.setItem('bh-settings', JSON.stringify(settings));
    $('#partsStatus').textContent = 'Actualizado ' + settings.partsUpdated;
    $('#settingsUpdated').textContent = 'Última actualización: ' + settings.partsUpdated;
    renderParts();
    toast('Listas actualizadas desde CSV');
  } catch (e) {
    parts = demoParts;
    $('#partsStatus').textContent = 'Error en CSV · usando datos demo';
    renderParts();
    toast('No se pudo actualizar; usamos datos locales');
  }
}

// ============ SETTINGS RENDER ============
function renderSettings() {
  // CSV URLs
  ['comparativa', 'marmes', 'multibahia'].forEach(k => {
    const el = $('#csv' + k[0].toUpperCase() + k.slice(1));
    if (el) el.value = settings.csv[k] || '';
  });
  $('#settingsUpdated').textContent = settings.partsUpdated ? 'ÚLTIMA ACTUALIZACIÓN: ' + settings.partsUpdated : '';

  // Tramos
  $('#tiers').innerHTML = settings.tiers.map((t, i) => `
    <div class="tier-row">
      <label>Hasta ${i === settings.tiers.length - 1 ? 'ADELANTE' : money(t.max)}
        <input data-tier="${i}" data-k="max" type="number" value="${t.max === Infinity ? '' : t.max}" placeholder="SIN LÍMITE">
      </label>
      <label><small>MULTIPLICADOR</small>
        <input data-tier="${i}" data-k="mult" type="number" step="0.1" value="${t.mult}">
      </label>
      <span></span>
    </div>
  `).join('');

  // Labor
  $('#laborList').innerHTML = settings.labor.map((l, i) => `
    <div class="labor-row">
      <label><input data-labor="${i}" data-k="name" value="${l.name}">
        <span class="mini"><input data-labor="${i}" data-k="part" type="checkbox" ${l.part ? 'checked' : ''}> + REPUESTO</span>
      </label>
      <label><input data-labor="${i}" data-k="price" type="number" value="${l.price}"></label>
      <button class="remove" data-labor-remove="${i}" type="button" aria-label="Eliminar trabajo">×</button>
    </div>
  `).join('');

  // Events
  $$('[data-tier]').forEach(e => e.oninput = () => {
    settings.tiers[e.dataset.tier][e.dataset.k] = e.dataset.k === 'max' ? (e.value ? Number(e.value) : Infinity) : Number(e.value);
  });
  $$('[data-labor]').forEach(e => e.oninput = () => {
    settings.labor[e.dataset.labor][e.dataset.k] = e.type === 'checkbox' ? e.checked : (e.dataset.k === 'price' ? Number(e.value) : e.value);
  });
  $$('[data-labor-remove]').forEach(e => e.onclick = () => {
    settings.labor.splice(e.dataset.laborRemove, 1);
    renderSettings();
  });
}

// ============ BRAND/TYPE FILTERS ============
function populateBrandFilter() {
  const brands = [...new Set(parts.map(p => p.model.split(' ')[0]).filter(Boolean))].sort();
  const sel = $('#brand-filter');
  sel.innerHTML = '<option value="">TODAS</option>' + brands.map(b => `<option value="${b}">${b}</option>`).join('');
}

function applyPartsFilters() {
  const q = normalize($('#partsSearch').value);
  const brand = $('#brand-filter').value;
  const type = $('#type-filter').value;

  const list = parts.filter(p => {
    const matchQ = !q || normalize(p.model + ' ' + p.part).includes(q);
    const matchBrand = !brand || p.model.startsWith(brand);
    const matchType = !type || (p.part || '').toUpperCase().includes(type.toUpperCase());
    return matchQ && matchBrand && matchType;
  });

  $('#partsList').innerHTML = list.length
    ? list.map((p, i) => {
        const choices = [p.stockM && p.marmes, p.stockB && p.multi].filter(Boolean);
        const cost = Math.min(...choices);
        return `<article class="part-card" role="listitem">
          <div class="part-top">
            <div>
              <div class="part-name">${p.model} · ${p.part}</div>
              <div class="part-sub">
                Marmes: ${p.marmes ? money(p.marmes) : '—'} ${p.stockM ? '· STOCK' : '· SIN STOCK'}<br>
                Multibahia: ${p.multi ? money(p.multi) : '—'} ${p.stockB ? '· STOCK' : '· AGOTADO'}
              </div>
            </div>
            <div class="part-price">${choices.length ? money(tierPrice(cost)) : '—'}</div>
          </div>
          <div class="part-foot">
            <span class="badge ${p.review || p.copy || !choices.length ? 'warn' : ''}">
              ${p.copy ? '⚠ PLACA COPIA' : p.review ? '⚠ ' + p.review : (choices.length ? 'MÁS BARATO CON STOCK' : 'SIN STOCK')}
            </span>
            <button class="primary add-part" data-i="${i}" type="button" ${choices.length ? '' : 'disabled'}>${choices.length ? 'AGREGAR' : 'SIN STOCK'}</button>
          </div>
        </article>`;
      }).join('')
    : '<div class="empty">NO ENCONTRAMOS REPUESTOS CON ESA BÚSQUEDA.</div>';

  $$('.add-part:not([disabled])').forEach(b => {
    b.onclick = () => {
      const p = list[b.dataset.i];
      const choices = [p.stockM && p.marmes, p.stockB && p.multi].filter(Boolean);
      const cost = Math.min(...choices);
      addWork({ name: `${p.part} · ${p.model}`, price: tierPrice(cost), kind: 'part', partCost: cost });
      toast('REPUESTO AGREGADO AL PRESUPUESTO');
      switchTab('presupuesto');
    };
  });
}

// ============ HISTORIAL ============
async function renderHistory() {
  const q = await allQuotes();
  $('#historyList').innerHTML = q.length
    ? q.map(x => `
        <article class="history-card" role="listitem">
          <div>
            <h3>${x.clientName || 'Sin nombre'} · ${x.device || 'Equipo'}</h3>
            <p>${x.number} · ${new Date(x.savedAt).toLocaleDateString('es-AR')} · <b>${money(x.total)}</b></p>
          </div>
          <div class="history-actions">
            <button data-dup="${x.id}" type="button">Duplicar</button>
            <button data-png="${x.id}" type="button">PNG</button>
          </div>
        </article>
      `).join('')
    : '<div class="empty">Todavía no guardaste presupuestos.</div>';

  $$('[data-dup]').forEach(b => b.onclick = async () => {
    const x = q.find(v => v.id == b.dataset.dup);
    const numero = await numeroParaNuevoPresupuesto();
    if (!numero) return;
    quote = { ...x, number: numero, date: new Date().toLocaleDateString('es-AR') };
    works = x.works || [];
    fillQuote();
    switchTab('presupuesto');
    goToStep(1);
    toast('Presupuesto duplicado');
  });
  $$('[data-png]').forEach(b => b.onclick = async () => {
    const x = q.find(v => v.id == b.dataset.png);
    await downloadPNG(x);
  });
}

function fillQuote() {
  ['clientName', 'clientPhone', 'clientAddress', 'device', 'failure', 'warranty', 'time', 'notes'].forEach(k => $('#' + k).value = quote[k] || '');
  $('#quoteNumber').textContent = quote.number;
  renderWorks();
  renderDeviceDetection();
  renderPreview();
}

// ============ PNG DOWNLOAD (BACKEND REAL) ============
function payloadDesdeRegistro(data) {
  const items = (data.works || []).filter(w => String(w.name || '').trim()).map(w => ({
    concepto: String(w.name || '').trim(),
    precio: Number(w.price) || 0
  }));
  return {
    presupuesto: {
      numero: data.number || '',
      fecha: data.date || '',
      cliente: {
        nombre: data.clientName || '',
        telefono: data.clientPhone || '',
        direccion: data.clientAddress || ''
      },
      equipo: {
        nombre: data.device || '',
        falla: data.failure || ''
      },
      items,
      total: Number(data.total) || items.reduce((a, it) => a + (Number(it.precio) || 0), 0),
      tiempo_horas: data.time === '' || data.time === null || data.time === undefined ? null : Number(data.time),
      garantia_dias: Number(data.warranty) || 0,
      observaciones: data.notes || '',
      validez_dias: 14
    }
  };
}

async function downloadPNG(data = null) {
  const payload = data ? payloadDesdeRegistro(data) : buildPayload();
  const numero = (data ? data.number : quote.number) || 'presupuesto';
  const errorLocal = data
    ? ((!payload.presupuesto.cliente.nombre || !payload.presupuesto.items.length) ? 'EL PRESUPUESTO ESTÁ INCOMPLETO' : '')
    : validarAntesDeGenerar();
  if (errorLocal) { toast(errorLocal); return; }

  try {
    const r = await fetch('/api/presupuesto/previsualizar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!r.ok) {
      let detalle = 'NO SE PUDO GENERAR EL PNG';
      try { const err = await r.json(); detalle = err.detail || detalle; } catch (_) {}
      throw new Error(detalle);
    }
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${numero}.png`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast(`PNG ${numero} DESCARGADO`);
  } catch (e) {
    console.error('downloadPNG', e);
    toast(e.message || 'ERROR AL DESCARGAR PNG');
  }
}

// ============ BACKUP ============
async function exportBackup() {
  const blob = new Blob([JSON.stringify({ settings, quotes: await allQuotes() }, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'bit-house-backup.json';
  a.click();
  toast('Backup exportado');
}

async function importBackup(file) {
  const text = await file.text();
  const x = JSON.parse(text);
  settings = x.settings || settings;
  localStorage.setItem('bh-settings', JSON.stringify(settings));
  if (x.quotes) {
    const d = await db(), tx = d.transaction('quotes', 'readwrite');
    x.quotes.forEach(q => tx.objectStore('quotes').put(q));
  }
  renderSettings();
  toast('Backup importado');
}

// ============ STEPPER ============
let currentStep = 1;

function renderReviewSummary() {
  const box = $('#reviewSummary');
  if (!box) return;
  syncQuote();
  const items = works.filter(w => String(w.name || '').trim());
  const filasItems = items.length
    ? `<div class="review-items">${items.map(w => `
        <div class="review-item">
          <span>${w.name || 'Trabajo'}</span>
          <b>${money(w.price)}</b>
        </div>`).join('')}</div>`
    : '<div class="empty">NO HAY TRABAJOS CARGADOS.</div>';

  box.innerHTML = `
    <div class="review-row"><span>Presupuesto</span><b>${quote.number || '—'}</b></div>
    <div class="review-row"><span>Cliente</span><b>${quote.clientName || 'Sin nombre'}</b></div>
    <div class="review-row"><span>Teléfono</span><b>${quote.clientPhone || '—'}</b></div>
    <div class="review-row"><span>Equipo</span><b>${quote.device || '—'}</b></div>
    <div class="review-row"><span>Falla</span><b>${quote.failure || '—'}</b></div>
    <div class="review-row"><span>Garantía / Tiempo</span><b>${quote.warranty || 0} días · ${quote.time ? quote.time + ' hs' : 'A confirmar'}</b></div>
    <div class="review-row review-total"><span>Total</span><b>${money(total())}</b></div>
    ${filasItems}
  `;
}

function goToStep(n) {
  const step = Math.min(4, Math.max(1, Number(n) || 1));
  currentStep = step;
  $$('.step-panel').forEach(p => p.classList.toggle('active', Number(p.dataset.stepPanel) === step));
  $$('.stepper-item').forEach(btn => {
    const s = Number(btn.dataset.step);
    btn.classList.toggle('active', s === step);
    btn.classList.toggle('done', s < step);
  });
  if (step === 4) renderReviewSummary();
  const form = $('#quoteForm');
  if (form) {
    const top = form.getBoundingClientRect().top + window.scrollY - 90;
    window.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
  }
}

// ============ TABS ============
function switchTab(t) {
  $$('.tab-panel').forEach(e => e.classList.toggle('active', e.id === 'tab-' + t));
  $$('.nav-item').forEach(e => {
    const active = e.dataset.tab === t;
    e.classList.toggle('active', active);
    e.setAttribute('aria-selected', active);
  });
  const searchPanel = $('#searchPanel');
  if (t === 'repuestos') {
    searchPanel.hidden = false;
    renderParts();
  } else {
    searchPanel.hidden = true;
  }
  if (t === 'historial') renderHistory();
  if (t === 'ajustes') renderSettings();
  scrollTo(0, 0);
}

// ============ INIT ============
async function init() {
  // Navegación primero: aunque falle algo después, los tabs siguen funcionando.
  $$('.nav-item').forEach(b => b.onclick = () => switchTab(b.dataset.tab));

  // Stepper
  $$('.stepper-item').forEach(b => b.onclick = () => goToStep(Number(b.dataset.step)));
  $$('[data-step-next]').forEach(b => b.onclick = () => goToStep(Number(b.dataset.stepNext)));
  $$('[data-step-prev]').forEach(b => b.onclick = () => goToStep(Number(b.dataset.stepPrev)));

  async function previsualizarPNGReal() {
    const error = validarAntesDeGenerar();
    if (error) { toast(error); return; }
    const btn = $('#previewBtn');
    if (btn) { btn.disabled = true; btn.textContent = 'GENERANDO VISTA PREVIA…'; }
    try {
      const payload = buildPayload();
      const r = await fetch('/api/presupuesto/previsualizar', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!r.ok) {
        let detalle = 'NO SE PUDO GENERAR LA VISTA PREVIA';
        try { const err = await r.json(); detalle = err.detail || detalle; } catch (_) {}
        throw new Error(detalle);
      }
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const cont = $('#preview');
      cont.innerHTML = '';
      const img = document.createElement('img');
      img.className = 'preview-real';
      img.alt = `Vista previa ${quote.number}`;
      img.src = url;
      img.onload = () => URL.revokeObjectURL(url);
      cont.appendChild(img);
      toast('VISTA PREVIA PNG LISTA');
    } catch (e) {
      console.error('previsualizarPNGReal', e);
      toast(e.message || 'ERROR AL PREVISUALIZAR');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = 'PREVISUALIZAR PNG'; }
    }
  }

  // Events base
  $('#addWork').onclick = () => addWork();
  $('#previewBtn').onclick = previsualizarPNGReal;
  $('#saveBtn').onclick = saveQuote;
  $('#newQuote').onclick = async () => {
    const numero = await numeroParaNuevoPresupuesto();
    if (!numero) return;
    works = [];
    ['clientName', 'clientPhone', 'clientAddress', 'device', 'failure', 'notes'].forEach(k => { quote[k] = ''; });
    quote.time = '';
    quote.warranty = 30;
    quote.date = new Date().toLocaleDateString('es-AR');
    quote.number = numero;
    fillQuote();
    goToStep(1);
    toast('NUEVO PRESUPUESTO LISTO');
  };
  $('#refreshParts').onclick = () => loadCatalog();

  $('#saveSettings').onclick = () => {
    settings.csv.comparativa = $('#csvComparativa').value;
    settings.csv.marmes = $('#csvMarmes').value;
    settings.csv.multibahia = $('#csvMultibahia').value;
    localStorage.setItem('bh-settings', JSON.stringify(settings));
    fetchPartsFromCSV();
    toast('AJUSTES GUARDADOS');
  };

  $('#addLabor').onclick = () => {
    settings.labor.push({ id: Date.now(), name: 'NUEVO TRABAJO', price: 0, part: false });
    renderSettings();
  };

  $('#exportBtn').onclick = exportBackup;
  $('#importBtn').onchange = async e => { if (e.target.files[0]) await importBackup(e.target.files[0]); e.target.value = ''; };

  // Search panel events
  $('#partsSearch').oninput = () => { clearTimeout(liveSearchTimer); liveSearchTimer = setTimeout(applyPartsFilters, 300); };
  $('#brand-filter').onchange = applyPartsFilters;
  $('#type-filter').onchange = applyPartsFilters;
  $('#clearFilters').onclick = () => {
    $('#partsSearch').value = '';
    $('#brand-filter').value = '';
    $('#type-filter').value = '';
    applyPartsFilters();
    toast('FILTROS LIMPIADOS');
  };

  // Detector de modelo en el campo Equipo
  $('#device').oninput = () => { renderDeviceDetection(); renderPreview(); };
  $('#searchCatalogBtn').onclick = () => buscarEnCatalogoCompleto($('#device').value.trim());

  // Quote number (reconciliar backend + historial local)
  try {
    const r = await fetch('/api/datos-empresa');
    const d = await r.json();
    let sugerido = d.numero_sugerido || quote.number;
    quote.warranty = d.garantia_dias || 30;

    // Si el historial local tiene un número mayor, sincronizar el contador del backend
    try {
      const historial = await allQuotes();
      const maxLocal = historial.reduce((max, item) => {
        const m = String(item.number || '').match(/(\d+)/g);
        const n = m ? Number(m[m.length - 1]) : 0;
        return Math.max(max, n);
      }, 0);
      const mSug = String(sugerido).match(/(\d+)/g);
      const nSug = mSug ? Number(mSug[mSug.length - 1]) : 0;
      if (maxLocal >= nSug) {
        const numeroLocal = `BH-${String(maxLocal).padStart(4, '0')}`;
        await fetch('/api/presupuesto/consumir-numero', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ numero: numeroLocal })
        }).catch(() => {});
        const r2 = await fetch('/api/datos-empresa', { cache: 'no-store' });
        if (r2.ok) {
          const d2 = await r2.json();
          sugerido = d2.numero_sugerido || sugerido;
        }
      }
    } catch (_) {}

    quote.number = sugerido;
  } catch (_) {}

  $('#quoteNumber').textContent = quote.number;

  // Load catalog
  try {
    await loadCatalog();
  } catch (_) {
    parts = demoParts;
    renderParts();
  }

  // Settings
  renderSettings();

  // Preview
  addWork({ name: '', price: 0 });
  renderDeviceDetection();
  renderPreview();
}

// Start
if (document.querySelector('#quoteForm') && document.querySelector('.nav-item')) {
  init().catch(err => {
    console.error('Error iniciando Bit House:', err);
    const t = document.querySelector('#toast');
    if (t) { t.textContent = 'ERROR AL INICIAR LA APP'; t.classList.add('show'); }
  });
}