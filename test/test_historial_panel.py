from datetime import datetime, timedelta

import pytest

from datos.auditoria_datos import obtener_toda_la_auditoria
from datos.visita_datos import contar_visitas_filtradas, obtener_visitas_abiertas_detalle, obtener_visitas_filtradas
from logica.gestion_retroactiva import aprobar_captura, registrar_captura
from logica.gestion_visitas import (
    exportar_historial_visitas,
    listar_historial_visitas,
    listar_visitas_para_exportar,
    registrar_entrada,
    registrar_salida,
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
