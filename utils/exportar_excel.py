import io

from openpyxl import Workbook
from openpyxl.styles import Font

# Caracteres que Excel/LibreOffice pueden interpretar como el inicio de una
# fórmula al abrir el archivo ("formula injection"). Varios campos de aquí
# vienen de texto libre que alguien tecleó (detalle de un motivo manual,
# búsqueda por persona que termina en "Filtros aplicados" de la hoja Info).
CARACTERES_PELIGROSOS_EXCEL = ("=", "+", "-", "@", "\t", "\r")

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


def _valor_seguro(valor):
    """Nunca se escribe un texto que Excel pueda confundir con una fórmula:
    se antepone un apóstrofo, que además fuerza data_type='s' en openpyxl
    (lo volvemos a forzar explícito en _escribir_fila_segura, sin depender
    de ese efecto colateral)."""
    if isinstance(valor, str) and valor.startswith(CARACTERES_PELIGROSOS_EXCEL):
        return "'" + valor
    return valor


def _escribir_fila_segura(hoja, valores: list) -> None:
    fila_segura = [_valor_seguro(valor) for valor in valores]
    hoja.append(fila_segura)
    numero_fila = hoja.max_row
    for numero_columna, (original, escrito) in enumerate(zip(valores, fila_segura), start=1):
        if escrito is not original:  # _valor_seguro le agregó el apóstrofo
            hoja.cell(row=numero_fila, column=numero_columna).data_type = "s"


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
        _escribir_fila_segura(hoja, _fila_bitacora(visita))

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
        _escribir_fila_segura(info, list(fila))

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()
