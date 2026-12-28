const rolUsuario = localStorage.getItem("rol");

let paginaActualHistorial = 1;
let totalPaginasHistorial = 1;

function cabeceraAuth() {
    return { 'Authorization': 'Bearer ' + token };
}

function escaparAtributo(texto) {
    return String(texto)
        .replace(/&/g, '&amp;')
        .replace(/"/g, '&quot;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
}

function formatoFechaLocal(fecha) {
    const anio = fecha.getFullYear();
    const mes = String(fecha.getMonth() + 1).padStart(2, '0');
    const dia = String(fecha.getDate()).padStart(2, '0');
    return `${anio}-${mes}-${dia}`;
}

function establecerFechasPorDefecto() {
    // decisión 2: el rango por default son los últimos 7 días
    const hoy = new Date();
    const hace7dias = new Date();
    hace7dias.setDate(hoy.getDate() - 7);
    document.getElementById('filtro-desde').value = formatoFechaLocal(hace7dias);
    document.getElementById('filtro-hasta').value = formatoFechaLocal(hoy);
}

function calcularTiempoAdentro(fecha, horaEntrada) {
    const entrada = new Date(`${fecha}T${horaEntrada}`);
    let segundos = Math.floor((Date.now() - entrada.getTime()) / 1000);
    if (segundos < 0) segundos = 0;
    const horas = Math.floor(segundos / 3600);
    const minutos = Math.floor((segundos % 3600) / 60);
    return `${horas}h ${minutos}m`;
}

// --- Personas dentro del SITE (decisión 1: polling cada 30s, sin botón) ---

async function cargarAdentro() {
    const respuesta = await fetch('/visitas/adentro', { headers: cabeceraAuth() });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    const tbody = document.getElementById('tabla-adentro');
    tbody.innerHTML = '';
    for (const v of datos.adentro) {
        const fila = document.createElement('tr');
        fila.innerHTML = `
            <td>${v.id_visita}</td>
            <td>${v.nombre_persona}</td>
            <td>${v.tipo_persona} / ${v.organizacion || '—'}</td>
            <td>${v.nombre_asunto}</td>
            <td>${v.hora_entrada_visita}</td>
            <td>${calcularTiempoAdentro(v.fecha_visita, v.hora_entrada_visita)}</td>
            <td>${v.tipo_entrada_visita}</td>
            <td>${v.operador_entrada}</td>
        `;
        tbody.appendChild(fila);
    }
}

// --- Historial con filtros (decisiones 2, 3, 4) ---

function valoresFiltroHistorial() {
    return {
        desde: document.getElementById('filtro-desde').value,
        hasta: document.getElementById('filtro-hasta').value,
        persona: document.getElementById('filtro-persona').value.trim(),
        tipo_entrada: document.getElementById('filtro-tipo-entrada').value,
        id_asunto: document.getElementById('filtro-asunto').value,
    };
}

function construirQueryHistorial(filtros, extra = {}) {
    const parametros = new URLSearchParams();
    parametros.set('desde', filtros.desde);
    parametros.set('hasta', filtros.hasta);
    if (filtros.persona) parametros.set('persona', filtros.persona);
    if (filtros.tipo_entrada) parametros.set('tipo_entrada', filtros.tipo_entrada);
    if (filtros.id_asunto) parametros.set('id_asunto', filtros.id_asunto);
    for (const [clave, valor] of Object.entries(extra)) parametros.set(clave, valor);
    return parametros.toString();
}

function celdaMotivoManual(motivo, detalle) {
    if (!motivo) return '—';
    return detalle ? `${motivo} (${detalle})` : motivo;
}

function celdaCapturaRetroactiva(v) {
    if (v.id_captura_retroactiva === null || v.id_captura_retroactiva === undefined) return '—';
    if (!v.aviso_captura) return `#${v.id_captura_retroactiva}`;
    return `#${v.id_captura_retroactiva} <span class="aviso-empalme" title="${escaparAtributo(v.aviso_captura)}">⚠</span>`;
}

function renderizarHistorial(visitas) {
    const tbody = document.getElementById('tabla-historial');
    tbody.innerHTML = '';
    for (const v of visitas) {
        const fila = document.createElement('tr');
        fila.innerHTML = `
            <td>${v.id_visita}</td>
            <td>${v.fecha_visita}</td>
            <td>${v.nombre_persona}</td>
            <td>${v.tipo_persona}</td>
            <td>${v.organizacion || '—'}</td>
            <td>${v.nombre_asunto}</td>
            <td>${v.hora_entrada_visita}</td>
            <td>${v.hora_salida_visita || '—'}</td>
            <td>${v.duracion || '—'}</td>
            <td>${v.tipo_entrada_visita}</td>
            <td>${v.tipo_salida_visita || '—'}</td>
            <td>${celdaMotivoManual(v.motivo_manual_entrada_visita, v.detalle_manual_entrada_visita)}</td>
            <td>${celdaMotivoManual(v.motivo_manual_salida_visita, v.detalle_manual_salida_visita)}</td>
            <td>${v.autorizador}</td>
            <td>${v.operador_entrada}</td>
            <td>${v.operador_salida || '—'}</td>
            <td>${v.site}</td>
            <td>${v.registrada_el ? `registrada el ${v.registrada_el}` : '—'}</td>
            <td>${celdaCapturaRetroactiva(v)}</td>
        `;
        tbody.appendChild(fila);
    }
}

async function cargarHistorial(pagina = 1) {
    const mensaje = document.getElementById('mensaje-historial');
    mensaje.textContent = '';
    const filtros = valoresFiltroHistorial();
    const respuesta = await fetch(`/visitas?${construirQueryHistorial(filtros, { pagina })}`, {
        headers: cabeceraAuth(),
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    if (!respuesta.ok) {
        mensaje.textContent = datos.detail || 'Error al cargar el historial';
        return;
    }
    paginaActualHistorial = datos.pagina;
    totalPaginasHistorial = datos.paginas;
    renderizarHistorial(datos.visitas);
    document.getElementById('texto-paginacion').textContent =
        `Página ${datos.pagina} de ${datos.paginas} (${datos.total} visitas)`;
}

// un solo listener para el ⚠: decisión 4 pide la descripción al pasar el
// cursor (title, nativo del navegador) o al hacer clic (este listener)
document.getElementById('tabla-historial').addEventListener('click', (evento) => {
    const span = evento.target.closest('.aviso-empalme');
    if (span) alert(span.title);
});

async function cargarAsuntosFiltro() {
    const respuesta = await fetch('/asuntos', { headers: cabeceraAuth() });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    const select = document.getElementById('filtro-asunto');
    for (const asunto of datos.asuntos) {
        const opcion = document.createElement('option');
        opcion.value = asunto.id_asunto;
        opcion.textContent = asunto.nombre_asunto;
        select.appendChild(opcion);
    }
}

// --- Exportar a Excel (decisión 5: solo admin, lo filtrado completo) ---

async function exportarHistorialExcel() {
    const mensaje = document.getElementById('mensaje-historial');
    mensaje.textContent = '';
    const filtros = valoresFiltroHistorial();
    const respuesta = await fetch(`/visitas/exportar?${construirQueryHistorial(filtros)}`, {
        headers: cabeceraAuth(),
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    if (!respuesta.ok) {
        const datos = await respuesta.json();
        mensaje.textContent = datos.detail || 'No se pudo exportar';
        return;
    }
    const disposicion = respuesta.headers.get('Content-Disposition') || '';
    const coincidencia = disposicion.match(/filename="?([^"]+)"?/);
    const nombreArchivo = coincidencia ? coincidencia[1] : 'bitacora.xlsx';
    const blob = await respuesta.blob();
    const enlace = document.createElement('a');
    enlace.href = URL.createObjectURL(blob);
    enlace.download = nombreArchivo;
    enlace.click();
    URL.revokeObjectURL(enlace.href);
}

// --- Auditoría y reglamento (se mantienen como estaban) ---

async function cargarAuditoria() {
    const respuesta = await fetch('/auditoria', {
        headers: cabeceraAuth(),
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    const tbody = document.getElementById('tabla-auditoria');
    tbody.innerHTML = '';
    for (const a of datos.auditoria) {
        const fila = document.createElement('tr');
        fila.innerHTML = `
            <td>${a.id_auditoria}</td>
            <td>${a.nombre_usuario}</td>
            <td>${a.fecha_auditoria}</td>
            <td>${a.hora_auditoria}</td>
            <td>${a.accion_auditoria}</td>
            <td>${a.tabla_afectada_auditoria}</td>
            <td>${a.id_registro_afectado_auditoria}</td>
        `;
        tbody.appendChild(fila);
    }
}

async function cargarReglamentoVigente() {
    const respuesta = await fetch('/reglamento-vigente', {
        headers: cabeceraAuth(),
    });

    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }

    const datos = await respuesta.json();
    const contenedor = document.getElementById('reglamento-vigente');

    if (!datos.reglamento) {
        contenedor.innerHTML = 'No hay reglamento vigente.';
        return;
    }
    contenedor.innerHTML = `
        <p><strong>Versión:</strong> ${datos.reglamento.nombre_version}</p>
        <p><strong>Ruta PDF:</strong> ${datos.reglamento.ruta_pdf}</p>
    `;
}

const formReglamento = document.getElementById('form-reglamento');
if (formReglamento) {
    formReglamento.addEventListener('submit', async function(event) {
        event.preventDefault();

        const nombreVersion = document.getElementById('nombre-version').value;
        const archivo = document.getElementById('archivo-reglamento').files[0];
        const mensaje = document.getElementById('mensaje-reglamento');

        if (!archivo) {
            mensaje.textContent = 'Selecciona un archivo PDF.';
            return;
        }

        const formData = new FormData();
        formData.append('nombre_version', nombreVersion);
        formData.append('archivo', archivo);

        const respuesta = await fetch('/reglamentos', {
            method: 'POST',
            headers: cabeceraAuth(),
            body: formData
        });
        if (respuesta.status === 401) {
            manejarNoAutorizado();
            return;
        }
        const datos = await respuesta.json();

        if (respuesta.ok) {
            mensaje.textContent = 'Reglamento subido correctamente.';
            document.getElementById('nombre-version').value = '';
            document.getElementById('archivo-reglamento').value = '';
            await cargarReglamentoVigente();
        } else {
            mensaje.textContent = datos.detail || 'Error al subir reglamento.';
        }
    });
}

document.getElementById('form-filtros-historial').addEventListener('submit', (evento) => {
    evento.preventDefault();
    cargarHistorial(1);
});
document.getElementById('boton-pagina-anterior').addEventListener('click', () => {
    if (paginaActualHistorial > 1) cargarHistorial(paginaActualHistorial - 1);
});
document.getElementById('boton-pagina-siguiente').addEventListener('click', () => {
    if (paginaActualHistorial < totalPaginasHistorial) cargarHistorial(paginaActualHistorial + 1);
});
document.getElementById('boton-exportar-excel').addEventListener('click', exportarHistorialExcel);

async function iniciarPanel() {
    establecerFechasPorDefecto();
    if (rolUsuario === 'admin') {
        document.getElementById('boton-exportar-excel').style.display = 'inline-block';
    }
    await cargarAsuntosFiltro();
    await Promise.all([
        cargarAdentro(),
        cargarHistorial(1),
        cargarAuditoria(),
        cargarReglamentoVigente(),
    ]);
    setInterval(cargarAdentro, 30000);
}

iniciarPanel();
