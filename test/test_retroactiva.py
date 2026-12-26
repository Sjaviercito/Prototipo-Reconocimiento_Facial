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
