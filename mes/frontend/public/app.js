// Frontend de Cremia MES/ERP: aplicación de una página, sin dependencias ni compilación.
// Habla con el backend en /api (nginx reenvía al contenedor mes-api).
"use strict";

const $ = (sel, raiz = document) => raiz.querySelector(sel);
const vista = $("#vista");
let usuario = null;
let catalogos = null;

// ------------------------------------------------------------ utilidades

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 0) => (v === null || v === undefined || v === "" ? "—" : Number(v).toLocaleString("es-CO", { minimumFractionDigits: d, maximumFractionDigits: d }));
const pct = (v, d = 1) => (v === null || v === undefined ? "—" : `${num(v * 100, d)} %`);
const cop = (v) => (v === null || v === undefined ? "—" : `$ ${num(v)}`);
const fecha = (v) => (v ? new Date(v.length === 10 ? v + "T00:00" : v).toLocaleDateString("es-CO") : "—");
const fechaHora = (v) => (v ? new Date(v).toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" }) : "—");
const estado = (e) => `<span class="estado ${esc(e)}">${esc(String(e).replace("_", " "))}</span>`;
const puede = (p) => usuario && usuario.permisos.includes(p);
const hoyISO = () => new Date().toISOString().slice(0, 10);

function aviso(texto, error = false) {
  const a = $("#aviso");
  a.textContent = texto;
  a.className = error ? "error" : "";
  a.hidden = false;
  clearTimeout(aviso.t);
  aviso.t = setTimeout(() => (a.hidden = true), error ? 7000 : 3500);
}

async function api(ruta, opciones = {}) {
  const r = await fetch(`/api${ruta}`, {
    credentials: "same-origin",
    headers: opciones.body ? { "Content-Type": "application/json" } : {},
    ...opciones,
    body: opciones.body ? JSON.stringify(opciones.body) : undefined,
  });
  if (r.status === 401 && ruta !== "/auth/login") {
    usuario = null;
    location.hash = "#/login";
    throw new Error("Inicie sesión");
  }
  const datos = r.headers.get("content-type")?.includes("json") ? await r.json() : null;
  if (!r.ok) {
    const d = datos?.detail;
    throw new Error(Array.isArray(d) ? d.map((x) => x.msg).join("; ") : d || `Error ${r.status}`);
  }
  return datos;
}

// Ejecuta una acción, avisa el resultado y vuelve a pintar la vista.
async function hacer(fn, exito) {
  try {
    await fn();
    if (exito) aviso(exito);
    await enrutar();
  } catch (e) {
    aviso(e.message, true);
  }
}

function tabla(columnas, filas, alClic) {
  if (!filas.length) return `<p class="vacio">Sin registros.</p>`;
  const cab = columnas.map((c) => `<th class="${c.num ? "num" : ""}">${esc(c.t)}</th>`).join("");
  const cuerpo = filas.map((f, i) => `<tr class="${alClic ? "clic" : ""}" data-i="${i}">${columnas
    .map((c) => `<td class="${c.num ? "num" : ""}">${c.f(f)}</td>`).join("")}</tr>`).join("");
  return `<div class="tabla"><table><thead><tr>${cab}</tr></thead><tbody>${cuerpo}</tbody></table></div>`;
}

function enlazarFilas(raiz, filas, alClic) {
  raiz.querySelectorAll("tr.clic").forEach((tr) => tr.addEventListener("click", () => alClic(filas[tr.dataset.i])));
}

// ------------------------------------------------------------ vistas

async function vLogin() {
  $("#barra").hidden = true;
  vista.innerHTML = `
    <div class="panel login">
      <h1>Cremia MES/ERP</h1>
      <p class="sub">Línea de yogur · La Hacienda</p>
      <form id="f">
        <label>Usuario <input name="usuario" autocomplete="username" required autofocus></label>
        <label>Contraseña <input name="clave" type="password" autocomplete="current-password" required></label>
        <button>Entrar</button>
        <p class="nota">Usuarios de demostración: jefe, calidad, operador, compras, gerencia y admin.</p>
      </form>
    </div>`;
  $("#f").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      usuario = await api("/auth/login", { method: "POST", body: { usuario: f.get("usuario"), clave: f.get("clave") } });
      location.hash = "#/tablero";
    } catch (err) {
      aviso(err.message, true);
    }
  });
}

async function vTablero() {
  const t = await api("/tablero");
  const enProceso = t.orden_en_proceso;
  vista.innerHTML = `
    <h1>Tablero de la planta</h1>
    <p class="sub">${fecha(t.hoy)} · indicadores sobre los últimos ${num(t.indicadores.lotes)} lotes envasados</p>
    <div class="rejilla">
      <div class="kpi"><div class="t">OEE de envasado</div><div class="v">${pct(t.oee_promedio)}</div><div class="n">meta: 82 %</div></div>
      <div class="kpi"><div class="t">Producto no conforme</div><div class="v">${pct(t.no_conforme, 2)}</div><div class="n">meta: 1,5 % o menos</div></div>
      <div class="kpi"><div class="t">Unidades conformes</div><div class="v">${num(t.unidades_conformes)}</div><div class="n">últimos lotes</div></div>
      <div class="kpi"><div class="t">Lotes por liberar</div><div class="v">${num(t.lotes_por_liberar)}</div><div class="n">envasados o retenidos</div></div>
      <div class="kpi"><div class="t">Pedidos abiertos</div><div class="v">${num(t.pedidos_abiertos)}</div><div class="n">por despachar</div></div>
    </div>
    <div class="dos">
      <section class="panel"><h2>Indicadores de gestión frente a la meta</h2>${tabla([
        { t: "Indicador", f: (r) => esc(r.nombre) },
        { t: "Actual", num: 1, f: (r) => indicador(r.valor, r.unidad) },
        { t: "Meta", num: 1, f: (r) => `${r.sentido === "menor" ? "≤ " : "≥ "}${indicador(r.meta, r.unidad)}` },
        { t: "", f: (r) => (r.cumple === null ? `<span class="vacio">sin datos</span>` : r.cumple ? `<span class="ok">Cumple</span>` : `<span class="no">Por debajo</span>`) }],
        t.indicadores.filas)}</section>
      <section class="panel"><h2>Paradas del envasado por causa</h2>${pareto(t.indicadores.paradas_por_causa)}
        ${t.instrumentos_vencidos.length ? `<h2 style="margin-top:16px">Calibraciones por vencer (15 días)</h2>${tabla([
          { t: "Instrumento", f: (i) => `<a href="#/instrumentos">${esc(i.tag)}</a>${i.critico ? " · crítico" : ""}` },
          { t: "Vence", f: (i) => `<span class="${i.vence < t.hoy ? "no" : ""}">${fecha(i.vence)}</span>` }], t.instrumentos_vencidos)}` : ""}</section>
    </div>
    <div class="dos">
      <section class="panel"><h2>En proceso</h2>${enProceso
        ? `<p><a href="#/lote/${esc(enProceso.codigo)}">${esc(enProceso.codigo)}</a> · ${num(enProceso.unidades_buenas)} de ${num(enProceso.unidades_plan)} unidades conformes</p>`
        : `<p class="vacio">Ningún lote en proceso.</p>`}
        <h2>Programa de hoy</h2><div id="prog"></div></section>
      <section class="panel"><h2>Últimos lotes</h2><div id="ult"></div></section>
    </div>
    <div class="dos">
      <section class="panel"><h2>Inventario que vence en 7 días</h2>${tabla([
        { t: "Lote", f: (l) => esc(l.codigo) }, { t: "Material", f: (l) => esc(l.material_nombre) },
        { t: "Disponible", num: 1, f: (l) => `${num(l.cantidad_disponible, 1)} ${esc(l.unidad)}` },
        { t: "Vence", f: (l) => fecha(l.vencimiento) }], t.lotes_por_vencer)}</section>
      <section class="panel"><h2>Insumos que faltan para lo programado</h2>${tabla([
        { t: "Insumo", f: (r) => esc(r.nombre) }, { t: "Requerido", num: 1, f: (r) => `${num(r.requerido, 2)} ${esc(r.unidad)}` },
        { t: "Disponible", num: 1, f: (r) => num(r.disponible, 2) }, { t: "Comprar", num: 1, f: (r) => `<b>${num(r.comprar, 2)}</b>` }], t.faltantes)}</section>
    </div>`;
  const colLote = [
    { t: "Lote", f: (o) => esc(o.codigo) }, { t: "Estado", f: (o) => estado(o.estado) },
    { t: "Conformes", num: 1, f: (o) => num(o.unidades_buenas) }, { t: "OEE", num: 1, f: (o) => pct(o.oee?.oee) }];
  $("#prog").innerHTML = tabla(colLote, t.programa_hoy, true);
  enlazarFilas($("#prog"), t.programa_hoy, (o) => (location.hash = `#/lote/${o.codigo}`));
  $("#ult").innerHTML = tabla(colLote, t.ultimos_lotes, true);
  enlazarFilas($("#ult"), t.ultimos_lotes, (o) => (location.hash = `#/lote/${o.codigo}`));
}

const indicador = (v, unidad) => (unidad === "%" ? pct(v) : v === null || v === undefined ? "—" : `${num(v, 1)} ${esc(unidad)}`);

// Diagrama de Pareto sencillo: minutos de parada por causa, de mayor a menor.
function pareto(filas) {
  if (!filas.length) return `<p class="vacio">Sin paradas registradas.</p>`;
  const total = filas.reduce((a, f) => a + f.minutos, 0);
  return `<div class="pareto">${filas.map((f) => `
    <div class="pareto-fila"><span>${esc(f.nombre)}</span>
      <span class="pareto-barra"><i style="width:${(100 * f.minutos) / filas[0].minutos}%"></i></span>
      <span class="num">${num(f.minutos, 1)} min · ${pct(f.minutos / total, 0)}</span></div>`).join("")}</div>`;
}

async function vOrdenes() {
  const ordenes = await api("/ordenes");
  const refs = catalogos.referencias.map((r) => `<option value="${esc(r.codigo)}">${esc(r.codigo)} · ${esc(r.nombre)}</option>`).join("");
  vista.innerHTML = `
    <h1>Órdenes y lotes</h1>
    <p class="sub">Cada orden es una carga del tanque T-301: entre 480 y 550 L de leche. Código del lote: REF-AAAAMMDD-N.</p>
    ${puede("ordenes_programar") ? `
    <section class="panel"><h2>Programar un lote</h2>
      <form id="f" class="fila">
        <label>Referencia <select name="referencia">${refs}</select></label>
        <label>Fecha <input type="date" name="fecha" value="${hoyISO()}" required></label>
        <label>Lote del día <select name="secuencia"><option value="1">1 (diurno)</option><option value="2">2 (nocturno)</option></select></label>
        <label>Leche (L) <input class="corto" type="number" name="litros" value="550" min="480" max="550" step="1"></label>
        <button>Programar</button>
      </form></section>` : ""}
    <section class="panel" id="lista"></section>`;
  const col = [
    { t: "Lote", f: (o) => `<b>${esc(o.codigo)}</b>` }, { t: "Fecha", f: (o) => fecha(o.fecha) },
    { t: "Ref.", f: (o) => esc(o.referencia) }, { t: "Estado", f: (o) => estado(o.estado) },
    { t: "Leche (L)", num: 1, f: (o) => num(o.litros_leche) }, { t: "Plan", num: 1, f: (o) => num(o.unidades_plan) },
    { t: "Conformes", num: 1, f: (o) => num(o.unidades_buenas) }, { t: "No conforme", num: 1, f: (o) => pct(o.no_conforme, 2) },
    { t: "OEE", num: 1, f: (o) => pct(o.oee?.oee) }];
  $("#lista").innerHTML = tabla(col, ordenes, true);
  enlazarFilas($("#lista"), ordenes, (o) => (location.hash = `#/lote/${o.codigo}`));
  $("#f")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    hacer(async () => {
      const o = await api("/ordenes", { method: "POST", body: {
        referencia: f.get("referencia"), fecha: f.get("fecha"), secuencia: Number(f.get("secuencia")), litros_leche: Number(f.get("litros")) } });
      location.hash = `#/lote/${o.codigo}`;
    }, "Lote programado");
  });
}

const MEDICIONES = [
  ["temp_pasteurizacion_min", "Temperatura mínima en el sostenimiento (°C)"],
  ["sostenimiento_min", "Tiempo de sostenimiento (min)"],
  ["ph_corte", "pH de corte"],
  ["acidez_th", "Acidez de confirmación (°Th)"],
  ["temp_envasado", "Temperatura de envasado (°C)"],
  ["temp_enfriamiento_4h", "Lote 2: temperatura a las 4 h del fin de la incubación (°C)"],
];

async function vLote(codigo) {
  const o = await api(`/ordenes/${encodeURIComponent(codigo)}`);
  const rc = o.receta_control;
  const acc = [];
  if (o.estado === "programada" && puede("ordenes_programar")) acc.push(["liberar_orden", "Liberar orden a planta"]);
  if (o.estado === "liberada" && puede("ordenes_operar")) acc.push(["iniciar", "Iniciar lote"]);
  if (["liberada", "en_proceso"].includes(o.estado) && !o.genealogia.atras.length && puede("ordenes_operar")) acc.push(["consumir", "Registrar consumo de insumos (FEFO)"]);
  if (o.estado === "en_proceso" && puede("ordenes_operar")) acc.push(["terminar_envasado", "Terminar envasado"]);
  const liberable = ["envasado", "retenido"].includes(o.estado) && puede("lote_liberar");
  const retenible = ["envasado", "liberado"].includes(o.estado) && puede("lote_liberar");
  vista.innerHTML = `
    <p><a href="#/ordenes">← Órdenes</a></p>
    <h1>Lote ${esc(o.codigo)} ${estado(o.estado)}</h1>
    <p class="sub">${esc(o.receta)} · ${num(o.litros_leche)} L de leche · lote ${o.secuencia} del ${fecha(o.fecha)} · máquina ${esc(rc.maquina)} · receta PLC n.º ${rc.numero_receta_plc}</p>
    <div class="acciones">
      ${acc.map(([a, t]) => `<button data-accion="${a}">${t}</button>`).join("")}
      ${liberable ? `<button data-liberar>Liberar lote (calidad)</button>` : ""}
      ${retenible ? `<button class="peligro" data-retener>Retener lote</button>` : ""}
    </div>
    ${o.faltantes.length ? `<div class="panel"><b class="no">Inventario insuficiente:</b> ${o.faltantes.map((f) => `${esc(f.nombre)} (faltan ${num(f.cantidad - f.disponible, 2)} ${esc(f.unidad)})`).join(", ")}</div>` : ""}
    ${o.motivo_retencion && o.estado === "retenido" ? `<div class="panel"><b class="no">Retenido:</b> ${esc(o.motivo_retencion)}</div>` : ""}
    <div class="rejilla">
      <div class="kpi"><div class="t">Llenadas</div><div class="v">${num(o.unidades_llenadas)}</div><div class="n">plan: ${num(o.unidades_plan)}</div></div>
      <div class="kpi"><div class="t">Conformes</div><div class="v">${num(o.unidades_buenas)}</div><div class="n">${num(o.empaques)} empaques</div></div>
      <div class="kpi"><div class="t">No conforme</div><div class="v">${pct(o.no_conforme, 2)}</div><div class="n">meta: 1,5 %</div></div>
      <div class="kpi"><div class="t">OEE</div><div class="v">${pct(o.oee?.oee)}</div><div class="n">${o.oee ? `D ${pct(o.oee.disponibilidad)} · R ${pct(o.oee.rendimiento)} · C ${pct(o.oee.calidad)}` : "sin envasado"}</div></div>
      <div class="kpi"><div class="t">Costo de materiales</div><div class="v">${o.costo ? cop(o.costo.por_unidad) : "—"}</div><div class="n">${o.costo ? `por unidad · total ${cop(o.costo.materiales)}` : "sin consumos"}</div></div>
    </div>
    <section class="panel"><h2>Paradas del envasado · ${num(o.minutos_parada, 1)} min</h2>
      <p class="nota">Las paradas llegan de la planta cuando la máquina se detiene; el operario les asigna la causa. Una parada sin señal se anota a mano.</p>
      <div id="paradas"></div>
      ${puede("ordenes_operar") && ["en_proceso", "envasado"].includes(o.estado) ? `
      <form id="fp" class="fila" style="margin-top:12px">
        <label>Duración (min) <input class="corto" name="minutos" type="number" min="0.1" step="0.1" required></label>
        <label>Causa <select name="causa">${causas()}</select></label>
        <label>Comentario <input name="comentario"></label>
        <button class="sec">Anotar parada</button>
      </form>` : ""}</section>
    <div class="dos">
      <section class="panel"><h2>Liberación por registro de proceso</h2>${tabla([
        { t: "Criterio", f: (c) => esc(c.criterio) }, { t: "Valor", f: (c) => esc(c.detalle) },
        { t: "", f: (c) => (c.cumple ? `<span class="ok">Cumple</span>` : `<span class="no">Pendiente</span>`) }], o.criterios)}
        ${puede("lote_medir") && !["liberado", "cerrado"].includes(o.estado) ? `
        <form id="fm" class="fila" style="margin-top:12px">
          <label>Medición <select name="nombre">${MEDICIONES.map(([k, t]) => `<option value="${k}">${t}</option>`).join("")}</select></label>
          <label>Valor <input class="corto" name="valor" type="number" step="0.01" required></label>
          <button class="sec">Registrar</button>
        </form>` : ""}</section>
      <section class="panel"><h2>Receta de control (escalada a ${num(rc.litros_leche)} L)</h2>${tabla([
        { t: "Insumo", f: (i) => esc(i.nombre) }, { t: "Cantidad", num: 1, f: (i) => `${num(i.cantidad, i.cantidad < 10 ? 3 : 1)} ${esc(i.unidad)}` }], rc.ingredientes)}</section>
    </div>
    <div class="dos">
      <section class="panel"><h2>Genealogía hacia atrás</h2>${tabla([
        { t: "Material", f: (g) => esc(g.material) }, { t: "Lote", f: (g) => esc(g.lote) }, { t: "Proveedor", f: (g) => esc(g.proveedor) },
        { t: "Cantidad", num: 1, f: (g) => `${num(g.cantidad, g.cantidad < 10 ? 3 : 1)} ${esc(g.unidad)}` }], o.genealogia.atras)}</section>
      <section class="panel"><h2>Genealogía hacia adelante (despachos)</h2>${tabla([
        { t: "Pedido", f: (g) => esc(g.pedido) }, { t: "Cliente", f: (g) => esc(g.cliente) },
        { t: "Unidades", num: 1, f: (g) => num(g.cantidad) }, { t: "Fecha", f: (g) => fechaHora(g.fecha) }], o.genealogia.adelante)}</section>
    </div>
    <section class="panel"><h2>Registro electrónico del lote</h2>${tabla([
      { t: "Hora", f: (e) => fechaHora(e.ts) }, { t: "Origen", f: (e) => esc(e.origen) }, { t: "Evento", f: (e) => esc(e.tipo.replaceAll("_", " ")) },
      { t: "Detalle", f: (e) => esc(Object.entries(e.detalle).map(([k, v]) => `${k}: ${v}`).join(" · ")) }], o.eventos)}</section>
    <section class="panel"><h2>Parámetros de la receta</h2>${tabla([
      { t: "Fase", f: (p) => esc(p.fase) }, { t: "Parámetro", f: (p) => esc(p.nombre) }, { t: "Valor", f: (p) => `${esc(p.valor)} ${esc(p.unidad)}` }], rc.parametros)}</section>`;

  const clasificable = puede("ordenes_operar") && !["liberado", "cerrado"].includes(o.estado);
  $("#paradas").innerHTML = tabla([
    { t: "Inicio", f: (p) => fechaHora(p.inicio) }, { t: "Máquina", f: (p) => esc(p.maquina) },
    { t: "Minutos", num: 1, f: (p) => (p.minutos === null ? `<span class="no">detenida</span>` : num(p.minutos, 1)) },
    { t: "Causa", f: (p) => (clasificable
      ? `<select data-parada="${p.id}">${causas(p.causa)}</select>`
      : `<span class="${p.causa === "sin_clasificar" ? "no" : ""}">${esc(p.causa_nombre)}</span>`) },
    { t: "Comentario", f: (p) => esc(p.comentario) }, { t: "Origen", f: (p) => esc(p.origen) }], o.paradas);
  vista.querySelectorAll("[data-parada]").forEach((sel) => sel.addEventListener("change", () =>
    hacer(() => api(`/paradas/${sel.dataset.parada}`, { method: "PUT", body: { causa: sel.value } }), "Causa registrada")));
  $("#fp")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    hacer(() => api(`/ordenes/${encodeURIComponent(o.codigo)}/paradas`, { method: "POST",
      body: { minutos: Number(f.get("minutos")), causa: f.get("causa"), comentario: f.get("comentario") } }), "Parada anotada");
  });

  const ruta = `/ordenes/${encodeURIComponent(o.codigo)}`;
  vista.querySelectorAll("[data-accion]").forEach((b) => b.addEventListener("click", () =>
    hacer(() => api(`${ruta}/acciones/${b.dataset.accion}`, { method: "POST" }), "Hecho")));
  vista.querySelector("[data-liberar]")?.addEventListener("click", () =>
    hacer(() => api(`${ruta}/liberar-lote`, { method: "POST" }), "Lote liberado: disponible para despacho"));
  vista.querySelector("[data-retener]")?.addEventListener("click", () => {
    const motivo = prompt("Motivo de la retención:");
    if (motivo) hacer(() => api(`${ruta}/retener`, { method: "POST", body: { motivo } }), "Lote retenido");
  });
  $("#fm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    hacer(() => api(`${ruta}/mediciones`, { method: "POST", body: { nombre: f.get("nombre"), valor: Number(f.get("valor")) } }), "Medición registrada");
  });
}

const causas = (actual) => catalogos.causas_parada
  .map((c) => `<option value="${esc(c.codigo)}" ${c.codigo === actual ? "selected" : ""}>${esc(c.nombre)}</option>`).join("");

async function vInstrumentos() {
  const filas = await api("/instrumentos");
  const hoy = hoyISO();
  vista.innerHTML = `
    <h1>Instrumentos y calibración</h1>
    <p class="sub">Plan de calibración de la línea. Un lote no se libera si un instrumento crítico que lo vigila tiene la verificación vencida.</p>
    <section class="panel">${tabla([
      { t: "Tag", f: (i) => `<b>${esc(i.tag)}</b>` }, { t: "Instrumento", f: (i) => esc(i.descripcion) },
      { t: "Crítico", f: (i) => (i.critico ? `sí${i.maquina ? ` (${esc(i.maquina)})` : ""}` : "no") },
      { t: "Frecuencia", f: (i) => (i.frecuencia_dias === 1 ? "cada turno" : `${i.frecuencia_dias} días`) },
      { t: "Última verificación", f: (i) => fecha(i.ultima_calibracion) },
      { t: "Vence", f: (i) => `<span class="${i.vence < hoy ? "no" : ""}">${fecha(i.vence)}</span>` },
      { t: "", f: (i) => (puede("instrumentos_calibrar") ? `<button class="sec" data-verificar="${i.id}">Registrar verificación hoy</button>` : "") }],
      filas)}</section>`;
  vista.querySelectorAll("[data-verificar]").forEach((b) => b.addEventListener("click", () =>
    hacer(() => api(`/instrumentos/${b.dataset.verificar}/verificacion`, { method: "POST", body: {} }), "Verificación registrada")));
}

async function vRecetas() {
  const recetas = await api("/recetas");
  vista.innerHTML = `
    <h1>Recetas maestras</h1>
    <p class="sub">ISA-88: la receta maestra aprobada se escala a una receta de control en cada orden. Para cambiarla se crea una versión nueva en borrador, que calidad aprueba.</p>
    <section class="panel" id="lista"></section>`;
  $("#lista").innerHTML = tabla([
    { t: "Receta", f: (r) => `<b>${esc(r.nombre)}</b>` }, { t: "Producto", f: (r) => esc(r.referencia_nombre) },
    { t: "Estado", f: (r) => estado(r.estado) }, { t: "Aprobada por", f: (r) => esc(r.aprobada_por || "—") },
    { t: "Fecha", f: (r) => fechaHora(r.fecha_aprobacion) }], recetas, true);
  enlazarFilas($("#lista"), recetas, (r) => (location.hash = `#/receta/${r.id}`));
}

async function vReceta(id) {
  const r = await api(`/recetas/${id}`);
  const editable = r.estado === "borrador" && puede("recetas_editar");
  vista.innerHTML = `
    <p><a href="#/recetas">← Recetas</a></p>
    <h1>${esc(r.nombre)} ${estado(r.estado)}</h1>
    <p class="sub">${esc(r.referencia_nombre)} · cantidades por ${num(r.litros_base)} L de leche · ${esc(r.notas)}</p>
    <div class="acciones">
      ${puede("recetas_editar") ? `<button class="sec" data-nueva>Crear versión nueva</button>` : ""}
      ${editable ? `<button data-guardar>Guardar cambios</button>` : ""}
      ${r.estado === "borrador" && puede("recetas_aprobar") ? `<button data-aprobar>Aprobar receta</button>` : ""}
    </div>
    <div class="dos">
      <section class="panel"><h2>Fórmula</h2>${tabla([
        { t: "Insumo", f: (i) => esc(i.nombre) },
        { t: "Cantidad", num: 1, f: (i) => (editable ? `<input class="corto" data-ing="${i.id}" type="number" step="any" value="${i.cantidad}">` : num(i.cantidad, i.cantidad < 10 ? 3 : 1)) },
        { t: "Unidad", f: (i) => esc(i.unidad) }], r.ingredientes)}</section>
      <section class="panel"><h2>Parámetros por fase</h2>${tabla([
        { t: "Fase", f: (p) => esc(p.fase) }, { t: "Parámetro", f: (p) => esc(p.nombre) },
        { t: "Valor", f: (p) => (editable ? `<input class="corto" data-par="${p.id}" value="${esc(p.valor)}">` : esc(p.valor)) },
        { t: "Unidad", f: (p) => esc(p.unidad) }], r.parametros)}</section>
    </div>`;
  vista.querySelector("[data-nueva]")?.addEventListener("click", () =>
    hacer(async () => { const n = await api(`/recetas/${id}/nueva-version`, { method: "POST" }); location.hash = `#/receta/${n.id}`; }, "Versión en borrador creada"));
  vista.querySelector("[data-aprobar]")?.addEventListener("click", () =>
    hacer(() => api(`/recetas/${id}/aprobar`, { method: "POST" }), "Receta aprobada; la versión anterior quedó obsoleta"));
  vista.querySelector("[data-guardar]")?.addEventListener("click", () => {
    const ingredientes = {}, parametros = {};
    vista.querySelectorAll("[data-ing]").forEach((x) => (ingredientes[x.dataset.ing] = Number(x.value)));
    vista.querySelectorAll("[data-par]").forEach((x) => (parametros[x.dataset.par] = x.value));
    hacer(() => api(`/recetas/${id}`, { method: "PUT", body: { ingredientes, parametros } }), "Cambios guardados");
  });
}

async function vInventario() {
  const [lotes, req] = await Promise.all([api("/inventario"), api("/compras/requerimiento")]);
  const mats = catalogos.materiales.filter((m) => m.categoria !== "producto");
  const provs = catalogos.proveedores.map((p) => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("");
  vista.innerHTML = `
    <h1>Inventario por lote y vencimiento</h1>
    <p class="sub">Los insumos se consumen y el producto se despacha por FEFO: primero en vencer, primero en salir.</p>
    ${puede("inventario_recibir") ? `
    <section class="panel"><h2>Recibir material</h2>
      <form id="f" class="fila">
        <label>Material <select name="material">${mats.map((m) => `<option value="${esc(m.codigo)}">${esc(m.nombre)} (${esc(m.unidad)})</option>`).join("")}</select></label>
        <label>Cantidad <input class="corto" name="cantidad" type="number" step="any" min="0" required></label>
        <label>Vence <input type="date" name="vencimiento"></label>
        <label>Proveedor <select name="proveedor">${provs}</select></label>
        <button>Recibir</button>
      </form><p class="nota">Si no se indica el vencimiento, se calcula con la vida útil del material.</p></section>` : ""}
    <section class="panel"><h2>Requerimiento de materiales de las órdenes programadas</h2><div id="req"></div></section>
    <section class="panel"><h2>Lotes disponibles</h2><div id="lotes"></div></section>`;
  $("#req").innerHTML = tabla([
    { t: "Insumo", f: (r) => esc(r.nombre) }, { t: "Requerido", num: 1, f: (r) => `${num(r.requerido, 2)} ${esc(r.unidad)}` },
    { t: "Disponible", num: 1, f: (r) => num(r.disponible, 2) },
    { t: "Comprar", num: 1, f: (r) => (r.comprar > 0 ? `<b class="no">${num(r.comprar, 2)}</b>` : `<span class="ok">0</span>`) }], req);
  $("#lotes").innerHTML = tabla([
    { t: "Lote", f: (l) => esc(l.codigo) }, { t: "Material", f: (l) => esc(l.material_nombre) },
    { t: "Disponible", num: 1, f: (l) => `${num(l.cantidad_disponible, l.cantidad_disponible < 10 ? 3 : 1)} ${esc(l.unidad)}` },
    { t: "Vence", f: (l) => fecha(l.vencimiento) }, { t: "Estado", f: (l) => estado(l.estado) },
    { t: "Proveedor", f: (l) => esc(l.proveedor || "Producción propia") }], lotes);
  $("#f")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    hacer(() => api("/inventario/recepciones", { method: "POST", body: {
      material: f.get("material"), cantidad: Number(f.get("cantidad")), vencimiento: f.get("vencimiento") || null,
      proveedor_id: Number(f.get("proveedor")) } }), "Material recibido");
  });
}

async function vPedidos() {
  const pedidos = await api("/pedidos");
  const clientes = catalogos.clientes.map((c) => `<option value="${c.id}">${esc(c.nombre)}</option>`).join("");
  const refs = catalogos.referencias.map((r) => `<option value="${esc(r.codigo)}">${esc(r.codigo)}</option>`).join("");
  vista.innerHTML = `
    <h1>Pedidos y despacho</h1>
    <p class="sub">El despacho toma los lotes liberados por calidad, por FEFO. La plataforma no factura: exporta los pedidos despachados al facturador electrónico de la planta.</p>
    ${puede("pedidos") ? `
    <section class="panel"><h2>Nuevo pedido</h2>
      <form id="f" class="fila">
        <label>Cliente <select name="cliente">${clientes}</select></label>
        <label>Entrega <input type="date" name="entrega" value="${hoyISO()}" required></label>
        <label>Referencia <select name="ref">${refs}</select></label>
        <label>Unidades <input class="corto" name="cantidad" type="number" min="1" required></label>
        <button>Crear pedido</button>
      </form>
      <p class="acciones"><a class="boton sec" href="/api/pedidos/exportar.csv">Exportar despachados (CSV)</a></p></section>` : ""}
    <section class="panel" id="lista"></section>`;
  $("#lista").innerHTML = tabla([
    { t: "Pedido", f: (p) => `<b>${esc(p.codigo)}</b>` }, { t: "Cliente", f: (p) => esc(p.cliente) },
    { t: "Entrega", f: (p) => fecha(p.fecha_entrega) },
    { t: "Productos", f: (p) => p.lineas.map((l) => `${esc(l.referencia)}: ${num(l.cantidad)}`).join("<br>") },
    { t: "Lotes despachados", f: (p) => p.lineas.flatMap((l) => l.lotes.map((x) => `${esc(x.lote)} (${num(x.cantidad)})`)).join("<br>") || "—" },
    { t: "Valor", num: 1, f: (p) => cop(p.lineas.reduce((s, l) => s + l.valor, 0)) },
    { t: "Estado", f: (p) => estado(p.estado) },
    { t: "", f: (p) => (p.estado === "abierto" && puede("pedidos") ? `<button data-despachar="${p.id}">Despachar</button>` : "") }], pedidos);
  vista.querySelectorAll("[data-despachar]").forEach((b) => b.addEventListener("click", () =>
    hacer(() => api(`/pedidos/${b.dataset.despachar}/despachar`, { method: "POST" }), "Pedido despachado")));
  $("#f")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    hacer(() => api("/pedidos", { method: "POST", body: {
      cliente_id: Number(f.get("cliente")), fecha_entrega: f.get("entrega"),
      lineas: [{ referencia: f.get("ref"), cantidad: Number(f.get("cantidad")) }] } }), "Pedido creado");
  });
}

async function vAuditoria() {
  const filas = await api("/auditoria");
  vista.innerHTML = `
    <h1>Rastro de auditoría</h1>
    <p class="sub">Cada cambio de receta, estado de lote, medición e inventario guarda usuario, fecha, valor anterior, valor nuevo y motivo (Resolución 2674 de 2013).</p>
    <section class="panel">${tabla([
      { t: "Fecha", f: (a) => fechaHora(a.ts) }, { t: "Usuario", f: (a) => esc(a.usuario) },
      { t: "Registro", f: (a) => `${esc(a.entidad)} ${esc(a.entidad_id)}` }, { t: "Acción", f: (a) => esc(a.accion) },
      { t: "Antes", f: (a) => esc(a.antes) }, { t: "Después", f: (a) => esc(a.despues) }, { t: "Motivo", f: (a) => esc(a.motivo) }], filas)}</section>`;
}

// ------------------------------------------------------------ enrutador

const RUTAS = [
  [/^#\/tablero$/, vTablero], [/^#\/ordenes$/, vOrdenes], [/^#\/lote\/(.+)$/, vLote],
  [/^#\/recetas$/, vRecetas], [/^#\/receta\/(\d+)$/, vReceta], [/^#\/inventario$/, vInventario],
  [/^#\/pedidos$/, vPedidos], [/^#\/instrumentos$/, vInstrumentos], [/^#\/auditoria$/, vAuditoria],
];

async function enrutar() {
  const hash = location.hash || "#/tablero";
  if (hash === "#/login") return vLogin();
  try {
    if (!usuario) usuario = await api("/auth/yo");
    if (!catalogos) catalogos = await api("/catalogos");
  } catch {
    return vLogin();
  }
  $("#barra").hidden = false;
  $("#quien").textContent = `${usuario.nombre} · ${usuario.rol_nombre}`;
  document.querySelectorAll("#menu a").forEach((a) => {
    a.classList.toggle("activo", hash.startsWith(a.getAttribute("href")));
    a.hidden = a.dataset.permiso ? !puede(a.dataset.permiso) : false;
  });
  for (const [re, fn] of RUTAS) {
    const m = hash.match(re);
    if (m) {
      try {
        return await fn(decodeURIComponent(m[1] || ""));
      } catch (e) {
        vista.innerHTML = `<div class="panel"><b class="no">${esc(e.message)}</b></div>`;
        return;
      }
    }
  }
  location.hash = "#/tablero";
}

$("#salir").addEventListener("click", async () => {
  await api("/auth/logout", { method: "POST" }).catch(() => {});
  usuario = null;
  catalogos = null;
  location.hash = "#/login";
});
window.addEventListener("hashchange", enrutar);
enrutar();
