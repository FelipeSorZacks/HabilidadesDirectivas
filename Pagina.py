import pandas as pd
import json
import sys
from pathlib import Path
from datetime import datetime

# 1. CARGAR Y LIMPIAR DATOS
RUTA_CSV = '/content/drive/MyDrive/Habilidades/datos_rendimiento_universidad.csv'
UMBRAL   = 6.0

try:
    # Detectar separador automáticamente
    with open(RUTA_CSV, 'r', encoding='utf-8') as f:
        primera = f.readline()
    sep = '\t' if '\t' in primera else ','

    df = pd.read_csv(RUTA_CSV, sep=sep, encoding='utf-8')
except FileNotFoundError:
    print(f"No se encontró el archivo: {RUTA_CSV}")
    sys.exit(1)

# Limpiar
df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')
df['calificacion'] = pd.to_numeric(df['calificacion'], errors='coerce')
df = df.dropna(subset=['calificacion'])
df['calificacion'] = df['calificacion'].clip(0, 10)
df['estado'] = df['calificacion'].apply(lambda x: 'Reprobado' if x < UMBRAL else 'Aprobado')

print(f"{len(df)} registros cargados")

# 2. CALCULAR ESTADÍSTICAS (LÓGICA DE NEGOCIO)

# KPIs generales
promedio_general   = round(df['calificacion'].mean(), 2)
total_registros    = len(df)
total_estudiantes  = df['id_estudiante'].nunique()
tasa_reprobacion   = round(df['estado'].eq('Reprobado').mean() * 100, 1)

# Reprobación por materia
rep_materia = (
    df.groupby('materia')
    .agg(
        total=('calificacion', 'count'),
        reprobados=('estado', lambda x: (x == 'Reprobado').sum()),
        promedio=('calificacion', 'mean')
    )
    .assign(
        tasa=lambda d: (d['reprobados'] / d['total'] * 100).round(1),
        promedio=lambda d: d['promedio'].round(2)
    )
    .sort_values('tasa', ascending=False)
    .reset_index()
)

# Promedio por carrera
prom_carrera = (
    df.groupby('carrera')
    .agg(
        total=('calificacion', 'count'),
        promedio=('calificacion', 'mean'),
        reprobados=('estado', lambda x: (x == 'Reprobado').sum())
    )
    .assign(
        promedio=lambda d: d['promedio'].round(2),
        tasa_rep=lambda d: (d['reprobados'] / d['total'] * 100).round(1)
    )
    .sort_values('promedio', ascending=False)
    .reset_index()
)

# Tendencia por semestre
tend_semestre = (
    df.groupby('semestre')
    .agg(
        total=('calificacion', 'count'),
        promedio=('calificacion', 'mean'),
        reprobados=('estado', lambda x: (x == 'Reprobado').sum())
    )
    .assign(
        promedio=lambda d: d['promedio'].round(2),
        tasa_rep=lambda d: (d['reprobados'] / d['total'] * 100).round(1)
    )
    .sort_index()
    .reset_index()
)

# Riesgo por estudiante
riesgo_est = (
    df.groupby('id_estudiante')
    .agg(
        carrera=('carrera', 'first'),
        promedio=('calificacion', 'mean'),
        cursadas=('materia', 'count'),
        reprobadas=('estado', lambda x: (x == 'Reprobado').sum()),
        semestre=('semestre', 'max')
    )
    .assign(promedio=lambda d: d['promedio'].round(2))
    .reset_index()
)

def nivel_riesgo(p):
    if p < 5.5:  return 'CRÍTICO'
    if p < 6.0:  return 'ALTO'
    if p < 7.0:  return 'MEDIO'
    return 'BAJO'

riesgo_est['nivel'] = riesgo_est['promedio'].apply(nivel_riesgo)
alumnos_riesgo = riesgo_est[riesgo_est['nivel'].isin(['CRÍTICO', 'ALTO'])].sort_values('promedio')

# Materia con más reprobación (para KPI)
peor_materia     = rep_materia.iloc[0]['materia']
peor_materia_tasa = rep_materia.iloc[0]['tasa']

# Carreras y años únicos (para filtros)
carreras_unicas = sorted(df['carrera'].unique().tolist())
anios_unicos    = sorted(df['año'].unique().tolist(), reverse=True)

print("Estadísticas calculadas")


# 3. SERIALIZAR DATOS PARA EL HTML
datos_json = json.dumps({
    "kpis": {
        "promedio_general":  promedio_general,
        "total_registros":   total_registros,
        "total_estudiantes": total_estudiantes,
        "tasa_reprobacion":  tasa_reprobacion,
        "peor_materia":      peor_materia,
        "peor_materia_tasa": peor_materia_tasa,
        "alumnos_riesgo":    len(alumnos_riesgo)
    },
    "materias":    rep_materia.to_dict(orient='records'),
    "carreras":    prom_carrera.to_dict(orient='records'),
    "semestres":   tend_semestre.to_dict(orient='records'),
    "estudiantes": riesgo_est.to_dict(orient='records'),
    # Registros individuales para que los filtros de carrera Y año funcionen juntos
    "registros":   df[['id_estudiante','carrera','materia','calificacion','semestre','año','estado']].to_dict(orient='records'),
    "carreras_unicas": carreras_unicas,
    "anios_unicos":    anios_unicos,
    "generado":    datetime.now().strftime('%d/%m/%Y %H:%M')
}, ensure_ascii=False, indent=2)


# 4. PLANTILLA HTML
html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>Dashboard Académico</title>
<script src="https://cdn.tailwindcss.com?plugins=forms"></script>
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700&family=DM+Mono:wght@400;500&display=swap" rel="stylesheet"/>
<link href="https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@400,0&display=swap" rel="stylesheet"/>
<style>
  body {{ font-family: 'DM Sans', sans-serif; background: #f1f5f9; }}
  .mono {{ font-family: 'DM Mono', monospace; }}
  .bar-fill {{ transition: width 0.8s cubic-bezier(.4,0,.2,1); }}
  .card {{ background: white; border-radius: 1rem; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,.05); }}
  .badge-critico {{ background:#fef2f2; color:#dc2626; }}
  .badge-alto    {{ background:#fff7ed; color:#ea580c; }}
  .badge-medio   {{ background:#fefce8; color:#ca8a04; }}
  .badge-bajo    {{ background:#f0fdf4; color:#16a34a; }}
</style>
<script>tailwind.config = {{theme:{{extend:{{colors:{{'primary':'#0f172a','accent':'#6366f1','danger':'#ef4444','success':'#22c55e'}}}}}}}}</script>
</head>
<body class="text-slate-700 antialiased min-h-screen">

<!-- DATOS DE PYTHON (solo lectura) -->
<script id="datos-python" type="application/json">
{datos_json}
</script>

<!-- MODAL IMPORTAR CSV -->
<div id="modal-import" class="hidden fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
  <div class="bg-white rounded-2xl shadow-2xl w-full max-w-md p-6">
    <div class="flex justify-between items-center mb-1">
      <h3 class="font-bold text-slate-900 text-lg">Importar nuevo CSV</h3>
      <button onclick="cerrarModal()" class="text-slate-400 hover:text-slate-700 transition-colors">
        <span class="material-symbols-outlined">close</span>
      </button>
    </div>
    <p class="text-xs text-slate-400 mb-5">Columnas requeridas: <span class="font-semibold text-slate-600">id_estudiante, carrera, materia, calificacion, semestre, año</span></p>

    <div id="drop-zone"
      class="border-2 border-dashed border-slate-200 rounded-xl p-10 text-center cursor-pointer hover:border-indigo-400 hover:bg-indigo-50 transition-all mb-4"
      onclick="document.getElementById('csv-file-input').click()"
      ondragover="event.preventDefault(); this.classList.add('border-indigo-400','bg-indigo-50')"
      ondragleave="this.classList.remove('border-indigo-400','bg-indigo-50')"
      ondrop="handleDrop(event)">
      <span class="material-symbols-outlined text-5xl text-slate-300 block mb-3">upload_file</span>
      <p class="text-sm font-medium text-slate-500">Arrastra tu CSV aquí</p>
      <p class="text-xs text-slate-400 mt-1">o <span class="text-indigo-500 font-semibold">haz clic para seleccionar</span></p>
      <p class="text-[10px] text-slate-300 mt-3">Soporta separador coma ( , ) o tabulación</p>
    </div>
    <input id="csv-file-input" type="file" accept=".csv,.txt" class="hidden" onchange="cargarCSV(this.files[0])">

    <div id="import-msg" class="hidden text-xs text-center py-2 px-3 rounded-lg font-medium"></div>
  </div>
</div>

<div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10">

  <!-- HEADER -->
  <div class="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-10">
    <div>
      <h1 class="text-3xl font-bold text-slate-900 tracking-tight">Dashboard Académico</h1>
      <p id="lbl-fuente" class="text-sm text-slate-400 mt-1 mono">Generado por Python · <span id="lbl-generado"></span></p>
    </div>
    <div class="flex flex-wrap gap-3 items-end">
      <div class="flex flex-col gap-1">
        <label class="text-[10px] font-semibold text-slate-400 uppercase tracking-widest ml-1">Carrera</label>
        <select id="f-carrera" onchange="filtrar()"
          class="form-select text-sm border-slate-200 rounded-lg bg-white min-w-[200px] focus:ring-accent focus:border-accent">
          <option value="">Todas las carreras</option>
        </select>
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-[10px] font-semibold text-slate-400 uppercase tracking-widest ml-1">Año</label>
        <select id="f-anio" onchange="filtrar()"
          class="form-select text-sm border-slate-200 rounded-lg bg-white min-w-[110px] focus:ring-accent focus:border-accent">
          <option value="">Todos</option>
        </select>
      </div>
      <button onclick="abrirModal()"
        class="px-4 py-2 bg-indigo-600 text-white text-sm font-semibold rounded-lg hover:bg-indigo-700 transition-colors flex items-center gap-2 shadow-sm">
        <span class="material-symbols-outlined text-base">upload</span>
        Importar CSV
      </button>
      <button onclick="exportarCSV()"
        class="px-4 py-2 bg-slate-900 text-white text-sm font-semibold rounded-lg hover:bg-slate-700 transition-colors flex items-center gap-2 shadow-sm">
        <span class="material-symbols-outlined text-base">download</span>
        Exportar resumen
      </button>
    </div>
  </div>

  <!-- KPI CARDS -->
  <div class="grid grid-cols-1 sm:grid-cols-3 gap-5 mb-10">
    <div class="card p-6">
      <p class="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-1">Promedio general</p>
      <p id="kpi-prom" class="text-4xl font-bold text-slate-900 mono">—</p>
      <p id="kpi-prom-sub" class="text-xs text-slate-400 mt-2">— registros</p>
    </div>
    <div class="card p-6">
      <p class="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-1">Tasa de reprobación</p>
      <p id="kpi-rep" class="text-4xl font-bold text-red-500 mono">—</p>
      <p id="kpi-rep-sub" class="text-xs text-slate-400 mt-2">—</p>
    </div>
    <div class="card p-6">
      <p class="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-1">Alumnos en riesgo</p>
      <p id="kpi-riesgo" class="text-4xl font-bold text-orange-500 mono">—</p>
      <p class="text-xs text-slate-400 mt-2">Promedio &lt; 6.0</p>
    </div>
  </div>

  <!-- MATERIAS + SEMESTRES -->
  <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">

    <div class="card p-6">
      <h3 class="font-semibold text-slate-900 mb-5">Reprobación por materia</h3>
      <div id="chart-materias" class="space-y-4"></div>
    </div>

    <div class="card p-6">
      <h3 class="font-semibold text-slate-900 mb-5">Tendencia por semestre</h3>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="text-[10px] font-bold uppercase tracking-widest text-slate-400 border-b border-slate-100">
              <th class="pb-3 text-left">Semestre</th>
              <th class="pb-3 text-right">Promedio</th>
              <th class="pb-3 text-right">Reprobados</th>
              <th class="pb-3 text-right">Tasa</th>
            </tr>
          </thead>
          <tbody id="tabla-semestres" class="divide-y divide-slate-50"></tbody>
        </table>
      </div>
    </div>

  </div>

  <!-- CARRERAS + TABLA RIESGO -->
  <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">

    <div class="card p-6 lg:col-span-1">
      <h3 class="font-semibold text-slate-900 mb-5">Promedio por carrera</h3>
      <div id="chart-carreras" class="space-y-4"></div>
    </div>

    <div class="card overflow-hidden lg:col-span-2 flex flex-col">
      <div class="p-6 border-b border-slate-100 flex justify-between items-center">
        <div>
          <h3 class="font-semibold text-slate-900">Alumnos en riesgo</h3>
          <p class="text-xs text-slate-400">Promedio individual menor a 6.0</p>
        </div>
        <span class="px-2 py-1 bg-red-50 text-red-600 text-[10px] font-bold rounded-md uppercase tracking-wider">Acción requerida</span>
      </div>
      <div class="overflow-x-auto flex-1">
        <table class="w-full text-left text-sm">
          <thead class="bg-slate-50 text-[10px] font-bold uppercase tracking-widest text-slate-400">
            <tr>
              <th class="px-5 py-3">ID</th>
              <th class="px-5 py-3">Carrera</th>
              <th class="px-5 py-3 text-center">Promedio</th>
              <th class="px-5 py-3 text-center">Reprobadas</th>
              <th class="px-5 py-3 text-center">Nivel</th>
            </tr>
          </thead>
          <tbody id="tabla-riesgo" class="divide-y divide-slate-50"></tbody>
        </table>
      </div>
    </div>

  </div>

</div>

<script>
// ── Datos calculados por Python (solo lectura) ────────────────
const D = JSON.parse(document.getElementById('datos-python').textContent);

// ── Modal ─────────────────────────────────────────────────────
function abrirModal()  {{ document.getElementById('modal-import').classList.remove('hidden'); }}
function cerrarModal() {{
    document.getElementById('modal-import').classList.add('hidden');
    document.getElementById('import-msg').classList.add('hidden');
    document.getElementById('csv-file-input').value = '';
}}

// ── Drag & drop ───────────────────────────────────────────────
function handleDrop(e) {{
    e.preventDefault();
    document.getElementById('drop-zone').classList.remove('border-indigo-400','bg-indigo-50');
    const file = e.dataTransfer.files[0];
    if (file) cargarCSV(file);
}}

// ── Parsear CSV en el navegador ───────────────────────────────
function parsearCSV(texto) {{
    const lineas = texto.trim().split('\\n');
    const sep = lineas[0].includes('\\t') ? '\\t' : ',';
    const headers = lineas[0].split(sep).map(h => h.trim().toLowerCase().replace(/\\s+/g,'_').replace(/[áa]/g,'a').replace(/[ñ]/g,'n'));

    const registros = [];
    for (let i = 1; i < lineas.length; i++) {{
        const vals = lineas[i].split(sep);
        if (vals.length < headers.length) continue;
        const obj = {{}};
        headers.forEach((h, idx) => obj[h] = (vals[idx] || '').trim());
        obj.calificacion = parseFloat(obj.calificacion);
        obj.semestre     = parseInt(obj.semestre);
        obj.ano          = parseInt(obj.ano || obj['a\xf1o'] || obj.year || '');
        // normalizar nombre del campo año
        obj['año']       = obj.ano;
        obj.estado       = obj.calificacion < 6 ? 'Reprobado' : 'Aprobado';
        if (!isNaN(obj.calificacion)) registros.push(obj);
    }}
    return registros;
}}

// ── Cargar CSV desde el input ─────────────────────────────────
function cargarCSV(file) {{
    if (!file) return;
    const reader = new FileReader();
    reader.onload = e => {{
        try {{
            const registros = parsearCSV(e.target.result);
            if (registros.length === 0) throw new Error('Sin datos válidos');

            // Reemplazar registros en D
            D.registros = registros;

            // Recalcular carreras y años únicos para los filtros
            D.carreras_unicas = [...new Set(registros.map(r => r.carrera))].sort();
            D.anios_unicos    = [...new Set(registros.map(r => r['año']))].filter(Boolean).sort((a,b) => b - a);
            D.generado        = new Date().toLocaleString('es-MX', {{hour12:false}}).replace(',','');

            // Repoblar selectores
            poblarFiltros();

            // Actualizar etiqueta de fuente
            document.getElementById('lbl-generado').textContent = D.generado;
            document.getElementById('lbl-fuente').innerHTML =
                `CSV importado: <span class="font-semibold text-slate-600">${{file.name}}</span> · ${{registros.length}} registros`;

            mostrarMsg(`${{registros.length}} registros cargados correctamente`, 'green');
            setTimeout(cerrarModal, 1400);
            filtrar();
        }} catch(err) {{
            mostrarMsg('Error al leer el CSV. Verifica columnas y formato.', 'red');
        }}
    }};
    reader.readAsText(file, 'UTF-8');
}}

function mostrarMsg(txt, color) {{
    const el = document.getElementById('import-msg');
    el.classList.remove('hidden','bg-green-50','text-green-700','bg-red-50','text-red-700');
    el.classList.add(color === 'green' ? 'bg-green-50' : 'bg-red-50',
                     color === 'green' ? 'text-green-700' : 'text-red-700');
    el.textContent = txt;
}}

// ── Poblar selectores ─────────────────────────────────────────
function poblarFiltros() {{
    const selC = document.getElementById('f-carrera');
    const selA = document.getElementById('f-anio');
    selC.innerHTML = '<option value="">Todas las carreras</option>';
    selA.innerHTML = '<option value="">Todos</option>';
    D.carreras_unicas.forEach(c => {{
        const o = document.createElement('option'); o.value = c; o.textContent = c; selC.appendChild(o);
    }});
    D.anios_unicos.forEach(a => {{
        const o = document.createElement('option'); o.value = a; o.textContent = a; selA.appendChild(o);
    }});
}}

// ── Datos calculados por Python (solo lectura) ────────────────

// ── Helpers de agrupación (equivalentes al groupby de Python) ─
function agrupar(arr, campo) {{
    return arr.reduce((acc, r) => {{
        const k = r[campo];
        if (!acc[k]) acc[k] = [];
        acc[k].push(r);
        return acc;
    }}, {{}});
}}

function promedio(arr) {{
    return arr.length ? arr.reduce((s, r) => s + r.calificacion, 0) / arr.length : 0;
}}

function tasaRep(arr) {{
    return arr.length ? (arr.filter(r => r.estado === 'Reprobado').length / arr.length * 100) : 0;
}}

function nivelRiesgo(p) {{
    if (p < 5.5) return 'CRÍTICO';
    if (p < 6.0) return 'ALTO';
    if (p < 7.0) return 'MEDIO';
    return 'BAJO';
}}

// ── Filtrar registros raw y recalcular todo ───────────────────
function filtrar() {{
    const carrera = document.getElementById('f-carrera').value;
    const anio    = document.getElementById('f-anio').value;

    // Aplicar ambos filtros sobre los registros individuales
    const regs = D.registros.filter(r =>
        (carrera === '' || r.carrera === carrera) &&
        (anio    === '' || String(r['año']) === String(anio))
    );

    if (regs.length === 0) {{
        ['kpi-prom','kpi-rep','kpi-riesgo'].forEach(id => document.getElementById(id).textContent = '—');
        document.getElementById('kpi-prom-sub').textContent = '0 registros';
        document.getElementById('kpi-rep-sub').textContent  = '—';
        document.getElementById('chart-materias').innerHTML  = '<p class="text-sm text-slate-400 py-4 text-center">Sin datos para este filtro</p>';
        document.getElementById('chart-carreras').innerHTML  = '<p class="text-sm text-slate-400 py-4 text-center">Sin datos para este filtro</p>';
        document.getElementById('tabla-semestres').innerHTML = '<tr><td colspan="4" class="py-6 text-center text-slate-400">Sin datos</td></tr>';
        document.getElementById('tabla-riesgo').innerHTML    = '<tr><td colspan="5" class="px-5 py-8 text-center text-slate-400">Sin datos para este filtro</td></tr>';
        return;
    }}

    // ── KPIs recalculados ────────────────────────────────────
    const promGen  = promedio(regs).toFixed(2);
    const tasaGeneral = tasaRep(regs).toFixed(1);

    // Materia con más reprobación en el filtro actual
    const grpMat = agrupar(regs, 'materia');
    let peorMat = '', peorTasa = 0;
    Object.entries(grpMat).forEach(([mat, rows]) => {{
        const t = tasaRep(rows);
        if (t > peorTasa) {{ peorTasa = t; peorMat = mat; }}
    }});

    // Estudiantes en riesgo en el filtro actual
    const grpEst = agrupar(regs, 'id_estudiante');
    const estResumen = Object.entries(grpEst).map(([id, rows]) => {{
        const p = promedio(rows);
        return {{
            id_estudiante: id,
            carrera: rows[0].carrera,
            promedio: p.toFixed(2),
            cursadas: rows.length,
            reprobadas: rows.filter(r => r.estado === 'Reprobado').length,
            nivel: nivelRiesgo(p)
        }};
    }});
    const enRiesgo = estResumen.filter(e => e.nivel === 'CRÍTICO' || e.nivel === 'ALTO').length;

    document.getElementById('kpi-prom').textContent     = promGen;
    document.getElementById('kpi-prom-sub').textContent  = `${{regs.length}} registros · ${{Object.keys(grpEst).length}} estudiantes`;
    document.getElementById('kpi-rep').textContent      = tasaGeneral + '%';
    document.getElementById('kpi-rep-sub').textContent   = peorMat ? `Más alta: ${{peorMat}} (${{peorTasa.toFixed(0)}}%)` : '—';
    document.getElementById('kpi-riesgo').textContent   = String(enRiesgo).padStart(2, '0');

    // ── Materias ─────────────────────────────────────────────
    const materias = Object.entries(grpMat).map(([mat, rows]) => ({{
        materia: mat,
        total: rows.length,
        reprobados: rows.filter(r => r.estado === 'Reprobado').length,
        tasa: tasaRep(rows).toFixed(1),
        promedio: promedio(rows).toFixed(2)
    }})).sort((a, b) => b.tasa - a.tasa);

    const elMat = document.getElementById('chart-materias');
    elMat.innerHTML = materias.slice(0, 8).map(m => {{
        const color = m.tasa >= 30 ? 'bg-red-400' : m.tasa >= 20 ? 'bg-orange-400' : 'bg-amber-300';
        return `
        <div>
          <div class="flex justify-between text-xs font-medium mb-1">
            <span class="text-slate-600">${{m.materia}}</span>
            <span class="mono font-bold text-slate-800">${{m.tasa}}%</span>
          </div>
          <div class="w-full bg-slate-100 h-2 rounded-full overflow-hidden">
            <div class="${{color}} bar-fill h-full rounded-full" style="width:${{m.tasa}}%"></div>
          </div>
        </div>`;
    }}).join('');

    // ── Carreras ─────────────────────────────────────────────
    const grpCar = agrupar(regs, 'carrera');
    const carreras = Object.entries(grpCar).map(([car, rows]) => ({{
        carrera: car,
        total: rows.length,
        promedio: promedio(rows).toFixed(2),
        reprobados: rows.filter(r => r.estado === 'Reprobado').length,
        tasa_rep: tasaRep(rows).toFixed(1)
    }})).sort((a, b) => b.promedio - a.promedio);

    const maxProm = Math.max(...carreras.map(c => parseFloat(c.promedio)));
    const elCar = document.getElementById('chart-carreras');
    elCar.innerHTML = carreras.map(c => `
    <div>
      <div class="flex justify-between text-xs font-medium mb-1">
        <span class="text-slate-600">${{c.carrera}}</span>
        <span class="mono font-bold text-slate-800">${{c.promedio}}</span>
      </div>
      <div class="w-full bg-slate-100 h-7 rounded-lg overflow-hidden">
        <div class="bg-indigo-500 bar-fill h-full rounded-lg opacity-80"
             style="width:${{(parseFloat(c.promedio)/maxProm*100).toFixed(1)}}%"></div>
      </div>
    </div>`).join('');

    // ── Semestres ─────────────────────────────────────────────
    const grpSem = agrupar(regs, 'semestre');
    const semestres = Object.entries(grpSem).map(([sem, rows]) => ({{
        semestre: parseInt(sem),
        total: rows.length,
        promedio: promedio(rows).toFixed(2),
        reprobados: rows.filter(r => r.estado === 'Reprobado').length,
        tasa_rep: tasaRep(rows).toFixed(1)
    }})).sort((a, b) => a.semestre - b.semestre);

    const tbodySem = document.getElementById('tabla-semestres');
    tbodySem.innerHTML = semestres.map(s => {{
        const color = s.tasa_rep >= 30 ? 'text-red-500' : s.tasa_rep >= 20 ? 'text-orange-500' : 'text-green-600';
        return `
        <tr class="hover:bg-slate-50 transition-colors">
          <td class="py-3 font-medium text-slate-800">Semestre ${{s.semestre}}</td>
          <td class="py-3 text-right mono font-bold text-slate-900">${{s.promedio}}</td>
          <td class="py-3 text-right text-slate-500">${{s.reprobados}}</td>
          <td class="py-3 text-right mono font-semibold ${{color}}">${{s.tasa_rep}}%</td>
        </tr>`;
    }}).join('');

    // ── Tabla riesgo ──────────────────────────────────────────
    const riesgosos = estResumen
        .filter(e => e.nivel === 'CRÍTICO' || e.nivel === 'ALTO')
        .sort((a, b) => parseFloat(a.promedio) - parseFloat(b.promedio));

    const tbodyRiesgo = document.getElementById('tabla-riesgo');
    tbodyRiesgo.innerHTML = riesgosos.length === 0
        ? `<tr><td colspan="5" class="px-5 py-8 text-center text-slate-400">Sin alumnos en riesgo con este filtro</td></tr>`
        : riesgosos.map(e => `
        <tr class="hover:bg-slate-50 transition-colors">
          <td class="px-5 py-3 font-semibold text-slate-900 mono">#${{e.id_estudiante}}</td>
          <td class="px-5 py-3 text-slate-600">${{e.carrera}}</td>
          <td class="px-5 py-3 text-center font-bold text-red-500 mono">${{e.promedio}}</td>
          <td class="px-5 py-3 text-center text-slate-600">${{e.reprobadas}} / ${{e.cursadas}}</td>
          <td class="px-5 py-3 text-center">
            <span class="px-2 py-0.5 rounded-md text-[10px] font-bold badge-${{e.nivel.toLowerCase()}}">${{e.nivel}}</span>
          </td>
        </tr>`).join('');

    // Guardar estado actual para exportar
    window._estadoActual = {{ materias, carreras, semestres, estResumen, promGen, tasaGeneral, enRiesgo, totalRegs: regs.length }};
}}

// ── Exportar resumen CSV del filtro activo ────────────────────
function exportarCSV() {{
    const s = window._estadoActual;
    if (!s) {{ alert('Espera a que carguen los datos'); return; }}

    let csv = '\\uFEFF';
    const carrera = document.getElementById('f-carrera').value || 'Todas';
    const anio    = document.getElementById('f-anio').value    || 'TodosLosAnios';

    csv += 'RESUMEN GENERAL\\n';
    csv += `Filtro carrera,${{carrera}}\\n`;
    csv += `Filtro año,${{anio}}\\n`;
    csv += `Total registros,${{s.totalRegs}}\\n`;
    csv += `Promedio general,${{s.promGen}}\\n`;
    csv += `Tasa reprobación,${{s.tasaGeneral}}%\\n`;
    csv += `Alumnos en riesgo,${{s.enRiesgo}}\\n\\n`;

    csv += 'REPROBACION POR MATERIA\\n';
    csv += 'Materia,Total,Reprobados,Tasa %,Promedio\\n';
    s.materias.forEach(m => csv += `${{m.materia}},${{m.total}},${{m.reprobados}},${{m.tasa}}%,${{m.promedio}}\\n`);
    csv += '\\n';

    csv += 'PROMEDIO POR CARRERA\\n';
    csv += 'Carrera,Total,Promedio,Reprobados,Tasa %\\n';
    s.carreras.forEach(c => csv += `${{c.carrera}},${{c.total}},${{c.promedio}},${{c.reprobados}},${{c.tasa_rep}}%\\n`);
    csv += '\\n';

    csv += 'TENDENCIA POR SEMESTRE\\n';
    csv += 'Semestre,Total,Promedio,Reprobados,Tasa %\\n';
    s.semestres.forEach(sem => csv += `${{sem.semestre}},${{sem.total}},${{sem.promedio}},${{sem.reprobados}},${{sem.tasa_rep}}%\\n`);
    csv += '\\n';

    csv += 'ALUMNOS EN RIESGO\\n';
    csv += 'ID,Carrera,Promedio,Cursadas,Reprobadas,Nivel\\n';
    s.estResumen
      .filter(e => e.nivel === 'CRÍTICO' || e.nivel === 'ALTO')
      .sort((a, b) => parseFloat(a.promedio) - parseFloat(b.promedio))
      .forEach(e => csv += `${{e.id_estudiante}},${{e.carrera}},${{e.promedio}},${{e.cursadas}},${{e.reprobadas}},${{e.nivel}}\\n`);

    const blob = new Blob([csv], {{type: 'text/csv;charset=utf-8;'}});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `resumen_${{carrera}}_${{anio}}_${{D.generado.replace(/[/:]/g,'-').replace(' ','_')}}.csv`;
    a.click();
}}

// ── Inicializar ───────────────────────────────────────────────
document.getElementById('lbl-generado').textContent = D.generado;
poblarFiltros();
filtrar();
</script>
</body>
</html>"""

# 5. GUARDAR HTML
ruta_salida = Path('dashboard_academico.html')
ruta_salida.write_text(html, encoding='utf-8')
print(f"Dashboard generado: {ruta_salida.resolve()}")

try:
    from google.colab import files
    files.download(str(ruta_salida))
    print("Descarga iniciada en el navegador")
except ImportError:
    print("Abre el archivo HTML en tu navegador")
