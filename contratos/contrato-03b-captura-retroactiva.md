# Contrato 03b — Solicitudes retroactivas con aprobación del admin (caídas del sistema)

**Rama:** `contrato-03b-captura-retroactiva`
**Base:** `main` actualizado, **después** de hacer merge del PR del Contrato 03 (`git checkout main && git pull`)

## Objetivo

Cuando el sistema completo está caído (sin luz, laptop muerta, servidor caído), las entradas y salidas se
anotan en una hoja de papel. Al regresar el sistema, todo lo que implique **meter o cambiar horas del
pasado** entra como una **solicitud** que un operador levanta y un admin aprueba, **sin perder
trazabilidad**: quién la levantó, quién la aprobó, de qué hoja salió, el motivo, y cuándo pasó en realidad
frente a cuándo se registró.

Hay tres tipos de solicitud, uno por cada caso de caída:

| Tipo (`tipo_captura`) | Caso | Al aprobar |
|---|---|---|
| `visita_completa` | Entró **y** salió durante la caída | Se crea la visita completa |
| `cierre` | Entró normal, **salió durante la caída** (su visita quedó abierta) | Se cierra esa visita con la hora de la hoja |
| `correccion_entrada` | Entró durante la caída, sigue adentro: el operador ya le registró una entrada manual con hora actual (Contrato 03) | Se corrige la hora de entrada de esa visita a la real |

## Decisiones ya tomadas (no se discuten)

1. **Separación de funciones (four-eyes / mínimo privilegio):**
   - solo un usuario con rol **operador** puede capturar;
   - solo un **admin** puede aprobar o rechazar;
   - nadie aprueba su propia captura (validarlo en `logica/` aunque hoy los roles ya lo impidan);
   - los admins no capturan.
2. **Una captura no es una visita hasta que se aprueba.**
   - Las capturas viven en su propia tabla `captura_retroactiva` con `estado` (`pendiente`, `aprobada` o
     `rechazada`).
   - Al aprobar, se crea la fila en `visita`.
   - La tabla `visita` solo contiene registros oficiales, así que el panel y los reportes no tienen que
     filtrar pendientes.
3. **Foto o escaneo de la hoja de papel obligatorio**:
   - formatos jpg, png o pdf, con un máximo de 10 MB;
   - se guarda en disco, en una carpeta nueva definida en `config.py` (por ejemplo,
     `documentos/hojas_papel/`), y en la BD solo va la ruta;
   - nombres de archivo generados por el sistema, nunca el nombre que manda el usuario.
4. **Plazo: hasta 7 días hacia atrás.** No se aceptan fechas futuras. Se valida al capturar **y otra vez al
   aprobar** (si el admin aprueba al día 9, ya no procede).
5. **Validaciones al capturar** (fail-fast en `logica/`; las repite la aprobación porque el estado pudo
   cambiar):
   - la persona y el asunto existen;
   - la hora de salida es mayor que la de entrada;
   - no se empalma con otra visita de la misma persona, ni con otra captura **pendiente** de la misma
     persona;
   - el motivo pertenece a la lista de la decisión 7 (si es "Otro", el detalle es obligatorio).
6. **Hora de salida obligatoria.** La captura retroactiva es solo para visitas **completas** (entraron y
   salieron mientras el sistema estaba caído). Si la persona sigue adentro cuando regresa el sistema, **no**
   se captura aquí: el operador le registra una **entrada manual** (Contrato 03) con el motivo
   `"Entró durante caída del sistema"` y la hora real en el detalle. Su salida se registra normal después.
   Así no existe el caso de una visita "a medias" pendiente de aprobación mientras la persona sigue en el
   site.
6b. **Segundo tipo de captura: "cierre de visita abierta".** Es el caso contrario: la persona entró con el
   sistema funcionando y **salió durante la caída**, así que su visita quedó abierta. No se le puede tomar
   foto porque ya no está.
   - La captura de este tipo apunta a la visita abierta (`id_visita_a_cerrar`) y solo trae la hora de
     salida, el motivo, el detalle y la foto de la hoja.
   - Mismas reglas: la captura la hace un operador, la aprueba un admin, plazo de 7 días, y la hora de
     salida debe ser posterior a la entrada y no futura.
   - Al aprobar, se cierra esa visita con `tipo_salida_visita = "retroactiva"`, la ruta de la hoja como
     foto de salida y el operador que atendió como `id_usuario_salida`.
   - Columna `tipo_captura` en `captura_retroactiva` (con CHECK de los tres tipos; ver 6c).
   - Si esa visita se cierra por otro medio antes de aprobarse, la aprobación responde 409.
6c. **Tercer tipo: "corrección de hora de entrada".**
   - Solo aplica a visitas con `tipo_entrada_visita = "manual"` y motivo `"Entró durante caída del
     sistema"`, de los últimos 7 días (pueden estar abiertas o ya cerradas).
   - La solicitud trae: `id_visita_a_corregir`, la nueva fecha y hora de entrada, el motivo, el detalle y la
     foto de la hoja.
   - Al crearla se guarda también la **hora original** de la visita, para que el historial muestre el antes
     y el después.
   - Validaciones: la hora nueva debe ser **anterior** a la registrada, no puede ser anterior a la última
     salida de esa persona, y debe estar dentro del plazo. Solo puede haber una solicitud pendiente por
     visita.
   - Al aprobar se actualizan la fecha y hora de entrada de la visita, y la visita queda ligada a la
     solicitud (`id_captura_retroactiva`). `fecha_hora_registro_visita` **no** cambia: sigue diciendo cuándo
     se registró la entrada original.
   - Columnas extra en `captura_retroactiva`: `id_visita_a_corregir` (nullable), `fecha_entrada_original` y
     `hora_entrada_original` (nullable).
   - `tipo_captura` acepta los tres valores: `"visita_completa"`, `"cierre"` y `"correccion_entrada"`.
7. **Motivo de la caída, lista fija + "Otro":** `"Sistema caído"`, `"Sin energía eléctrica"`,
   `"Falla de red"`, `"Falla de la estación/cámara"` y `"Otro"` (con detalle obligatorio). La lista vive en
   un solo lugar del backend, igual que la del Contrato 03.
8. **Reglamento:** si la persona no tiene firmado el reglamento vigente, la captura **sí procede** y queda
   marcada `sin_firma_reglamento = 1`, calculado al aprobar. Su próxima entrada normal ya le exige firmar
   (eso ya funciona).
9. **Al aprobar, la visita se crea así:**
   - `tipo_entrada_visita = "retroactiva"` y `tipo_salida_visita = "retroactiva"`;
   - `id_usuario_entrada` es el operador que **atendió** en papel (un campo de la captura, que puede ser
     distinto de quien captura);
   - la foto de entrada es la ruta de la hoja;
   - `id_site` es el actual;
   - `autorizador_nombre_copiado` se copia igual que en una entrada normal;
   - nueva columna `visita.id_captura_retroactiva` (FK, NULL en las demás visitas), para ir de la visita a
     su captura, su hoja y su aprobación.
10. **Rechazar exige un motivo** (texto, mínimo 5 caracteres). Una captura rechazada no se edita ni se
    borra: se queda como historial, y si hay que corregir algo se hace una captura nueva.
11. **Dos tiempos distintos, siempre guardados:** cuándo pasó la visita (fecha, hora de entrada y de
    salida) y cuándo se capturó, aprobó o rechazó (timestamps propios). Nunca se mezclan.
12. **Auditoría:** "Captura retroactiva registrada", "Captura retroactiva aprobada" y "Captura retroactiva
    rechazada", con el id de la captura. La aprobación registra también el id de la visita creada.

## Alcance

### Esquema (`crear_bd.py`)
- Tabla `captura_retroactiva` con:
  - `id_captura_retroactiva`, `id_persona`, `id_asunto`, `id_site`;
  - `fecha_visita`, `hora_entrada`, `hora_salida`;
  - `id_usuario_atendio`, `id_usuario_captura`, `fecha_hora_captura`;
  - `motivo`, `detalle`, `ruta_hoja`;
  - `estado` (con un CHECK de los 3 valores);
  - `id_usuario_resolucion`, `fecha_hora_resolucion`, `motivo_rechazo`, `sin_firma_reglamento`;
  - todas las FK correspondientes.
- `visita.id_captura_retroactiva` (FK nullable).

### Backend
- `logica/gestion_retroactiva.py`: `registrar_captura`, `aprobar_captura` y `rechazar_captura`, con todas
  las validaciones. **La aprobación es atómica**: insertar la visita, actualizar la captura y escribir la
  auditoría van en una sola transacción (mismo patrón que `registrar_persona`).
- La aprobación reutiliza las funciones de datos existentes: `insertar_visita` en una visita completa y
  `cerrar_visita` en un cierre. Agrégales un parámetro opcional `conexion` (el mismo patrón que ya usan
  `insertar_persona` e `insertar_auditoria`) para que entren en la transacción; no dupliques SQL. Para la
  corrección de entrada crea una función nueva en `datos/visita_datos.py` que actualice solo la fecha y la
  hora de entrada.
- Las columnas de `visita` del Contrato 03 ya existen (`tipo_salida_visita`, `fecha_hora_registro_visita`,
  `motivo_manual_entrada_visita`, `id_site`, ...); úsalas tal cual.
- Endpoints (todos protegidos y verificando el rol en el backend):
  - `POST /capturas-retroactivas` (operador, multipart con el archivo);
  - `GET /capturas-retroactivas?estado=...` (los admins ven todas; un operador ve solo las suyas);
  - `POST /capturas-retroactivas/{id}/aprobar` (admin);
  - `POST /capturas-retroactivas/{id}/rechazar` (admin, Form `motivo_rechazo`);
  - `GET /capturas-retroactivas/{id}/hoja` (sirve el archivo; solo admin o el operador que la capturó);
  - `GET /motivos-retroactiva`.
- Respuestas: 403 por rol incorrecto o autoaprobación; 400 por validación; 409 si ya no está pendiente.

### Frontend
- Página nueva `/capturas-retroactivas` (`capturas_retroactivas.html` / `.js`) con la barra de
  navegación, y un link "Captura retroactiva" en `nav.js` visible para operadores y admins.
- **Vista operador:** elegir el tipo ("Visita completa", "Cerrar visita abierta" o "Corregir hora de
  entrada"). En la corrección se elige de las visitas que califican (decisión 6c), mostrando su hora
  actual, y se capturan la hora real, el motivo, el detalle y la hoja. En el cierre se elige
  de la lista de personas que hoy están adentro (con su hora de entrada) y se capturan la hora de salida,
  el motivo, el detalle y la hoja. En la visita completa: formulario con persona (buscador, puede reusar `GET /personas`), asunto, fecha, hora
  de entrada, hora de salida, operador que atendió, motivo, detalle y archivo de la hoja; abajo,
  la lista de sus capturas con su estado.
- **Vista admin:** lista de pendientes (las más antiguas primero, porque el plazo corre), y por cada una
  sus datos, un link para ver la hoja y los botones Aprobar / Rechazar (con motivo). Pestaña o filtro para
  ver las aprobadas y rechazadas.

### Tests
- Un operador captura → `pendiente`; un admin no puede capturar (403).
- Un operador no puede aprobar (403); nadie aprueba su propia captura.
- Validaciones: más de 7 días, fecha futura, salida antes que la entrada, empalme con visita, empalme con
  otra pendiente, motivo inválido, "Otro" sin detalle, y sin archivo o con un tipo no permitido.
- Aprobar crea la visita con `tipo = "retroactiva"`, `id_captura_retroactiva`, el operador que atendió y
  `id_site`, y es atómica (si falla la auditoría, no queda ni visita ni cambio de estado).
- Capturar sin hora de salida → 400.
- Cierre: aprobar cierra la visita abierta con `tipo_salida_visita = "retroactiva"`; un cierre de una
  visita que ya se cerró por otro medio → 409; una salida anterior a la entrada → 400.
- `visita.fecha_hora_registro_visita` (del Contrato 03) se llena con el momento de la aprobación en una
  visita completa.
- Corrección: aprobar cambia la hora de entrada y conserva la original en la solicitud;
  `fecha_hora_registro_visita` no cambia. Se rechaza si la visita no es manual por caída, si la hora nueva
  no es anterior a la registrada, si invade la última salida, o si ya hay otra corrección pendiente.
- `sin_firma_reglamento` se marca correctamente.
- Rechazar sin motivo → 400; aprobar o rechazar algo ya resuelto → 409.
- Revalidación del plazo al aprobar (una captura de hace 6 días aprobada "al día 9" → rechazada por plazo;
  mockea la fecha actual).
- Toda la suite en verde.

## Fuera de alcance (no tocar)

- Mostrar en el panel o en el historial que una visita fue retroactiva (Contrato 04).
- Notificaciones por correo al admin cuando hay capturas pendientes.
- Editar o borrar capturas.
- OCR de la hoja o captura masiva de varias visitas en un solo envío.

## Criterios de aceptación

- [ ] `pytest` en verde, con los tests nuevos.
- [ ] Commits chicos: esquema, lógica de captura (un commit por tipo), lógica de aprobación y rechazo, endpoints, frontend del
      operador, frontend del admin y tests.
- [ ] PR abierto a `main` con `gh pr create`, **sin hacer merge**, indicando que hay que **resetear la BD**.

## Cómo probarlo (checklist para Javier)

- [ ] Necesitas un admin y **un usuario operador con contraseña** para entrar al panel.
- [ ] Como operador: captura una visita de ayer con una foto cualquiera como "hoja" → queda pendiente.
- [ ] Como operador: intenta una de hace 10 días → error; salida antes que la entrada → error.
- [ ] Como admin: ves la pendiente, abres la hoja y la apruebas → en `/admin` → `visita` aparece como
      `retroactiva` con `id_captura_retroactiva`.
- [ ] Captura otra y recházala sin motivo → error; con motivo → queda `rechazada`.
- [ ] Intenta capturar sin hora de salida → error (para eso está la entrada manual).
- [ ] Haz una entrada manual con el motivo "Entró durante caída del sistema"; como operador levanta
      "Corregir hora de entrada" a 2 horas antes; como admin apruébala → la visita muestra la hora nueva, y la
      solicitud guarda la original.
- [ ] Deja a alguien "adentro"; como operador captura un "Cerrar visita abierta" con hora de hace 1 hora;
      como admin apruébalo → la visita queda cerrada como `retroactiva`.
