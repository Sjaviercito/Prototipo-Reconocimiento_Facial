
from datos.conexion import obtener_conexion
from config import VISITAS_POR_PAGINA
import sqlite3
from dominio import DatosVisita, MOTIVO_MANUAL_CAIDA_SISTEMA

def tiene_visita_abierta(id_persona: int) -> bool:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM visita WHERE id_persona = ? AND hora_salida_visita IS NULL", (id_persona,))
        resultado = cursor.fetchone()
        return resultado is not None
    finally:
        conexion.close()

def insertar_visita(visita: DatosVisita, id_captura_retroactiva: int | None = None, conexion: sqlite3.Connection | None = None) -> int:
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
        INSERT INTO visita(
            id_persona,
            id_usuario_entrada,
            id_autorizador,
            fecha_visita,
            hora_entrada_visita,
            fotografia_entrada_visita,
            tipo_entrada_visita,
            autorizador_nombre_copiado,
            id_asunto,
            id_site,
            fecha_hora_registro_visita,
            motivo_manual_entrada_visita,
            detalle_manual_entrada_visita,
            id_captura_retroactiva
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            visita.id_persona,
            visita.id_usuario_entrada,
            visita.id_autorizador,
            visita.fecha,
            visita.hora_entrada,
            visita.fotografia_entrada,
            visita.tipo_entrada,
            visita.autorizador,
            visita.id_asunto,
            visita.id_site,
            visita.fecha_hora_registro,
            visita.motivo_manual_entrada,
            visita.detalle_manual_entrada,
            id_captura_retroactiva
        ))
        if propia:
            conexion.commit()
        id_visita = cursor.lastrowid
        return id_visita
    finally:
        if propia:
            conexion.close()

def obtener_visita_abierta(id_persona: int) -> sqlite3.Row | None:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT id_visita FROM visita WHERE id_persona = ? AND hora_salida_visita IS NULL", (id_persona,))
        resultado = cursor.fetchone()
        return resultado
    finally:
        conexion.close()


def cerrar_visita(
    id_visita: int,
    hora_salida_visita: str,
    fotografia_salida_visita: str,
    id_usuario_salida: int,
    tipo_salida_visita: str,
    motivo_manual_salida: str | None = None,
    detalle_manual_salida: str | None = None,
    id_captura_retroactiva: int | None = None,
    conexion: sqlite3.Connection | None = None,
) -> int:
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        # id_captura_retroactiva se incluye siempre: en un cierre retroactivo
        # liga la visita a su captura; en un cierre normal (facial/manual)
        # llega None y la columna ya era NULL, así que no cambia nada.
        cursor.execute("""
            UPDATE visita SET
                hora_salida_visita = ?,
                fotografia_salida_visita = ?,
                id_usuario_salida = ?,
                tipo_salida_visita = ?,
                motivo_manual_salida_visita = ?,
                detalle_manual_salida_visita = ?,
                id_captura_retroactiva = ?
            WHERE id_visita = ?""",
                    (hora_salida_visita, fotografia_salida_visita, id_usuario_salida,
                     tipo_salida_visita, motivo_manual_salida, detalle_manual_salida,
                     id_captura_retroactiva, id_visita))
        if propia:
            conexion.commit()
        filas = cursor.rowcount
        return filas
    finally:
        if propia:
            conexion.close()


def obtener_visitas_abiertas() -> list[sqlite3.Row]:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            SELECT v.id_visita, p.nombre_persona, v.fecha_visita, v.hora_entrada_visita
            FROM visita v
            JOIN persona p ON v.id_persona = p.id_persona
            WHERE v.hora_salida_visita IS NULL""")
        resultado = cursor.fetchall()
        return resultado
    finally:
        conexion.close()


def obtener_visitas_abiertas_detalle() -> list[sqlite3.Row]:
    """Contrato 04, decisión 1: detalle para 'Personas dentro del site' del
    panel. Ordenado por quien lleva más tiempo adentro (entrada más vieja
    primero); el tiempo transcurrido se calcula en el frontend, en cada
    ciclo de polling."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            SELECT v.id_visita, p.nombre_persona, p.tipo_persona,
                COALESCE(d.nombre_departamento, pr.nombre_proveedor) AS organizacion,
                a.nombre_asunto,
                v.fecha_visita, v.hora_entrada_visita,
                v.tipo_entrada_visita,
                ue.nombre_usuario AS operador_entrada
            FROM visita v
            JOIN persona p ON v.id_persona = p.id_persona
            LEFT JOIN departamento d ON p.id_departamento = d.id_departamento
            LEFT JOIN proveedor pr ON p.id_proveedor = pr.id_proveedor
            JOIN asunto a ON v.id_asunto = a.id_asunto
            JOIN usuario ue ON v.id_usuario_entrada = ue.id_usuario
            WHERE v.hora_salida_visita IS NULL
            ORDER BY v.fecha_visita ASC, v.hora_entrada_visita ASC
        """)
        return cursor.fetchall()
    finally:
        conexion.close()


def _condiciones_historial(
    desde: str, hasta: str,
    persona: str | None,
    tipo_entrada: str | None,
    id_asunto: int | None,
) -> tuple[str, list]:
    """Contrato 04, decisión 2: siempre con parámetros, nunca concatenando
    texto de un filtro dentro del SQL."""
    condiciones = ["v.fecha_visita BETWEEN ? AND ?"]
    parametros: list = [desde, hasta]
    if persona:
        condiciones.append("p.nombre_persona LIKE ? COLLATE NOCASE")
        parametros.append(f"%{persona}%")
    if tipo_entrada:
        condiciones.append("v.tipo_entrada_visita = ?")
        parametros.append(tipo_entrada)
    if id_asunto is not None:
        condiciones.append("v.id_asunto = ?")
        parametros.append(id_asunto)
    return " AND ".join(condiciones), parametros


def contar_visitas_filtradas(
    desde: str, hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
) -> int:
    where, parametros = _condiciones_historial(desde, hasta, persona, tipo_entrada, id_asunto)
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute(f"""
            SELECT COUNT(*) AS total
            FROM visita v
            JOIN persona p ON v.id_persona = p.id_persona
            WHERE {where}
        """, parametros)
        return cursor.fetchone()["total"]
    finally:
        conexion.close()


def obtener_visitas_filtradas(
    desde: str, hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
    pagina: int | None = None,
) -> list[sqlite3.Row]:
    """Contrato 04, decisiones 2, 3 y 8: una sola consulta filtrada,
    reutilizada por el historial del panel (pagina=1,2,...) y por la
    exportación a Excel (pagina=None: todo lo filtrado, sin límite)."""
    where, parametros = _condiciones_historial(desde, hasta, persona, tipo_entrada, id_asunto)
    limite = ""
    if pagina is not None:
        limite = "LIMIT ? OFFSET ?"
        parametros = parametros + [VISITAS_POR_PAGINA, (pagina - 1) * VISITAS_POR_PAGINA]
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute(f"""
            SELECT v.id_visita, v.fecha_visita, p.nombre_persona, p.tipo_persona,
                COALESCE(d.nombre_departamento, pr.nombre_proveedor) AS organizacion,
                a.nombre_asunto,
                v.hora_entrada_visita, v.hora_salida_visita,
                v.tipo_entrada_visita, v.tipo_salida_visita,
                v.motivo_manual_entrada_visita, v.detalle_manual_entrada_visita,
                v.motivo_manual_salida_visita, v.detalle_manual_salida_visita,
                v.autorizador_nombre_copiado AS autorizador,
                ue.nombre_usuario AS operador_entrada,
                us.nombre_usuario AS operador_salida,
                s.nombre_site AS site,
                v.fecha_hora_registro_visita,
                v.id_captura_retroactiva,
                cr.sin_firma_reglamento,
                cr.empalme_detectado,
                cr.descripcion_empalme
            FROM visita v
            JOIN persona p ON v.id_persona = p.id_persona
            LEFT JOIN departamento d ON p.id_departamento = d.id_departamento
            LEFT JOIN proveedor pr ON p.id_proveedor = pr.id_proveedor
            JOIN asunto a ON v.id_asunto = a.id_asunto
            JOIN usuario ue ON v.id_usuario_entrada = ue.id_usuario
            LEFT JOIN usuario us ON v.id_usuario_salida = us.id_usuario
            JOIN site s ON v.id_site = s.id_site
            LEFT JOIN captura_retroactiva cr ON v.id_captura_retroactiva = cr.id_captura_retroactiva
            WHERE {where}
            ORDER BY v.id_visita DESC
            {limite}
        """, parametros)
        return cursor.fetchall()
    finally:
        conexion.close()


def obtener_ultima_visita(id_persona: int) -> sqlite3.Row | None:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM visita WHERE id_persona = ? ORDER BY id_visita DESC LIMIT 1", (id_persona,))
        resultado =  cursor.fetchone()
        return resultado
    finally:
        conexion.close()


def obtener_visita(id_visita: int) -> sqlite3.Row | None:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM visita WHERE id_visita = ?", (id_visita,))
        return cursor.fetchone()
    finally:
        conexion.close()


def obtener_visitas_empalmadas(id_persona: int, fecha: str, hora_entrada: str, hora_salida: str, excluir_id_visita: int | None = None) -> list[sqlite3.Row]:
    """Contrato 03b (corrección): visitas de la misma persona, abiertas o
    cerradas, cuyo horario se empalma con el nuevo intervalo
    [hora_entrada, hora_salida). Ya no bloquea nada por sí solo — es un
    aviso para el admin (independencia del evento retroactivo); una visita
    abierta se trata como si siguiera hasta ahora mismo."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        inicio_nuevo = f"{fecha} {hora_entrada}"
        fin_nuevo = f"{fecha} {hora_salida}"
        cursor.execute("""
            SELECT * FROM visita
            WHERE id_persona = ?
              AND (? IS NULL OR id_visita != ?)
              AND (fecha_visita || ' ' || hora_entrada_visita) < ?
              AND (hora_salida_visita IS NULL OR (fecha_visita || ' ' || hora_salida_visita) > ?)
            ORDER BY fecha_visita, hora_entrada_visita
        """, (id_persona, excluir_id_visita, excluir_id_visita, fin_nuevo, inicio_nuevo))
        return cursor.fetchall()
    finally:
        conexion.close()


def obtener_visitas_entrada_manual_por_caida() -> list[sqlite3.Row]:
    """Contrato 03b, decisión 6c: entradas manuales candidatas a 'corrección
    de hora de entrada' por el motivo (quién decide si además siguen dentro
    del plazo es logica/, no esta capa)."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            SELECT v.id_visita, v.fecha_visita, v.hora_entrada_visita, p.nombre_persona
            FROM visita v
            JOIN persona p ON v.id_persona = p.id_persona
            WHERE v.tipo_entrada_visita = 'manual'
              AND v.motivo_manual_entrada_visita = ?
            ORDER BY v.fecha_visita DESC, v.hora_entrada_visita DESC
        """, (MOTIVO_MANUAL_CAIDA_SISTEMA,))
        return cursor.fetchall()
    finally:
        conexion.close()


def obtener_ultima_visita_cerrada_antes_de(id_persona: int, momento: str, excluir_id_visita: int) -> sqlite3.Row | None:
    """La visita cerrada más reciente de esa persona (excluyendo una dada)
    cuyo momento de salida sea anterior a `momento` ('YYYY-MM-DD HH:MM:SS').
    Usado para no dejar que una corrección de entrada se empalme con la
    salida de una visita previa (decisión 6c)."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            SELECT * FROM visita
            WHERE id_persona = ?
              AND id_visita != ?
              AND hora_salida_visita IS NOT NULL
              AND (fecha_visita || ' ' || hora_salida_visita) < ?
            ORDER BY (fecha_visita || ' ' || hora_salida_visita) DESC
            LIMIT 1
        """, (id_persona, excluir_id_visita, momento))
        return cursor.fetchone()
    finally:
        conexion.close()


def actualizar_entrada_visita(
    id_visita: int,
    fecha_entrada: str,
    hora_entrada: str,
    id_captura_retroactiva: int,
    conexion: sqlite3.Connection | None = None,
) -> int:
    """Corrección de hora de entrada (decisión 6c): solo toca fecha/hora de
    entrada y liga la visita a la solicitud que la corrigió.
    fecha_hora_registro_visita NO se toca: sigue diciendo cuándo se
    registró la entrada original."""
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            UPDATE visita SET
                fecha_visita = ?,
                hora_entrada_visita = ?,
                id_captura_retroactiva = ?
            WHERE id_visita = ?""",
                    (fecha_entrada, hora_entrada, id_captura_retroactiva, id_visita))
        if propia:
            conexion.commit()
        return cursor.rowcount
    finally:
        if propia:
            conexion.close()
