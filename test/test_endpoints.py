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


# --- Contrato 03: fichaje manual ---

def test_listar_personas_no_expone_embedding(base_temporal):
    respuesta = client.get("/personas")
    assert respuesta.status_code == 200
    personas = respuesta.json()["personas"]
    assert len(personas) >= 1
    for persona in personas:
        assert "rostro_embedding_persona" not in persona
    assert personas[0]["nombre_persona"] == "Luis"


def test_listar_motivos_manual(base_temporal):
    respuesta = client.get("/motivos-manual")
    assert respuesta.status_code == 200
    assert "Otro" in respuesta.json()["motivos"]


def test_procesar_visita_manual_entrada_ok(base_temporal, monkeypatch):
    monkeypatch.setattr(
        "api.main.capturar_frame",
        lambda: {"ok": True, "frame": np.zeros((2, 2, 3))},
    )
    monkeypatch.setattr("api.main.cv2.imwrite", lambda *a, **k: True)
    monkeypatch.setattr(
        gestion_reglamento, "obtener_reglamento_vigente",
        lambda: {"id_reglamento": 1, "nombre_version_reglamento": "v1"},
    )
    monkeypatch.setattr(
        gestion_reglamento, "obtener_firma", lambda id_p, id_r: {"id_firma": 1}
    )

    respuesta = client.post(
        "/gestionar-visita/manual",
        data={"id_operador": 1, "id_persona": 1, "motivo": "Mala iluminación", "id_asunto": 1},
    )

    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["tipo"] == "entrada"
    assert datos["nombre"] == "Luis"

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT tipo_entrada_visita, motivo_manual_entrada_visita FROM visita WHERE id_persona = 1")
    fila = cursor.fetchone()
    conexion.close()
    assert fila["tipo_entrada_visita"] == "manual"
    assert fila["motivo_manual_entrada_visita"] == "Mala iluminación"


def test_procesar_visita_manual_sin_firma_de_reglamento_da_409(base_temporal, monkeypatch):
    # reglamento real (no mockeado): obtener_o_generar_token_firma hace un INSERT
    # real en firma, que por la FK necesita un id_reglamento que sí exista.
    from datos import reglamento_datos
    reglamento_datos.insertar_reglamento("ruta/reglamento.pdf", "v1", 1)

    monkeypatch.setattr(
        "api.main.capturar_frame",
        lambda: {"ok": True, "frame": np.zeros((2, 2, 3))},
    )
    monkeypatch.setattr("api.main.cv2.imwrite", lambda *a, **k: True)
    # nadie ha firmado todavía: no_acepto (comportamiento real, sin mockear)

    respuesta = client.post(
        "/gestionar-visita/manual",
        data={"id_operador": 1, "id_persona": 1, "motivo": "Mala iluminación", "id_asunto": 1},
    )

    assert respuesta.status_code == 409
    assert "token" in respuesta.json()["detail"]


def test_procesar_visita_manual_503_si_la_camara_no_captura(base_temporal, monkeypatch):
    monkeypatch.setattr(
        "api.main.capturar_frame",
        lambda: {"ok": False, "mensaje": "No se pudo acceder a la cámara"},
    )

    respuesta = client.post(
        "/gestionar-visita/manual",
        data={"id_operador": 1, "id_persona": 1, "motivo": "Mala iluminación", "id_asunto": 1},
    )

    assert respuesta.status_code == 503


def test_procesar_visita_manual_motivo_invalido_no_escribe_evidencia(base_temporal, monkeypatch):
    # integridad de evidencia: un motivo inválido no debe dejar ninguna foto
    # huérfana en disco. Se mockea el reglamento como ya aceptado (igual que
    # test_procesar_visita_manual_entrada_ok) para que el único motivo por el
    # que podría llegar a tronar sea el motivo inválido, no la falta de
    # reglamento — si la validación no corriera antes del cv2.imwrite, esta
    # entrada SÍ habría escrito la foto antes de que registrar_entrada
    # rechazara el motivo.
    monkeypatch.setattr(
        "api.main.capturar_frame",
        lambda: {"ok": True, "frame": np.zeros((2, 2, 3))},
    )
    llamadas_imwrite = []
    monkeypatch.setattr("api.main.cv2.imwrite", lambda *a, **k: llamadas_imwrite.append(a))
    monkeypatch.setattr(
        gestion_reglamento, "obtener_reglamento_vigente",
        lambda: {"id_reglamento": 1, "nombre_version_reglamento": "v1"},
    )
    monkeypatch.setattr(
        gestion_reglamento, "obtener_firma", lambda id_p, id_r: {"id_firma": 1}
    )

    respuesta = client.post(
        "/gestionar-visita/manual",
        data={"id_operador": 1, "id_persona": 1, "motivo": "Motivo que no existe en la lista", "id_asunto": 1},
    )

    assert respuesta.status_code == 400
    assert llamadas_imwrite == []