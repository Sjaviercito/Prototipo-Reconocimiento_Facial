# Contrato 01 — Asunto en el fichaje + limpieza de endpoints duplicados

**Rama:** `contrato-01-asunto-fichaje`
**Base:** `main` actualizado (`git checkout main && git pull`)

## Objetivo

Que el fichaje web (`/gestionar-visita`) vuelva a funcionar. Hoy `POST /gestionar-visita/procesar` exige
`id_asunto`, pero el frontend no lo manda, así que cada intento truena con 422. Además, quitar dos endpoints
duplicados o muertos en `api/main.py`.

## Decisiones ya tomadas (no se discuten)

1. **El asunto es un selector fijo en la pantalla de fichaje (opción A).** El operador elige el asunto una vez
   y todas las **entradas** siguientes usan el que esté seleccionado, hasta que lo cambie. No se pausa el
   polling para preguntar por cada visitante.
2. **El polling solo arranca cuando hay un asunto seleccionado.** Si no hay ninguno, el contador no corre y
   se muestra un aviso claro ("Selecciona un asunto para empezar a fichar").
3. **Las salidas no usan el asunto.** La salida cierra la visita abierta tal como hoy.
4. **El asunto es un catálogo, igual que departamentos y proveedores**: un `GET` para listar y un `POST` para
   crear, más un botón "+" en la pantalla para dar de alta uno nuevo sin salir. Sigue exactamente el patrón
   que ya existe para `/departamentos` (mismo estilo de endpoint, de respuesta y de manejo de duplicados).
   Para estos catálogos simples se acepta el patrón actual `api → datos` sin capa `logica/`.
5. **Fail-fast en la lógica:** `registrar_entrada` valida que el `id_asunto` exista antes de insertar. Si no
   existe, lanza `ValueError`, y el endpoint lo convierte en 400 con un mensaje claro (no un 500 por la FK).
6. **Al cerrar sesión del operador** se limpia el asunto seleccionado. El siguiente operador elige el suyo.

## Alcance

### A. Backend del asunto
- `GET /asuntos` (protegido con `verificar_sesion`) → `{"asuntos": [{id_asunto, nombre_asunto}, ...]}`.
- `POST /asuntos` (Form `nombre`, protegido) → `{"id_asunto", "nombre"}`. Un nombre duplicado responde 400
  igual que departamentos. Revisa cómo `insertar_departamento` maneja el duplicado y replica ese manejo en
  `datos/asunto_datos.py` si hace falta.
- En `logica/gestion_visitas.registrar_entrada`: validar la existencia del asunto (decisión 5).

### B. Frontend del fichaje (`api/static/gestionar_visita.html` y `.js`)
- Agregar un `<select>` de asunto en la sección de sesión activa, que se llene con `GET /asuntos` al
  iniciar la sesión del operador.
- Agregar un botón "+" que permita crear un asunto nuevo (`POST /asuntos`), recargue el select y lo deje
  seleccionado. Usa como referencia el patrón de "+" que ya existe en `setup_persona.js`.
- `ficharVisitante()` manda `id_asunto` en el FormData.
- Aplicar las decisiones 2 y 6 (polling condicionado al asunto y limpieza al cerrar sesión).
- Manejar 401 con `manejarNoAutorizado()`, como el resto del archivo.

### C. Limpieza en `api/main.py`
- `POST /autorizadores` está definido **dos veces**. Conserva el que recibe `id_departamento: int` (coincide
  con la firma de `insertar_autorizador` y con la FK) y elimina el que recibe `departamento: str`. Confirma
  antes en `setup_persona.js` que el frontend manda `id_departamento`.
- `POST /firma/guardar` es el flujo viejo de firma (PNG suelto), reemplazado por `POST /firmar/{token}`.
  Elimínalo **solo si** ningún archivo de `api/static/` lo llama. Elimina también su clase `FirmaData`
  duplicada si queda sin uso. Si `GET /firma` también quedó huérfano, **no lo borres**: anótalo en hallazgos.

### D. Tests
- `GET /asuntos` regresa el asunto sembrado por `base_temporal`.
- `POST /asuntos` crea uno nuevo; un nombre duplicado responde 400.
- `registrar_entrada` con un `id_asunto` inexistente lanza `ValueError` y no inserta la visita.
- `POST /gestionar-visita/procesar` con `reconocer_visitante_web` mockeado: una entrada guarda el
  `id_asunto` enviado en la visita. Mockea también lo que haga falta para no tocar cámara ni disco real
  (por ejemplo, `cv2.imwrite` y el directorio de evidencias).
- Toda la suite existente sigue en verde.

## Fuera de alcance (no tocar)

- Cambiar el polling, el cooldown o el login/logout del operador más allá de lo descrito.
- Editar o borrar asuntos desde el panel admin.
- Mostrar el asunto en el panel o en el historial de visitas (va en un contrato futuro).
- Cualquier cambio de esquema de BD. La tabla `asunto` y la FK en `visita` ya existen.
- Los demás pendientes del `CLAUDE.md` (fichaje manual, Excel, soft delete, INE, producción).

## Criterios de aceptación

- [ ] `pytest` en verde, con los tests nuevos de la sección D.
- [ ] Commits chicos y separados, como mínimo: endpoints de asunto, validación en lógica, frontend del
      fichaje, limpieza de `/autorizadores`, limpieza de `/firma/guardar` y tests (pueden ir junto a su
      cambio).
- [ ] PR abierto a `main` con `gh pr create`, **sin hacer merge**, con las secciones que pide el `CLAUDE.md`.
- [ ] En "Cómo probarlo manualmente", los pasos en navegador: login del operador → sin asunto no ficha →
      crear asunto con "+" → seleccionarlo → ficha entrada → ficha salida → cerrar sesión limpia el asunto.
