from dataclasses import dataclass

# Contrato 03, decisión 3: lista fija de motivos del fichaje manual.
# Un solo lugar en el backend; el frontend la obtiene de GET /motivos-manual,
# no la hardcodea.
MOTIVO_OTRO = "Otro"
# nombrado aparte porque logica/gestion_retroactiva.py lo compara literal
# (decisión 6c: solo esta entrada manual se puede corregir).
MOTIVO_MANUAL_CAIDA_SISTEMA = "Entró durante caída del sistema"
MOTIVOS_MANUAL = [
    "No reconoció la cara",
    "Cubrebocas o lentes",
    "Mala iluminación",
    MOTIVO_MANUAL_CAIDA_SISTEMA,
    MOTIVO_OTRO,
]

# Contrato 03b, decisión 7: motivos de la caída para la captura retroactiva.
# Lista fija distinta de MOTIVOS_MANUAL; mismo patrón (un solo lugar en el
# backend, el frontend la obtiene de GET /motivos-retroactiva).
MOTIVOS_RETROACTIVA = [
    "Sistema caído",
    "Sin energía eléctrica",
    "Falla de red",
    "Falla de la estación/cámara",
    MOTIVO_OTRO,
]

TIPOS_CAPTURA_RETROACTIVA = ["visita_completa", "cierre", "correccion_entrada"]

# Contrato 04, decisión 2: valores válidos del filtro tipo_entrada del historial.
TIPOS_ENTRADA_VISITA = ["facial", "manual", "retroactiva"]

@dataclass(frozen=True)
class DatosPersona:
    nombre: str
    tipo: str
    telefono: str
    id_autorizador: int
    rostro: bytes
    correo: str
    firma: str
    ine: str
    id_departamento: int | None = None
    id_proveedor: int | None = None


@dataclass(frozen=True)
class DatosVisita:
    id_persona: int
    id_usuario_entrada: int
    id_autorizador: int
    id_asunto: int
    fecha: str
    hora_entrada: str
    fotografia_entrada: str
    tipo_entrada: str
    autorizador: str
    id_site: int
    fecha_hora_registro: str
    motivo_manual_entrada: str | None = None
    detalle_manual_entrada: str | None = None


@dataclass(frozen=True)
class DatosUsuario:
    nombre: str
    rol: str
    username: str
    correo: str
    contrasena_hash: str
    pin_hash: str
    rostro: bytes | None = None