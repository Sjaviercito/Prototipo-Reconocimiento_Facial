import pytest
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)

# páginas que deben llevar la barra de navegación compartida (contrato 02, decisión 6)
PAGINAS_CON_BARRA_NAV = [
    "/",
    "/admin",
    "/gestionar-visita",
    "/setup/personas",
    "/setup/operadores",
    "/menu",
    "/capturas-retroactivas",
]


@pytest.mark.parametrize("ruta", PAGINAS_CON_BARRA_NAV)
def test_pagina_responde_200_e_incluye_barra_de_navegacion(ruta):
    respuesta = client.get(ruta)
    assert respuesta.status_code == 200
    assert "/static/nav.js" in respuesta.text


@pytest.mark.parametrize("ruta", ["/login-page", "/ver-qr/token-falso"])
def test_pagina_sin_barra_no_incluye_nav_js(ruta):
    respuesta = client.get(ruta)
    assert respuesta.status_code == 200
    assert "/static/nav.js" not in respuesta.text
