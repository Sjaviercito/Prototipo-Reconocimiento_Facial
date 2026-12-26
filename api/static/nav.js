// Barra de navegación compartida. Se incluye con un <script> en cada página
// que la necesita (ver CLAUDE.md); agregar una pantalla nueva es cambiar
// solo este archivo, no cada página.
const ENLACES_NAV = [
    { ruta: '/', texto: 'Panel' },
    { ruta: '/gestionar-visita', texto: 'Gestionar visita' },
    { ruta: '/setup/personas', texto: 'Registrar persona' },
    { ruta: '/setup/operadores', texto: 'Registrar operador' },
];

// nombre distinto de cerrarSesion() a propósito: gestionar_visita.js ya usa
// ese nombre para el logout del operador por cámara+PIN, que es otra cosa.
function cerrarSesionPanel() {
    localStorage.removeItem('token');
    localStorage.removeItem('rol');
    window.location.href = '/login-page';
}

function construirBarraNav() {
    const rolUsuario = localStorage.getItem('rol');
    const rutaActual = window.location.pathname;

    const enlaces = ENLACES_NAV.slice();
    if (rolUsuario === 'operador' || rolUsuario === 'admin') {
        // contrato 03b: visible para operadores (capturan) y admins (aprueban/rechazan)
        enlaces.push({ ruta: '/capturas-retroactivas', texto: 'Captura retroactiva' });
    }
    if (rolUsuario === 'admin') {
        enlaces.push({ ruta: '/admin', texto: 'Admin' });
    }

    const nav = document.createElement('nav');
    nav.id = 'barra-nav';

    for (const enlace of enlaces) {
        if (enlace.ruta === rutaActual) {
            // página actual: se marca como activa y no es clicable
            const activo = document.createElement('span');
            activo.className = 'nav-activo';
            activo.textContent = enlace.texto;
            nav.appendChild(activo);
        } else {
            const link = document.createElement('a');
            link.href = enlace.ruta;
            link.textContent = enlace.texto;
            nav.appendChild(link);
        }
    }

    const botonSalir = document.createElement('button');
    botonSalir.type = 'button';
    botonSalir.textContent = 'Cerrar sesión';
    botonSalir.onclick = cerrarSesionPanel;
    nav.appendChild(botonSalir);

    document.body.prepend(nav);
}

construirBarraNav();

window.cerrarSesionPanel = cerrarSesionPanel;
