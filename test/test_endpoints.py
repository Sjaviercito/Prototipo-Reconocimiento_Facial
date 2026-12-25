import numpy as np
import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.seguridad import verificar_sesion
from datos.conexion import obtener_conexion
from logica import gestion_reglamento


def sesion_falsa():
    return {"id_usuario": 1, "rol": "admin", "username": "test_admin"}

app.dependency_overrides[verificar_sesion] = sesion_falsa

client = TestClient(app)


def test_listar_departamentos(base_temporal):
    respuesta = client.get("/departamentos")
    assert respuesta.status_code == 200
    assert "departamentos" in respuesta.json()


def test_crear_departamento(base_temporal):
    respuesta = client.post("/departamentos", data={"nombre": "TestDepto"})
    assert respuesta.status_code == 200


def test_crear_departamento_duplicado(base_temporal):
    client.post("/departamentos", data={"nombre": "Duplicado"})
    respuesta = client.post("/departamentos", data={"nombre": "Duplicado"})
    assert respuesta.status_code == 400
    
    
def test_regenerar_token(con_firma_pendiente):
    id_firma = con_firma_pendiente["id_firma"]
    respuesta = client.post(f"/firmas-pendientes/{id_firma}/regenerar")
    assert respuesta.status_code == 200
    assert "token" in respuesta.json()


def test_listar_asuntos(base_temporal):
    respuesta = client.get("/asuntos")
    assert respuesta.status_code == 200
    nombres = [a["nombre_asunto"] for a in respuesta.json()["asuntos"]]
    assert "redes" in nombres  # sembrado por base_temporal


def test_crear_asunto(base_temporal):
    respuesta = client.post("/asuntos", data={"nombre": "mantenimiento"})
    assert respuesta.status_code == 200
    assert respuesta.json()["nombre"] == "mantenimiento"


def test_crear_asunto_duplicado(base_temporal):
    client.post("/asuntos", data={"nombre": "Soporte"})
    respuesta = client.post("/asuntos", data={"nombre": "Soporte"})
    assert respuesta.status_code == 400


def test_crear_asunto_vacio_o_solo_espacios_responde_400(base_temporal):
    respuesta_vacio = client.post("/asuntos", data={"nombre": ""})
    assert respuesta_vacio.status_code == 400

    respuesta_espacios = client.post("/asuntos", data={"nombre": "   "})
    assert respuesta_espacios.status_code == 400


def test_procesar_visita_entrada_guarda_el_asunto_enviado(base_temporal, monkeypatch):
    # evitar tocar cámara: reconocimiento mockeado, encuentra a la persona sembrada (id 1)
    monkeypatch.setattr(
        "api.main.reconocer_visitante_web",
        lambda: {
            "ok": True,
            "id_persona": 1,
            "nombre": "Luis",
            "tiene_visita_abierta": False,
            "frame": np.zeros((2, 2, 3)),
        },
    )
    # evitar tocar disco real (carpeta de evidencias)
    monkeypatch.setattr("api.main.cv2.imwrite", lambda *a, **k: True)

    # simular reglamento vigente ya aceptado por la persona, sin pasar por firma/QR
    monkeypatch.setattr(
        gestion_reglamento, "obtener_reglamento_vigente",
        lambda: {"id_reglamento": 1, "nombre_version_reglamento": "v1"},
    )
    monkeypatch.setattr(
        gestion_reglamento, "obtener_firma", lambda id_p, id_r: {"id_firma": 1}
    )

    respuesta = client.post(
        "/gestionar-visita/procesar",
        data={"id_operador": 1, "id_asunto": 1},
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["tipo"] == "entrada"

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT id_asunto FROM visita WHERE id_persona = 1")
    fila = cursor.fetchone()
    conexion.close()
    assert fila["id_asunto"] == 1