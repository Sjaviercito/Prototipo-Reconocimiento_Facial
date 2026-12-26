# Contrato 03 — Fichaje manual (plan B cuando no reconoce la cara) + preparación de site

**Rama:** `contrato-03-fichaje-manual`
**Base:** `main` actualizado, **después** de hacer merge del PR del Contrato 02 (`git checkout main && git pull`)

## Objetivo

1. Requisito funcional del README: *"Manual entry / exit registration as fallback when recognition fails"*.
   Cuando la cámara no reconoce a una persona ya registrada (mala luz, lentes, cubrebocas, cambio de look),
   el operador debe poder registrar su entrada o salida a mano desde `/gestionar-visita`, dejando evidencia
   y motivo.
2. Preparación barata para el futuro multi-site: cada visita registra en qué site ocurrió.

> **Contexto de arquitectura (no implementar, solo tenerlo presente):** a futuro el sistema correrá en 3
> data centers con un servidor central y estaciones con cámara que sigan funcionando sin red (copia local +
> cola de sincronización). Hoy es una sola instancia. No metas nada que amarre la estación con el servidor
> de forma que estorbe esa separación más adelante.

## Decisiones ya tomadas (no se discuten)

1. **"Manual" significa que falló el reconocimiento, no la cámara.** El operador elige a la persona de una
   lista y el sistema **sí toma una foto** con la cámara como evidencia; la foto sigue siendo obligatoria. Si
   la cámara no captura, el registro manual falla con un error claro. (Cuando el sistema completo está
   caído se usa papel y la captura retroactiva, que es el Contrato 03b.)
2. **Sin reconocimiento ni anti-spoofing en el manual**: la identidad la valida el operador visualmente. Por
   eso el motivo es obligatorio.
3. **Motivo de una lista fija + "Otro":**
   - Opciones: `"No reconoció la cara"`, `"Cubrebocas o lentes"`, `"Mala iluminación"`,
     `"Entró durante caída del sistema"` y `"Otro"`.
   - Con `"Otro"`, el detalle en texto es obligatorio (mínimo 5 caracteres sin contar espacios). Con los
     demás motivos es opcional.
   - La lista vive en **un solo lugar** del backend (una constante en `config.py` o `dominio.py`), y el
     frontend la obtiene de un endpoint, no hardcodeada.
   - Se valida en `logica/` (fail-fast): una categoría que no esté en la lista → `ValueError`.
   - Se guardan por separado la categoría y el detalle, para poder filtrar y contar después.
3b. **La hora del fichaje manual NUNCA se edita**: siempre es la del servidor. Si la persona entró durante
   una caída y sigue adentro, el operador le registra la entrada manual con el motivo
   `"Entró durante caída del sistema"`, y si la hora real era otra, después levanta una **solicitud de
   corrección de hora** que el admin aprueba (Contrato 03b). Así ningún operador puede cambiar horas por su
   cuenta, y la visita existe desde ya, de modo que su salida se puede registrar normal.
   - **Nueva columna `fecha_hora_registro_visita`** en `visita` (NOT NULL): el momento real en que se creó
     la fila, para **todas** las visitas (facial, manual y, después, retroactiva). En auditoría siempre se
     distingue cuándo pasó y cuándo se registró.
4. **Lo puede usar cualquier operador con sesión de fichaje abierta.** Queda auditado con su id.
5. **Mismas reglas de negocio que el facial**, sin duplicar código:
   - el sistema decide si es entrada o salida con `tiene_visita_abierta`;
   - una entrada exige el reglamento firmado (mismo 409 con token/QR que el facial) y un asunto (el
     seleccionado en el selector del Contrato 01);
   - no se permite una visita abierta duplicada;
   - **no** aplica el cooldown (es una acción deliberada del operador).
6. **Se extienden `registrar_entrada` y `registrar_salida`** con el tipo (`"facial"` o `"manual"`) y los
   campos de motivo opcionales. Si el tipo es `"manual"`, el motivo es obligatorio. **No** crees funciones
   paralelas `registrar_entrada_manual`.
7. **Esquema, tabla `visita`:**
   - agregar `tipo_salida_visita TEXT` (NULL mientras la visita está abierta);
   - agregar `motivo_manual_entrada_visita TEXT` y `detalle_manual_entrada_visita TEXT`;
   - agregar `motivo_manual_salida_visita TEXT` y `detalle_manual_salida_visita TEXT`.

   El facial guarda `"facial"` en `tipo_entrada_visita` y en `tipo_salida_visita`; el manual guarda
   `"manual"`.
8. **Preparación de site:**
   - Nueva tabla `site(id_site INTEGER PK, nombre_site TEXT NOT NULL UNIQUE COLLATE NOCASE)`.
   - `visita.id_site INTEGER NOT NULL` con su FK.
   - El site de esta instancia se configura con la variable `SITE_ACTUAL` del `.env` (con un default como
     `"Site 1"` si no existe), leída en `config.py`.
   - Al iniciar la app o crear la BD, si ese site no existe se inserta.
   - Toda visita nueva (facial o manual) guarda el `id_site` actual.
   - Fuera de eso no se agrega nada multi-site: ni site en usuarios, ni filtros por site.
9. **Auditoría:** "Registro Entrada Manual" / "Registro Salida Manual", distintas de las faciales.
10. **Captura sin reconocimiento:** extrae a `vision/reconocimiento.py` una función `capturar_frame()` que
    solo abra la cámara y regrese el frame, y haz que `capturar_y_reconocer` la use (DRY: una sola forma de
    abrir la cámara). El frame manual se guarda en las mismas carpetas de evidencia y con el mismo formato
    de nombre que el facial.
11. **El polling se pausa mientras el operador está en el formulario manual** y se reanuda al terminar o al
    cancelar, para que nunca haya dos capturas peleando por la cámara.

## Alcance

### Backend
- `GET /personas` (protegido) → lista mínima para el selector: `id_persona`, `nombre_persona`, `tipo_persona`
  y el nombre del departamento o proveedor. **Nunca** regreses embeddings ni datos sensibles.
- `GET /motivos-manual` (protegido) → la lista de la decisión 3.
- `POST /gestionar-visita/manual` (protegido). Recibe en el Form `id_operador`, `id_persona`, `motivo`,
  `detalle` (opcional) e `id_asunto` (obligatorio solo si resulta entrada). No acepta ninguna hora. Captura el frame, guarda la
  evidencia y registra entrada o salida aplicando las decisiones 3 y 5. Respuesta con la misma forma que
  `/procesar` (`tipo`, `nombre`, `id_visita`). Errores: 400 por motivo o asunto inválido o regla no
  cumplida; 409 si falta la firma del reglamento; 503 si la cámara no captura.
- Esquema: decisiones 7 y 8 en `crear_bd.py`, `DatosVisita`, `insertar_visita` y `cerrar_visita`. Actualiza
  el fixture `base_temporal`. No toques el `CLAUDE.md`; documenta `SITE_ACTUAL` en la descripción del PR.

### Frontend (`gestionar_visita.html` / `.js`)
- Botón **"Registro manual"**, visible solo con la sesión de operador abierta.
- Formulario:
  - selector de persona con un campo de búsqueda por nombre (filtrar en el cliente basta);
  - selector de motivo (de `GET /motivos-manual`);
  - campo de detalle (obligatorio solo con "Otro");
  - botones "Registrar" y "Cancelar".
- Aplicar la decisión 11.
- El resultado se muestra igual que el facial, marcado como manual (por ejemplo, "ENTRADA MANUAL: Luis").
- Manejar el 409 abriendo el QR (igual que el facial) y el 401 con `manejarNoAutorizado()`.

### Tests
- Manual sin motivo, con motivo fuera de la lista, o con "Otro" o "Entró durante caída del sistema" sin
  detalle o con detalle de puros espacios → `ValueError`.
- Entrada manual válida guarda `tipo_entrada_visita="manual"`, motivo, detalle e `id_site`; la auditoría
  dice "Manual".
- Salida manual guarda `tipo_salida_visita="manual"` y su motivo.
- Toda visita nueva (facial o manual) llena `fecha_hora_registro_visita`.
- El facial sigue guardando `"facial"` en entrada y salida, y también guarda `id_site` (regresión).
- `POST /gestionar-visita/manual` con `capturar_frame` mockeado: entrada OK, 409 sin firma de reglamento, y
  503 cuando la captura falla.
- `GET /personas` no expone `rostro_embedding_persona`.
- El site de `SITE_ACTUAL` se crea solo si no existe (es idempotente).
- Toda la suite en verde.

## Fuera de alcance (no tocar)

- Mostrar en el panel o en el historial si una visita fue manual, o su site (va en el Contrato 04).
- Captura retroactiva desde papel (Contrato 03b).
- Cualquier otra cosa multi-site: sincronización, estación separada, site por usuario.
- Registrar personas nuevas desde esta pantalla.
- Cambiar el flujo facial más allá de usar `capturar_frame()` y guardar `tipo_salida_visita` e `id_site`.

## Criterios de aceptación

- [ ] `pytest` en verde, con los tests nuevos.
- [ ] Commits chicos: `capturar_frame`, tabla `site` + `SITE_ACTUAL`, columnas de `visita` + datos, lógica
      con validación de motivos, endpoints (`/personas`, `/motivos-manual`, `/manual`), frontend y tests.
- [ ] PR abierto a `main` con `gh pr create`, **sin hacer merge**. En "Cambios de esquema de BD" deja claro
      que hay que **resetear la BD de desarrollo** y que existe la nueva variable `SITE_ACTUAL`.

## Cómo probarlo (checklist para Javier, en la prueba final con cámara)

- [ ] Resetea la BD y vuelve a registrar el reglamento, el operador y una persona.
- [ ] Con la sesión de operador abierta y un asunto elegido → "Registro manual": el contador se detiene.
- [ ] Elige a la persona sin motivo → error. Con "Otro" sin detalle → error. Con "Mala iluminación" →
      "ENTRADA MANUAL: nombre".
- [ ] Otra vez manual con la misma persona → "SALIDA MANUAL".
- [ ] "Cancelar" reanuda el contador.
- [ ] Una persona sin firma de reglamento → se abre el QR.
- [ ] En `/admin` → `visita`: aparecen `manual`, el motivo, el detalle e `id_site`; en `site` está tu
      `SITE_ACTUAL`.
