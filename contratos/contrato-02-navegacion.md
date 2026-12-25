# Contrato 02 — Barra de navegación compartida

**Rama:** `contrato-02-navegacion`
**Base:** `main` actualizado, **después** de hacer merge del PR #1 (`git checkout main && git pull`)

## Objetivo

Hoy, para moverse entre pantallas (panel, gestionar visita, registrar persona, registrar operador, admin)
hay que escribir la URL a mano. Este contrato agrega una barra de navegación compartida para llegar a todo
con un clic desde cualquier pantalla interna.

## Decisiones ya tomadas (no se discuten)

1. **Un solo archivo compartido, `api/static/nav.js`**, con el mismo patrón que `auth.js`. Inserta la barra
   al inicio del `<body>` y cada página solo agrega su `<script>`. No se copian los links página por página
   (DRY: agregar una pantalla nueva debe ser cambiar un solo archivo).
2. **Links de la barra:** Panel (`/`), Gestionar visita (`/gestionar-visita`), Registrar persona
   (`/setup/personas`), Registrar operador (`/setup/operadores`), Admin (`/admin`) y Cerrar sesión.
3. **"Admin" solo se muestra si el rol es admin.** Usa el mismo mecanismo con el que hoy `panel.js` decide
   si muestra el botón "Panel Admin"; no inventes otro. Ocultarlo es solo comodidad: la seguridad real sigue
   siendo el 403 del backend.
4. **El link de la página actual se marca** como activo (por ejemplo, en negritas o subrayado) y no es
   clicable.
5. **"Cerrar sesión" cierra la sesión del panel (el token)** y manda a `/login-page`, reusando la lógica de
   logout que ya existe en `panel.js`. Muévela a un solo lugar compartido para no duplicarla.
6. **Páginas que llevan la barra:** `panel.html`, `admin.html`, `gestionar_visita.html`,
   `setup_persona.html`, `setup_operadores.html` y `menu.html`.
   **No la llevan:** `login.html`, `firma.html` (se abre en el celular del visitante) y `ver_qr.html`
   (se le muestra al visitante).
7. **Arreglar `menu.html`:** hoy tiene los botones dentro del `<head>` (HTML inválido). Déjalo como HTML
   válido con la barra y sus tres botones dentro del `<body>`.

## Alcance

- Crear `api/static/nav.js` (y su CSS, mínimo y en un archivo aparte si hace falta).
- Incluirlo en las páginas de la decisión 6.
- Centralizar el logout del panel (decisión 5) y que `panel.js` use la versión compartida.
- Arreglar `menu.html` (decisión 7).
- Test con `TestClient` que confirme que las páginas de la decisión 6 responden 200 y que su HTML incluye
  `/static/nav.js`.

## Fuera de alcance (no tocar)

- Rediseñar estilos o el look general de las páginas.
- Crear pantallas nuevas o cambiar a dónde redirige el login.
- Cambiar la lógica del fichaje, del registro o del panel admin.
- Avisar o confirmar si el operador sale de "Gestionar visita" con su sesión de fichaje abierta. Anótalo en
  hallazgos si lo consideras importante.

## Criterios de aceptación

- [ ] `pytest` en verde, con el test nuevo.
- [ ] Commits chicos: `nav.js` + CSS, inclusión en las páginas, logout centralizado, arreglo de `menu.html`
      y test.
- [ ] PR abierto a `main` con `gh pr create`, **sin hacer merge**, con las secciones que pide el `CLAUDE.md`.

## Cómo probarlo (checklist para Javier)

- [ ] Entra con el admin: la barra aparece en Panel, con "Admin" visible.
- [ ] Desde la barra llegas a cada pantalla sin escribir URLs; el link de la página actual sale marcado.
- [ ] En `/menu` los tres botones funcionan y la página se ve bien.
- [ ] Entra con un usuario operador (no admin): "Admin" no aparece.
- [ ] "Cerrar sesión" te manda al login, y al picar "atrás" en el navegador no te deja usar el panel.
- [ ] `login`, `firma` y `ver-qr` no tienen barra.
