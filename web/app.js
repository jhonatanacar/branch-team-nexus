// TEAM NEXUS · app del usuario final. Solo lee data/pronostico.json (lo prepara la central cada 6 h).
// Con una conexión basta: el service worker guarda la app y el último pronóstico, y todo funciona sin señal.
'use strict';

const ICONO = { riega: '🚨', moderado: '⚠️', no: '✅' };
const $ = (id) => document.getElementById(id);

const guardado = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } };
let datos = null, origen = '', pueblo = guardado('pueblo') || 'Huaraz', sel = 0;

// --- idioma: español por defecto; el usuario puede elegir quechua (textos en textos.js)
let idioma = guardado('idioma') === 'qu' ? 'qu' : 'es';
// t('clave', {var: valor}) → texto en el idioma elegido; si falta en quechua, sale en español
function t(k, vars) {
  let s = (TEXTOS[idioma] && TEXTOS[idioma][k] !== undefined) ? TEXTOS[idioma][k] : TEXTOS.es[k];
  if (vars && typeof s === 'string') s = s.replace(/\{(\w+)\}/g, (m, v) => (vars[v] !== undefined ? vars[v] : m));
  return s;
}
const tituloNivel = (nv) => `${ICONO[nv]} ${t(nv + '_titulo')}`;
const confianza = (c) => t('confianza', { c: t('conf_' + c) });

// textos fijos del HTML: data-t = contenido, data-t-aria = aria-label
function traducirPagina() {
  document.documentElement.lang = idioma === 'qu' ? 'qu' : 'es';
  document.title = t('titulo_app');
  document.querySelectorAll('[data-t]').forEach((el) => { el.textContent = t(el.dataset.t); });
  document.querySelectorAll('[data-t-aria]').forEach((el) => el.setAttribute('aria-label', t(el.dataset.tAria)));
  const [antes, despues] = t('vacio_2').split('{boton}');
  const p = $('vacio-2'); p.textContent = antes || '';
  const b = document.createElement('b'); b.textContent = '↻ ' + t('actualizar'); p.append(b, despues || '');
  document.querySelectorAll('[data-idioma]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.idioma === idioma)));
}
document.querySelectorAll('[data-idioma]').forEach((b) => {
  b.onclick = () => { idioma = b.dataset.idioma; guardado('idioma', idioma); traducirPagina(); mostrarTema(); pintar(); };
});

// --- tiempo: todo en hora de Lima (UTC-5), sin depender de la zona horaria del celular
const ahoraLima = () => Date.now() - 5 * 3600e3;
const msLima = (s) => { const [d, h] = s.split('T'); const [y, m, dd] = d.split('-').map(Number); return Date.UTC(y, m - 1, dd, Number(h.slice(0, 2))); };
const diaDe = (s) => { const t = new Date(msLima(s)); return { dow: t.getUTCDay(), d: t.getUTCDate(), m: t.getUTCMonth() + 1 }; };
const fechaCorta = (s) => { const f = diaDe(s); return `${t('dias')[f.dow]} ${f.d}/${f.m}`; };
function nombreNoche(n) {
  const hoy = new Date(ahoraLima()); const hoyD = Date.UTC(hoy.getUTCFullYear(), hoy.getUTCMonth(), hoy.getUTCDate());
  const dif = Math.round((msLima(n.fecha + 'T00') - hoyD) / 864e5);
  if (dif <= 0) return t('esta_noche'); if (dif === 1) return t('manana_noche');
  return t('noche_del', { fecha: fechaCorta(n.inicio) });
}
const fmt = (t) => (t > 0 ? '+' : '') + t.toFixed(1).replace('-', '−') + ' °C';
// instante (ms UTC) → "lunes 30/11 21:48" en hora de Lima
const fechaHora = (ms) => { const f = new Date(ms - 5 * 3600e3); return `${t('dias')[f.getUTCDay()]} ${f.getUTCDate()}/${f.getUTCMonth() + 1} ${String(f.getUTCHours()).padStart(2, '0')}:${String(f.getUTCMinutes()).padStart(2, '0')}`; };
const hace = (ms) => { const h = (Date.now() - ms) / 3600e3; return h < 1 ? t('hace_menos') : h < 48 ? t('hace_horas', { n: Math.round(h) }) : t('hace_dias', { n: Math.round(h / 24) }); };

// --- datos: red primero; si no hay señal, lo último guardado
async function cargar(forzar) {
  $('estado-txt').textContent = forzar ? t('buscando') : t('cargando');
  try {
    const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), 10000);
    const r = await fetch('data/pronostico.json', { cache: 'no-store', signal: ctl.signal });
    clearTimeout(to);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    datos = await r.json();
    origen = r.headers.get('X-Nexus-Origen') === 'cache' ? 'guardado' : 'red';
    guardado('pronostico', JSON.stringify(datos));
    if (origen === 'red') guardado('sincronizado', String(Date.now()));   // última vez que este celular bajó datos
  } catch (e) {
    const g = guardado('pronostico');
    datos = g ? JSON.parse(g) : null; origen = 'guardado';
  }
  sel = 0; pintar();
}

function nochesVigentes() {
  return datos ? datos.noches.filter((n) => msLima(n.fin) > ahoraLima()) : [];
}

function pintarEstado(vig) {
  const e = $('estado'), txt = $('estado-txt');
  e.classList.remove('viejo');
  // cabecera: cuándo procesó la central y cuándo se actualizó este celular
  const sinc = Number(guardado('sincronizado')) || 0;
  const proc = datos ? Date.parse(datos.generado_utc.replace('Z', ':00Z')) : 0;
  $('procesado').textContent = proc ? `${fechaHora(proc)} (${hace(proc)})` : '—';
  $('sincronizado').textContent = sinc ? `${fechaHora(sinc)} (${hace(sinc)})` : '—';
  if (!datos) { txt.textContent = t('sin_guardado'); e.classList.add('viejo'); return; }
  const horas = (Date.now() - proc) / 3600e3;
  const sinRed = origen === 'guardado' || !navigator.onLine;
  txt.innerHTML = '';
  const b = document.createElement('b'); b.textContent = sinRed ? t('sin_conexion') : t('al_dia');
  txt.append(b);
  if (!vig.length) { txt.append(' · ' + t('vencido')); e.classList.add('viejo'); }
  else if (horas > 12) { txt.append(' · ' + t('viejo')); e.classList.add('viejo'); }
  else if (sinRed) txt.append(' · ' + t('usando_guardado'));
}

function pintarPueblos() {
  const nav = $('pueblos'); nav.innerHTML = '';
  for (const p of Object.keys(datos.pueblos)) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = p;
    b.setAttribute('aria-pressed', String(p === pueblo));
    b.onclick = () => { pueblo = p; guardado('pueblo', p); pintar(); };
    nav.append(b);
  }
}

function pintar() {
  const vig = nochesVigentes();
  pintarEstado(vig);
  if (!datos || !vig.length) { $('contenido').classList.add('oculto'); $('vacio').classList.toggle('oculto', !!datos); $('pueblos').innerHTML = ''; return; }
  if (!datos.pueblos[pueblo]) pueblo = Object.keys(datos.pueblos)[0];
  pintarPueblos();
  $('contenido').classList.remove('oculto'); $('vacio').classList.add('oculto');
  sel = Math.min(sel, vig.length - 1);
  const n = vig[sel], p = n.pueblos[pueblo], u = datos.umbrales;

  const d = $('decision'); d.className = 'decision ' + p.nivel;
  $('cuando').textContent = `${nombreNoche(n)} · ${pueblo} · ${confianza(n.confianza)}`;
  $('titulo').textContent = tituloNivel(p.nivel);
  let consejo = t('consejo_base', { t: fmt(p.tmin), h: p.hora_min });
  if (p.nivel === 'riega') consejo += ' ' + t('consejo_riega') + (p.tmin <= u.humo ? ' ' + t('consejo_humo') : '');
  else if (p.nivel === 'moderado') consejo += ' ' + t('consejo_moderado');
  else consejo += ' ' + t('consejo_no');
  consejo += ' ' + t('viento', { v: Math.round(p.viento_kmh) });
  $('consejo').textContent = consejo;
  $('tmin').textContent = fmt(p.tmin);
  $('tgfs').textContent = fmt(p.tmin_gfs);
  $('nota').textContent = p.nivel_gfs !== p.nivel
    ? t('nota_difiere', { x: t(p.nivel_gfs + '_corto') })
    : t('nota_coincide');
  // el mensaje de WhatsApp sale en el idioma elegido
  const msg = `🥔 ${t('msg_cabecera', { pueblo })}\n${nombreNoche(n)} (${fechaCorta(n.inicio)}): ${t(p.nivel + '_titulo')}\n${consejo}\n${t('msg_pie')}`;
  $('compartir').href = 'https://wa.me/?text=' + encodeURIComponent(msg);

  $('titulo-curva').textContent = t('curva_titulo', { noche: nombreNoche(n).toLowerCase() });
  curva(n, p);
  semana(vig);
  $('titulo-mapa').textContent = t('mapa_titulo', { fecha: fechaCorta(n.inicio) });
  mapa(n);
  $('pie-modelo').textContent = datos.modelo + '.';
}

function curva(n, p) {
  const svg = $('curva'), W = 320, H = 170, L = 30, R = 8, T = 10, B = 24;
  const vals = p.curva.concat(p.curva_gfs, [0]);
  let lo = Math.floor(Math.min(...vals)) - 1, hi = Math.ceil(Math.max(...vals)) + 1;
  const x = (i) => L + (i * (W - L - R)) / Math.max(1, p.curva.length - 1);
  const y = (v) => T + ((hi - v) * (H - T - B)) / (hi - lo);
  const linea = (arr, color, ancho, guion) => `<polyline fill="none" stroke="${color}" stroke-width="${ancho}" ${guion ? 'stroke-dasharray="5 4"' : ''} stroke-linejoin="round" points="${arr.map((v, i) => x(i).toFixed(1) + ',' + y(v).toFixed(1)).join(' ')}"/>`;
  let s = '';
  const paso = Math.max(1, Math.round((hi - lo) / 4));
  for (let v = Math.ceil(lo / paso) * paso; v <= hi; v += paso) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${L - 4}" y="${y(v) + 4}" text-anchor="end">${v}°</text>`;
  s += `<line x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}" stroke="var(--azul)" stroke-width="1.5"/>`;
  n.horas.forEach((h, i) => { if (i % 3 === 0) s += `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${h}h</text>`; });
  s += linea(p.curva_gfs, 'var(--tx2)', 2, true) + linea(p.curva, 'var(--marca)', 3, false);
  const im = p.curva.indexOf(Math.min(...p.curva));
  s += `<circle cx="${x(im)}" cy="${y(p.curva[im])}" r="4" fill="var(--marca)"/>`;
  svg.innerHTML = s;
}

function semana(vig) {
  const ul = $('semana'); ul.innerHTML = '';
  vig.forEach((n, i) => {
    const p = n.pueblos[pueblo];
    const li = document.createElement('li'), b = document.createElement('button');
    b.type = 'button'; b.setAttribute('aria-current', String(i === sel));
    const nom = i === 0 ? nombreNoche(n) : fechaCorta(n.inicio);
    b.innerHTML = `<span>${ICONO[p.nivel]}</span><span>${nom}</span><span class="t">${fmt(p.tmin)}</span><span class="conf">${t('conf_' + n.confianza)}</span>`;
    b.onclick = () => { sel = i; pintar(); window.scrollTo({ top: 0, behavior: 'smooth' }); };
    li.append(b); ul.append(li);
  });
}

// paleta fría-cálida de −8 a 15 °C (como el mapa de la app de escritorio)
const PALETA = [[59, 76, 192], [141, 176, 254], [221, 221, 221], [244, 154, 123], [180, 4, 38]];
function color(t) {
  const f = Math.max(0, Math.min(1, (t + 8) / 23)) * (PALETA.length - 1), i = Math.min(PALETA.length - 2, Math.floor(f)), a = f - i;
  return PALETA[i].map((c, k) => Math.round(c + (PALETA[i + 1][k] - c) * a));
}
function mapa(n) {
  const g = datos.grilla, cv = $('mapa'), esc = 8, F = g.filas, C = g.columnas;
  cv.width = C * esc; cv.height = F * esc;
  const ctx = cv.getContext('2d');
  for (let r = 0; r < F; r++) for (let c = 0; c < C; c++) {   // fila 0 = sur: se dibuja abajo
    const [R, G, B] = color(n.mapa[r * C + c] / 10);
    ctx.fillStyle = `rgb(${R},${G},${B})`; ctx.fillRect(c * esc, (F - 1 - r) * esc, esc, esc);
  }
  ctx.strokeStyle = '#111'; ctx.lineWidth = 1.5;
  for (const k of datos.pueblos[pueblo].celdas) { const r = Math.floor(k / C), c = k % C; ctx.strokeRect(c * esc + 1, (F - 1 - r) * esc + 1, esc - 2, esc - 2); }
  for (const [nom, p] of Object.entries(datos.pueblos)) {
    const c = ((p.lon - g.lon_min) / (g.lon_max - g.lon_min)) * C * esc, r = (1 - (p.lat - g.lat_min) / (g.lat_max - g.lat_min)) * F * esc;
    ctx.fillStyle = nom === pueblo ? '#000' : '#444';
    ctx.beginPath(); ctx.moveTo(c, r - 7); ctx.lineTo(c - 6, r + 5); ctx.lineTo(c + 6, r + 5); ctx.closePath(); ctx.fill();
    ctx.font = 'bold 12px system-ui'; ctx.fillStyle = '#000'; ctx.fillText(nom, c + 8, r + 4);
  }
}

// --- tema claro / oscuro: por defecto sigue al celular; el botón lo fija y se recuerda
const oscuroSistema = window.matchMedia('(prefers-color-scheme: dark)');
const temaActual = () => document.documentElement.dataset.theme || (oscuroSistema.matches ? 'dark' : 'light');
function mostrarTema() {
  const oscuro = temaActual() === 'dark';
  const txt = oscuro ? t('tema_a_claro') : t('tema_a_oscuro');
  $('tema').textContent = oscuro ? '☀️' : '🌙';
  $('tema').setAttribute('aria-label', txt); $('tema').title = txt;
  document.querySelector('meta[name="theme-color"]').content = oscuro ? '#141513' : '#1f5f3a';
}
$('tema').onclick = () => {
  const nuevo = temaActual() === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = nuevo; guardado('tema', nuevo); mostrarTema();
};
oscuroSistema.addEventListener('change', mostrarTema);
traducirPagina();
mostrarTema();

// --- instalación y modo sin señal
let pedido = null;
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); pedido = e; $('instalar').classList.remove('oculto'); });
$('instalar').onclick = async () => { if (!pedido) return; pedido.prompt(); await pedido.userChoice; pedido = null; $('instalar').classList.add('oculto'); };
$('actualizar').onclick = () => cargar(true);
window.addEventListener('online', () => cargar(true));
window.addEventListener('offline', () => pintar());
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
setInterval(pintar, 15 * 60e3);   // al pasar la noche, avanza sola aunque no haya señal
cargar(false);
