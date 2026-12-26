from datos.persona_datos import obtener_persona
from datos.autorizador_datos import obtener_autorizador
from datos.asunto_datos import obtener_asunto
from datos.site_datos import obtener_o_crear_site_actual
from datos.visita_datos import tiene_visita_abierta, insertar_visita, obtener_visita_abierta, cerrar_visita, obtener_ultima_visita
from datos.auditoria_datos import insertar_auditoria
from datetime import datetime
from dominio import DatosVisita, MOTIVOS_MANUAL, MOTIVO_OTRO
from config import SITE_ACTUAL


def _validar_motivo_manual(motivo: str | None, detalle: str | None) -> None:
    """Decisión 3 del contrato 03: motivo obligatorio y de la lista fija;
    con 'Otro', detalle obligatorio (mínimo 5 caracteres sin contar espacios).
    Con los demás motivos el detalle es opcional."""
    if motivo is None:
        raise ValueError("El motivo es obligatorio en el fichaje manual")
    if motivo not in MOTIVOS_MANUAL:
        raise ValueError("Ese motivo no es válido")
    if motivo == MOTIVO_OTRO:
        detalle_sin_espacios = "".join((detalle or "").split())
        if len(detalle_sin_espacios) < 5:
            raise ValueError("Con el motivo 'Otro' el detalle es obligatorio (mínimo 5 caracteres)")


def registrar_entrada(
    id_persona: int,
    id_usuario_entrada: int,
    ruta_foto: str,
    tipo_entrada_visita: str,
    id_asunto: int,
    motivo_manual: str | None = None,
    detalle_manual: str | None = None,
) -> int:
    if tipo_entrada_visita == "manual":
        _validar_motivo_manual(motivo_manual, detalle_manual)
    if obtener_asunto(id_asunto) is None:
        raise ValueError("El asunto no existe")
    if tiene_visita_abierta(id_persona):
        raise ValueError("La persona ya tiene una visita abierta")
    persona = obtener_persona(id_persona)
    if persona is None:
        raise ValueError("La persona no existe")
    autorizador_id = persona["id_autorizador"]
    autorizador = obtener_autorizador(autorizador_id)
    autorizador_nombre = autorizador["nombre_autorizador"]
    id_site = obtener_o_crear_site_actual(SITE_ACTUAL)
    ahora = datetime.now()
    visita = DatosVisita(
        id_persona=id_persona,
        id_usuario_entrada=id_usuario_entrada,
        id_autorizador=autorizador_id,
        fecha=ahora.strftime("%Y-%m-%d"),
        hora_entrada=ahora.strftime("%H:%M:%S"),
        fotografia_entrada=ruta_foto,
        tipo_entrada=tipo_entrada_visita,
        autorizador=autorizador_nombre,
        id_asunto=id_asunto,
        id_site=id_site,
        fecha_hora_registro=ahora.strftime("%Y-%m-%d %H:%M:%S"),
        motivo_manual_entrada=motivo_manual,
        detalle_manual_entrada=detalle_manual,
    )
    id_visita = insertar_visita(visita)
    accion = "Registro Entrada Manual" if tipo_entrada_visita == "manual" else "Registro Entrada"
    insertar_auditoria(
        id_usuario_entrada,
        accion,
        "Visita",
        id_visita
    )
    return id_visita

def registrar_salida(
    id_persona: int,
    id_usuario_salida: int,
    fotografia_salida_visita: str,
    tipo_salida_visita: str,
    motivo_manual: str | None = None,
    detalle_manual: str | None = None,
) -> int:
    if tipo_salida_visita == "manual":
        _validar_motivo_manual(motivo_manual, detalle_manual)
    if not tiene_visita_abierta(id_persona):
        raise ValueError("No se puede registrar salida. La persona no tiene visita abierta")

    visita = obtener_visita_abierta(id_persona)
    id_visita = visita["id_visita"]
    hora_salida_visita = datetime.now().strftime("%H:%M:%S")
    filas = cerrar_visita(
        id_visita, hora_salida_visita, fotografia_salida_visita, id_usuario_salida,
        tipo_salida_visita, motivo_manual, detalle_manual,
    )
    if filas == 1:
        accion = "Registro Salida Manual" if tipo_salida_visita == "manual" else "Registro Salida"
        insertar_auditoria(
            id_usuario_salida,
            accion,
            "Visita",
            id_visita
        )
        return id_visita
    else:
        raise ValueError("No se pudo cerrar la visita")

def puede_procesar(id_persona: int, cooldow_segundos: int) -> bool:
    ultima = obtener_ultima_visita(id_persona)
    if ultima is None:
        return True
    if ultima["hora_salida_visita"] is not None:
        hora_evento = ultima["hora_salida_visita"]
    else:
        hora_evento = ultima["hora_entrada_visita"]
    momento_evento = f"{ultima['fecha_visita']} {hora_evento}"
    resultado = datetime.strptime(momento_evento, "%Y-%m-%d %H:%M:%S")
    tiempo_transcurido = datetime.now() - resultado
    if tiempo_transcurido.total_seconds() < cooldow_segundos:
        return False
    return True
