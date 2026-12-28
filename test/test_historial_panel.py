import io
from datetime import datetime, timedelta

import pytest
from openpyxl import load_workbook

from datos.auditoria_datos import obtener_toda_la_auditoria
from datos.visita_datos import contar_visitas_filtradas, obtener_visitas_abiertas_detalle, obtener_visitas_filtradas
from logica.gestion_retroactiva import aprobar_captura, registrar_captura
from logica.gestion_visitas import (
    exportar_historial_visitas,
    listar_historial_visitas,
    listar_visitas_para_exportar,
    registrar_entrada,
    registrar_salida,
    serializar_visita_historial,
    validar_filtros_historial,
)

# base_temporal siembra: id_usuario 1 "Op" (operador), 2 "Op2" (operador),
# 3 "Admin" (admin); id_persona 1 "Luis" (depto "secihti"); id_asunto 1 "redes".


def hoy() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def hace(dias: int) -> str:
    return (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d")


def entrar_y_salir(tipo_entrada="facial", motivo_manual=None):
    registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg",
        tipo_entrada_visita=tipo_entrada, id_asunto=1, motivo_manual=motivo_manual,
    )
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fs.jpg", tipo_salida_visita="facial")


# --- validar_filtros_historial (decisión 2: falla antes de tocar la BD) ---

def test_validar_filtros_formato_de_fecha_invalido(base_temporal):
    with pytest.raises(ValueError):
        validar_filtros_historial("no-es-fecha", hoy(), None, None)


def test_validar_filtros_desde_posterior_a_hasta(base_temporal):
    with pytest.raises(ValueError):
        validar_filtros_historial(hoy(), hace(1), None, None)


def test_validar_filtros_tipo_entrada_invalido(base_temporal):
    with pytest.raises(ValueError):
        validar_filtros_historial(hace(1), hoy(), "inventado", None)


def test_validar_filtros_asunto_inexistente(base_temporal):
    with pytest.raises(ValueError):
        validar_filtros_historial(hace(1), hoy(), None, 999)


def test_validar_filtros_rango_valido_no_lanza_error(base_temporal):
    validar_filtros_historial(hace(1), hoy(), "facial", 1)


# --- obtener_visitas_abiertas_detalle (decisión 1) ---

def test_abiertas_detalle_solo_trae_visitas_sin_salida(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    filas = obtener_visitas_abiertas_detalle()
    assert len(filas) == 1
    assert filas[0]["nombre_persona"] == "Luis"
    assert filas[0]["organizacion"] == "secihti"
    assert filas[0]["nombre_asunto"] == "redes"
    assert filas[0]["operador_entrada"] == "Op"

    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fs.jpg", tipo_salida_visita="facial")
    assert obtener_visitas_abiertas_detalle() == []


# --- obtener_visitas_filtradas / contar_visitas_filtradas (decisiones 2, 3, 8) ---

def test_filtrar_por_persona_no_distingue_mayusculas(base_temporal):
    entrar_y_salir()
    assert contar_visitas_filtradas(hoy(), hoy(), persona="lUiS") == 1
    assert contar_visitas_filtradas(hoy(), hoy(), persona="nadie") == 0


def test_filtrar_por_persona_con_comilla_o_porcentaje_no_rompe_la_consulta(base_temporal):
    # el objetivo es que no truene (parámetros, nunca texto concatenado);
    # la decisión no pide escapar el comodín '%' si el usuario lo escribe.
    entrar_y_salir()
    assert contar_visitas_filtradas(hoy(), hoy(), persona="' OR '1'='1") == 0
    assert contar_visitas_filtradas(hoy(), hoy(), persona="100%") == 0


def test_filtrar_por_tipo_entrada(base_temporal):
    entrar_y_salir(tipo_entrada="manual", motivo_manual="Mala iluminación")
    assert contar_visitas_filtradas(hoy(), hoy(), tipo_entrada="manual") == 1
    assert contar_visitas_filtradas(hoy(), hoy(), tipo_entrada="facial") == 0


def test_filtrar_por_asunto(base_temporal):
    from datos.asunto_datos import insertar_asunto
    id_asunto_2 = insertar_asunto("soporte")
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=id_asunto_2)

    assert contar_visitas_filtradas(hoy(), hoy(), id_asunto=id_asunto_2) == 1
    assert contar_visitas_filtradas(hoy(), hoy(), id_asunto=1) == 0


def test_filtros_combinados(base_temporal):
    entrar_y_salir(tipo_entrada="manual", motivo_manual="Mala iluminación")
    assert contar_visitas_filtradas(hoy(), hoy(), persona="luis", tipo_entrada="manual", id_asunto=1) == 1
    assert contar_visitas_filtradas(hoy(), hoy(), persona="luis", tipo_entrada="facial", id_asunto=1) == 0


def test_paginacion_pagina_2_trae_el_resto_y_total_es_correcto(base_temporal):
    for _ in range(55):
        entrar_y_salir()

    assert contar_visitas_filtradas(hoy(), hoy()) == 55
    pagina1 = obtener_visitas_filtradas(hoy(), hoy(), pagina=1)
    pagina2 = obtener_visitas_filtradas(hoy(), hoy(), pagina=2)
    assert len(pagina1) == 50
    assert len(pagina2) == 5
    assert {f["id_visita"] for f in pagina1}.isdisjoint({f["id_visita"] for f in pagina2})


def test_sin_paginar_trae_todo_lo_filtrado(base_temporal):
    for _ in range(55):
        entrar_y_salir()
    assert len(obtener_visitas_filtradas(hoy(), hoy(), pagina=None)) == 55


# --- listar_historial_visitas: paginación + serialización juntas ---

def test_listar_historial_visitas_pagina_y_serializa(base_temporal):
    for _ in range(55):
        entrar_y_salir()

    resultado = listar_historial_visitas(hoy(), hoy(), pagina=1)
    assert resultado["total"] == 55
    assert resultado["paginas"] == 2
    assert len(resultado["visitas"]) == 50
    assert resultado["visitas"][0]["nombre_persona"] == "Luis"

    resultado_2 = listar_historial_visitas(hoy(), hoy(), pagina=2)
    assert len(resultado_2["visitas"]) == 5


def test_listar_historial_visitas_pagina_invalida_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        listar_historial_visitas(hoy(), hoy(), pagina=0)


# --- serializar_visita_historial: marca "registrada el" y avisos de retroactiva ---

def test_visita_retroactiva_trae_aviso_sin_firma_de_reglamento(base_temporal):
    # base_temporal no siembra un reglamento vigente: persona_puede_entrar
    # regresa "sin_reglamento" (no "acepto"), así que la aprobación marca
    # sin_firma_reglamento=1 (ver logica/gestion_retroactiva._aprobar_visita_completa).
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(1), hora_entrada="08:00", hora_salida="10:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)

    visitas = listar_visitas_para_exportar(hace(2), hoy())
    assert len(visitas) == 1
    visita = visitas[0]
    assert visita["id_captura_retroactiva"] == id_captura
    assert visita["tipo_entrada_visita"] == "retroactiva"
    assert visita["aviso_captura"] is not None
    assert "firma" in visita["aviso_captura"].lower()
    # se aprobó "ahora", pero la entrada que representa es de hace 1 día:
    # fecha_hora_registro_visita no coincide con fecha_visita + hora_entrada_visita
    assert visita["registrada_el"] is not None


def test_visita_normal_no_trae_marca_registrada_el_ni_aviso(base_temporal):
    entrar_y_salir()
    visita = listar_visitas_para_exportar(hoy(), hoy())[0]
    assert visita["registrada_el"] is None
    assert visita["id_captura_retroactiva"] is None
    assert visita["aviso_captura"] is None


def test_visita_cerrada_normal_trae_duracion(base_temporal):
    entrar_y_salir()
    visita = listar_visitas_para_exportar(hoy(), hoy())[0]
    assert visita["duracion"] is not None


def test_visita_abierta_en_el_historial_no_trae_duracion(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    visita = listar_visitas_para_exportar(hoy(), hoy())[0]
    assert visita["duracion"] is None
    assert visita["hora_salida_visita"] is None


def _fila_visita_de_prueba(**sobrescribir) -> dict:
    """Una fila con todas las columnas que espera serializar_visita_historial
    (ver datos/visita_datos.py: obtener_visitas_filtradas), para probar la
    serialización sin tener que fabricar una visita real por cada caso."""
    fila = {
        "id_visita": 1, "fecha_visita": "2026-12-27", "nombre_persona": "Luis",
        "tipo_persona": "gobierno", "organizacion": "secihti", "nombre_asunto": "redes",
        "hora_entrada_visita": "08:00:00", "hora_salida_visita": "10:00:00",
        "tipo_entrada_visita": "facial", "tipo_salida_visita": "facial",
        "motivo_manual_entrada_visita": None, "detalle_manual_entrada_visita": None,
        "motivo_manual_salida_visita": None, "detalle_manual_salida_visita": None,
        "autorizador": "Angel", "operador_entrada": "Op", "operador_salida": "Op",
        "site": "Site 1", "fecha_hora_registro_visita": "2026-12-27 08:00:00",
        "id_captura_retroactiva": None, "sin_firma_reglamento": None,
        "empalme_detectado": 0, "descripcion_empalme": None,
    }
    fila.update(sobrescribir)
    return fila


def test_duracion_que_cruza_medianoche_no_da_negativa(base_temporal):
    # el esquema no guarda una fecha de salida separada (solo hora_salida_visita);
    # si la salida es "menor" que la entrada, se asume que cruzó la medianoche.
    fila = _fila_visita_de_prueba(
        fecha_hora_registro_visita="2026-12-27 23:30:00",
        hora_entrada_visita="23:30:00", hora_salida_visita="00:15:00",
    )
    visita = serializar_visita_historial(fila)
    assert visita["duracion"] == "0:45:00"


def test_duracion_normal_sin_cruzar_medianoche_no_se_altera(base_temporal):
    visita = serializar_visita_historial(_fila_visita_de_prueba())
    assert visita["duracion"] == "2:00:00"


# --- exportar_historial_visitas: regla de quién exporta + auditoría (decisiones 5, 6, 8) ---

def test_exportar_operador_lanza_permission_error(base_temporal):
    with pytest.raises(PermissionError):
        exportar_historial_visitas("operador", 1, hoy(), hoy())


def test_exportar_admin_regresa_bytes_y_nombre_de_archivo(base_temporal):
    entrar_y_salir(tipo_entrada="manual", motivo_manual="Mala iluminación")

    contenido, nombre_archivo = exportar_historial_visitas("admin", 3, hoy(), hoy(), tipo_entrada="manual")
    assert isinstance(contenido, bytes)
    assert len(contenido) > 0
    assert nombre_archivo.startswith("bitacora_")
    assert nombre_archivo.endswith(f"_{hoy()}_{hoy()}.xlsx")


def test_exportar_deja_auditoria_con_los_filtros_y_el_total(base_temporal):
    entrar_y_salir(tipo_entrada="manual", motivo_manual="Mala iluminación")
    exportar_historial_visitas("admin", 3, hoy(), hoy(), tipo_entrada="manual")

    auditoria = obtener_toda_la_auditoria()[0]
    assert "Exportación Excel" in auditoria["accion_auditoria"]
    assert f"desde={hoy()}" in auditoria["accion_auditoria"]
    assert "tipo=manual" in auditoria["accion_auditoria"]
    assert "1 visitas" in auditoria["accion_auditoria"]


def test_exportar_excel_nunca_genera_formulas_con_detalle_peligroso(base_temporal):
    # "formula injection": un detalle que empiece con =, +, -, @, tab o \r
    # no debe volverse una fórmula al abrir el .xlsx. Con el motivo "Otro"
    # el detalle queda como "Otro (<detalle>)" (logica/gestion_visitas.py:
    # serializar_visita_historial + utils/exportar_excel._motivo_manual_texto),
    # así que aquí se prueba igual: lo que importa es que el valor completo
    # de la celda nunca empiece con uno de esos caracteres.
    detalle_peligroso = '=HYPERLINK("http://x","y")'
    registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual",
        id_asunto=1, motivo_manual="Otro", detalle_manual=detalle_peligroso,
    )
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fs.jpg", tipo_salida_visita="facial")

    contenido, _ = exportar_historial_visitas("admin", 3, hoy(), hoy())

    libro = load_workbook(io.BytesIO(contenido))
    for hoja in (libro["Bitácora"], libro["Info"]):
        for fila in hoja.iter_rows():
            for celda in fila:
                assert celda.data_type != "f", f"fórmula detectada en {hoja.title}!{celda.coordinate}"

    encabezados = [celda.value for celda in libro["Bitácora"][1]]
    columna_motivo_entrada = encabezados.index("Motivo manual (entrada)") + 1
    celda_motivo = libro["Bitácora"].cell(row=2, column=columna_motivo_entrada)
    assert celda_motivo.value == f'Otro ({detalle_peligroso})'
    assert celda_motivo.data_type == "s"


def test_exportar_excel_nunca_genera_formulas_con_texto_libre_que_si_empieza_peligroso(base_temporal):
    # a diferencia del motivo manual (siempre viene prefijado por una
    # palabra fija), un asunto es texto libre y puede llegar tal cual a su
    # columna: aquí sí se ejercita el apóstrofo + data_type='s'.
    from datos.asunto_datos import insertar_asunto
    nombre_asunto_peligroso = '=HYPERLINK("http://x","y")'
    id_asunto_peligroso = insertar_asunto(nombre_asunto_peligroso)
    registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg",
        tipo_entrada_visita="facial", id_asunto=id_asunto_peligroso,
    )
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fs.jpg", tipo_salida_visita="facial")

    contenido, _ = exportar_historial_visitas("admin", 3, hoy(), hoy())

    libro = load_workbook(io.BytesIO(contenido))
    for hoja in (libro["Bitácora"], libro["Info"]):
        for fila in hoja.iter_rows():
            for celda in fila:
                assert celda.data_type != "f", f"fórmula detectada en {hoja.title}!{celda.coordinate}"

    encabezados = [celda.value for celda in libro["Bitácora"][1]]
    columna_asunto = encabezados.index("Asunto") + 1
    celda_asunto = libro["Bitácora"].cell(row=2, column=columna_asunto)
    assert celda_asunto.value == "'" + nombre_asunto_peligroso
    assert celda_asunto.data_type == "s"


def test_exportar_excel_nunca_genera_formulas_con_busqueda_peligrosa(base_temporal):
    # la búsqueda por persona queda escrita en la hoja "Info" (Filtros
    # aplicados); tampoco ahí debe volverse una fórmula, aunque no haya
    # ninguna persona que coincida con la búsqueda.
    entrar_y_salir()
    contenido, _ = exportar_historial_visitas("admin", 3, hoy(), hoy(), persona="=1+1")

    libro = load_workbook(io.BytesIO(contenido))
    for hoja in (libro["Bitácora"], libro["Info"]):
        for fila in hoja.iter_rows():
            for celda in fila:
                assert celda.data_type != "f", f"fórmula detectada en {hoja.title}!{celda.coordinate}"

    fila_filtros = next(f for f in libro["Info"].iter_rows(min_row=2) if f[0].value == "Filtros aplicados")
    celda_filtros = fila_filtros[1]
    assert "=1+1" in celda_filtros.value
    if celda_filtros.value.startswith(("=", "+", "-", "@", "\t", "\r")):
        assert celda_filtros.data_type == "s"
