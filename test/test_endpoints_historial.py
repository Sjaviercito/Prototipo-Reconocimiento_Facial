import io
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from api.main import app
from api.seguridad import verificar_sesion
from datos.asunto_datos import insertar_asunto
from datos.auditoria_datos import obtener_toda_la_auditoria
from logica.gestion_retroactiva import aprobar_captura, registrar_captura
from logica.gestion_visitas import registrar_entrada, registrar_salida

client = TestClient(app)


def sesion_como(id_usuario: int, rol: str):
    app.dependency_overrides[verificar_sesion] = lambda: {
        "id_usuario": id_usuario, "rol": rol, "username": f"u{id_usuario}"
    }


@pytest.fixture(autouse=True)
def _restaurar_override_sesion():
    anterior = app.dependency_overrides.get(verificar_sesion)
    yield
    if anterior is not None:
        app.dependency_overrides[verificar_sesion] = anterior
    else:
        app.dependency_overrides.pop(verificar_sesion, None)


# base_temporal siembra: id_usuario 1 "Op" (operador), 2 "Op2" (operador),
# 3 "Admin" (admin); id_persona 1 "Luis"; id_asunto 1 "redes".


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


# --- GET /visitas/adentro (decisión 1) ---

def test_visitas_adentro_solo_trae_abiertas(base_temporal):
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=1)
    sesion_como(1, "operador")
    respuesta = client.get("/visitas/adentro")
    assert respuesta.status_code == 200
    adentro = respuesta.json()["adentro"]
    assert len(adentro) == 1
    fila = adentro[0]
    assert fila["nombre_persona"] == "Luis"
    assert fila["tipo_persona"] == "gobierno"
    assert fila["organizacion"] == "secihti"
    assert fila["nombre_asunto"] == "redes"
    assert fila["tipo_entrada_visita"] == "facial"
    assert fila["operador_entrada"] == "Op"


def test_visitas_adentro_no_incluye_cerradas(base_temporal):
    entrar_y_salir()
    sesion_como(1, "operador")
    respuesta = client.get("/visitas/adentro")
    assert respuesta.json()["adentro"] == []


# --- GET /visitas: filtros ---

def test_historial_por_defecto_trae_lo_de_hoy(base_temporal):
    entrar_y_salir()
    sesion_como(1, "operador")
    respuesta = client.get("/visitas", params={"desde": hoy(), "hasta": hoy()})
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 1


def test_historial_rango_fuera_de_las_visitas_regresa_vacio(base_temporal):
    entrar_y_salir()
    sesion_como(1, "operador")
    respuesta = client.get("/visitas", params={"desde": hace(10), "hasta": hace(5)})
    assert respuesta.json()["total"] == 0


def test_historial_rango_invalido_da_400(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.get("/visitas", params={"desde": hoy(), "hasta": hace(1)})
    assert respuesta.status_code == 400


def test_historial_fecha_con_formato_invalido_da_400(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.get("/visitas", params={"desde": "no-es-fecha", "hasta": hoy()})
    assert respuesta.status_code == 400


def test_historial_filtra_por_persona_sin_distinguir_mayusculas(base_temporal):
    entrar_y_salir()
    sesion_como(1, "operador")
    assert client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "persona": "LUIS"}).json()["total"] == 1
    assert client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "persona": "nadie"}).json()["total"] == 0


def test_historial_busqueda_con_comilla_o_porcentaje_no_rompe_la_consulta(base_temporal):
    entrar_y_salir()
    sesion_como(1, "operador")
    for texto in ["O'Brien", "100%", "' OR '1'='1"]:
        respuesta = client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "persona": texto})
        assert respuesta.status_code == 200


def test_historial_filtra_por_tipo_entrada(base_temporal):
    entrar_y_salir(tipo_entrada="manual", motivo_manual="Mala iluminación")
    sesion_como(1, "operador")
    assert client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "tipo_entrada": "manual"}).json()["total"] == 1
    assert client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "tipo_entrada": "facial"}).json()["total"] == 0


def test_historial_filtra_por_asunto(base_temporal):
    id_asunto_2 = insertar_asunto("soporte")
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="facial", id_asunto=id_asunto_2)
    sesion_como(1, "operador")
    assert client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "id_asunto": id_asunto_2}).json()["total"] == 1
    assert client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "id_asunto": 1}).json()["total"] == 0


def test_historial_filtros_combinados(base_temporal):
    entrar_y_salir(tipo_entrada="manual", motivo_manual="Mala iluminación")
    sesion_como(1, "operador")
    coincide = client.get("/visitas", params={
        "desde": hoy(), "hasta": hoy(), "persona": "luis", "tipo_entrada": "manual", "id_asunto": 1,
    })
    assert coincide.json()["total"] == 1

    no_coincide = client.get("/visitas", params={
        "desde": hoy(), "hasta": hoy(), "persona": "luis", "tipo_entrada": "facial", "id_asunto": 1,
    })
    assert no_coincide.json()["total"] == 0


def test_historial_paginacion(base_temporal):
    for _ in range(55):
        entrar_y_salir()

    sesion_como(1, "operador")
    pagina1 = client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "pagina": 1}).json()
    assert pagina1["total"] == 55
    assert pagina1["paginas"] == 2
    assert len(pagina1["visitas"]) == 50

    pagina2 = client.get("/visitas", params={"desde": hoy(), "hasta": hoy(), "pagina": 2}).json()
    assert len(pagina2["visitas"]) == 5


def test_historial_marca_captura_retroactiva_con_aviso_y_registrada_el(base_temporal):
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=1, motivo="Sistema caído",
        ruta_hoja="hoja.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(1), hora_entrada="08:00", hora_salida="10:00",
    )
    aprobar_captura(id_captura, id_usuario_aprueba=3)

    sesion_como(3, "admin")
    respuesta = client.get("/visitas", params={"desde": hace(2), "hasta": hoy()})
    visita = respuesta.json()["visitas"][0]
    assert visita["id_captura_retroactiva"] == id_captura
    assert visita["tipo_entrada_visita"] == "retroactiva"
    assert visita["aviso_captura"] is not None
    assert visita["registrada_el"] is not None


# --- GET /visitas/exportar (decisiones 5, 6, 7, 8) ---

def test_exportar_operador_recibe_403(base_temporal):
    entrar_y_salir()
    sesion_como(1, "operador")
    respuesta = client.get("/visitas/exportar", params={"desde": hoy(), "hasta": hoy()})
    assert respuesta.status_code == 403


def test_exportar_admin_recibe_xlsx_valido(base_temporal):
    entrar_y_salir()

    sesion_como(3, "admin")
    respuesta = client.get("/visitas/exportar", params={"desde": hoy(), "hasta": hoy()})
    assert respuesta.status_code == 200
    assert "spreadsheetml" in respuesta.headers["content-type"]
    assert "attachment" in respuesta.headers["content-disposition"]
    assert ".xlsx" in respuesta.headers["content-disposition"]

    libro = load_workbook(io.BytesIO(respuesta.content))
    assert "Bitácora" in libro.sheetnames
    assert "Info" in libro.sheetnames

    hoja = libro["Bitácora"]
    filas = list(hoja.iter_rows(values_only=True))
    encabezados = [str(c).lower() for c in filas[0]]
    assert len(filas) == 2  # encabezado + 1 visita filtrada

    # decisión 5: nunca fotos, ni rutas de archivo, ni embeddings
    for encabezado in encabezados:
        assert "foto" not in encabezado
        assert "ruta" not in encabezado
        assert "embedding" not in encabezado
    for fila in filas[1:]:
        for valor in fila:
            if isinstance(valor, str):
                assert ".jpg" not in valor
            assert not isinstance(valor, bytes)

    info = libro["Info"]
    valores_info = {fila[0]: fila[1] for fila in info.iter_rows(values_only=True, min_row=2)}
    assert valores_info["Total de visitas"] == 1
    assert valores_info["Exportó"] == "Admin"

    auditorias = obtener_toda_la_auditoria()
    assert "Exportación Excel" in auditorias[0]["accion_auditoria"]


def test_exportar_exporta_exactamente_lo_filtrado_no_solo_la_pagina_visible(base_temporal):
    for _ in range(55):
        entrar_y_salir()

    sesion_como(3, "admin")
    respuesta = client.get("/visitas/exportar", params={"desde": hoy(), "hasta": hoy()})
    assert respuesta.status_code == 200
    libro = load_workbook(io.BytesIO(respuesta.content))
    filas = list(libro["Bitácora"].iter_rows(values_only=True))
    assert len(filas) - 1 == 55  # todas, no solo las 50 de la primera página
