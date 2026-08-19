import pytest
from logica.gestion_visitas import registrar_entrada


def test_registrar_entrada_crea_visita(base_temporal):
    id_visita = registrar_entrada(
        id_persona=1,
        id_usuario_entrada=1,
        ruta_foto="foto.jpg",
        tipo_entrada_visita="facial",
        id_asunto=1
    )
    assert id_visita == 1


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