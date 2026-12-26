const rolActual = localStorage.getItem('rol');
let personasCache = [];
let visitasAbiertasCache = [];
let visitasParaCorreccionCache = [];

// --- Arranque: una sola página, vista según el rol (decisión 1) ---
async function iniciar() {
    if (rolActual === 'operador') {
        document.getElementById('seccion-operador').style.display = 'block';
        await Promise.all([
            cargarPersonasVC(), cargarAsuntosVC(), cargarOperadoresAtendio(),
            cargarMotivosRetroactiva(), cargarPersonasAdentro(), cargarVisitasParaCorreccion(),
        ]);
        await cargarMisCapturas();
    } else if (rolActual === 'admin') {
        document.getElementById('seccion-admin').style.display = 'block';
        await cargarPendientesAdmin();
        await cargarHistorialAdmin();
    }
}

function cabeceraAuth() {
    return { 'Authorization': 'Bearer ' + token };
}

async function obtenerJSON(url) {
    const respuesta = await fetch(url, { headers: cabeceraAuth() });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        throw new Error('401');
    }
    return respuesta.json();
}

// --- Catálogos para el formulario del operador ---

async function cargarPersonasVC() {
    const datos = await obtenerJSON('/personas');
    personasCache = datos.personas;
    renderizarPersonasVC(personasCache);
}

function renderizarPersonasVC(lista) {
    const select = document.getElementById('vc-persona');
    select.innerHTML = '<option value="">-- Elige a la persona --</option>';
    for (const persona of lista) {
        const opcion = document.createElement('option');
        opcion.value = persona.id_persona;
        opcion.textContent = `${persona.nombre_persona} (${persona.organizacion || persona.tipo_persona})`;
        select.appendChild(opcion);
    }
}

function filtrarPersonasVC() {
    const texto = document.getElementById('vc-buscar-persona').value.trim().toLowerCase();
    renderizarPersonasVC(personasCache.filter(p => p.nombre_persona.toLowerCase().includes(texto)));
}

async function cargarAsuntosVC() {
    const datos = await obtenerJSON('/asuntos');
    const select = document.getElementById('vc-asunto');
    select.innerHTML = '<option value="">-- Elige el asunto --</option>';
    for (const asunto of datos.asuntos) {
        const opcion = document.createElement('option');
        opcion.value = asunto.id_asunto;
        opcion.textContent = asunto.nombre_asunto;
        select.appendChild(opcion);
    }
}

async function cargarOperadoresAtendio() {
    const datos = await obtenerJSON('/usuarios');
    const operadores = datos.usuarios.filter(u => u.rol_usuario === 'operador');
    for (const idSelect of ['vc-atendio', 'cierre-atendio']) {
        const select = document.getElementById(idSelect);
        select.innerHTML = '<option value="">-- Elige quién atendió --</option>';
        for (const operador of operadores) {
            const opcion = document.createElement('option');
            opcion.value = operador.id_usuario;
            opcion.textContent = operador.nombre_usuario;
            select.appendChild(opcion);
        }
    }
}

async function cargarMotivosRetroactiva() {
    const datos = await obtenerJSON('/motivos-retroactiva');
    for (const select of document.querySelectorAll('.select-motivo-retroactiva')) {
        select.innerHTML = '<option value="">-- Elige el motivo --</option>';
        for (const motivo of datos.motivos) {
            const opcion = document.createElement('option');
            opcion.value = motivo;
            opcion.textContent = motivo;
            select.appendChild(opcion);
        }
    }
}

async function cargarPersonasAdentro() {
    const datos = await obtenerJSON('/adentro');
    visitasAbiertasCache = datos.adentro;
    const select = document.getElementById('cierre-visita');
    select.innerHTML = '<option value="">-- Elige a la persona --</option>';
    for (const visita of visitasAbiertasCache) {
        const opcion = document.createElement('option');
        opcion.value = visita.id_visita;
        opcion.textContent = `${visita.nombre_persona} (entró ${visita.fecha_visita} ${visita.hora_entrada_visita})`;
        select.appendChild(opcion);
    }
}

function diasDesde(fecha) {
    const unDia = 24 * 60 * 60 * 1000;
    const hoy = new Date();
    const otraFecha = new Date(fecha + 'T00:00:00');
    return Math.round((hoy.setHours(0, 0, 0, 0) - otraFecha.getTime()) / unDia);
}

async function cargarVisitasParaCorreccion() {
    // decisión 6c: solo entradas manuales (el servidor es quien de verdad
    // valida que el motivo haya sido "Entró durante caída del sistema";
    // GET /visitas no expone el motivo, así que aquí solo se preselecciona
    // por tipo + plazo — una elección que no califique la rechaza el
    // servidor con un mensaje claro).
    const datos = await obtenerJSON('/visitas');
    visitasParaCorreccionCache = datos.visitas.filter(
        v => v.tipo_entrada_visita === 'manual' && diasDesde(v.fecha_visita) <= 7
    );
    const select = document.getElementById('correccion-visita');
    select.innerHTML = '<option value="">-- Elige la visita --</option>';
    for (const visita of visitasParaCorreccionCache) {
        const opcion = document.createElement('option');
        opcion.value = visita.id_visita;
        opcion.textContent = `${visita.nombre_persona} — ${visita.fecha_visita} ${visita.hora_entrada_visita}`;
        select.appendChild(opcion);
    }
}

function mostrarHoraActualCorreccion() {
    const idVisita = document.getElementById('correccion-visita').value;
    const parrafo = document.getElementById('correccion-hora-actual');
    const visita = visitasParaCorreccionCache.find(v => String(v.id_visita) === idVisita);
    parrafo.textContent = visita ? `Hora registrada actualmente: ${visita.fecha_visita} ${visita.hora_entrada_visita}` : '';
}

// --- Mostrar el formulario según el tipo elegido (decisión: tres tipos) ---
function mostrarFormularioSegunTipo() {
    const tipo = document.getElementById('select-tipo-captura').value;
    document.getElementById('form-visita-completa').style.display = tipo === 'visita_completa' ? 'block' : 'none';
    document.getElementById('form-cierre').style.display = tipo === 'cierre' ? 'block' : 'none';
    document.getElementById('form-correccion').style.display = tipo === 'correccion_entrada' ? 'block' : 'none';
    document.getElementById('resultado-captura').textContent = '';
}

// --- Envío de cada tipo de captura ---

function motivoValido(motivo, detalle) {
    if (!motivo) return 'Elige un motivo.';
    if (motivo === 'Otro' && detalle.replace(/\s/g, '').length < 5) {
        return "Con el motivo \"Otro\" el detalle es obligatorio (mínimo 5 caracteres).";
    }
    return null;
}

async function enviarCaptura(formData) {
    const resultado = document.getElementById('resultado-captura');
    const respuesta = await fetch('/capturas-retroactivas', {
        method: 'POST',
        headers: cabeceraAuth(),
        body: formData,
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    if (respuesta.ok) {
        resultado.textContent = `Captura registrada (ID ${datos.id_captura_retroactiva}), pendiente de aprobación.`;
        document.getElementById('select-tipo-captura').value = '';
        mostrarFormularioSegunTipo();
        await Promise.all([cargarPersonasAdentro(), cargarVisitasParaCorreccion(), cargarMisCapturas()]);
    } else {
        resultado.textContent = datos.detail || 'Error al registrar la captura';
    }
}

async function enviarVisitaCompleta() {
    const idPersona = document.getElementById('vc-persona').value;
    const idAsunto = document.getElementById('vc-asunto').value;
    const fecha = document.getElementById('vc-fecha').value;
    const horaEntrada = document.getElementById('vc-hora-entrada').value;
    const horaSalida = document.getElementById('vc-hora-salida').value;
    const idAtendio = document.getElementById('vc-atendio').value;
    const motivo = document.getElementById('vc-motivo').value;
    const detalle = document.getElementById('vc-detalle').value.trim();
    const archivo = document.getElementById('vc-archivo').files[0];
    const resultado = document.getElementById('resultado-captura');

    if (!idPersona || !idAsunto || !fecha || !horaEntrada || !horaSalida || !idAtendio || !archivo) {
        resultado.textContent = 'Completa todos los campos y adjunta la hoja.';
        return;
    }
    const error = motivoValido(motivo, detalle);
    if (error) { resultado.textContent = error; return; }

    const formData = new FormData();
    formData.append('tipo_captura', 'visita_completa');
    formData.append('id_persona', idPersona);
    formData.append('id_asunto', idAsunto);
    formData.append('fecha_visita', fecha);
    formData.append('hora_entrada', horaEntrada);
    formData.append('hora_salida', horaSalida);
    formData.append('id_usuario_atendio', idAtendio);
    formData.append('motivo', motivo);
    formData.append('detalle', detalle);
    formData.append('archivo', archivo);
    await enviarCaptura(formData);
}

async function enviarCierre() {
    const idVisita = document.getElementById('cierre-visita').value;
    const horaSalida = document.getElementById('cierre-hora-salida').value;
    const idAtendio = document.getElementById('cierre-atendio').value;
    const motivo = document.getElementById('cierre-motivo').value;
    const detalle = document.getElementById('cierre-detalle').value.trim();
    const archivo = document.getElementById('cierre-archivo').files[0];
    const resultado = document.getElementById('resultado-captura');

    if (!idVisita || !horaSalida || !idAtendio || !archivo) {
        resultado.textContent = 'Completa todos los campos y adjunta la hoja.';
        return;
    }
    const error = motivoValido(motivo, detalle);
    if (error) { resultado.textContent = error; return; }

    const formData = new FormData();
    formData.append('tipo_captura', 'cierre');
    formData.append('id_visita_a_cerrar', idVisita);
    formData.append('hora_salida', horaSalida);
    formData.append('id_usuario_atendio', idAtendio);
    formData.append('motivo', motivo);
    formData.append('detalle', detalle);
    formData.append('archivo', archivo);
    await enviarCaptura(formData);
}

async function enviarCorreccion() {
    const idVisita = document.getElementById('correccion-visita').value;
    const fecha = document.getElementById('correccion-fecha').value;
    const hora = document.getElementById('correccion-hora').value;
    const motivo = document.getElementById('correccion-motivo').value;
    const detalle = document.getElementById('correccion-detalle').value.trim();
    const archivo = document.getElementById('correccion-archivo').files[0];
    const resultado = document.getElementById('resultado-captura');

    if (!idVisita || !fecha || !hora || !archivo) {
        resultado.textContent = 'Completa todos los campos y adjunta la hoja.';
        return;
    }
    const error = motivoValido(motivo, detalle);
    if (error) { resultado.textContent = error; return; }

    const formData = new FormData();
    formData.append('tipo_captura', 'correccion_entrada');
    formData.append('id_visita_a_corregir', idVisita);
    formData.append('fecha_visita', fecha);
    formData.append('hora_entrada', hora);
    formData.append('motivo', motivo);
    formData.append('detalle', detalle);
    formData.append('archivo', archivo);
    await enviarCaptura(formData);
}

// --- Ver la hoja (protegida: hay que mandar el Authorization a mano) ---
async function verHoja(idCaptura) {
    const respuesta = await fetch(`/capturas-retroactivas/${idCaptura}/hoja`, { headers: cabeceraAuth() });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    if (!respuesta.ok) {
        alert('No se pudo abrir la hoja');
        return;
    }
    const blob = await respuesta.blob();
    window.open(URL.createObjectURL(blob), '_blank');
}

// --- Mis capturas (operador) ---
async function cargarMisCapturas() {
    const datos = await obtenerJSON('/capturas-retroactivas/lista');
    const tbody = document.getElementById('tabla-mis-capturas');
    tbody.innerHTML = '';
    for (const captura of datos.capturas) {
        const fila = document.createElement('tr');
        const fechaHora = captura.fecha_visita ? `${captura.fecha_visita} ${captura.hora_entrada || ''}` : '—';
        fila.innerHTML = `
            <td>${captura.id_captura_retroactiva}</td>
            <td>${captura.tipo_captura}</td>
            <td>${captura.nombre_persona || '—'}</td>
            <td>${fechaHora}</td>
            <td>${captura.estado}</td>
            <td><button type="button" onclick="verHoja(${captura.id_captura_retroactiva})">Ver hoja</button></td>
        `;
        tbody.appendChild(fila);
    }
}

// --- Vista admin ---
async function cargarPendientesAdmin() {
    const datos = await obtenerJSON('/capturas-retroactivas/lista?estado=pendiente');
    const tbody = document.getElementById('tabla-pendientes');
    tbody.innerHTML = '';
    for (const captura of datos.capturas) {
        const fila = document.createElement('tr');
        const fechaHora = captura.fecha_visita ? `${captura.fecha_visita} ${captura.hora_entrada || ''}` : '—';
        fila.innerHTML = `
            <td>${captura.id_captura_retroactiva}</td>
            <td>${captura.tipo_captura}</td>
            <td>${captura.nombre_persona || '—'}</td>
            <td>${fechaHora}</td>
            <td>${captura.nombre_usuario_captura || '—'}</td>
            <td><button type="button" onclick="verHoja(${captura.id_captura_retroactiva})">Ver hoja</button></td>
            <td>
                <button type="button" onclick="aprobarCapturaAdmin(${captura.id_captura_retroactiva})">Aprobar</button>
                <button type="button" onclick="rechazarCapturaAdmin(${captura.id_captura_retroactiva})">Rechazar</button>
            </td>
        `;
        tbody.appendChild(fila);
    }
}

async function cargarHistorialAdmin() {
    const estado = document.getElementById('filtro-historial').value;
    const datos = await obtenerJSON(`/capturas-retroactivas/lista?estado=${estado}`);
    const tbody = document.getElementById('tabla-historial');
    tbody.innerHTML = '';
    for (const captura of datos.capturas) {
        const fila = document.createElement('tr');
        fila.innerHTML = `
            <td>${captura.id_captura_retroactiva}</td>
            <td>${captura.tipo_captura}</td>
            <td>${captura.nombre_persona || '—'}</td>
            <td>${captura.estado}</td>
            <td>${captura.id_usuario_resolucion || '—'}</td>
            <td>${captura.motivo_rechazo || '—'}</td>
        `;
        tbody.appendChild(fila);
    }
}

async function aprobarCapturaAdmin(idCaptura) {
    const respuesta = await fetch(`/capturas-retroactivas/${idCaptura}/aprobar`, {
        method: 'POST',
        headers: cabeceraAuth(),
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    if (respuesta.ok) {
        alert(`Aprobada. Visita #${datos.id_visita}`);
        await Promise.all([cargarPendientesAdmin(), cargarHistorialAdmin()]);
    } else {
        alert(datos.detail || 'No se pudo aprobar');
    }
}

async function rechazarCapturaAdmin(idCaptura) {
    const motivoRechazo = prompt('Motivo del rechazo (mínimo 5 caracteres):');
    if (motivoRechazo === null) return;

    const formData = new FormData();
    formData.append('motivo_rechazo', motivoRechazo);
    const respuesta = await fetch(`/capturas-retroactivas/${idCaptura}/rechazar`, {
        method: 'POST',
        headers: cabeceraAuth(),
        body: formData,
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    if (respuesta.ok) {
        await Promise.all([cargarPendientesAdmin(), cargarHistorialAdmin()]);
    } else {
        alert(datos.detail || 'No se pudo rechazar');
    }
}

document.getElementById('select-tipo-captura').addEventListener('change', mostrarFormularioSegunTipo);
document.getElementById('vc-buscar-persona').addEventListener('input', filtrarPersonasVC);
document.getElementById('correccion-visita').addEventListener('change', mostrarHoraActualCorreccion);

window.enviarVisitaCompleta = enviarVisitaCompleta;
window.enviarCierre = enviarCierre;
window.enviarCorreccion = enviarCorreccion;
window.verHoja = verHoja;
window.aprobarCapturaAdmin = aprobarCapturaAdmin;
window.rechazarCapturaAdmin = rechazarCapturaAdmin;
window.cargarHistorialAdmin = cargarHistorialAdmin;

iniciar();
