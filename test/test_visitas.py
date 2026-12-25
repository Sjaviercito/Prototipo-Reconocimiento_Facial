import pytest
from logica.gestion_visitas import registrar_entrada
from datos.visita_datos import tiene_visita_abierta


def test_registrar_entrada_crea_visita(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1,
        id_usuario_entrada=1,
        ruta_foto="foto.jpg",
        tipo_entrada_visita="facial",
        id_asunto=1
    )
    assert id_visita == 1


def test_registrar_entrada_con_asunto_inexistente_lanza_error(base_temporal):
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1,
            id_usuario_entrada=1,
            ruta_foto="foto.jpg",
            tipo_entrada_visita="facial",
            id_asunto=999
        )
    assert not tiene_visita_abierta(1)  # no se insertó la visita


def test_registrar_entrada_dos_veces_lanza_error(base_temporal):
    registrar_entrada(
        id_persona=1,
        id_usuario_entrada=1,
        ruta_foto="foto.jpg",
        tipo_entrada_visita="facial",
        id_asunto=1
    )
    with pytest.raises(ValueError):
        registrar_entrada(
            id_persona=1,
            id_usuario_entrada=1,
            ruta_foto="foto2.jpg",
            tipo_entrada_visita="facial",
            id_asunto=1
        )