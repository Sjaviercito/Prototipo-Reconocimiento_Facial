from datetime import datetime

from config import SITE_ACTUAL, PLAZO_CAPTURA_RETROACTIVA_DIAS
from datos.asunto_datos import obtener_asunto
from datos.auditoria_datos import insertar_auditoria
from datos.autorizador_datos import obtener_autorizador
from datos.captura_retroactiva_datos import (
    actualizar_resolucion_captura,
    obtener_capturas_pendientes_empalmadas,
    existe_captura_pendiente_para_visita,
    insertar_captura_retroactiva,
    obtener_captura,
)
from datos.conexion import obtener_conexion
from datos.persona_datos import obtener_persona
from datos.site_datos import obtener_o_crear_site_actual
from datos.visita_datos import (
    actualizar_entrada_visita,
    cerrar_visita,
    obtener_visitas_empalmadas,
    obtener_visitas_entrada_manual_por_caida,
    insertar_visita,
    obtener_ultima_visita_cerrada_antes_de,
    obtener_visita,
)
from dominio import DatosVisita, MOTIVO_MANUAL_CAIDA_SISTEMA, MOTIVO_OTRO, MOTIVOS_RETROACTIVA, TIPOS_CAPTURA_RETROACTIVA
from logica.gestion_reglamento import persona_puede_entrar


class CapturaNoPendienteError(Exception):
    """La captura ya no está pendiente, o la visita que referencia ya se
    resolvió por otro medio. Es un conflicto de estado (409), no un error
    de validación de los datos enviados (400)."""


def validar_motivo_retroactiva(motivo: str | None, detalle: str | None) -> None:
    """Decisión 7 del contrato 03b: motivo obligatorio y de la lista fija;
    con 'Otro', detalle obligatorio (mínimo 5 caracteres sin contar espacios)."""
    if motivo is None:
        raise ValueError("El motivo es obligatorio")
    if motivo not in MOTIVOS_RETROACTIVA:
        raise ValueError("Ese motivo no es válido")
    if motivo == MOTIVO_OTRO:
        detalle_sin_espacios = "".join((detalle or "").split())
        if len(detalle_sin_espacios) < 5:
            raise ValueError("Con el motivo 'Otro' el detalle es obligatorio (mínimo 5 caracteres)")


def _normalizar_hora(hora: str | None) -> str:
    """Acepta 'HH:MM' o 'HH:MM:SS' y siempre regresa 'HH:MM:SS', para que se
    pueda comparar lexicográficamente igual que el resto del esquema."""
    if not hora:
        raise ValueError("La hora es obligatoria")
    hora = hora.strip()
    if len(hora.split(":")) == 2:
        hora = f"{hora}:00"
    try:
        datetime.strptime(hora, "%H:%M:%S")
    except ValueError:
        raise ValueError("Hora inválida")
    return hora


def _parsear_momento(fecha: str, hora: str) -> datetime:
    try:
        return datetime.strptime(f"{fecha} {hora}", "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        raise ValueError("Fecha u hora inválida")


def _dentro_del_plazo(fecha: str) -> bool:
    """Decisión 4: no futura, y hasta PLAZO_CAPTURA_RETROACTIVA_DIAS días atrás."""
    try:
        fecha_dt = datetime.strptime(fecha, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise ValueError("Fecha inválida")
    hoy = datetime.now().date()
    if fecha_dt > hoy:
        return False
    return (hoy - fecha_dt).days <= PLAZO_CAPTURA_RETROACTIVA_DIAS


def _describir_empalmes_visita_completa(
    id_persona: int, fecha_visita: str, hora_entrada: str, hora_salida: str, excluir_captura_id: int | None = None,
) -> tuple[bool, str | None]:
    """Contrato 03b (corrección), decisión 5: el empalme de una visita_completa
    con otra visita (abierta o cerrada) o con otra captura pendiente de la
    misma persona ya no es un error — es un aviso para que el admin decida.
    Regresa (empalme_detectado, descripcion_empalme)."""
    partes = []
    for visita in obtener_visitas_empalmadas(id_persona, fecha_visita, hora_entrada, hora_salida):
        if visita["hora_salida_visita"] is None:
            partes.append(
                f"visita abierta #{visita['id_visita']} (entró {visita['fecha_visita']} {visita['hora_entrada_visita']})"
            )
        else:
            partes.append(
                f"visita #{visita['id_visita']} ({visita['fecha_visita']} {visita['hora_entrada_visita']} a {visita['hora_salida_visita']})"
            )
    for captura in obtener_capturas_pendientes_empalmadas(
        id_persona, fecha_visita, hora_entrada, hora_salida, excluir_id=excluir_captura_id
    ):
        partes.append(
            f"captura pendiente #{captura['id_captura_retroactiva']} "
            f"({captura['fecha_visita']} {captura['hora_entrada']} a {captura['hora_salida']})"
        )
    if not partes:
        return False, None
    return True, "Se empalma con: " + "; ".join(partes)


def validar_captura_visita_completa(
    id_persona: int,
    id_asunto: int,
    fecha_visita: str,
    hora_entrada: str,
    hora_salida: str,
    motivo: str,
    detalle: str | None,
    excluir_captura_id: int | None = None,
) -> tuple[str, str, bool, str | None]:
    """Decisión 5 (corrección). Regresa (hora_entrada, hora_salida,
    empalme_detectado, descripcion_empalme) ya normalizados/calculados.
    El evento retroactivo es independiente de cualquier otro: ni una visita
    abierta ni un empalme con otra visita o captura pendiente bloquean
    capturar ni aprobar — solo generan un aviso para el admin."""
    validar_motivo_retroactiva(motivo, detalle)
    if obtener_persona(id_persona) is None:
        raise ValueError("La persona no existe")
    if obtener_asunto(id_asunto) is None:
        raise ValueError("El asunto no existe")
    if not _dentro_del_plazo(fecha_visita):
        raise ValueError(f"La fecha debe ser de los últimos {PLAZO_CAPTURA_RETROACTIVA_DIAS} días y no puede ser futura")

    hora_entrada = _normalizar_hora(hora_entrada)
    hora_salida = _normalizar_hora(hora_salida)
    if hora_salida <= hora_entrada:
        raise ValueError("La hora de salida debe ser posterior a la de entrada")
    if _parsear_momento(fecha_visita, hora_salida) > datetime.now():
        raise ValueError("La hora de salida no puede ser futura")

    empalme_detectado, descripcion_empalme = _describir_empalmes_visita_completa(
        id_persona, fecha_visita, hora_entrada, hora_salida, excluir_captura_id=excluir_captura_id,
    )

    return hora_entrada, hora_salida, empalme_detectado, descripcion_empalme


def validar_captura_cierre(
    id_visita_a_cerrar: int,
    hora_salida: str,
    motivo: str,
    detalle: str | None,
    excluir_captura_id: int | None = None,
) -> str:
    """Decisión 6b. Regresa hora_salida ya normalizada."""
    validar_motivo_retroactiva(motivo, detalle)
    visita = obtener_visita(id_visita_a_cerrar)
    if visita is None:
        raise ValueError("La visita no existe")
    if visita["hora_salida_visita"] is not None:
        raise CapturaNoPendienteError("Esa visita ya se cerró por otro medio")
    if not _dentro_del_plazo(visita["fecha_visita"]):
        raise ValueError(f"La visita debe ser de los últimos {PLAZO_CAPTURA_RETROACTIVA_DIAS} días")

    hora_salida = _normalizar_hora(hora_salida)
    if hora_salida <= visita["hora_entrada_visita"]:
        raise ValueError("La hora de salida debe ser posterior a la de entrada")
    if _parsear_momento(visita["fecha_visita"], hora_salida) > datetime.now():
        raise ValueError("La hora de salida no puede ser futura")

    if existe_captura_pendiente_para_visita(id_visita_a_cerrar, "id_visita_a_cerrar", excluir_id=excluir_captura_id):
        raise ValueError("Ya hay una captura pendiente para cerrar esta visita")

    return hora_salida


def validar_captura_correccion(
    id_visita_a_corregir: int,
    fecha_entrada_nueva: str,
    hora_entrada_nueva: str,
    motivo: str,
    detalle: str | None,
    excluir_captura_id: int | None = None,
) -> str:
    """Decisión 6c. Regresa hora_entrada_nueva ya normalizada."""
    validar_motivo_retroactiva(motivo, detalle)
    visita = obtener_visita(id_visita_a_corregir)
    if visita is None:
        raise ValueError("La visita no existe")
    if visita["tipo_entrada_visita"] != "manual" or visita["motivo_manual_entrada_visita"] != MOTIVO_MANUAL_CAIDA_SISTEMA:
        raise ValueError("Solo se puede corregir la hora de entrada de una visita manual por caída del sistema")
    if not _dentro_del_plazo(visita["fecha_visita"]):
        raise ValueError(f"La visita debe ser de los últimos {PLAZO_CAPTURA_RETROACTIVA_DIAS} días")
    if not _dentro_del_plazo(fecha_entrada_nueva):
        raise ValueError(f"La hora nueva debe estar dentro de los últimos {PLAZO_CAPTURA_RETROACTIVA_DIAS} días")

    hora_entrada_nueva = _normalizar_hora(hora_entrada_nueva)
    momento_nuevo = _parsear_momento(fecha_entrada_nueva, hora_entrada_nueva)
    momento_registrado = _parsear_momento(visita["fecha_visita"], visita["hora_entrada_visita"])
    if momento_nuevo >= momento_registrado:
        raise ValueError("La hora nueva debe ser anterior a la registrada")
    if momento_nuevo > datetime.now():
        raise ValueError("La hora nueva no puede ser futura")

    anterior = obtener_ultima_visita_cerrada_antes_de(
        visita["id_persona"], momento_registrado.strftime("%Y-%m-%d %H:%M:%S"), id_visita_a_corregir
    )
    if anterior is not None:
        momento_salida_anterior = _parsear_momento(anterior["fecha_visita"], anterior["hora_salida_visita"])
        if momento_nuevo < momento_salida_anterior:
            raise ValueError("La hora nueva no puede ser anterior a la última salida de esa persona")

    if existe_captura_pendiente_para_visita(id_visita_a_corregir, "id_visita_a_corregir", excluir_id=excluir_captura_id):
        raise ValueError("Ya hay una solicitud de corrección pendiente para esta visita")

    return hora_entrada_nueva


def listar_visitas_corregibles() -> list[dict]:
    """Decisión 6c: visitas que de verdad califican para 'corrección de hora
    de entrada' — entrada manual por caída del sistema y, además, dentro del
    plazo (el plazo es una regla de negocio, no vive en datos/)."""
    candidatas = obtener_visitas_entrada_manual_por_caida()
    return [dict(visita) for visita in candidatas if _dentro_del_plazo(visita["fecha_visita"])]


def registrar_captura(
    tipo_captura: str,
    id_usuario_captura: int,
    motivo: str,
    ruta_hoja: str,
    detalle: str | None = None,
    id_usuario_atendio: int | None = None,
    id_persona: int | None = None,
    id_asunto: int | None = None,
    fecha_visita: str | None = None,
    hora_entrada: str | None = None,
    hora_salida: str | None = None,
    id_visita_a_cerrar: int | None = None,
    id_visita_a_corregir: int | None = None,
) -> int:
    """Decisiones 1-3: solo valida y guarda la solicitud; no toca `visita`
    hasta que se aprueba (decisión 2)."""
    if tipo_captura not in TIPOS_CAPTURA_RETROACTIVA:
        raise ValueError("Tipo de captura no válido")

    id_site = obtener_o_crear_site_actual(SITE_ACTUAL)
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if tipo_captura == "visita_completa":
        if id_usuario_atendio is None:
            raise ValueError("El operador que atendió es obligatorio")
        if hora_salida is None:
            raise ValueError("La hora de salida es obligatoria para una visita completa")
        hora_entrada, hora_salida, empalme_detectado, descripcion_empalme = validar_captura_visita_completa(
            id_persona, id_asunto, fecha_visita, hora_entrada, hora_salida, motivo, detalle
        )
        id_captura = insertar_captura_retroactiva(
            tipo_captura="visita_completa", id_site=id_site, id_usuario_captura=id_usuario_captura,
            fecha_hora_captura=ahora, motivo=motivo, ruta_hoja=ruta_hoja, detalle=detalle,
            id_persona=id_persona, id_asunto=id_asunto, fecha_visita=fecha_visita,
            hora_entrada=hora_entrada, hora_salida=hora_salida, id_usuario_atendio=id_usuario_atendio,
            empalme_detectado=int(empalme_detectado), descripcion_empalme=descripcion_empalme,
        )
    elif tipo_captura == "cierre":
        if id_usuario_atendio is None:
            raise ValueError("El operador que atendió es obligatorio")
        hora_salida = validar_captura_cierre(id_visita_a_cerrar, hora_salida, motivo, detalle)
        id_captura = insertar_captura_retroactiva(
            tipo_captura="cierre", id_site=id_site, id_usuario_captura=id_usuario_captura,
            fecha_hora_captura=ahora, motivo=motivo, ruta_hoja=ruta_hoja, detalle=detalle,
            id_visita_a_cerrar=id_visita_a_cerrar, hora_salida=hora_salida, id_usuario_atendio=id_usuario_atendio,
        )
    else:
        # correccion_entrada: decisión 6c no pide id_usuario_atendio, la
        # aprobación no toca id_usuario_entrada/salida de la visita.
        visita_original = obtener_visita(id_visita_a_corregir) if id_visita_a_corregir is not None else None
        hora_entrada_nueva = validar_captura_correccion(id_visita_a_corregir, fecha_visita, hora_entrada, motivo, detalle)
        id_captura = insertar_captura_retroactiva(
            tipo_captura="correccion_entrada", id_site=id_site, id_usuario_captura=id_usuario_captura,
            fecha_hora_captura=ahora, motivo=motivo, ruta_hoja=ruta_hoja, detalle=detalle,
            id_visita_a_corregir=id_visita_a_corregir, fecha_visita=fecha_visita, hora_entrada=hora_entrada_nueva,
            fecha_entrada_original=visita_original["fecha_visita"] if visita_original else None,
            hora_entrada_original=visita_original["hora_entrada_visita"] if visita_original else None,
        )

    insertar_auditoria(id_usuario_captura, "Captura retroactiva registrada", "captura_retroactiva", id_captura)
    return id_captura


def _aprobar_visita_completa(captura, id_usuario_aprueba: int, ahora: str, conexion) -> dict:
    hora_entrada, hora_salida, empalme_detectado, descripcion_empalme = validar_captura_visita_completa(
        captura["id_persona"], captura["id_asunto"], captura["fecha_visita"],
        captura["hora_entrada"], captura["hora_salida"], captura["motivo"], captura["detalle"],
        excluir_captura_id=captura["id_captura_retroactiva"],
    )
    persona = obtener_persona(captura["id_persona"])
    autorizador = obtener_autorizador(persona["id_autorizador"])
    verificacion = persona_puede_entrar(captura["id_persona"])
    sin_firma_reglamento = 0 if verificacion["estado"] == "acepto" else 1

    visita = DatosVisita(
        id_persona=captura["id_persona"],
        id_usuario_entrada=captura["id_usuario_atendio"],
        id_autorizador=persona["id_autorizador"],
        fecha=captura["fecha_visita"],
        hora_entrada=hora_entrada,
        fotografia_entrada=captura["ruta_hoja"],
        tipo_entrada="retroactiva",
        autorizador=autorizador["nombre_autorizador"],
        id_asunto=captura["id_asunto"],
        id_site=captura["id_site"],
        fecha_hora_registro=ahora,
    )
    id_visita = insertar_visita(visita, id_captura_retroactiva=captura["id_captura_retroactiva"], conexion=conexion)
    cerrar_visita(
        id_visita, hora_salida, captura["ruta_hoja"], captura["id_usuario_atendio"],
        tipo_salida_visita="retroactiva", id_captura_retroactiva=captura["id_captura_retroactiva"], conexion=conexion,
    )
    # el aviso de empalme se recalcula aquí: pudo cambiar desde que se
    # capturó (otra visita o captura ya no está, o apareció una nueva)
    filas = actualizar_resolucion_captura(
        captura["id_captura_retroactiva"], "aprobada", id_usuario_aprueba, ahora,
        sin_firma_reglamento=sin_firma_reglamento,
        empalme_detectado=int(empalme_detectado), descripcion_empalme=descripcion_empalme,
        conexion=conexion,
    )
    if filas != 1:
        raise CapturaNoPendienteError("Esa captura ya no estaba pendiente")
    return {"id_visita": id_visita}


def _aprobar_cierre(captura, id_usuario_aprueba: int, ahora: str, conexion) -> dict:
    hora_salida = validar_captura_cierre(
        captura["id_visita_a_cerrar"], captura["hora_salida"], captura["motivo"], captura["detalle"],
        excluir_captura_id=captura["id_captura_retroactiva"],
    )
    filas = cerrar_visita(
        captura["id_visita_a_cerrar"], hora_salida, captura["ruta_hoja"], captura["id_usuario_atendio"],
        tipo_salida_visita="retroactiva", id_captura_retroactiva=captura["id_captura_retroactiva"], conexion=conexion,
    )
    if filas != 1:
        raise CapturaNoPendienteError("Esa visita ya no se pudo cerrar")
    filas = actualizar_resolucion_captura(
        captura["id_captura_retroactiva"], "aprobada", id_usuario_aprueba, ahora, conexion=conexion,
    )
    if filas != 1:
        raise CapturaNoPendienteError("Esa captura ya no estaba pendiente")
    return {"id_visita": captura["id_visita_a_cerrar"]}


def _aprobar_correccion(captura, id_usuario_aprueba: int, ahora: str, conexion) -> dict:
    hora_entrada_nueva = validar_captura_correccion(
        captura["id_visita_a_corregir"], captura["fecha_visita"], captura["hora_entrada"],
        captura["motivo"], captura["detalle"], excluir_captura_id=captura["id_captura_retroactiva"],
    )
    actualizar_entrada_visita(
        captura["id_visita_a_corregir"], captura["fecha_visita"], hora_entrada_nueva,
        captura["id_captura_retroactiva"], conexion=conexion,
    )
    filas = actualizar_resolucion_captura(
        captura["id_captura_retroactiva"], "aprobada", id_usuario_aprueba, ahora, conexion=conexion,
    )
    if filas != 1:
        raise CapturaNoPendienteError("Esa captura ya no estaba pendiente")
    return {"id_visita": captura["id_visita_a_corregir"]}


_APROBADORES_POR_TIPO = {
    "visita_completa": _aprobar_visita_completa,
    "cierre": _aprobar_cierre,
    "correccion_entrada": _aprobar_correccion,
}


def aprobar_captura(id_captura_retroactiva: int, id_usuario_aprueba: int) -> dict:
    """Decisiones 1, 5, 6b, 6c y 12. Atómica: insertar/actualizar la visita,
    actualizar la captura y escribir la auditoría van en una sola
    transacción (mismo patrón que registrar_persona)."""
    captura = obtener_captura(id_captura_retroactiva)
    if captura is None:
        raise ValueError("La captura no existe")
    if captura["estado"] != "pendiente":
        raise CapturaNoPendienteError("Esa captura ya fue resuelta")
    if captura["id_usuario_captura"] == id_usuario_aprueba:
        raise PermissionError("Nadie puede aprobar su propia captura")

    aprobador = _APROBADORES_POR_TIPO[captura["tipo_captura"]]
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conexion = obtener_conexion()
    try:
        resultado = aprobador(captura, id_usuario_aprueba, ahora, conexion)
        # decisión 12: la aprobación también deja constancia del id de la
        # visita creada/tocada; auditoria no tiene un campo libre para eso,
        # así que se incluye en el texto de la acción.
        accion = f"Captura retroactiva aprobada (visita {resultado['id_visita']})"
        insertar_auditoria(
            id_usuario_aprueba, accion, "captura_retroactiva",
            id_captura_retroactiva, conexion=conexion,
        )
        conexion.commit()
        return resultado
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def rechazar_captura(id_captura_retroactiva: int, id_usuario_rechaza: int, motivo_rechazo: str | None) -> None:
    """Decisión 10: motivo obligatorio, mínimo 5 caracteres sin contar
    espacios. Una captura rechazada no se edita ni se borra."""
    motivo_sin_espacios = "".join((motivo_rechazo or "").split())
    if len(motivo_sin_espacios) < 5:
        raise ValueError("El motivo de rechazo es obligatorio (mínimo 5 caracteres)")

    captura = obtener_captura(id_captura_retroactiva)
    if captura is None:
        raise ValueError("La captura no existe")
    if captura["estado"] != "pendiente":
        raise CapturaNoPendienteError("Esa captura ya fue resuelta")

    conexion = obtener_conexion()
    try:
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # rechazar no recalcula el aviso de empalme (eso solo pasa al
        # aprobar); se conserva el que ya tenía la captura, para no perder
        # la evidencia de por qué se rechazó
        filas = actualizar_resolucion_captura(
            id_captura_retroactiva, "rechazada", id_usuario_rechaza, ahora,
            motivo_rechazo=motivo_rechazo,
            empalme_detectado=captura["empalme_detectado"], descripcion_empalme=captura["descripcion_empalme"],
            conexion=conexion,
        )
        if filas != 1:
            raise CapturaNoPendienteError("Esa captura ya fue resuelta")
        insertar_auditoria(
            id_usuario_rechaza, "Captura retroactiva rechazada", "captura_retroactiva",
            id_captura_retroactiva, conexion=conexion,
        )
        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()
