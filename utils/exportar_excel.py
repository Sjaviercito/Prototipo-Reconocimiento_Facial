import io

from openpyxl import Workbook
from openpyxl.styles import Font

ENCABEZADOS_BITACORA = [
    "ID", "Fecha", "Nombre", "Tipo de persona", "Organización", "Asunto",
    "Entrada", "Salida", "Duración", "Tipo de entrada", "Tipo de salida",
    "Motivo manual (entrada)", "Motivo manual (salida)", "Autorizó",
    "Operador entrada", "Operador salida", "Site", "Registrada el",
    "ID captura retroactiva", "Aviso",
]


def _motivo_manual_texto(motivo: str | None, detalle: str | None) -> str:
    if not motivo:
        return ""
    return f"{motivo} ({detalle})" if detalle else motivo


def _fila_bitacora(visita: dict) -> list:
    return [
        visita["id_visita"],
        visita["fecha_visita"],
        visita["nombre_persona"],
        visita["tipo_persona"],
        visita["organizacion"] or "",
        visita["nombre_asunto"],
        visita["hora_entrada_visita"],
        visita["hora_salida_visita"] or "",
        visita["duracion"] or "",
        visita["tipo_entrada_visita"],
        visita["tipo_salida_visita"] or "",
        _motivo_manual_texto(visita["motivo_manual_entrada_visita"], visita["detalle_manual_entrada_visita"]),
        _motivo_manual_texto(visita["motivo_manual_salida_visita"], visita["detalle_manual_salida_visita"]),
        visita["autorizador"],
        visita["operador_entrada"],
        visita["operador_salida"] or "",
        visita["site"],
        visita["registrada_el"] or "",
        visita["id_captura_retroactiva"] or "",
        visita["aviso_captura"] or "",
    ]


def generar_excel_bitacora(
    visitas: list[dict],
    site: str,
    desde: str,
    hasta: str,
    descripcion_filtros: str,
    exporto: str,
    fecha_hora_exportacion: str,
) -> bytes:
    """Contrato 04, decisión 7: hoja 'Bitácora' con las columnas de la
    decisión 4 (nunca fotos, rutas de archivo ni embeddings) y hoja 'Info'
    para que el archivo se explique solo si circula. Fechas/horas se
    escriben como texto, igual que en la BD: nunca se le pasan objetos
    date/datetime a openpyxl."""
    libro = Workbook()

    hoja = libro.active
    hoja.title = "Bitácora"
    hoja.append(ENCABEZADOS_BITACORA)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for visita in visitas:
        hoja.append(_fila_bitacora(visita))

    info = libro.create_sheet("Info")
    info.append(["Campo", "Valor"])
    for celda in info[1]:
        celda.font = Font(bold=True)
    for fila in [
        ("Site", site),
        ("Rango de fechas", f"{desde} a {hasta}"),
        ("Filtros aplicados", descripcion_filtros),
        ("Exportó", exporto),
        ("Exportado el", fecha_hora_exportacion),
        ("Total de visitas", len(visitas)),
    ]:
        info.append(fila)

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()
