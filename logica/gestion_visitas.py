import math

from datos.persona_datos import obtener_persona
from datos.autorizador_datos import obtener_autorizador
from datos.asunto_datos import obtener_asunto
from datos.site_datos import obtener_o_crear_site_actual
from datos.usuario_datos import obtener_usuario
from datos.visita_datos import (
    tiene_visita_abierta, insertar_visita, obtener_visita_abierta, cerrar_visita, obtener_ultima_visita,
    obtener_visitas_abiertas_detalle, obtener_visitas_filtradas, contar_visitas_filtradas,
)
from datos.auditoria_datos import insertar_auditoria
from datetime import datetime, timedelta
from dominio import DatosVisita, MOTIVOS_MANUAL, MOTIVO_OTRO, TIPOS_ENTRADA_VISITA
from config import SITE_ACTUAL, VISITAS_POR_PAGINA
from utils.exportar_excel import generar_excel_bitacora


def validar_motivo_manual(motivo: str | None, detalle: str | None) -> None:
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
        validar_motivo_manual(motivo_manual, detalle_manual)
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
        validar_motivo_manual(motivo_manual, detalle_manual)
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


# --- Contrato 04: panel (quién está adentro, historial filtrado, Excel) ---

def listar_personas_dentro() -> list[dict]:
    """Decisión 1. El tiempo que llevan adentro no se calcula aquí: lo hace
    el frontend en cada ciclo de polling, a partir de fecha/hora de entrada."""
    return [dict(fila) for fila in obtener_visitas_abiertas_detalle()]


def validar_filtros_historial(desde: str, hasta: str, tipo_entrada: str | None, id_asunto: int | None) -> None:
    """Decisión 2: falla antes de tocar la consulta filtrada (fail-fast)."""
    try:
        fecha_desde = datetime.strptime(desde, "%Y-%m-%d").date()
        fecha_hasta = datetime.strptime(hasta, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise ValueError("Las fechas deben tener formato YYYY-MM-DD")
    if fecha_desde > fecha_hasta:
        raise ValueError("'desde' no puede ser posterior a 'hasta'")
    if tipo_entrada is not None and tipo_entrada not in TIPOS_ENTRADA_VISITA:
        raise ValueError("Tipo de entrada no válido")
    if id_asunto is not None and obtener_asunto(id_asunto) is None:
        raise ValueError("El asunto no existe")


def _calcular_duracion(fecha: str, hora_entrada: str, hora_salida: str | None) -> str | None:
    """El esquema no guarda una fecha de salida separada (solo hora): si la
    hora de salida es menor que la de entrada, asumimos que la visita cruzó
    la medianoche y le sumamos un día, en vez de regresar una duración
    negativa. Ver hallazgo en el PR: las visitas nocturnas siguen mal
    representadas en general (se resuelve en un contrato aparte)."""
    if not hora_salida:
        return None
    entrada = datetime.strptime(f"{fecha} {hora_entrada}", "%Y-%m-%d %H:%M:%S")
    salida = datetime.strptime(f"{fecha} {hora_salida}", "%Y-%m-%d %H:%M:%S")
    if salida < entrada:
        salida += timedelta(days=1)
    return str(salida - entrada)


def serializar_visita_historial(fila) -> dict:
    """Decisión 4: una fila de visita más lo que agregaron los contratos
    01-03b (asunto, site, aviso de empalme, firma de reglamento), lista para
    el historial del panel y la exportación a Excel (misma serialización
    para las dos, DRY)."""
    momento_entrada = f"{fila['fecha_visita']} {fila['hora_entrada_visita']}"
    registrada_el = (
        fila["fecha_hora_registro_visita"]
        if fila["fecha_hora_registro_visita"] != momento_entrada
        else None
    )

    avisos = []
    if fila["id_captura_retroactiva"] is not None:
        if fila["sin_firma_reglamento"]:
            avisos.append("Sin firma de reglamento")
        if fila["empalme_detectado"]:
            avisos.append(fila["descripcion_empalme"] or "Empalme detectado")

    return {
        "id_visita": fila["id_visita"],
        "fecha_visita": fila["fecha_visita"],
        "nombre_persona": fila["nombre_persona"],
        "tipo_persona": fila["tipo_persona"],
        "organizacion": fila["organizacion"],
        "nombre_asunto": fila["nombre_asunto"],
        "hora_entrada_visita": fila["hora_entrada_visita"],
        "hora_salida_visita": fila["hora_salida_visita"],
        "duracion": _calcular_duracion(fila["fecha_visita"], fila["hora_entrada_visita"], fila["hora_salida_visita"]),
        "tipo_entrada_visita": fila["tipo_entrada_visita"],
        "tipo_salida_visita": fila["tipo_salida_visita"],
        "motivo_manual_entrada_visita": fila["motivo_manual_entrada_visita"],
        "detalle_manual_entrada_visita": fila["detalle_manual_entrada_visita"],
        "motivo_manual_salida_visita": fila["motivo_manual_salida_visita"],
        "detalle_manual_salida_visita": fila["detalle_manual_salida_visita"],
        "autorizador": fila["autorizador"],
        "operador_entrada": fila["operador_entrada"],
        "operador_salida": fila["operador_salida"],
        "site": fila["site"],
        "registrada_el": registrada_el,
        "id_captura_retroactiva": fila["id_captura_retroactiva"],
        "aviso_captura": "; ".join(avisos) if avisos else None,
    }


def listar_historial_visitas(
    desde: str,
    hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
    pagina: int = 1,
) -> dict:
    """Decisión 3: paginado en el servidor, 50 por página, de la más
    reciente a la más vieja."""
    validar_filtros_historial(desde, hasta, tipo_entrada, id_asunto)
    if pagina < 1:
        raise ValueError("La página debe ser 1 o mayor")

    total = contar_visitas_filtradas(desde, hasta, persona, tipo_entrada, id_asunto)
    filas = obtener_visitas_filtradas(desde, hasta, persona, tipo_entrada, id_asunto, pagina=pagina)
    paginas = max(1, math.ceil(total / VISITAS_POR_PAGINA))
    return {
        "visitas": [serializar_visita_historial(fila) for fila in filas],
        "total": total,
        "pagina": pagina,
        "paginas": paginas,
    }


def listar_visitas_para_exportar(
    desde: str,
    hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
) -> list[dict]:
    """Decisión 5: lo mismo que el historial pero sin paginar — exporta
    exactamente lo filtrado, todas las páginas."""
    validar_filtros_historial(desde, hasta, tipo_entrada, id_asunto)
    filas = obtener_visitas_filtradas(desde, hasta, persona, tipo_entrada, id_asunto, pagina=None)
    return [serializar_visita_historial(fila) for fila in filas]


def _describir_filtros_historial(persona: str | None, tipo_entrada: str | None, id_asunto: int | None) -> str:
    partes = []
    if persona:
        partes.append(f"persona contiene '{persona}'")
    if tipo_entrada:
        partes.append(f"tipo={tipo_entrada}")
    if id_asunto is not None:
        asunto = obtener_asunto(id_asunto)
        partes.append(f"asunto={asunto['nombre_asunto'] if asunto else id_asunto}")
    return ", ".join(partes) if partes else "ninguno"


def exportar_historial_visitas(
    rol: str,
    id_usuario: int,
    desde: str,
    hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
) -> tuple[bytes, str]:
    """Decisiones 5, 6 y 8: la regla de quién puede exportar y la auditoría
    de la exportación viven aquí, no en api/main.py."""
    if rol != "admin":
        raise PermissionError("Solo un admin puede exportar a Excel")

    visitas = listar_visitas_para_exportar(desde, hasta, persona, tipo_entrada, id_asunto)

    usuario_exporta = obtener_usuario(id_usuario)
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    descripcion_filtros = _describir_filtros_historial(persona, tipo_entrada, id_asunto)

    contenido = generar_excel_bitacora(
        visitas=visitas,
        site=SITE_ACTUAL,
        desde=desde,
        hasta=hasta,
        descripcion_filtros=descripcion_filtros,
        exporto=usuario_exporta["nombre_usuario"],
        fecha_hora_exportacion=ahora,
    )
    nombre_site_archivo = "".join(c if c.isalnum() else "_" for c in SITE_ACTUAL.strip())
    nombre_archivo = f"bitacora_{nombre_site_archivo}_{desde}_{hasta}.xlsx"

    # decisión 6: no hay un único registro afectado (es una exportación de
    # muchas visitas a la vez), así que el detalle completo queda en el
    # texto de la acción, que sí tiene espacio libre.
    accion = f"Exportación Excel (desde={desde}, hasta={hasta}, filtros={descripcion_filtros}, {len(visitas)} visitas)"
    insertar_auditoria(id_usuario, accion, "visita", 0)

    return contenido, nombre_archivo
