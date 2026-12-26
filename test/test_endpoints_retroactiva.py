from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.seguridad import verificar_sesion
from logica.gestion_retroactiva import registrar_captura
from logica.gestion_visitas import registrar_entrada, registrar_salida

client = TestClient(app)


@pytest.fixture(autouse=True)
def _hojas_papel_en_tmp(monkeypatch, tmp_path):
    # igual que se mockea cv2.imwrite en los tests del fichaje facial/manual:
    # las hojas de prueba no deben escribirse en el documentos/hojas_papel/
    # real del proyecto.
    monkeypatch.setattr("api.main.HOJAS_PAPEL_DIR", str(tmp_path))


@pytest.fixture(autouse=True)
def _restaurar_override_sesion():
    # sesion_como() reasigna app.dependency_overrides[verificar_sesion] por
    # prueba; se restaura al terminar para no dejarlo en un estado impredecible
    # para otros archivos de test (dependency_overrides es global en app).
    anterior = app.dependency_overrides.get(verificar_sesion)
    yield
    if anterior is not None:
        app.dependency_overrides[verificar_sesion] = anterior
    else:
        app.dependency_overrides.pop(verificar_sesion, None)


# base_temporal siembra: id_usuario 1 "Op" (operador), 2 "Op2" (operador),
# 3 "Admin" (admin); id_persona 1 "Luis"; id_asunto 1 "redes".

def sesion_como(id_usuario: int, rol: str):
    app.dependency_overrides[verificar_sesion] = lambda: {
        "id_usuario": id_usuario, "rol": rol, "username": f"u{id_usuario}"
    }


def hace(dias: int) -> str:
    return (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d")


def datos_visita_completa() -> dict:
    return {
        "tipo_captura": "visita_completa",
        "motivo": "Sistema caído",
        "id_usuario_atendio": "2",
        "id_persona": "1",
        "id_asunto": "1",
        "fecha_visita": hace(2),
        "hora_entrada": "08:00",
        "hora_salida": "10:00",
    }


def archivo_valido(nombre="hoja.jpg"):
    return {"archivo": (nombre, b"contenido falso de la hoja", "image/jpeg")}


def test_operador_captura_queda_pendiente(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "pendiente"


def test_admin_no_puede_capturar(base_temporal):
    sesion_como(3, "admin")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    assert respuesta.status_code == 403


def test_capturar_con_tipo_de_archivo_no_permitido_da_400(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post(
        "/capturas-retroactivas", data=datos_visita_completa(),
        files={"archivo": ("hoja.txt", b"no es una imagen", "text/plain")},
    )
    assert respuesta.status_code == 400


def test_capturar_motivo_invalido_no_escribe_archivo_en_disco(base_temporal, tmp_path):
    sesion_como(1, "operador")
    datos = datos_visita_completa()
    datos["motivo"] = "Motivo inventado"
    respuesta = client.post("/capturas-retroactivas", data=datos, files=archivo_valido())
    assert respuesta.status_code == 400
    assert list(tmp_path.iterdir()) == []


def test_operador_no_puede_aprobar(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    id_captura = respuesta.json()["id_captura_retroactiva"]

    sesion_como(1, "operador")
    respuesta = client.post(f"/capturas-retroactivas/{id_captura}/aprobar")
    assert respuesta.status_code == 403


def test_nadie_aprueba_su_propia_captura_via_api(base_temporal):
    # id_usuario_captura = 3 (el admin), construido directo con la lógica
    # para simular el caso que hoy ya evitan los roles (decisión 1)
    id_captura = registrar_captura(
        tipo_captura="visita_completa", id_usuario_captura=3, motivo="Sistema caído",
        ruta_hoja="hoja.jpg", id_usuario_atendio=2,
        id_persona=1, id_asunto=1, fecha_visita=hace(2), hora_entrada="08:00", hora_salida="10:00",
    )
    sesion_como(3, "admin")
    respuesta = client.post(f"/capturas-retroactivas/{id_captura}/aprobar")
    assert respuesta.status_code == 403


def test_aprobar_crea_la_visita(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    id_captura = respuesta.json()["id_captura_retroactiva"]

    sesion_como(3, "admin")
    respuesta = client.post(f"/capturas-retroactivas/{id_captura}/aprobar")
    assert respuesta.status_code == 200
    assert "id_visita" in respuesta.json()


def test_aprobar_algo_ya_resuelto_da_409(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    id_captura = respuesta.json()["id_captura_retroactiva"]

    sesion_como(3, "admin")
    client.post(f"/capturas-retroactivas/{id_captura}/aprobar")
    respuesta = client.post(f"/capturas-retroactivas/{id_captura}/aprobar")
    assert respuesta.status_code == 409


def test_rechazar_sin_motivo_da_400(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    id_captura = respuesta.json()["id_captura_retroactiva"]

    sesion_como(3, "admin")
    respuesta = client.post(f"/capturas-retroactivas/{id_captura}/rechazar", data={"motivo_rechazo": ""})
    assert respuesta.status_code == 400


def test_rechazar_con_motivo_queda_rechazada(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    id_captura = respuesta.json()["id_captura_retroactiva"]

    sesion_como(3, "admin")
    respuesta = client.post(
        f"/capturas-retroactivas/{id_captura}/rechazar", data={"motivo_rechazo": "la hoja no es legible"}
    )
    assert respuesta.status_code == 200


def test_listar_capturas_operador_ve_solo_las_suyas(base_temporal):
    sesion_como(1, "operador")
    client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())

    sesion_como(2, "operador")
    datos = datos_visita_completa()
    datos["id_usuario_atendio"] = "1"
    datos["fecha_visita"] = hace(3)  # distinto horario: no se empalma con la primera captura
    respuesta_2 = client.post("/capturas-retroactivas", data=datos, files=archivo_valido())
    assert respuesta_2.status_code == 200

    sesion_como(1, "operador")
    respuesta = client.get("/capturas-retroactivas/lista")
    capturas = respuesta.json()["capturas"]
    assert len(capturas) == 1
    assert capturas[0]["id_usuario_captura"] == 1

    sesion_como(3, "admin")
    respuesta = client.get("/capturas-retroactivas/lista")
    assert len(respuesta.json()["capturas"]) == 2


def test_ver_hoja_solo_admin_o_quien_capturo(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.post("/capturas-retroactivas", data=datos_visita_completa(), files=archivo_valido())
    id_captura = respuesta.json()["id_captura_retroactiva"]

    sesion_como(2, "operador")  # otro operador, no capturó esta
    respuesta = client.get(f"/capturas-retroactivas/{id_captura}/hoja")
    assert respuesta.status_code == 403

    sesion_como(1, "operador")  # quien la capturó
    respuesta = client.get(f"/capturas-retroactivas/{id_captura}/hoja")
    assert respuesta.status_code == 200

    sesion_como(3, "admin")
    respuesta = client.get(f"/capturas-retroactivas/{id_captura}/hoja")
    assert respuesta.status_code == 200


def test_listar_motivos_retroactiva(base_temporal):
    sesion_como(1, "operador")
    respuesta = client.get("/motivos-retroactiva")
    assert respuesta.status_code == 200
    assert "Otro" in respuesta.json()["motivos"]


def test_visitas_corregibles_solo_entrada_manual_por_caida_dentro_del_plazo(base_temporal):
    # califica: manual, por caída del sistema
    id_v1 = registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="Entró durante caída del sistema",
    )
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fs.jpg", tipo_salida_visita="facial")

    # no califica: manual, pero por otro motivo
    registrar_entrada(
        id_persona=1, id_usuario_entrada=1, ruta_foto="f2.jpg", tipo_entrada_visita="manual", id_asunto=1,
        motivo_manual="No reconoció la cara",
    )
    registrar_salida(id_persona=1, id_usuario_salida=1, fotografia_salida_visita="fs2.jpg", tipo_salida_visita="facial")

    # no califica: ni siquiera es manual
    registrar_entrada(id_persona=1, id_usuario_entrada=1, ruta_foto="f3.jpg", tipo_entrada_visita="facial", id_asunto=1)

    sesion_como(1, "operador")
    respuesta = client.get("/capturas-retroactivas/visitas-corregibles")
    assert respuesta.status_code == 200
    ids = [v["id_visita"] for v in respuesta.json()["visitas"]]
    assert ids == [id_v1]
