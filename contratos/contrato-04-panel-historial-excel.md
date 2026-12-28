# Contrato 04 — Panel: quién está adentro, historial con filtros y exportación a Excel

**Rama:** `contrato-04-panel-historial-excel`
**Base:** `main` actualizado, **después** de hacer merge del PR #4 (`git checkout main && git pull`)

## Objetivo

Que el panel (`/`) sirva para operar y para auditar:
1. ver en tiempo real quién está dentro del site;
2. consultar el historial de visitas con filtros, mostrando lo que se agregó en los contratos 01–03b
   (asunto, tipo facial/manual/retroactiva, motivos, site, aviso de empalme, firma de reglamento);
3. exportar a Excel lo filtrado (requisito del README: *"Visit log export to Excel"*).

## Decisiones ya tomadas (no se discuten)

1. **"Personas dentro del site" se actualiza sola cada 30 s** (polling desde el frontend, sin botón). Por
   cada persona muestra: nombre, tipo (empleado/proveedor) y su organización, asunto, hora de entrada,
   **tiempo que lleva adentro** (calculado en el frontend a partir de la entrada y actualizado en cada
   ciclo), tipo de entrada (facial/manual) y el operador que la registró. Ordenado por quien lleva más
   tiempo.
2. **Filtros del historial:** rango de fechas (desde/hasta, por default los últimos 7 días), búsqueda por
   nombre de persona (contiene, sin distinguir mayúsculas), tipo de entrada (`facial`, `manual`,
   `retroactiva` o todos) y asunto. **El filtrado se hace en el servidor** (SQL con parámetros, nunca
   concatenando texto); el cliente solo manda los filtros.
3. **Paginación en el servidor:** 50 visitas por página, ordenadas de la más reciente a la más vieja, con
   el total de resultados. La bitácora va a crecer y hoy `/visitas` regresa todo.
4. **Columnas del historial:** id, fecha, nombre, tipo de persona, organización, asunto, entrada, salida,
   duración, tipo de entrada, tipo de salida, motivo manual (entrada/salida, con detalle si lo hay),
   autorizó (el nombre copiado), operador de entrada, operador de salida y site. Además:
   - si `fecha_hora_registro_visita` no coincide con la fecha y hora de entrada (retroactivas o
     corregidas), se muestra una marca "registrada el …";
   - una visita retroactiva muestra su `id_captura_retroactiva` y, si la captura tenía
     `sin_firma_reglamento` o `empalme_detectado`, una marca visible (⚠) con la descripción al pasar el
     cursor o al hacer clic.
5. **Exportar a Excel: solo admin**, verificado en el backend (403 para los demás); en el frontend el botón
   solo lo ve el admin. **Exporta exactamente lo filtrado** (todas las páginas, no solo la visible), con las
   mismas columnas que la decisión 4, en `.xlsx` generado con `openpyxl` (agrégalo a `requirements.txt`).
   **Sin fotos, ni rutas de archivos, ni embeddings**: solo datos.
6. **Cada exportación queda en auditoría**: quién, cuándo y con qué filtros (en el texto de la acción, por
   ejemplo `Exportación Excel (desde=2026-12-01, hasta=2026-12-07, tipo=manual, 23 visitas)`).
7. **Formato del Excel:**
   - una hoja "Bitácora" con encabezados en negritas y una fila congelada;
   - fechas y horas como texto en el mismo formato que la BD;
   - nombre de archivo generado por el sistema: `bitacora_<site>_<desde>_<hasta>.xlsx`;
   - una segunda hoja "Info" con: site, rango de fechas, filtros aplicados, quién exportó, cuándo y el total
     de visitas (para que el archivo se explique solo si circula).
8. **Capas:** la consulta filtrada vive en `datos/visita_datos.py` (una función con parámetros opcionales,
   reutilizada por el historial y por la exportación: DRY); la generación del `.xlsx` vive en
   `utils/exportar_excel.py`; la regla de quién puede exportar y la auditoría van en `logica/`.
9. **Limpieza del panel (hallazgo del Contrato 02):** quitar los botones viejos "Cerrar sesión", "Panel
   Admin" y "Actualizar" de `panel.html`, que ya cubre la barra de navegación o hacen redundantes el polling
   y el botón "Buscar" de los filtros.

## Alcance

### Backend
- `GET /visitas/adentro` (protegido): lista de la decisión 1. Reemplaza al endpoint actual de "adentro"
  que usa `panel.js`; si el viejo queda sin uso, elimínalo.
- `GET /visitas` (protegido): acepta `desde`, `hasta`, `persona`, `tipo_entrada`, `id_asunto` y `pagina`;
  regresa `{"visitas": [...], "total": N, "pagina": p, "paginas": M}`. Valida las fechas (formato, y
  `desde` <= `hasta`) → 400 si no.
- `GET /visitas/exportar` (solo admin): mismos filtros, sin paginar; responde el `.xlsx` como descarga
  (`Content-Disposition: attachment`).

### Frontend (`panel.html` / `panel.js`)
- Sección "Personas dentro del site" con polling cada 30 s (decisión 1).
- Sección "Historial" con el formulario de filtros, botón "Buscar", tabla con las columnas de la decisión
  4, controles de página (anterior/siguiente, "página X de Y", total) y el botón "Exportar a Excel" (solo
  admin), que descarga lo filtrado.
- Mantener la sección de reglamento y la de auditoría como están.
- Manejar el 401 con `manejarNoAutorizado()` y los errores de filtros con un mensaje claro.

### Tests
- Filtros: cada uno por separado y combinados; búsqueda sin distinguir mayúsculas; rango inválido → 400.
- Paginación: con más de 50 visitas sembradas, la página 2 trae el resto y `total` es correcto.
- Un nombre con `'` o `%` en la búsqueda no rompe la consulta (parámetros SQL).
- `GET /visitas/adentro` solo trae visitas abiertas, con los campos de la decisión 1.
- Exportar: un operador recibe 403; el admin recibe un `.xlsx` válido (ábrelo con `openpyxl` en el test)
  con las filas filtradas, la hoja "Info" y **ninguna** columna con rutas de archivo o embeddings; queda la
  fila de auditoría con los filtros.
- Las visitas retroactivas o corregidas traen los datos para la marca "registrada el …" y los avisos.
- Toda la suite en verde.

## Fuera de alcance (no tocar)

- Editar o borrar visitas desde el panel.
- Gráficas o estadísticas.
- Filtros por site o por operador (cuando haya multi-site).
- Exportar a PDF o CSV.
- Ver las fotos de evidencia desde el historial (puede ir en un contrato futuro, con control de acceso).
- La sección de auditoría y la de reglamento, salvo quitar los botones de la decisión 9.

## Criterios de aceptación

- [ ] `pytest` en verde, con los tests nuevos.
- [ ] Commits chicos: consulta filtrada + paginación en datos, endpoints, "adentro" con polling,
      historial con filtros en frontend, exportación Excel (utils + endpoint + auditoría), limpieza de
      botones y tests.
- [ ] PR abierto a `main` con `gh pr create`, **sin hacer merge**.

## Cómo probarlo (checklist para Javier)

- [ ] Con visitas de prueba de distintos tipos (facial, manual, retroactiva) y asuntos:
- [ ] "Personas dentro" se actualiza sola (deja la pestaña abierta y ficha a alguien en otra) y el tiempo
      adentro avanza.
- [ ] Los filtros de fechas, nombre, tipo y asunto funcionan, y la paginación también.
- [ ] Una visita retroactiva muestra "registrada el …" y su ⚠ si tuvo empalme o no tenía firma.
- [ ] Como admin: "Exportar a Excel" descarga el archivo con lo filtrado, y la hoja "Info" dice quién y
      cuándo. En auditoría aparece la exportación.
- [ ] Como operador: no aparece el botón de exportar.
