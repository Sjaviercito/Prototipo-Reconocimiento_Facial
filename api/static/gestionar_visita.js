let idOperador = null;
let contador = null;
let guardarId = null;
let personasManualCache = [];
async function loginOperador() {
    const pin = document.getElementById('pin').value.trim();
    if (!pin) { alert('Escribe el PIN'); return; }

    const formData = new FormData();
    formData.append('pin', pin);

    const respuesta = await fetch('/gestionar-visita/login-operador', {
        method: 'POST',
        body: formData
    });

    const datos = await respuesta.json();
    if (!respuesta.ok) {
        alert(datos.detail || 'Error en login');
        return;
    }

    // login ok: guardar operador y cambiar de estado
    idOperador = datos.id_operador;
    document.getElementById('nombre-operador').textContent = datos.nombre;
    document.getElementById('seccion-login').style.display = 'none';
    document.getElementById('seccion-fichaje').style.display = 'block';
    await cargarAsuntos();
    iniciarPollingSiHayAsunto();
}

async function cargarAsuntos() {
    const respuesta = await fetch('/asuntos', {
        headers: { 'Authorization': 'Bearer ' + token }
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    if (!respuesta.ok) {
        document.getElementById('aviso-asunto').textContent = 'No se pudo cargar el catálogo de asuntos';
        return;
    }
    const datos = await respuesta.json();
    const select = document.getElementById('select-asunto');
    const valorPrevio = select.value;
    select.innerHTML = '';

    // opción vacía: el operador debe elegir, no se preselecciona ningún asunto real
    const opcionVacia = document.createElement('option');
    opcionVacia.value = '';
    opcionVacia.textContent = 'Selecciona un asunto';
    select.appendChild(opcionVacia);

    for (const item of datos.asuntos) {
        const opcion = document.createElement('option');
        opcion.value = item.id_asunto;
        opcion.textContent = item.nombre_asunto;
        select.appendChild(opcion);
    }
    if (valorPrevio) {
        select.value = valorPrevio;
    }
}

function iniciarPollingSiHayAsunto() {
    const select = document.getElementById('select-asunto');
    const aviso = document.getElementById('aviso-asunto');
    if (!select.value) {
        if (guardarId) {
            clearInterval(guardarId);
            guardarId = null;
        }
        aviso.textContent = 'Selecciona un asunto para empezar a fichar';
        return;
    }
    aviso.textContent = '';
    if (guardarId) { return; } // el polling ya está corriendo
    contador = 5;
    document.getElementById('contador-fichajes').textContent = contador;
    guardarId = setInterval(contadorFichajes, 1000);
}

async function mostrarNuevoAsunto() {
    document.getElementById('form-nuevo-asunto').style.display = 'block';
}

async function agregarAsunto() {
    const nombre = document.getElementById('nuevo-asunto-nombre').value.trim();
    if (!nombre) { alert('Escribe el nombre del asunto'); return; }

    const formData = new FormData();
    formData.append('nombre', nombre);

    const respuesta = await fetch('/asuntos', {
        method: 'POST',
        headers: { 'Authorization': 'Bearer ' + token },
        body: formData
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    if (respuesta.ok) {
        await cargarAsuntos();
        document.getElementById('select-asunto').value = datos.id_asunto;
        document.getElementById('nuevo-asunto-nombre').value = '';
        document.getElementById('form-nuevo-asunto').style.display = 'none';
        iniciarPollingSiHayAsunto();
    } else {
        alert(datos.detail || 'Error al agregar asunto');
    }
}

async function ficharVisitante() {
    const idAsunto = document.getElementById('select-asunto').value;
    const formData = new FormData();
    formData.append('id_operador', idOperador);
    formData.append('id_asunto', idAsunto);

    const respuesta = await fetch('/gestionar-visita/procesar', {
        method: 'POST',
        headers: { 'Authorization': 'Bearer ' + token },
        body: formData
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }

    const datos = await respuesta.json();
    const resultado = document.getElementById('resultado');
    if (!respuesta.ok) {
        if (respuesta.status === 404){
            return
        }
        else{
            if (datos.detail.token){
            window.open(`/ver-qr/${datos.detail.token}`, '_blank')
            return;
        }
        resultado.textContent = datos.detail || 'Error al fichar';
        return;
        } 
    }
    if (datos.tipo === "cooldown"){
        return
    }else{
        resultado.textContent = `${datos.tipo.toUpperCase()}: ${datos.nombre} (visita ${datos.id_visita})`;
    }
    
}
async function cerrarSesion(){
    clearInterval(guardarId)
    const formData = new FormData();
    formData.append('id_operador', idOperador);
    const respuesta = await fetch('/gestionar-visita/logout-operador', {
        method: 'POST',
        headers: {'Authorization': 'Bearer ' + token},
        body: formData
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    if (respuesta.ok) {
        idOperador = null;
        guardarId = null;
        document.getElementById('seccion-fichaje').style.display = 'none';
        document.getElementById('seccion-login').style.display = 'block';
        document.getElementById('pin').value = '';
        // decisión 6: al cerrar sesión se limpia el asunto seleccionado
        document.getElementById('select-asunto').innerHTML = '';
        document.getElementById('form-nuevo-asunto').style.display = 'none';
        document.getElementById('nuevo-asunto-nombre').value = '';
        document.getElementById('aviso-asunto').textContent = '';
    }
    else{
        alert(datos.detail || 'No se pudo verificar tu identidad')
        guardarId = setInterval(contadorFichajes, 1000)       
        }
    }

function contadorFichajes(){
    contador = contador -1;
    const resultado = document.getElementById('contador-fichajes')
    resultado.textContent = `${contador}`
    if (contador == 0){
        ficharVisitante()
        contador = 5;
    }
}

// --- Registro manual (contrato 03): plan B cuando no reconoce la cara ---

async function mostrarFormularioManual() {
    // decisión 11: pausar el polling mientras se usa el formulario manual,
    // para que nunca haya dos capturas peleando por la cámara
    if (guardarId) {
        clearInterval(guardarId);
        guardarId = null;
    }
    document.getElementById('resultado-manual').textContent = '';
    document.getElementById('buscar-persona-manual').value = '';
    document.getElementById('detalle-manual').value = '';
    document.getElementById('form-manual').style.display = 'block';
    await cargarPersonasManual();
    await cargarMotivosManual();
}

async function cargarPersonasManual() {
    const respuesta = await fetch('/personas', {
        headers: { 'Authorization': 'Bearer ' + token }
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    personasManualCache = datos.personas;
    renderizarPersonasManual(personasManualCache);
}

function renderizarPersonasManual(lista) {
    const select = document.getElementById('select-persona-manual');
    select.innerHTML = '';

    // opción vacía siempre primero: nunca se autoselecciona una persona real
    // (integridad de evidencia), y se conserva aunque se filtre la lista
    const opcionVacia = document.createElement('option');
    opcionVacia.value = '';
    opcionVacia.textContent = '-- Elige a la persona --';
    select.appendChild(opcionVacia);

    for (const persona of lista) {
        const opcion = document.createElement('option');
        opcion.value = persona.id_persona;
        opcion.textContent = `${persona.nombre_persona} (${persona.organizacion || persona.tipo_persona})`;
        select.appendChild(opcion);
    }
}

function filtrarPersonasManual() {
    const texto = document.getElementById('buscar-persona-manual').value.trim().toLowerCase();
    const filtradas = personasManualCache.filter(
        p => p.nombre_persona.toLowerCase().includes(texto)
    );
    renderizarPersonasManual(filtradas);
}

async function cargarMotivosManual() {
    const respuesta = await fetch('/motivos-manual', {
        headers: { 'Authorization': 'Bearer ' + token }
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }
    const datos = await respuesta.json();
    const select = document.getElementById('select-motivo-manual');
    select.innerHTML = '';

    // opción vacía siempre primero: nunca se autoselecciona un motivo real
    const opcionVacia = document.createElement('option');
    opcionVacia.value = '';
    opcionVacia.textContent = '-- Elige el motivo --';
    select.appendChild(opcionVacia);

    for (const motivo of datos.motivos) {
        const opcion = document.createElement('option');
        opcion.value = motivo;
        opcion.textContent = motivo;
        select.appendChild(opcion);
    }
}

async function registrarManual() {
    const idPersona = document.getElementById('select-persona-manual').value;
    const motivo = document.getElementById('select-motivo-manual').value;
    const detalle = document.getElementById('detalle-manual').value.trim();
    const idAsunto = document.getElementById('select-asunto').value;
    const resultadoManual = document.getElementById('resultado-manual');

    if (!idPersona) { resultadoManual.textContent = 'Elige a la persona.'; return; }
    if (!motivo) { resultadoManual.textContent = 'Elige un motivo.'; return; }
    if (motivo === 'Otro' && detalle.replace(/\s/g, '').length < 5) {
        resultadoManual.textContent = "Con el motivo \"Otro\" el detalle es obligatorio (mínimo 5 caracteres).";
        return;
    }

    const formData = new FormData();
    formData.append('id_operador', idOperador);
    formData.append('id_persona', idPersona);
    formData.append('motivo', motivo);
    formData.append('detalle', detalle);
    formData.append('id_asunto', idAsunto);

    const respuesta = await fetch('/gestionar-visita/manual', {
        method: 'POST',
        headers: { 'Authorization': 'Bearer ' + token },
        body: formData
    });
    if (respuesta.status === 401) {
        manejarNoAutorizado();
        return;
    }

    const datos = await respuesta.json();
    if (!respuesta.ok) {
        if (datos.detail && datos.detail.token) {
            window.open(`/ver-qr/${datos.detail.token}`, '_blank');
            return;
        }
        resultadoManual.textContent = datos.detail || 'Error al registrar el fichaje manual';
        return;
    }

    // mismo lugar que el resultado del facial, marcado como manual
    document.getElementById('resultado').textContent =
        `${datos.tipo.toUpperCase()} MANUAL: ${datos.nombre} (visita ${datos.id_visita})`;
    cerrarFormularioManual();
}

function cancelarManual() {
    cerrarFormularioManual();
}

function cerrarFormularioManual() {
    document.getElementById('form-manual').style.display = 'none';
    document.getElementById('buscar-persona-manual').value = '';
    document.getElementById('detalle-manual').value = '';
    document.getElementById('resultado-manual').textContent = '';
    // decisión 11: reanudar el polling al terminar o cancelar
    iniciarPollingSiHayAsunto();
}

document.getElementById('select-asunto').addEventListener('change', iniciarPollingSiHayAsunto);
document.getElementById('buscar-persona-manual').addEventListener('input', filtrarPersonasManual);

window.loginOperador = loginOperador;
window.ficharVisitante = ficharVisitante;
window.cerrarSesion = cerrarSesion;
window.mostrarNuevoAsunto = mostrarNuevoAsunto;
window.agregarAsunto = agregarAsunto;
window.mostrarFormularioManual = mostrarFormularioManual;
window.registrarManual = registrarManual;
window.cancelarManual = cancelarManual;