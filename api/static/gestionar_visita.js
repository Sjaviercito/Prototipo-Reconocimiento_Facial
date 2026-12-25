let idOperador = null;
let contador = null;
let guardarId = null;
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
document.getElementById('select-asunto').addEventListener('change', iniciarPollingSiHayAsunto);

window.loginOperador = loginOperador;
window.ficharVisitante = ficharVisitante;
window.cerrarSesion = cerrarSesion;
window.mostrarNuevoAsunto = mostrarNuevoAsunto;
window.agregarAsunto = agregarAsunto;