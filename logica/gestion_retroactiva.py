from datetime import datetime

from config import SITE_ACTUAL, PLAZO_CAPTURA_RETROACTIVA_DIAS
from datos.asunto_datos import obtener_asunto
from datos.auditoria_datos import insertar_auditoria
from datos.captura_retroactiva_datos import (
    existe_captura_pendiente_empalmada,
    existe_captura_pendiente_para_visita,
    insertar_captura_retroactiva,
)
from datos.persona_datos import obtener_persona
from datos.site_datos import obtener_o_crear_site_actual
from datos.visita_datos import (
    existe_empalme_visita,
    obtener_ultima_visita_cerrada_antes_de,
    obtener_visita,
    tiene_visita_abierta,
)
from dominio import MOTIVO_OTRO, MOTIVOS_RETROACTIVA, TIPOS_CAPTURA_RETROACTIVA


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


def validar_captura_visita_completa(
    id_persona: int,
    id_asunto: int,
    fecha_visita: str,
    hora_entrada: str,
    hora_salida: str,
    motivo: str,
    detalle: str | None,
    excluir_captura_id: int | None = None,
) -> tuple[str, str]:
    """Decisión 5. Regresa (hora_entrada, hora_salida) ya normalizadas."""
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

    if tiene_visita_abierta(id_persona):
        raise ValueError("La persona ya tiene una visita abierta; para eso está la entrada manual")
    if existe_empalme_visita(id_persona, fecha_visita, hora_entrada, hora_salida):
        raise ValueError("Esa persona ya tiene una visita registrada que se empalma con este horario")
    if existe_captura_pendiente_empalmada(id_persona, fecha_visita, hora_entrada, hora_salida, excluir_id=excluir_captura_id):
        raise ValueError("Ya hay otra captura pendiente de esa persona que se empalma con este horario")

    return hora_entrada, hora_salida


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
    if visita["tipo_entrada_visita"] != "manual" or visita["motivo_manual_entrada_visita"] != "Entró durante caída del sistema":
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
    hasta que se aprueba (decisión 2).

    Soporta los tres tipos (decisión 6c: TIPOS_CAPTURA_RETROACTIVA)."""
    if tipo_captura not in TIPOS_CAPTURA_RETROACTIVA:
        raise ValueError("Tipo de captura no válido")

    id_site = obtener_o_crear_site_actual(SITE_ACTUAL)
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if tipo_captura == "visita_completa":
        if id_usuario_atendio is None:
            raise ValueError("El operador que atendió es obligatorio")
        if hora_salida is None:
            raise ValueError("La hora de salida es obligatoria para una visita completa")
        hora_entrada, hora_salida = validar_captura_visita_completa(
            id_persona, id_asunto, fecha_visita, hora_entrada, hora_salida, motivo, detalle
        )
        id_captura = insertar_captura_retroactiva(
            tipo_captura="visita_completa", id_site=id_site, id_usuario_captura=id_usuario_captura,
            fecha_hora_captura=ahora, motivo=motivo, ruta_hoja=ruta_hoja, detalle=detalle,
            id_persona=id_persona, id_asunto=id_asunto, fecha_visita=fecha_visita,
            hora_entrada=hora_entrada, hora_salida=hora_salida, id_usuario_atendio=id_usuario_atendio,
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
