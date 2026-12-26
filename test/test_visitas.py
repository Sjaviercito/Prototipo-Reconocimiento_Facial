import pytest
from logica.gestion_visitas import registrar_entrada, registrar_salida
from datos.visita_datos import tiene_visita_abierta
from datos.conexion import obtener_conexion
from datos.site_datos import obtener_o_crear_site_actual


def test_registrar_entrada_crea_visita(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1,
        id_usuario_entrada=1,
        ruta_foto="foto.jpg",
        tipo_entrada_visita="facial",
        id_asunto=1
    )
    assert id_visita == 1


def test_registrar_entrada_con_asunto_inexistente_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1,
            id_usuario_entrada=1,
            ruta_foto="foto.jpg",
            tipo_entrada_visita="facial",
            id_asunto=999
        )
    assert not tiene_visita_abierta(1)  # no se insertó la visita


def test_registrar_entrada_dos_veces_lanza_error(base_temporal):
    registrar_entrada(
        id_persona=1,
        id_usuario_entrada=1,
        ruta_foto="foto.jpg",
        tipo_entrada_visita="facial",
        id_asunto=1
    )
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1,
            id_usuario_entrada=1,
            ruta_foto="foto2.jpg",
            tipo_entrada_visita="facial",
            id_asunto=1
        )


# --- Contrato 03: fichaje manual ---

def test_registrar_entrada_manual_sin_motivo_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
            tipo_entrada_visita="manual", id_asunto=1,
        )


def test_registrar_entrada_manual_motivo_fuera_de_lista_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
            tipo_entrada_visita="manual", id_asunto=1,
            motivo_manual="Motivo que no existe en la lista",
        )


def test_registrar_entrada_manual_otro_sin_detalle_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
            tipo_entrada_visita="manual", id_asunto=1,
            motivo_manual="Otro",
        )


def test_registrar_entrada_manual_otro_detalle_de_puros_espacios_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
            tipo_entrada_visita="manual", id_asunto=1,
            motivo_manual="Otro", detalle_manual="      ",
        )


def test_registrar_entrada_manual_caida_del_sistema_sin_detalle_no_lanza_error(base_temporal):
    # decisión 3: solo "Otro" exige detalle obligatorio; los demás motivos
    # (incluido "Entró durante caída del sistema") lo dejan opcional.
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
        tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    assert id_visita == 1


def test_registrar_entrada_manual_guarda_motivo_detalle_site_y_queda_auditada(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
        tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Otro", detalle_manual="se le olvidó el gafete",
    )

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM visita WHERE id_visita = ?", (id_visita,))
    fila = cursor.fetchone()
    cursor.execute("SELECT accion_auditoria FROM auditoria ORDER BY id_auditoria DESC LIMIT 1")
    auditoria = cursor.fetchone()
    conexion.close()

    assert fila["tipo_entrada_visita"] == "manual"
    assert fila["motivo_manual_entrada_visita"] == "Otro"
    assert fila["detalle_manual_entrada_visita"] == "se le olvidó el gafete"
    assert fila["id_site"] is not None
    assert fila["fecha_hora_registro_visita"] is not None
    assert auditoria["accion_auditoria"] == "Registro Entrada Manual"


def test_registrar_salida_manual_guarda_tipo_y_motivo_y_queda_auditada(base_temporal):
    registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
        tipo_entrada_visita="facial", id_asunto=1,
    )
    id_visita = registrar_salida(
        id_persona=1, id_usuario_salida=1, fotografia_salida_visita="foto_salida.jpg",
        tipo_salida_visita="manual", motivo_manual="Mala iluminación",
    )

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM visita WHERE id_visita = ?", (id_visita,))
    fila = cursor.fetchone()
    cursor.execute("SELECT accion_auditoria FROM auditoria ORDER BY id_auditoria DESC LIMIT 1")
    auditoria = cursor.fetchone()
    conexion.close()

    assert fila["tipo_salida_visita"] == "manual"
    assert fila["motivo_manual_salida_visita"] == "Mala iluminación"
    assert auditoria["accion_auditoria"] == "Registro Salida Manual"


def test_registrar_entrada_y_salida_facial_sigue_guardando_facial_y_site(base_temporal):
    # regresión: el facial no cambia su tipo ni deja de llenar fecha_hora_registro/id_site
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="foto.jpg",
        tipo_entrada_visita="facial", id_asunto=1,
    )
    registrar_salida(
        id_persona=1, id_usuario_salida=1, fotografia_salida_visita="foto_salida.jpg",
        tipo_salida_visita="facial",
    )

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM visita WHERE id_visita = ?", (id_visita,))
    fila = cursor.fetchone()
    conexion.close()

    assert fila["tipo_entrada_visita"] == "facial"
    assert fila["tipo_salida_visita"] == "facial"
    assert fila["id_site"] is not None
    assert fila["fecha_hora_registro_visita"] is not None
    assert fila["motivo_manual_entrada_visita"] is None
    assert fila["motivo_manual_salida_visita"] is None


def test_obtener_o_crear_site_actual_es_idempotente(base_temporal):
    # base_temporal ya corrió crear_tablas(), que siembra SITE_ACTUAL una vez
    id_primera_vez = obtener_o_crear_site_actual("Site de prueba")
    id_segunda_vez = obtener_o_crear_site_actual("Site de prueba")
    assert id_primera_vez == id_segunda_vez

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT COUNT(*) AS total FROM site WHERE nombre_site = ?", ("Site de prueba",))
    total = cursor.fetchone()["total"]
    conexion.close()
    assert total == 1