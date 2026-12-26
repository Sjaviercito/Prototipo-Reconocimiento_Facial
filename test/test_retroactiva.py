import pytest
from datetime import datetime, timedelta

from datos.captura_retroactiva_datos import obtener_captura
from datos.conexion import obtener_conexion
from datos.visita_datos import tiene_visita_abierta, obtener_visita
from logica import gestion_retroactiva as gr
from logica.gestion_retroactiva import (
    CapturaNoPendienteError,
    aprobar_captura,
    registrar_captura,
    rechazar_captura,
)
from logica.gestion_visitas import registrar_entrada, registrar_salida


def hace(dias: int) -> str:
    return (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d")


def hoy() -> str:
    return hace(0)


# id_usuario=1 "Op" (operador, captura), id_usuario=2 "Op2" (operador, puede
# "atender" o aprobar-mal), id_usuario=3 "Admin" (aprueba/rechaza).
# id_persona=1 "Luis", id_asunto=1 "redes" (sembrados por base_temporal).


# --- registrar_captura: visita_completa ---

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


def test_captura_visita_completa_hora_salida_futura_da_error(base_temporal, monkeypatch):
    # mockear "ahora" (igual que test_revalidacion_del_plazo_al_aprobar) en
    # vez de usar un reloj real cerca de medianoche, para que el caso no sea
    # intermitente.
    class AhoraFijo(gr.datetime):
        @classmethod
        def now(cls):
            return gr.datetime(2026, 1, 1, 10, 0, 0)

    monkeypatch.setattr(gr, "datetime", AhoraFijo)
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_persona=1, id_asunto=1, fecha_visita="2026-01-01", hora_entrada="08:00", hora_salida="11:00",
        )


# --- Contrato 03b (corrección): independencia del evento retroactivo ---
# una visita abierta, o un empalme con otra visita/captura, ya no bloquean
# nada: solo generan un aviso para que decida el admin.

def test_persona_adentro_hoy_no_bloquea_capturar_ni_aprobar_visita_pasada(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    assert tiene_visita_abierta(1)

    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    fila = obtener_captura(id_captura)
    assert fila["empalme_detectado"] == 0  # hoy no se empalma con hace 2 días

    resultado = aprobar_captura(id_captura, id_usuario_aprueba=3)
    assert resultado["id_visita"] is not None
    assert tiene_visita_abierta(1)  # la visita de hoy sigue intacta: eventos independientes


def test_empalme_con_visita_abierta_genera_aviso_sin_bloquear(base_temporal):
    id_visita_abierta = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    backdatear_visita(id_visita_abierta, hace(1), "08:00:00")  # sigue abierta, pero de ayer

    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(1), hora_entrada="10:00", hora_salida="12:00",
    )
    fila = obtener_captura(id_captura)
    assert fila["empalme_detectado"] == 1
    assert f"#{id_visita_abierta}" in fila["descripcion_empalme"]

    resultado = aprobar_captura(id_captura, id_usuario_aprueba=3)
    assert resultado["id_visita"] is not None
    assert tiene_visita_abierta(1)  # la visita abierta original no se toca


def test_empalme_con_visita_cerrada_genera_aviso_sin_bloquear(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="f2.jpg", tipo_salida_visita="facial")
    backdatear_visita(id_visita, hace(2))
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("UPDATE visita SET hora_salida_visita = '10:00:00' WHERE id_visita = ?", (id_visita,))
    conexion.commit()
    conexion.close()

    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="09:00", hora_salida="11:00",
    )
    fila = obtener_captura(id_captura)
    assert fila["empalme_detectado"] == 1
    assert f"#{id_visita}" in fila["descripcion_empalme"]

    resultado = aprobar_captura(id_captura, id_usuario_aprueba=3)
    assert resultado["id_visita"] is not None


def test_empalme_con_otra_captura_pendiente_genera_aviso_sin_bloquear(base_temporal):
    primera = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    segunda = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja2.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="09:00", hora_salida="11:00",
    )
    fila = obtener_captura(segunda)
    assert fila["empalme_detectado"] == 1
    assert f"#{primera}" in fila["descripcion_empalme"]

    aprobar_captura(primera, id_usuario_aprueba=3)
    resultado = aprobar_captura(segunda, id_usuario_aprueba=3)
    assert resultado["id_visita"] is not None


def test_aviso_de_empalme_se_recalcula_al_aprobar(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    assert obtener_captura(id_captura)["empalme_detectado"] == 0

    # aparece una visita que sí se empalma, después de haber capturado
    id_visita_nueva = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="fx.jpg", tipo_entrada_visita="facial", id_asunto=1)
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fy.jpg", tipo_salida_visita="facial")
    backdatear_visita(id_visita_nueva, hace(2), "09:00:00")
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("UPDATE visita SET hora_salida_visita = '09:30:00' WHERE id_visita = ?", (id_visita_nueva,))
    conexion.commit()
    conexion.close()

    aprobar_captura(id_captura, id_usuario_aprueba=3)
    fila = obtener_captura(id_captura)
    assert fila["empalme_detectado"] == 1
    assert f"#{id_visita_nueva}" in fila["descripcion_empalme"]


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


# --- aprobar_captura: visita_completa ---

def test_aprobar_visita_completa_crea_la_visita(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    antes_de_aprobar = datetime.now().replace(microsecond=0)
    resultado = aprobar_captura(id_captura, id_usuario_aprueba=3)
    id_visita = resultado["id_visita"]

    visita = obtener_visita(id_visita)
    assert visita["tipo_entrada_visita"] == "retroactiva"
    assert visita["tipo_salida_visita"] == "retroactiva"
    assert visita["id_captura_retroactiva"] == id_captura
    assert visita["id_usuario_entrada"] == 2  # el que atendió, no el que capturó
    assert visita["id_site"] is not None
    assert visita["fecha_visita"] == hace(2)
    assert visita["hora_entrada_visita"] == "08:00:00"
    assert visita["hora_salida_visita"] == "10:00:00"
    # fecha_hora_registro_visita (contrato 03) se llena con el momento de la
    # aprobación, no con el de la captura ni con el de la visita real
    registro = datetime.strptime(visita["fecha_hora_registro_visita"], "%Y-%m-%d %H:%M:%S")
    assert registro >= antes_de_aprobar

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT estado FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    assert cursor.fetchone()["estado"] == "aprobada"
    cursor.execute("SELECT accion_auditoria FROM auditoria ORDER BY id_auditoria DESC LIMIT 1")
    assert f"visita {id_visita}" in cursor.fetchone()["accion_auditoria"]
    conexion.close()


def test_aprobar_marca_sin_firma_reglamento_si_no_firmo(base_temporal):
    # base_temporal no inserta ningún reglamento vigente real
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT sin_firma_reglamento FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    assert cursor.fetchone()["sin_firma_reglamento"] == 1
    conexion.close()


def test_aprobar_marca_con_firma_si_ya_firmo(base_temporal, monkeypatch):
    from logica import gestion_reglamento
    monkeypatch.setattr(
        gestion_reglamento, "obtener_reglamento_vigente",
        lambda: {"id_reglamento": 1, "nombre_version_reglamento": "v1"},
    )
    monkeypatch.setattr(gestion_reglamento, "obtener_firma", lambda id_p, id_r: {"id_firma": 1})

    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT sin_firma_reglamento FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    assert cursor.fetchone()["sin_firma_reglamento"] == 0
    conexion.close()


def test_nadie_aprueba_su_propia_captura(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    with pytest.raises(PermissionError):
        aprobar_captura(id_captura, id_usuario_aprueba=1)


def test_aprobar_algo_ya_resuelto_da_conflicto(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)
    with pytest.raises(CapturaNoPendienteError):
        aprobar_captura(id_captura, id_usuario_aprueba=3)


def test_aprobar_con_lectura_obsoleta_de_estado_no_duplica_la_visita(base_temporal, monkeypatch):
    # actualizar_resolucion_captura exige estado = 'pendiente' en el WHERE:
    # aquí se simula que aprobar_captura lee un snapshot obsoleto (como si
    # otra resolución ya hubiera corrido justo antes) para probar que ese
    # WHERE, no solo el chequeo inicial, es lo que evita la segunda visita.
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    captura_obsoleta = dict(obtener_captura(id_captura))
    monkeypatch.setattr(gr, "obtener_captura", lambda _id: captura_obsoleta)

    aprobar_captura(id_captura, id_usuario_aprueba=3)
    with pytest.raises(CapturaNoPendienteError):
        aprobar_captura(id_captura, id_usuario_aprueba=3)

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT COUNT(*) AS total FROM visita WHERE id_persona = 1")
    assert cursor.fetchone()["total"] == 1  # no se duplicó
    conexion.close()


def test_revalidacion_del_plazo_al_aprobar(base_temporal, monkeypatch):
    # se captura hace 6 días (dentro del plazo)...
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(6), hora_entrada="08:00", hora_salida="10:00",
    )
    # ...pero se aprueba "3 días después" (ya serían 9 días): mockear "ahora"
    hoy_real = gr.datetime

    class FechaFutura(hoy_real):
        @classmethod
        def now(cls):
            return hoy_real.now() + timedelta(days=3)

    monkeypatch.setattr(gr, "datetime", FechaFutura)
    with pytest.raises(ValueError):
        aprobar_captura(id_captura, id_usuario_aprueba=3)


def test_aprobar_visita_completa_es_atomica_si_falla_la_auditoria(base_temporal, monkeypatch):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )

    def insertar_auditoria_falsa(*args, **kwargs):
        raise Exception("fallo simulado")

    monkeypatch.setattr(gr, "insertar_auditoria", insertar_auditoria_falsa)
    with pytest.raises(Exception):
        aprobar_captura(id_captura, id_usuario_aprueba=3)

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT COUNT(*) AS total FROM visita WHERE id_persona = 1")
    assert cursor.fetchone()["total"] == 0  # no quedó ninguna visita a medias
    cursor.execute("SELECT estado FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    assert cursor.fetchone()["estado"] == "pendiente"  # tampoco cambió el estado
    conexion.close()


# --- rechazar_captura ---

def test_rechazar_sin_motivo_da_error(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    with pytest.raises(ValueError):
        rechazar_captura(id_captura, id_usuario_rechaza=3, motivo_rechazo="")


def test_rechazar_con_motivo_queda_rechazada(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    rechazar_captura(id_captura, id_usuario_rechaza=3, motivo_rechazo="la hoja no es legible")

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT estado, motivo_rechazo FROM captura_retroactiva WHERE id_captura_retroactiva = ?", (id_captura,))
    fila = cursor.fetchone()
    cursor.execute("SELECT accion_auditoria FROM auditoria ORDER BY id_auditoria DESC LIMIT 1")
    auditoria = cursor.fetchone()
    conexion.close()

    assert fila["estado"] == "rechazada"
    assert fila["motivo_rechazo"] == "la hoja no es legible"
    assert auditoria["accion_auditoria"] == "Captura retroactiva rechazada"


def test_rechazar_algo_ya_resuelto_da_conflicto(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    rechazar_captura(id_captura, id_usuario_rechaza=3, motivo_rechazo="motivo valido aqui")
    with pytest.raises(CapturaNoPendienteError):
        rechazar_captura(id_captura, id_usuario_rechaza=3, motivo_rechazo="otro motivo valido")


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


def test_captura_cierre_pendiente_y_aprobar_cierra_la_visita(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    backdatear_visita(id_visita, hace(2))
    id_captura = registrar_captura(
        tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_visita_a_cerrar=id_visita, hora_salida="23:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)

    visita = obtener_visita(id_visita)
    assert visita["hora_salida_visita"] == "23:00:00"
    assert visita["tipo_salida_visita"] == "retroactiva"
    assert visita["id_usuario_salida"] == 2
    assert visita["id_captura_retroactiva"] == id_captura
    assert not tiene_visita_abierta(1)


def test_cierre_de_visita_ya_cerrada_por_otro_medio_da_conflicto(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    backdatear_visita(id_visita, hace(2))
    id_captura = registrar_captura(
        tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
        ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
        id_visita_a_cerrar=id_visita, hora_salida="23:00",
    )
    # la visita se cierra por el flujo normal antes de que se apruebe la captura
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="f2.jpg", tipo_salida_visita="facial")

    with pytest.raises(CapturaNoPendienteError):
        aprobar_captura(id_captura, id_usuario_aprueba=3)


def test_cierre_salida_antes_que_entrada_da_error(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    visita = obtener_visita(1)
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="cierre", id_usuario_captura=1, motivo="Sin energía eléctrica",
            ruta_hoja="hoja1.jpg", id_usuario_atendio=2,
            id_visita_a_cerrar=1, hora_salida="00:00:01",
        )


# --- correccion_entrada ---

def test_correccion_entrada_aprobar_cambia_la_hora_y_conserva_la_original(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    visita_antes = obtener_visita(id_visita)
    fecha_original = visita_antes["fecha_visita"]
    hora_original = visita_antes["hora_entrada_visita"]
    registro_antes = visita_antes["fecha_hora_registro_visita"]

    id_captura = registrar_captura(
        tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg",
        id_visita_a_corregir=id_visita, fecha_visita=fecha_original, hora_entrada="06:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)

    visita_despues = obtener_visita(id_visita)
    assert visita_despues["hora_entrada_visita"] == "06:00:00"
    assert visita_despues["id_captura_retroactiva"] == id_captura
    assert visita_despues["fecha_hora_registro_visita"] == registro_antes  # no cambia

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "SELECT fecha_entrada_original, hora_entrada_original FROM captura_retroactiva WHERE id_captura_retroactiva = ?",
        (id_captura,),
    )
    fila = cursor.fetchone()
    conexion.close()
    assert fila["fecha_entrada_original"] == fecha_original
    assert fila["hora_entrada_original"] == hora_original


def test_correccion_entrada_rechaza_si_la_visita_no_es_manual_por_caida(base_temporal):
    id_visita = registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    visita = obtener_visita(id_visita)
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
            ruta_hoja="hoja1.jpg",
            id_visita_a_corregir=id_visita, fecha_visita=visita["fecha_visita"], hora_entrada="06:00",
        )


def test_correccion_entrada_hora_nueva_no_anterior_a_la_registrada_da_error(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    visita = obtener_visita(id_visita)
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
    visita = obtener_visita(id_visita)
    registrar_captura(
        tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja1.jpg",
        id_visita_a_corregir=id_visita, fecha_visita=visita["fecha_visita"], hora_entrada="05:00",
    )
    with pytest.raises(ValueError):
        registrar_captura(
            tipo_captura="correccion_entrada", id_usuario_captura=1, motivo="Falla de red",
            ruta_hoja="hoja2.jpg",
            id_visita_a_corregir=id_visita, fecha_visita=visita["fecha_visita"], hora_entrada="04:00",
        )
