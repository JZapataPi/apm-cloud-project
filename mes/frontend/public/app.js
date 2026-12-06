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
const ETIQUETAS = { en_elaboracion: "en elaboración", en_revision: "en revisión" };
const estado = (e) => `<span class="estado ${esc(e)}">${esc(ETIQUETAS[e] || String(e).replaceAll("_", " "))}</span>`;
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

let modo = { acceso_libre: false, usuarios: [] };

async function vLogin() {
  $("#barra").hidden = true;
  document.body.classList.add("sin-sesion");
  modo = await api("/auth/modo").catch(() => modo);
  const entrar = async (u, clave = "") => {
    try {
      usuario = await api("/auth/login", { method: "POST", body: { usuario: u, clave } });
      location.hash = "#/tablero";
    } catch (err) {
      aviso(err.message, true);
    }
  };
  vista.innerHTML = `
    <div class="login">
      <div class="marca-login">
        <div>
          ${$(".marca svg").outerHTML}
          <h1>Cremia MES/ERP</h1>
          <p>Ejecución y gestión de la producción de la línea de yogur de La Hacienda.</p>
        </div>
        <ul>
          <li>Recetas ISA-88 y registro electrónico de lote</li>
          <li>OEE, paradas y rechazos desde la planta</li>
          <li>Inventario FEFO, compras y despacho</li>
        </ul>
      </div>
      ${modo.acceso_libre ? `
      <div class="perfiles">
        <h2>¿Con qué rol entras?</h2>
        <p class="nota">Modo demostración: cada rol ve y puede hacer lo que le corresponde en la planta.</p>
        ${modo.usuarios.map((u) => `<button type="button" class="sec perfil" data-usuario="${esc(u.usuario)}">
          <b>${esc(u.rol_nombre)}</b><span>${esc(u.nombre)}</span></button>`).join("")}
      </div>` : `
      <form id="f">
        <h2>Iniciar sesión</h2>
        <label>Usuario <input name="usuario" autocomplete="username" required autofocus></label>
        <label>Contraseña <input name="clave" type="password" autocomplete="current-password" required></label>
        <button>Entrar</button>
        <p class="nota">Usuarios de demostración: jefe, calidad, operador, compras, gerencia y admin.</p>
      </form>`}
    </div>`;
  vista.querySelectorAll("[data-usuario]").forEach((b) => b.addEventListener("click", () => entrar(b.dataset.usuario)));
  $("#f")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    entrar(f.get("usuario"), f.get("clave"));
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
        { t: "", f: (r) => (r.cumple === null ? `<span class="vacio">sin datos</span>` : r.cumple ? `<span class="estado liberado">Cumple</span>` : `<span class="estado retenido">Por debajo</span>`) }],
        t.indicadores.filas)}</section>
      <section class="panel"><h2>Paradas del envasado por causa</h2>${pareto(t.indicadores.paradas_por_causa)}
        <h2 style="margin-top:16px">Unidades rechazadas por causa</h2>${pareto(t.indicadores.rechazos_por_causa.map((r) => ({ nombre: r.nombre, minutos: r.cantidad })), "und")}
        ${t.instrumentos_vencidos.length ? `<h2 style="margin-top:16px">Calibraciones por vencer (15 días)</h2>${tabla([
          { t: "Instrumento", f: (i) => `<a href="#/instrumentos">${esc(i.tag)}</a>${i.critico ? " · crítico" : ""}` },
          { t: "Vence", f: (i) => `<span class="${i.vence < t.hoy ? "no" : ""}">${fecha(i.vence)}</span>` }], t.instrumentos_vencidos)}` : ""}</section>
    </div>
    <div class="dos">
      <section class="panel"><h2>En proceso</h2>${enProceso
        ? `<p><a href="#/lote/${esc(enProceso.codigo)}">${esc(enProceso.codigo)}</a> · fase: <b>${esc(enProceso.fase || "—")}</b> · ${num(enProceso.unidades_buenas)} de ${num(enProceso.unidades_plan)} unidades conformes</p>`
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

const indicador = (v, unidad) => (unidad === "%" ? pct(v) : v === null || v === undefined ? "—" : `${num(v, unidad === "lotes" ? 1 : 0)} ${esc(unidad)}`);

// Diagrama de Pareto sencillo: minutos de parada por causa, de mayor a menor.
function pareto(filas, unidad = "min") {
  if (!filas.length) return `<p class="vacio">Sin registros.</p>`;
  const total = filas.reduce((a, f) => a + f.minutos, 0);
  return `<div class="pareto">${filas.map((f) => `
    <div class="pareto-fila"><span>${esc(f.nombre)}</span>
      <span class="pareto-barra"><i style="width:${(100 * f.minutos) / filas[0].minutos}%"></i></span>
      <span class="num">${num(f.minutos, unidad === "min" ? 1 : 0)} ${unidad} · ${pct(f.minutos / total, 0)}</span></div>`).join("")}</div>`;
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
      <div class="kpi"><div class="t">Rendimiento</div><div class="v">${num(o.rendimiento_leche, 2)}</div><div class="n">L conformes por L de leche</div></div>
      <div class="kpi"><div class="t">Costo de materiales</div><div class="v">${o.costo ? cop(o.costo.por_unidad) : "—"}</div><div class="n">${o.costo ? `por unidad · total ${cop(o.costo.materiales)}` : "sin consumos"}</div></div>
    </div>
    <div class="dos">
      <section class="panel"><h2>Fases del lote (ISA-88)${o.tiempos_fase.ciclo_min ? ` · ciclo de ${num(o.tiempos_fase.ciclo_min)} min` : ""}</h2>
        <div id="fases"></div>
        ${o.estado === "en_proceso" && puede("ordenes_operar") && siguienteFase(o) ? `
        <div class="acciones"><button class="sec" data-fase="${siguienteFase(o).codigo}">Registrar «${esc(siguienteFase(o).nombre)}»</button></div>` : ""}</section>
      <section class="panel"><h2>Unidades no conformes por causa</h2>
        <div id="rechazos"></div>
        ${puede("lote_medir") && o.unidades_llenadas > o.unidades_buenas && !["liberado", "cerrado"].includes(o.estado) ? `
        <form id="fr" class="fila" style="margin-top:12px">
          <label>Causa <select name="causa">${catalogos.causas_rechazo.map((c) => `<option value="${esc(c.codigo)}">${esc(c.nombre)}</option>`).join("")}</select></label>
          <label>Unidades <input class="corto" name="cantidad" type="number" min="1" step="1" required></label>
          <button class="sec">Clasificar</button>
        </form>` : ""}</section>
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
        { t: "", f: (c) => (c.cumple ? `<span class="estado liberado">Cumple</span>` : `<span class="estado retenido">Pendiente</span>`) }], o.criterios)}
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
        { t: "Material", f: (g) => esc(g.material) },
        { t: "Lote", f: (g) => `${esc(g.lote)}${g.origen ? `<div class="nota">${esc(g.origen)}</div>` : ""}` },
        { t: "Proveedor", f: (g) => esc(g.proveedor) },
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

  $("#fases").innerHTML = tabla([
    { t: "Fase", f: (f) => esc(f.fase) }, { t: "Inicio", f: (f) => fechaHora(f.inicio) },
    { t: "Minutos", num: 1, f: (f) => (f.minutos === null ? "en curso" : num(f.minutos)) }], o.tiempos_fase.fases);
  $("#rechazos").innerHTML = tabla([
    { t: "Causa", f: (r) => `<span class="${r.causa === "sin_clasificar" ? "no" : ""}">${esc(r.nombre)}</span>` },
    { t: "Unidades", num: 1, f: (r) => num(r.cantidad) }], o.rechazos);
  vista.querySelector("[data-fase]")?.addEventListener("click", (e) =>
    hacer(() => api(`/ordenes/${encodeURIComponent(o.codigo)}/fases`, { method: "POST", body: { fase: e.target.dataset.fase } }), "Fase registrada"));
  $("#fr")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    hacer(() => api(`/ordenes/${encodeURIComponent(o.codigo)}/rechazos`, { method: "POST",
      body: { causa: f.get("causa"), cantidad: Number(f.get("cantidad")) } }), "Rechazo clasificado");
  });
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

// Siguiente fase ISA-88 que el lote puede registrar.
function siguienteFase(o) {
  const hechas = o.fases_registradas;
  const ultima = Math.max(-1, ...hechas.map((h) => catalogos.fases.findIndex((f) => f.codigo === h)));
  return catalogos.fases[ultima + 1] || null;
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
    <p class="sub">ISA-88: la receta maestra liberada se escala a una receta de control en cada orden. Un cambio crea una versión nueva: en elaboración → en revisión → aprobada por calidad con firma electrónica → liberada. Al liberarla, la anterior queda obsoleta; los lotes en curso terminan con su versión.</p>
    <section class="panel" id="lista"></section>`;
  $("#lista").innerHTML = tabla([
    { t: "Receta", f: (r) => `<b>${esc(r.nombre)}</b>` }, { t: "Producto", f: (r) => esc(r.referencia_nombre) },
    { t: "Estado", f: (r) => estado(r.estado) }, { t: "Aprobada por", f: (r) => esc(r.aprobada_por || "—") },
    { t: "Fecha", f: (r) => fechaHora(r.fecha_aprobacion) }], recetas, true);
  enlazarFilas($("#lista"), recetas, (r) => (location.hash = `#/receta/${r.id}`));
}

async function vReceta(id) {
  const r = await api(`/recetas/${id}`);
  const editable = r.estado === "en_elaboracion" && puede("recetas_editar");
  const acciones = [
    ["enviar_revision", "Enviar a revisión", r.estado === "en_elaboracion" && puede("recetas_editar")],
    ["devolver", "Devolver con observaciones", r.estado === "en_revision" && puede("recetas_aprobar")],
    ["aprobar", "Aprobar (firma electrónica)", r.estado === "en_revision" && puede("recetas_aprobar")],
    ["liberar", "Liberar para producción", r.estado === "aprobada" && puede("recetas_liberar")],
  ].filter((a) => a[2]);
  vista.innerHTML = `
    <p><a href="#/recetas">← Recetas</a></p>
    <h1>${esc(r.nombre)} ${estado(r.estado)}</h1>
    <p class="sub">${esc(r.referencia_nombre)} · cantidades por ${num(r.litros_base)} L de leche · ${esc(r.notas)}</p>
    <div class="acciones">
      ${puede("recetas_editar") && ["liberada", "aprobada"].includes(r.estado) ? `<button class="sec" data-nueva>Crear versión nueva</button>` : ""}
      ${editable ? `<button class="sec" data-guardar>Guardar cambios</button>` : ""}
      ${acciones.map(([a, t]) => `<button data-receta="${a}">${t}</button>`).join("")}
    </div>
    ${r.aprobada_por ? `<p class="nota">Aprobada por ${esc(r.aprobada_por)} el ${fechaHora(r.fecha_aprobacion)}</p>` : ""}
    <div id="firma" class="panel" hidden><h2>Firma electrónica</h2>
      <form id="ff" class="fila">${modo.acceso_libre
        ? `<p class="nota">Aprueba ${esc(usuario.nombre)} (${esc(usuario.rol_nombre)}). En modo demostración la firma es esta confirmación.</p>`
        : `<label>Contraseña de ${esc(usuario.usuario)} <input type="password" name="clave" autocomplete="current-password" required></label>`}
      <button>Firmar y aprobar</button></form></div>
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
  vista.querySelector("[data-nueva]")?.addEventListener("click", () => {
    const motivo = prompt("Motivo del cambio de receta:");
    if (motivo) hacer(async () => { const n = await api(`/recetas/${id}/nueva-version`, { method: "POST", body: { motivo } }); location.hash = `#/receta/${n.id}`; }, "Versión nueva en elaboración");
  });
  const MENSAJES = { enviar_revision: "Receta enviada a revisión", devolver: "Receta devuelta a elaboración",
    aprobar: "Receta aprobada", liberar: "Receta liberada; la versión anterior quedó obsoleta" };
  vista.querySelectorAll("[data-receta]").forEach((b) => b.addEventListener("click", () => {
    const accion = b.dataset.receta;
    if (accion === "aprobar") { $("#firma").hidden = false; $("#ff [name=clave]")?.focus(); return; }
    let motivo = "";
    if (accion === "devolver") { motivo = prompt("Observaciones para quien elaboró la receta:"); if (!motivo) return; }
    hacer(() => api(`/recetas/${id}/${accion}`, { method: "POST", body: { motivo } }), MENSAJES[accion]);
  }));
  $("#ff").addEventListener("submit", (e) => {
    e.preventDefault();
    hacer(() => api(`/recetas/${id}/aprobar`, { method: "POST", body: { clave: new FormData(e.target).get("clave") } }), MENSAJES.aprobar);
  });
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
    { t: "Disponible", num: 1, f: (r) => num(r.disponible, 2) }, { t: "En compra", num: 1, f: (r) => num(r.en_compra, 2) },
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

// ------------------------------------------------------------ plan, leche, compras y reportes

async function vPlan(params = "") {
  const q = new URLSearchParams(params);
  const p = await api(`/plan/propuesta?${q}`);
  const nombreRef = (c) => catalogos.referencias.find((r) => r.codigo === c)?.nombre || c;
  vista.innerHTML = `
    <h1>Plan semanal de producción</h1>
    <p class="sub">Ciclo de 10 lotes (Recetas y lotes, 7.5): 5 de YB-200, 3 de YV-150 y 2 de YV-300 en cinco días. La planta trabaja de lunes a sábado, así que una semana toma los 12 lotes siguientes del ciclo.</p>
    <section class="panel"><h2>Ciclo</h2>${tabla([
      { t: "Día del ciclo", f: (d) => d.dia }, { t: "Lote 1", f: (d) => esc(d.l1) }, { t: "Lote 2", f: (d) => esc(d.l2) }],
      p.ciclo.map(([l1, l2], i) => ({ dia: i + 1, l1, l2 })))}</section>
    <section class="panel"><h2>Propuesta</h2>
      <form id="fq" class="fila">
        <label>Desde <input type="date" name="desde" value="${esc(p.desde)}"></label>
        <label>Empieza en el día del ciclo <select name="dia_ciclo">${[1, 2, 3, 4, 5].map((d) => `<option ${d === p.dia_ciclo ? "selected" : ""}>${d}</option>`).join("")}</select></label>
        <label>Lotes <input class="corto" type="number" name="lotes" min="1" max="24" value="${p.lotes.length}"></label>
        <button class="sec">Ver propuesta</button>
        ${puede("ordenes_programar") ? `<button type="button" id="crear">Programar los lotes nuevos</button>` : ""}
      </form>
      <p class="nota">El día del ciclo se sugiere a partir de los últimos días programados. Los lotes que ya existen no se tocan.</p>
      <div id="prop"></div></section>`;
  $("#prop").innerHTML = tabla([
    { t: "Fecha", f: (l) => new Date(l.fecha + "T00:00").toLocaleDateString("es-CO", { weekday: "short", day: "numeric", month: "short" }) },
    { t: "Lote", f: (l) => l.secuencia }, { t: "Día del ciclo", f: (l) => l.dia_ciclo },
    { t: "Referencia", f: (l) => `${esc(l.referencia)} · ${esc(nombreRef(l.referencia))}` },
    { t: "Unidades", num: 1, f: (l) => num(l.unidades_plan) },
    { t: "", f: (l) => (l.existente ? `<a href="#/lote/${esc(l.existente)}">${esc(l.existente)}</a> ya programado` : `<span class="ok">nuevo</span>`) }], p.lotes);
  const leer = () => new URLSearchParams(new FormData($("#fq")));
  $("#fq").addEventListener("submit", (e) => { e.preventDefault(); vPlan(leer().toString()).catch((err) => aviso(err.message, true)); });
  $("#crear")?.addEventListener("click", async () => {
    const f = leer();
    try {
      const creadas = await api("/plan", { method: "POST", body: { desde: f.get("desde"), dia_ciclo: Number(f.get("dia_ciclo")), lotes: Number(f.get("lotes")) } });
      aviso(`${creadas.length} órdenes programadas`);
      await vPlan(f.toString());
    } catch (err) {
      aviso(err.message, true);
    }
  });
}

const CAMPOS_CANTINA = [
  ["acidez", "Acidez (% á. láctico)", 0.15, 0.01], ["densidad", "Densidad (g/mL)", 1.031, 0.001],
  ["grasa", "Grasa (%)", 3.4, 0.1], ["solidos_totales", "Sólidos totales (%)", 12.0, 0.1], ["ph", "pH", 6.7, 0.01]];

async function vLeche() {
  const d = await api("/leche/recepciones");
  const provs = catalogos.proveedores.filter((p) => p.tipo === "leche").map((p) => `<option value="${p.id}">${esc(p.nombre)}</option>`).join("");
  const lim = (k) => { const l = d.limites[k]; return l.max === null ? `≥ ${num(l.min, 2)}` : `${num(l.min, 3)}–${num(l.max, 3)}`; };
  vista.innerHTML = `
    <h1>Recepción de leche por cantina</h1>
    <p class="sub">Cada cantina se analiza antes de mezclarla (Decreto 616 de 2006). Solo la leche aceptada entra al tanque y queda como un lote ligado al proveedor, al tanque y a sus cantinas. El lote 1 se carga desde TK-101 y el lote 2 desde TK-102.</p>
    ${puede("inventario_recibir") ? `
    <section class="panel"><h2>Registrar recepción</h2>
      <form id="f">
        <div class="fila">
          <label>Proveedor <select name="proveedor">${provs}</select></label>
          <label>Tanque <select name="tanque">${Object.entries(d.tanques).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>
          <label>Cantinas <input class="corto" type="number" id="ncant" min="1" max="30" value="14"></label>
        </div>
        <div class="tabla" style="margin-top:10px"><table><thead><tr><th>N.º</th><th>Litros</th>
          ${CAMPOS_CANTINA.map(([k, t]) => `<th>${esc(t)}<div class="nota">${lim(k)}</div></th>`).join("")}
          <th>Alcohol negativo</th><th>Sin antibióticos</th></tr></thead><tbody id="cant"></tbody></table></div>
        <div class="acciones"><button>Registrar análisis y recibir</button></div>
      </form></section>` : ""}
    <section class="panel"><h2>Recepciones recientes</h2><div id="lista"></div></section>`;
  const filas = (n) => Array.from({ length: n }, (_, i) => `<tr><td>${i + 1}</td>
    <td><input class="mini" name="litros" type="number" step="0.1" min="0" max="50" value="40"></td>
    ${CAMPOS_CANTINA.map(([k, , v, paso]) => `<td><input class="mini" name="${k}" type="number" step="${paso}" value="${v}" required></td>`).join("")}
    <td><input type="checkbox" name="alcohol" checked></td><td><input type="checkbox" name="antib" checked></td></tr>`).join("");
  if ($("#cant")) {
    $("#cant").innerHTML = filas(14);
    $("#ncant").addEventListener("change", (e) => ($("#cant").innerHTML = filas(Math.max(1, Math.min(30, Number(e.target.value))))));
    $("#f").addEventListener("submit", (e) => {
      e.preventDefault();
      const cantinas = [...$("#cant").querySelectorAll("tr")].map((tr, i) => {
        const v = (n) => Number(tr.querySelector(`[name=${n}]`).value);
        return { numero: i + 1, litros: v("litros"), acidez: v("acidez"), densidad: v("densidad"), grasa: v("grasa"),
          solidos_totales: v("solidos_totales"), ph: v("ph"), alcohol_negativo: tr.querySelector("[name=alcohol]").checked,
          antibioticos_negativo: tr.querySelector("[name=antib]").checked };
      });
      const f = new FormData(e.target);
      hacer(() => api("/leche/recepciones", { method: "POST", body: { proveedor_id: Number(f.get("proveedor")), tanque: f.get("tanque"), cantinas } }),
        "Recepción registrada");
    });
  }
  $("#lista").innerHTML = tabla([
    { t: "Recepción", f: (r) => `<b>${esc(r.codigo)}</b>` }, { t: "Fecha", f: (r) => fechaHora(r.fecha) },
    { t: "Proveedor", f: (r) => esc(r.proveedor) }, { t: "Tanque", f: (r) => esc(r.tanque) },
    { t: "Cantinas aceptadas", num: 1, f: (r) => `${r.aceptadas} de ${r.cantinas}` },
    { t: "Litros aceptados", num: 1, f: (r) => num(r.litros_aceptados) },
    { t: "Rechazadas", f: (r) => r.detalle.filter((c) => !c.aceptada).map((c) => `<span class="no">N.º ${c.numero}</span>: ${esc(c.motivo)}`).join("<br>") || "—" },
    { t: "Lote de leche", f: (r) => esc(r.lote || "—") }], d.recepciones);
}

async function vCompras() {
  const [ocs, req] = await Promise.all([api("/compras/ordenes"), api("/compras/requerimiento")]);
  const faltan = req.filter((r) => r.comprar > 0);
  vista.innerHTML = `
    <h1>Compras</h1>
    <p class="sub">Las órdenes de compra cubren lo que falta para las órdenes programadas, descontando el inventario aprobado y lo que ya está en camino. La leche no se compra por orden: llega cada mañana y se recibe por cantina.</p>
    <section class="panel"><h2>Faltantes para lo programado</h2>${tabla([
      { t: "Insumo", f: (r) => esc(r.nombre) }, { t: "Requerido", num: 1, f: (r) => `${num(r.requerido, 2)} ${esc(r.unidad)}` },
      { t: "Disponible", num: 1, f: (r) => num(r.disponible, 2) }, { t: "En compra", num: 1, f: (r) => num(r.en_compra, 2) },
      { t: "Comprar", num: 1, f: (r) => `<b class="no">${num(r.comprar, 2)}</b>` }], faltan)}
      ${puede("compras") && faltan.some((r) => r.codigo !== "LECHE") ? `<div class="acciones"><button id="gen">Generar órdenes de compra</button></div>` : ""}</section>
    <section class="panel"><h2>Órdenes de compra</h2><div id="lista"></div></section>`;
  $("#lista").innerHTML = ocs.length ? ocs.map((oc) => `
    <div class="oc"><p><b>${esc(oc.codigo)}</b> ${estado(oc.estado)} · ${esc(oc.proveedor)} · entrega ${fecha(oc.fecha_entrega)} · ${cop(oc.valor)}
      ${oc.estado === "abierta" && puede("inventario_recibir") ? `<button class="sec" data-recibir="${oc.id}">Recibir</button>` : ""}
      ${oc.estado === "abierta" && puede("compras") ? `<button class="sec" data-anular="${oc.id}">Anular</button>` : ""}</p>
      ${tabla([{ t: "Material", f: (l) => esc(l.nombre) }, { t: "Cantidad", num: 1, f: (l) => `${num(l.cantidad, l.unidad === "und" ? 0 : 1)} ${esc(l.unidad)}` },
        { t: "Costo", num: 1, f: (l) => cop(l.cantidad * l.costo_unitario) }, { t: "Lote recibido", f: (l) => esc(l.lote || "—") }], oc.lineas)}</div>`).join("")
    : `<p class="vacio">Sin órdenes de compra.</p>`;
  $("#gen")?.addEventListener("click", () => hacer(() => api("/compras/ordenes/generar", { method: "POST" }), "Órdenes de compra creadas"));
  vista.querySelectorAll("[data-recibir]").forEach((b) => b.addEventListener("click", () =>
    hacer(() => api(`/compras/ordenes/${b.dataset.recibir}/recibir`, { method: "POST" }), "Mercancía recibida: lotes en inventario")));
  vista.querySelectorAll("[data-anular]").forEach((b) => b.addEventListener("click", () => {
    const motivo = prompt("Motivo de la anulación:");
    if (motivo) hacer(() => api(`/compras/ordenes/${b.dataset.anular}/anular`, { method: "POST", body: { motivo } }), "Orden anulada");
  }));
}

async function vReportes(params = "") {
  const r = await api(`/reportes/produccion?${params}`);
  vista.innerHTML = `
    <h1>Reportes de producción</h1>
    <form id="f" class="fila" style="margin-bottom:16px">
      <label>Desde <input type="date" name="desde" value="${esc(r.desde)}"></label>
      <label>Hasta <input type="date" name="hasta" value="${esc(r.hasta)}"></label>
      <button class="sec">Actualizar</button>
    </form>
    <section class="panel"><h2>Producción por turno</h2>
      <p class="nota">Turno A, 7:00–14:00 (envasado del lote 2 del día anterior); turno B, 12:00–19:00 (envasado del lote 1).</p>${tabla([
      { t: "Fecha", f: (x) => fecha(x.fecha) }, { t: "Turno", f: (x) => esc(x.turno) }, { t: "Lotes", f: (x) => x.lotes.map(esc).join(", ") },
      { t: "Llenadas", num: 1, f: (x) => num(x.llenadas) }, { t: "Conformes", num: 1, f: (x) => num(x.conformes) },
      { t: "No conforme", num: 1, f: (x) => pct(x.no_conforme, 2) }, { t: "OEE", num: 1, f: (x) => pct(x.oee) }], r.turnos)}</section>
    <section class="panel"><h2>Producción, ventas y margen por referencia</h2>
      <p class="nota">Margen sobre el costo real de materiales de cada lote; no incluye mano de obra, energía ni gastos fijos.</p>${tabla([
      { t: "Referencia", f: (x) => `<b>${esc(x.referencia)}</b>` }, { t: "Lotes", num: 1, f: (x) => x.lotes },
      { t: "Conformes", num: 1, f: (x) => num(x.conformes) }, { t: "Costo por unidad", num: 1, f: (x) => cop(x.costo_unidad) },
      { t: "Precio", num: 1, f: (x) => cop(x.precio) }, { t: "Margen por unidad", num: 1, f: (x) => cop(x.margen_unidad) },
      { t: "Despachadas", num: 1, f: (x) => num(x.despachadas) }, { t: "Ventas", num: 1, f: (x) => cop(x.ventas) },
      { t: "Margen de lo vendido", num: 1, f: (x) => cop(x.margen_ventas) }], r.referencias)}</section>
    <div class="dos">
      <section class="panel"><h2>Máquinas de envasado (últimos 30 días)</h2>${tabla([
        { t: "Máquina", f: (x) => esc(x.maquina) }, { t: "Horas", num: 1, f: (x) => num(x.horas_periodo, 1) },
        { t: "Horas acumuladas", num: 1, f: (x) => num(x.horas_total, 1) }, { t: "Paradas", num: 1, f: (x) => x.paradas },
        { t: "MTBF (h)", num: 1, f: (x) => num(x.mtbf_horas, 1) }, { t: "MTTR (min)", num: 1, f: (x) => num(x.mttr_min, 1) }], r.maquinas)}
        <p class="nota">Las horas de operación alimentan el mantenimiento preventivo de EMP-401 y LL-402.</p></section>
      <section class="panel"><h2>Producto terminado liberado</h2>${tabla([
        { t: "Referencia", f: (x) => esc(x.referencia) }, { t: "Unidades", num: 1, f: (x) => num(x.unidades) },
        { t: "Lotes", num: 1, f: (x) => x.lotes }], r.producto_terminado)}</section>
    </div>`;
  $("#f").addEventListener("submit", (e) => {
    e.preventDefault();
    vReportes(new URLSearchParams(new FormData(e.target)).toString()).catch((err) => aviso(err.message, true));
  });
}

// ------------------------------------------------------------ planta en vivo (datos del SCADA)

const SEVERIDAD = { critical: ["Crítica", "retenido"], high: ["Alta", "retenido"], medium: ["Media", "envasado"], low: ["Baja", "aprobada"] };
const sev = (s) => { const [t, c] = SEVERIDAD[s] || [s, ""]; return `<span class="estado ${c}">${esc(t)}</span>`; };
const RUTA = { bags: "Bolsas (EMP-401)", cups: "Vasos (LL-402)" };
const ESTADO_LOTE = { RUNNING: ["En proceso", "en_proceso"], DONE: ["Meta cumplida", "liberado"], CLOSED: ["Cerrado", "cerrado"] };
const estadoLote = (s) => { const [t, c] = ESTADO_LOTE[s] || [s, ""]; return `<span class="estado ${c}">${esc(t)}</span>`; };

// Gráfica de línea mínima en SVG (sin librerías): OEE del lote del SCADA.
function grafica(serie) {
  if (serie.length < 2) return `<p class="vacio">Todavía no hay suficientes muestras de OEE (el SCADA guarda una cada 30 s).</p>`;
  const W = 640, H = 170, P = 26;
  const t0 = new Date(serie[0].ts).getTime(), t1 = new Date(serie[serie.length - 1].ts).getTime();
  const x = (ts) => P + ((new Date(ts).getTime() - t0) / Math.max(t1 - t0, 1)) * (W - 2 * P);
  const y = (v) => H - P - (Math.min(Math.max(v, 0), 100) / 100) * (H - 2 * P);
  const linea = (k) => serie.map((m) => `${x(m.ts).toFixed(1)},${y(m[k]).toFixed(1)}`).join(" ");
  const ejes = [0, 50, 82, 100].map((v) => `<line x1="${P}" x2="${W - P}" y1="${y(v)}" y2="${y(v)}" class="g-eje${v === 82 ? " meta" : ""}"/><text x="2" y="${y(v) + 4}" class="g-txt">${v}</text>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="grafica" role="img" aria-label="OEE del lote en el tiempo">${ejes}
    <polyline points="${linea("availability")}" class="g-d"/><polyline points="${linea("performance")}" class="g-r"/>
    <polyline points="${linea("quality")}" class="g-c"/><polyline points="${linea("oee")}" class="g-oee"/></svg>
    <p class="leyenda"><i class="g-oee"></i>OEE <i class="g-d"></i>Disponibilidad <i class="g-r"></i>Rendimiento <i class="g-c"></i>Calidad <i class="g-meta"></i>Meta 82 %</p>`;
}

async function vPlanta() {
  const d = await api("/scada/resumen");
  if (!d.disponible) {
    vista.innerHTML = `<h1>Planta en vivo</h1><div class="panel"><p class="vacio">${esc(d.motivo)}</p>
      <p class="nota">En Docker el MES comparte el PostgreSQL del SCADA y esta pantalla muestra sus lotes, OEE, alarmas y señales.</p></div>`;
    return;
  }
  const l = d.lote, o = d.oee;
  const avance = l && l.target_units ? l.units_produced / l.target_units : null;
  vista.innerHTML = `
    <h1>Planta en vivo <span class="estado ${d.en_linea ? "liberado" : "retenido"}">${d.en_linea ? "Gemelo en línea" : "Sin datos recientes"}</span></h1>
    <p class="sub">Datos que el SCADA (Node-RED) guarda en la base compartida. Último dato: ${fechaHora(d.ultimo_dato)} · se actualiza cada 5 s.</p>
    <div class="rejilla">
      <div class="kpi"><div class="t">Lote del SCADA</div><div class="v">${l ? esc(l.recipe || "—") : "—"}</div><div class="n">${l ? `${esc(l.id)} · ${RUTA[l.route] || esc(l.route)}` : "sin lotes"}</div></div>
      <div class="kpi"><div class="t">Avance</div><div class="v">${pct(avance)}</div><div class="n">${l ? `${num(l.units_produced)} de ${num(l.target_units)} · ${num(l.units_packaged)} al final de la banda` : ""}</div></div>
      <div class="kpi"><div class="t">OEE</div><div class="v">${o ? `${num(o.oee, 1)} %` : "—"}</div><div class="n">${o ? `D ${num(o.availability, 1)} · R ${num(o.performance, 1)} · C ${num(o.quality, 1)}` : "sin muestras"}</div></div>
      <div class="kpi"><div class="t">Ritmo</div><div class="v">${o ? num(o.rate_u_min, 1) : "—"}</div><div class="n">unidades por minuto</div></div>
      <div class="kpi"><div class="t">Alarmas activas</div><div class="v">${num(d.alarmas_activas.length)}</div><div class="n">${d.alarmas_activas.filter((a) => !a.acked_at).length} sin reconocer</div></div>
    </div>
    <section class="panel"><h2>OEE del lote ${l ? esc(l.id) : ""} ${l ? estadoLote(l.status) : ""}</h2>${grafica(d.oee_serie)}</section>
    <div class="dos">
      <section class="panel"><h2>Alarmas activas</h2>${tabla([
        { t: "Desde", f: (a) => fechaHora(a.ts) }, { t: "Prioridad", f: (a) => sev(a.severity) },
        { t: "Alarma", f: (a) => esc(a.message) }, { t: "Reconocida", f: (a) => (a.acked_at ? "sí" : `<b class="no">no</b>`) }], d.alarmas_activas)}</section>
      <section class="panel"><h2>Señales del gemelo</h2>${tabla([
        { t: "Señal", f: (s) => esc(s.nombre) }, { t: "Tag", f: (s) => `<code>${esc(s.tag)}</code>` },
        { t: "Valor", num: 1, f: (s) => num(s.value) }, { t: "Hora", f: (s) => fechaHora(s.ts) }], d.senales)}</section>
    </div>
    <div class="dos">
      <section class="panel"><h2>Lotes registrados por el SCADA</h2>${tabla([
        { t: "Lote", f: (b) => esc(b.id) }, { t: "Receta", f: (b) => esc(b.recipe || "—") }, { t: "Estado", f: (b) => estadoLote(b.status) },
        { t: "Meta", num: 1, f: (b) => num(b.target_units) }, { t: "Producidas", num: 1, f: (b) => num(b.units_produced) },
        { t: "Inicio", f: (b) => fechaHora(b.started_at) }], d.lotes)}</section>
      <section class="panel"><h2>Historial de alarmas</h2>${tabla([
        { t: "Hora", f: (a) => fechaHora(a.ts) }, { t: "Prioridad", f: (a) => sev(a.severity) }, { t: "Alarma", f: (a) => esc(a.message) },
        { t: "Normalizada", f: (a) => (a.cleared_at ? fechaHora(a.cleared_at) : `<b class="no">activa</b>`) }], d.alarmas_recientes)}</section>
    </div>`;
  clearTimeout(vPlanta.t);
  vPlanta.t = setTimeout(() => { if (location.hash === "#/planta") vPlanta().catch(() => {}); }, 5000);
}

// ------------------------------------------------------------ enrutador

const RUTAS = [
  [/^#\/tablero$/, vTablero], [/^#\/ordenes$/, vOrdenes], [/^#\/lote\/(.+)$/, vLote],
  [/^#\/recetas$/, vRecetas], [/^#\/receta\/(\d+)$/, vReceta], [/^#\/inventario$/, vInventario],
  [/^#\/pedidos$/, vPedidos], [/^#\/instrumentos$/, vInstrumentos], [/^#\/auditoria$/, vAuditoria],
  [/^#\/planta$/, vPlanta], [/^#\/plan$/, vPlan], [/^#\/leche$/, vLeche], [/^#\/compras$/, vCompras], [/^#\/reportes$/, vReportes],
];

async function enrutar() {
  const hash = location.hash || "#/tablero";
  if (hash === "#/login") return vLogin();
  try {
    if (!usuario) { usuario = await api("/auth/yo"); modo = await api("/auth/modo").catch(() => modo); }
    if (!catalogos) catalogos = await api("/catalogos");
  } catch {
    return vLogin();
  }
  $("#barra").hidden = false;
  document.body.classList.remove("sin-sesion");
  $("#quien").textContent = `${usuario.nombre} · ${usuario.rol_nombre}`;
  document.querySelectorAll("#menu a").forEach((a) => {
    a.classList.toggle("activo", hash === a.getAttribute("href") || hash.startsWith(a.getAttribute("href") + "/"));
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
