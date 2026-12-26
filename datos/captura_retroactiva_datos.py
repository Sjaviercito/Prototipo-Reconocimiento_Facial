from datos.conexion import obtener_conexion
import sqlite3


def insertar_captura_retroactiva(
    tipo_captura: str,
    id_site: int,
    id_usuario_captura: int,
    fecha_hora_captura: str,
    motivo: str,
    ruta_hoja: str,
    detalle: str | None = None,
    id_persona: int | None = None,
    id_asunto: int | None = None,
    fecha_visita: str | None = None,
    hora_entrada: str | None = None,
    hora_salida: str | None = None,
    id_visita_a_cerrar: int | None = None,
    id_visita_a_corregir: int | None = None,
    fecha_entrada_original: str | None = None,
    hora_entrada_original: str | None = None,
    id_usuario_atendio: int | None = None,
    empalme_detectado: int = 0,
    descripcion_empalme: str | None = None,
    conexion: sqlite3.Connection | None = None,
) -> int:
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            INSERT INTO captura_retroactiva(
                tipo_captura, id_persona, id_asunto, fecha_visita, hora_entrada, hora_salida,
                id_visita_a_cerrar, id_visita_a_corregir, fecha_entrada_original, hora_entrada_original,
                id_site, id_usuario_atendio, id_usuario_captura, fecha_hora_captura,
                motivo, detalle, ruta_hoja, empalme_detectado, descripcion_empalme
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tipo_captura, id_persona, id_asunto, fecha_visita, hora_entrada, hora_salida,
                id_visita_a_cerrar, id_visita_a_corregir, fecha_entrada_original, hora_entrada_original,
                id_site, id_usuario_atendio, id_usuario_captura, fecha_hora_captura,
                motivo, detalle, ruta_hoja, empalme_detectado, descripcion_empalme
            ))
        if propia:
            conexion.commit()
        return cursor.lastrowid
    finally:
        if propia:
            conexion.close()


def obtener_captura(id_captura_retroactiva: int) -> sqlite3.Row | None:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura_retroactiva,))
        return cursor.fetchone()
    finally:
        conexion.close()


def obtener_capturas(estado: str | None = None, id_usuario_captura: int | None = None) -> list[sqlite3.Row]:
    """Listado para GET /capturas-retroactivas. nombre_persona se resuelve
    directo (visita_completa) o a través de la visita referida (cierre /
    correccion_entrada), para que el admin siempre vea a quién corresponde."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        condiciones = []
        parametros = []
        if estado is not None:
            condiciones.append("c.estado = ?")
            parametros.append(estado)
        if id_usuario_captura is not None:
            condiciones.append("c.id_usuario_captura = ?")
            parametros.append(id_usuario_captura)
        where = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        cursor.execute(f"""
            SELECT c.*,
                COALESCE(p.nombre_persona, pc.nombre_persona, pr.nombre_persona) AS nombre_persona,
                uc.nombre_usuario AS nombre_usuario_captura,
                ua.nombre_usuario AS nombre_usuario_atendio
            FROM captura_retroactiva c
            LEFT JOIN persona p ON c.id_persona = p.id_persona
            LEFT JOIN visita vc ON c.id_visita_a_cerrar = vc.id_visita
            LEFT JOIN persona pc ON vc.id_persona = pc.id_persona
            LEFT JOIN visita vr ON c.id_visita_a_corregir = vr.id_visita
            LEFT JOIN persona pr ON vr.id_persona = pr.id_persona
            LEFT JOIN usuario uc ON c.id_usuario_captura = uc.id_usuario
            LEFT JOIN usuario ua ON c.id_usuario_atendio = ua.id_usuario
            {where}
            ORDER BY c.fecha_hora_captura ASC
        """, parametros)
        return cursor.fetchall()
    finally:
        conexion.close()


def actualizar_resolucion_captura(
    id_captura_retroactiva: int,
    estado: str,
    id_usuario_resolucion: int,
    fecha_hora_resolucion: str,
    motivo_rechazo: str | None = None,
    sin_firma_reglamento: int | None = None,
    empalme_detectado: int = 0,
    descripcion_empalme: str | None = None,
    conexion: sqlite3.Connection | None = None,
) -> int:
    """El WHERE exige estado = 'pendiente': si otra resolución ya corrió
    primero (aprobar dos veces, o aprobar + rechazar casi a la vez), aquí
    regresa 0 filas en vez de pisar la resolución anterior; quien llama debe
    tratar 0 como conflicto (CapturaNoPendienteError)."""
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            UPDATE captura_retroactiva SET
                estado = ?,
                id_usuario_resolucion = ?,
                fecha_hora_resolucion = ?,
                motivo_rechazo = ?,
                sin_firma_reglamento = ?,
                empalme_detectado = ?,
                descripcion_empalme = ?
            WHERE id_captura_retroactiva = ? AND estado = 'pendiente'""",
                    (estado, id_usuario_resolucion, fecha_hora_resolucion,
                     motivo_rechazo, sin_firma_reglamento, empalme_detectado, descripcion_empalme,
                     id_captura_retroactiva))
        if propia:
            conexion.commit()
        return cursor.rowcount
    finally:
        if propia:
            conexion.close()


def obtener_capturas_pendientes_empalmadas(id_persona: int, fecha: str, hora_entrada: str, hora_salida: str, excluir_id: int | None = None) -> list[sqlite3.Row]:
    """Contrato 03b (corrección): otras capturas PENDIENTES de tipo
    visita_completa de la misma persona cuyo horario propuesto se empalma
    con [hora_entrada, hora_salida) — para el aviso, ya no bloquea."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        inicio_nuevo = f"{fecha} {hora_entrada}"
        fin_nuevo = f"{fecha} {hora_salida}"
        cursor.execute("""
            SELECT * FROM captura_retroactiva
            WHERE tipo_captura = 'visita_completa'
              AND estado = 'pendiente'
              AND id_persona = ?
              AND (? IS NULL OR id_captura_retroactiva != ?)
              AND (fecha_visita || ' ' || hora_entrada) < ?
              AND (fecha_visita || ' ' || hora_salida) > ?
            ORDER BY fecha_visita, hora_entrada
        """, (id_persona, excluir_id, excluir_id, fin_nuevo, inicio_nuevo))
        return cursor.fetchall()
    finally:
        conexion.close()


def existe_captura_pendiente_para_visita(id_visita: int, columna: str, excluir_id: int | None = None) -> bool:
    """columna: 'id_visita_a_cerrar' o 'id_visita_a_corregir'. Evita dos
    solicitudes pendientes apuntando a la misma visita (decisión 6c, y por
    la misma razón para 'cierre')."""
    if columna not in ("id_visita_a_cerrar", "id_visita_a_corregir"):
        raise ValueError("Columna no válida")
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute(f"""
            SELECT 1 FROM captura_retroactiva
            WHERE {columna} = ?
              AND estado = 'pendiente'
              AND (? IS NULL OR id_captura_retroactiva != ?)
            LIMIT 1
        """, (id_visita, excluir_id, excluir_id))
        return cursor.fetchone() is not None
    finally:
        conexion.close()
