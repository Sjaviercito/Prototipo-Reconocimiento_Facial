import pytest
from datetime import datetime, timedelta

from datos.conexion import obtener_conexion
from logica.gestion_retroactiva import registrar_captura
from logica.gestion_visitas import registrar_entrada, registrar_salida


def hace(dias: int) -> str:
    return (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d")


def hoy() -> str:
    return hace(0)


# id_usuario=1 "Op" (operador, captura), id_usuario=2 "Op2" (atiende).
# id_persona=1 "Luis", id_asunto=1 "redes" (sembrados por base_temporal).


def test_captura_visita_completa_queda_pendiente(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    fila = cursor.fetchone()
    cursor.execute("SELECT accion_auditoria FROM auditoria ORDER BY id_auditoria DESC LIMIT 1")
    auditoria = cursor.fetchone()
    conexion.close()

    assert fila["estado"] == "pendiente"
    assert fila["hora_entrada"] == "08:00:00"  # normalizada con segundos
    assert auditoria["accion_auditoria"] == "Captura retroactiva registrada"


def test_captura_visita_completa_sin_hora_salida_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida=None,
        )


def test_captura_visita_completa_mas_de_7_dias_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hace(10), hora_entrada="08:00", hora_salida="10:00",
        )


def test_captura_visita_completa_fecha_futura_da_error(base_temporal):
    manana = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=manana, hora_entrada="08:00", hora_salida="10:00",
        )


def test_captura_visita_completa_salida_antes_que_entrada_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="10:00", hora_salida="08:00",
        )


def test_captura_visita_completa_empalme_con_visita_existente_da_error(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="f2.jpg", tipo_salida_visita="facial")
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hoy(), hora_entrada="00:00", hora_salida="23:59",
        )


def test_captura_visita_completa_empalme_con_otra_pendiente_da_error(base_temporal):
    registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja2.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="09:00", hora_salida="11:00",
        )


def test_captura_motivo_invalido_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Motivo inventado",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
        )


def test_captura_otro_sin_detalle_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Otro",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
        )


def test_captura_tipo_no_permitido_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="algo_raro", id_usuario_captura=1, motivo="Sistema caído", ruta_hoja="hoja1.jpg",
        )


# --- cierre ---

def backdatear_visita(id_visita: int, fecha: str, hora_entrada: str = "08:00:00") -> None:
    """Las pruebas de 'cierre' necesitan una visita de hace días (no
    'ahora mismo'), para que una hora de salida de hoy no quede en el
    futuro respecto a la entrada real."""
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "UPDATE visita SET fecha_visita = ?, hora_entrada_visita = ? WHERE id_visita = ?",
        (fecha, hora_entrada, id_visita),
    )
    conexion.commit()
    conexion.close()


def test_captura_cierre_queda_pendiente(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    backdatear_visita(id_visita, hace(2))
    id_captura = registrar_captura(
        tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_visita_a_cerrar=id_visita, hora_salida="23:00",
    )
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT estado, hora_salida FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    fila = cursor.fetchone()
    conexion.close()
    assert fila["estado"] == "pendiente"
    assert fila["hora_salida"] == "23:00:00"


def test_cierre_salida_antes_que_entrada_da_error(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_visita_a_cerrar=1, hora_salida="00:00:01",
        )


def test_cierre_de_visita_que_no_existe_da_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_visita_a_cerrar=999, hora_salida="10:00",
        )


def test_cierre_dos_capturas_pendientes_para_la_misma_visita_da_error(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    backdatear_visita(id_visita, hace(2))
    registrar_captura(
        tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_visita_a_cerrar=id_visita, hora_salida="22:00",
    )
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="cierre", id_usuario_captura=2, motivo="Falla de red",
            ruta_hoja="hoja2.jpg", id_usuario_atendio=1,
            id_visita_a_cerrar=id_visita, hora_salida="23:00",
        )


# --- correccion_entrada ---

def test_captura_correccion_entrada_queda_pendiente_y_guarda_original(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    visita = obtener_conexion()
    cursor = visita.cursor()
    cursor.execute("SELECT fecha_visita, hora_entrada_visita FROM visita WHERE id_visita = ?", (id_visita,))
    original = cursor.fetchone()
    visita.close()

    id_captura = registrar_captura(
        tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg",
        id_visita_a_corregir=id_visita, fecha_visita=original["fecha_visita"], hora_entrada="06:00",
    )

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "SELECT estado, fecha_entrada_original, hora_entrada_original FROM captura_retroactiva WHERE id_captura_retroactiva = ?",
        (id_captura,),
    )
    fila = cursor.fetchone()
    conexion.close()
    assert fila["estado"] == "pendiente"
    assert fila["fecha_entrada_original"] == original["fecha_visita"]
    assert fila["hora_entrada_original"] == original["hora_entrada_visita"]


def test_correccion_entrada_rechaza_si_la_visita_no_es_manual_por_caida(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg",
            id_visita_a_corregir=id_visita, fecha_visita=hoy(), hora_entrada="06:00",
        )


def test_correccion_entrada_hora_nueva_no_anterior_a_la_registrada_da_error(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT fecha_visita, hora_entrada_visita FROM visita WHERE id_visita = ?", (id_visita,))
    visita = cursor.fetchone()
    conexion.close()
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg",
            id_visita_a_corregir=id_visita, fecha_visita=visita["fecha_visita"],
            hora_entrada=visita["hora_entrada_visita"],  # igual a la registrada, no anterior
        )


def test_correccion_entrada_invade_ultima_salida_da_error(base_temporal):
    fecha = hace(2)

    # primera visita: entra 08:00, sale 10:00 (horas fijas, no depende del reloj real)
    id_v1 = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="f2.jpg", tipo_salida_visita="facial")
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "UPDATE visita SET fecha_visita=?, hora_entrada_visita=?, hora_salida_visita=? WHERE id_visita=?",
        (fecha, "08:00:00", "10:00:00", id_v1),
    )
    conexion.commit()
    conexion.close()

    # segunda visita (manual por caída), mismo día, registrada a las 11:00
    id_v2 = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f3.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("UPDATE visita SET fecha_visita=?, hora_entrada_visita=? WHERE id_visita=?", (fecha, "11:00:00", id_v2))
    conexion.commit()
    conexion.close()

    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg",
            id_visita_a_corregir=id_v2, fecha_visita=fecha, hora_entrada="09:00",  # antes de que saliera de la primera (10:00)
        )


def test_correccion_entrada_solo_una_pendiente_por_visita(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT fecha_visita FROM visita WHERE id_visita = ?", (id_visita,))
    fecha = cursor.fetchone()["fecha_visita"]
    conexion.close()
    registrar_captura(
        tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg",
        id_visita_a_corregir=id_visita, fecha_visita=fecha, hora_entrada="05:00",
    )
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Falla de red",
            ruta_hoja="hoja2.jpg",
            id_visita_a_corregir=id_visita, fecha_visita=fecha, hora_entrada="04:00",
        )
