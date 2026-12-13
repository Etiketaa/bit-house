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
let deferredPrompt;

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

async function saveQuote() {
  const d = await db();
  const tx = d.transaction('quotes', 'readwrite');
  tx.objectStore('quotes').add({ ...quote, works, total: total(), savedAt: new Date().toISOString() });
  tx.oncomplete = () => { toast('Presupuesto guardado en el celu'); renderHistory(); };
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

function tierPrice(cost) {
  const t = settings.tiers.find(x => cost <= Number(x.max));
  return Math.ceil(cost * (t?.mult || 2) / 100) * 100;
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

async function loadLocalCatalog() {
  try {
    const [m, b] = await Promise.all([
      fetch('/data/marmes.json').then(r => r.json()).catch(() => ({ items: [] })),
      fetch('/data/multibahia.json').then(r => r.json()).catch(() => ({ items: [] }))
    ]);
    parts = snapshotParts(m, b);
    $('#partsStatus').textContent = `${parts.length} productos disponibles · copia local`;
    renderParts();
  } catch (_) {
    parts = demoParts;
    $('#partsStatus').textContent = 'Sin conexión · datos demo';
    renderParts();
  }
}

async function loadCatalog() {
  $('#partsStatus').textContent = 'Cargando catálogo completo…';
  try {
    const r = await fetch('/api/actualizar-presupuestos', { method: 'POST' });
    if (!r.ok) throw new Error('endpoint');
    const data = await r.json();
    if (!data.resultado?.items?.length) throw new Error('empty');
    parts = data.resultado.items;
    $('#partsStatus').textContent = `${parts.length} productos disponibles` + (data.updated ? ' · Marmes ' + data.updated : '');
    renderParts();
  } catch (e) {
    try { await loadLocalCatalog(); }
    catch (_) { parts = demoParts; $('#partsStatus').textContent = 'Sin conexión · datos demo'; renderParts(); }
  }
}

async function liveSearch() {
  const q = $('#partsSearch').value.trim();
  if (q.length < 2) { renderParts(); return; }
  $('#partsStatus').textContent = 'Buscando…';
  try {
    const r = await fetch('/api/precios-comparativos?q=' + encodeURIComponent(q));
    const data = await r.json();
    parts = data.items || [];
    $('#partsStatus').textContent = (data.warnings?.[0] || 'Datos actualizados') + (data.updated ? ' · ' + data.updated : '');
    renderParts();
  } catch (e) {
    $('#partsStatus').textContent = 'Sin conexión · filtrando copia local';
    renderParts();
  }
}

function renderParts() {
  const q = normalize($('#partsSearch').value);
  const list = parts.filter(p => !q || normalize(p.model + ' ' + p.part).includes(q));
  $('#partsList').innerHTML = list.length
    ? list.map((p, i) => {
        const choices = [p.stockM && p.marmes, p.stockB && p.multi].filter(Boolean);
        const cost = Math.min(...choices);
        return `<article class="part-card" role="listitem">
          <div class="part-top">
            <div>
              <div class="part-name">${p.model} · ${p.part}</div>
              <div class="part-sub">
                Marmes: ${p.marmes ? money(p.marmes) : '—'} ${p.stockM ? '· stock' : '· sin stock'}<br>
                Multibahia: ${p.multi ? money(p.multi) : '—'} ${p.stockB ? '· stock' : '· agotado'}
              </div>
            </div>
            <div class="part-price">${choices.length ? money(tierPrice(cost)) : '—'}</div>
          </div>
          <div class="part-foot">
            <span class="badge ${p.review || p.copy ? 'warn' : ''}">
              ${p.copy ? '⚠ Placa COPIA' : p.review ? '⚠ ' + p.review : (choices.length ? 'Más barato con stock' : 'Sin stock')}
            </span>
            <button class="primary add-part" data-i="${i}" type="button">Agregar</button>
          </div>
        </article>`;
      }).join('')
    : '<div class="empty">No encontramos repuestos con esa búsqueda.</div>';

  $$('.add-part').forEach(b => {
    b.onclick = () => {
      const p = list[b.dataset.i];
      const choices = [p.stockM && p.marmes, p.stockB && p.multi].filter(Boolean);
      const cost = Math.min(...choices);
      addWork({ name: `${p.part} · ${p.model}`, price: tierPrice(cost), kind: 'part', partCost: cost });
      toast('Repuesto agregado al presupuesto');
      switchTab('presupuesto');
    };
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
  $('#settingsUpdated').textContent = settings.partsUpdated ? 'Última actualización: ' + settings.partsUpdated : '';

  // Tramos
  $('#tiers').innerHTML = settings.tiers.map((t, i) => `
    <div class="tier-row">
      <label>Hasta ${i === settings.tiers.length - 1 ? 'adelante' : money(t.max)}
        <input data-tier="${i}" data-k="max" type="number" value="${t.max === Infinity ? '' : t.max}" placeholder="Sin límite">
      </label>
      <label><small>Multiplicador</small>
        <input data-tier="${i}" data-k="mult" type="number" step="0.1" value="${t.mult}">
      </label>
      <span></span>
    </div>
  `).join('');

  // Labor
  $('#laborList').innerHTML = settings.labor.map((l, i) => `
    <div class="labor-row">
      <label><input data-labor="${i}" data-k="name" value="${l.name}">
        <span class="mini"><input data-labor="${i}" data-k="part" type="checkbox" ${l.part ? 'checked' : ''}> + repuesto</span>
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
    quote = { ...x, number: 'BH-' + String(Date.now()).slice(-4), date: new Date().toLocaleDateString('es-AR') };
    works = x.works || [];
    fillQuote();
    switchTab('presupuesto');
    toast('Presupuesto duplicado');
  });
  $$('[data-png]').forEach(b => b.onclick = async () => {
    const x = q.find(v => v.id == b.dataset.png);
    downloadPNG(x);
  });
}

function fillQuote() {
  ['clientName', 'clientPhone', 'clientAddress', 'device', 'failure', 'warranty', 'time', 'notes'].forEach(k => $('#' + k).value = quote[k] || '');
  $('#quoteNumber').textContent = quote.number;
  renderWorks();
  renderPreview();
}

// ============ PNG DOWNLOAD (CANVAS) ============
function downloadPNG(data = quote) {
  const c = document.createElement('canvas'), ctx = c.getContext('2d');
  c.width = 1000; c.height = 720;
  ctx.fillStyle = '#f5f7fb'; ctx.fillRect(0, 0, c.width, c.height);
  ctx.fillStyle = '#fff'; ctx.roundRect(40, 40, 920, 640, 24); ctx.fill();
  ctx.fillStyle = '#1B4F8A'; ctx.font = 'bold 38px Inter, system-ui'; ctx.fillText('⬡ Bit House', 80, 105);
  ctx.fillStyle = '#718096'; ctx.font = '20px Inter'; ctx.fillText('Servicio técnico · Bahía Blanca', 80, 140);
  ctx.textAlign = 'right'; ctx.fillStyle = '#172033'; ctx.font = 'bold 22px Inter'; ctx.fillText(data.number || quote.number, 920, 105);
  ctx.font = '18px Inter'; ctx.fillStyle = '#718096'; ctx.fillText(data.date || quote.date, 920, 135);
  ctx.textAlign = 'left'; ctx.strokeStyle = '#1B4F8A'; ctx.lineWidth = 4;
  ctx.beginPath(); ctx.moveTo(80, 170); ctx.lineTo(920, 170); ctx.stroke();
  ctx.fillStyle = '#172033'; ctx.font = 'bold 21px Inter'; ctx.fillText(data.clientName || quote.clientName || 'Cliente sin nombre', 80, 215);
  ctx.font = '18px Inter'; ctx.fillText(data.device || quote.device || 'Equipo', 80, 250);
  if (data.failure || quote.failure) ctx.fillText(data.failure || quote.failure, 80, 285);
  let ys = 315;
  (data.works || works).forEach(w => {
    ctx.fillText(w.name, 80, ys);
    ctx.textAlign = 'right'; ctx.fillText(money(w.price), 920, ys); ctx.textAlign = 'left';
    ctx.strokeStyle = '#e7ebf2'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(80, ys + 12); ctx.lineTo(920, ys + 12); ctx.stroke();
    ys += 45;
  });
  ctx.fillStyle = '#0d3f91'; ctx.font = 'bold 34px Inter'; ctx.textAlign = 'right'; ctx.fillText(money(data.total ?? total()), 920, ys + 35); ctx.textAlign = 'left';
  ctx.fillStyle = '#718096'; ctx.font = '16px Inter'; ctx.fillText('Garantía: ' + (data.warranty || quote.warranty || 0) + ' días', 80, ys + 35);
  const a = document.createElement('a');
  a.download = `${data.number || quote.number}.png`;
  a.href = c.toDataURL('image/png');
  a.click();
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

// ============ TABS ============
function switchTab(t) {
  $$('.tab-panel').forEach(e => e.classList.toggle('active', e.id === 'tab-' + t));
  $$('.nav-item').forEach(e => {
    const active = e.dataset.tab === t;
    e.classList.toggle('active', active);
    e.setAttribute('aria-selected', active);
  });
  if (t === 'historial') renderHistory();
  if (t === 'ajustes') renderSettings();
  if (t === 'repuestos') renderParts();
  scrollTo(0, 0);
}

// ============ INIT ============
async function init() {
  // Quote number
  try {
    const r = await fetch('/api/datos-empresa');
    const d = await r.json();
    quote.number = d.numero_sugerido || quote.number;
    quote.warranty = d.garantia_dias || 30;
  } catch (_) {}

  $('#quoteNumber').textContent = quote.number;

  // Load catalog
  await loadCatalog();

  // Settings
  renderSettings();

  // Preview
  addWork({ name: '', price: 0 });
  renderPreview();

  // Events
  $('#addWork').onclick = () => addWork();
  $('#previewBtn').onclick = () => { renderPreview(); toast('Vista previa actualizada'); };
  $('#saveBtn').onclick = saveQuote;
  $('#newQuote').onclick = () => {
    quote = { ...quote, number: 'BH-' + String(Date.now()).slice(-4), date: new Date().toLocaleDateString('es-AR') };
    works = [];
    fillQuote();
  };
  $('#refreshParts').onclick = () => loadCatalog();
  $('#partsSearch').oninput = () => { clearTimeout(liveSearchTimer); liveSearchTimer = setTimeout(liveSearch, 450); };
  $('#previewBtn').ondblclick = () => downloadPNG();

  $('#installBtn').onclick = () => deferredPrompt?.prompt();

  $('#saveSettings').onclick = () => {
    settings.csv.comparativa = $('#csvComparativa').value;
    settings.csv.marmes = $('#csvMarmes').value;
    settings.csv.multibahia = $('#csvMultibahia').value;
    localStorage.setItem('bh-settings', JSON.stringify(settings));
    fetchPartsFromCSV();
    toast('Ajustes guardados');
  };

  $('#addLabor').onclick = () => {
    settings.labor.push({ id: Date.now(), name: 'Nuevo trabajo', price: 0, part: false });
    renderSettings();
  };

  $('#exportBtn').onclick = exportBackup;
  $('#importBtn').onchange = async e => { if (e.target.files[0]) await importBackup(e.target.files[0]); e.target.value = ''; };

  $$('.nav-item').forEach(b => b.onclick = () => switchTab(b.dataset.tab));

  // PWA install prompt
  window.addEventListener('beforeinstallprompt', e => { e.preventDefault(); deferredPrompt = e; $('#installBtn').hidden = false; });
}

// Start
init();