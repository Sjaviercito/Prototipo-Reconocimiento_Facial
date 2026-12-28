import token

from contextlib import asynccontextmanager
from fastapi import FastAPI
import qrcode
import io
from fastapi import Response
from config import URL_BASE, COOLDOWN_VISITA_SEGUNDOS, SALIDAS_DIR, SITE_ACTUAL
from config import HOJAS_PAPEL_DIR, EXTENSIONES_HOJA_PERMITIDAS, TAMANO_MAXIMO_HOJA_BYTES
from datos.visita_datos import obtener_visitas_abiertas, tiene_visita_abierta
from datos.site_datos import obtener_o_crear_site_actual
from datos.captura_retroactiva_datos import obtener_captura, obtener_capturas
from fastapi.responses import HTMLResponse, FileResponse
from fastapi import HTTPException, BackgroundTasks
from pydantic import BaseModel
import bcrypt
import cv2
from datos.usuario_datos import obtener_usuario_por_username
from api.seguridad import crear_token
from fastapi import Depends
from api.seguridad import verificar_sesion
from fastapi.staticfiles import StaticFiles
from datos.auditoria_datos import obtener_toda_la_auditoria
from datos.reglamento_datos import obtener_reglamento_vigente, insertar_reglamento
from datetime import datetime
from fastapi import UploadFile, File, Form
from config import REGLAMENTOS_DIR
import os
from logica.gestion_personas import registrar_persona
from datos.usuario_datos import obtener_todos_los_usuarios
from datos.admin_bd_datos import obtener_todas_las_tablas_con_registros, reiniciar_base_de_datos
from vision.captura_facial import CapturaFacialUI
from logica.gestion_operadores import registrar_usuario
from dominio import DatosUsuario, DatosPersona, MOTIVOS_MANUAL, MOTIVOS_RETROACTIVA
from logica.notificaciones import notificar_nuevo_reglamento, notificar_acuse_firmado
from config import ENTRADAS_DIR
from datetime import datetime
from datos.departamento_datos import obtener_departamentos, insertar_departamento
from datos.proveedores_datos import obtener_proveedores, insertar_proveedor
from datos.asunto_datos import obtener_asuntos, insertar_asunto
from datos.autorizador_datos import obtener_autorizadores, insertar_autorizador
from datos.autorizador_datos import obtener_autorizadores, insertar_autorizador
from utils.validaciones import validar_pin, validar_password
from logica.gestion_operadores import validar_pin_unico
from vision.login_operador import login_operador_web, verificar_cierre_operador
from vision.reconocimiento_visitante import reconocer_visitante_web
from vision.reconocimiento import capturar_frame
from logica.gestion_visitas import (
    registrar_entrada, registrar_salida, puede_procesar, validar_motivo_manual,
    listar_personas_dentro, listar_historial_visitas, exportar_historial_visitas,
)
from logica.gestion_retroactiva import (
    registrar_captura, aprobar_captura, rechazar_captura, CapturaNoPendienteError,
    validar_captura_visita_completa, validar_captura_cierre, validar_captura_correccion,
    listar_visitas_corregibles,
)
from logica.gestion_reglamento import persona_puede_entrar, regenerar_token, obtener_o_generar_token_firma
from datos.firma_datos import obtener_firma_por_token, actualizar_ruta_firma
from utils.generar_acuse import generar_acuse_firmado
from datos.persona_datos import obtener_persona, obtener_personas_lista

@asynccontextmanager
async def lifespan(app: FastAPI):
    # decisión 8 del contrato 03: si el site de esta instancia no existe, se crea
    obtener_o_crear_site_actual(SITE_ACTUAL)
    yield

app = FastAPI(lifespan=lifespan)
captura_operadores = CapturaFacialUI("operadores")
captura_personas = CapturaFacialUI("personas")
app.mount("/static", StaticFiles(directory="api/static"), name="static")

@app.get("/menu", response_class=HTMLResponse)
def menu_local():
    with open("api/static/menu.html", "r", encoding="utf-8") as f:
        return f.read()
    
@app.get("/adentro")
def quien_esta_adentro(sesion: dict = Depends(verificar_sesion)):
    visitas = obtener_visitas_abiertas()
    return {"adentro": [dict(fila) for fila in visitas]}

@app.get("/visitas/adentro")
def ver_personas_dentro_del_site(sesion: dict = Depends(verificar_sesion)):
    return {"adentro": listar_personas_dentro()}

@app.get("/visitas")
def ver_historial_de_visitas(
    desde: str,
    hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
    pagina: int = 1,
    sesion: dict = Depends(verificar_sesion),
):
    try:
        return listar_historial_visitas(desde, hasta, persona, tipo_entrada, id_asunto, pagina)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/visitas/exportar")
def exportar_historial_de_visitas(
    desde: str,
    hasta: str,
    persona: str | None = None,
    tipo_entrada: str | None = None,
    id_asunto: int | None = None,
    sesion: dict = Depends(verificar_sesion),
):
    try:
        contenido, nombre_archivo = exportar_historial_visitas(
            sesion["rol"], sesion["id_usuario"], desde, hasta, persona, tipo_entrada, id_asunto,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )

@app.get("/login-page", response_class=HTMLResponse)
def login_page():
    with open("api/static/login.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/", response_class=HTMLResponse)
def panel():
    with open("api/static/panel.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/ver-qr/{token}", response_class=HTMLResponse)
def ver_qr():
    with open("api/static/ver_qr.html", "r", encoding="utf-8") as f:
        return f.read()
class LoginDatos(BaseModel):
    username: str
    password: str

@app.post("/login")
def login(datos: LoginDatos):
    usuario = obtener_usuario_por_username(datos.username)

    if usuario is None:
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

    hash_guardado = usuario["contrasena_usuario"]

    if not bcrypt.checkpw(datos.password.encode("utf-8"), hash_guardado.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

    rol = usuario["rol_usuario"]

    token = crear_token({
        "id_usuario": usuario["id_usuario"],
        "username": datos.username,
        "rol": rol
    })

    return {
        "token": token,
        "rol": rol
    }

@app.get("/departamentos")
def listar_departamentos(sesion: dict = Depends(verificar_sesion)):
    return {"departamentos": [dict(fila) for fila in obtener_departamentos()]}

@app.get("/proveedores")
def listar_proveedores(sesion: dict = Depends(verificar_sesion)):
    return {"proveedores": [dict(fila) for fila in obtener_proveedores()]}

@app.get("/autorizadores")
def listar_autorizadores(sesion: dict = Depends(verificar_sesion)):
    return {"autorizadores": [dict(fila) for fila in obtener_autorizadores()]}

@app.get("/asuntos")
def listar_asuntos(sesion: dict = Depends(verificar_sesion)):
    return {"asuntos": [dict(fila) for fila in obtener_asuntos()]}

@app.get("/personas")
def listar_personas(sesion: dict = Depends(verificar_sesion)):
    # lista mínima para el selector del fichaje manual; nunca el rostro/embedding
    return {"personas": [dict(fila) for fila in obtener_personas_lista()]}

@app.get("/motivos-manual")
def listar_motivos_manual(sesion: dict = Depends(verificar_sesion)):
    return {"motivos": MOTIVOS_MANUAL}

@app.post("/departamentos")
def crear_departamento(nombre: str = Form(...), sesion: dict = Depends(verificar_sesion)):
    try:
        id_departamento = insertar_departamento(nombre)
        return {"id_departamento": id_departamento, "nombre": nombre}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    
@app.post("/proveedores")
def crear_proveedor(nombre: str = Form(...), sesion: dict = Depends(verificar_sesion)):
    try:
        id_proveedor = insertar_proveedor(nombre)
        return {"id_proveedor": id_proveedor, "nombre": nombre}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/asuntos")
def crear_asunto(nombre: str = Form(default=""), sesion: dict = Depends(verificar_sesion)):
    try:
        id_asunto = insertar_asunto(nombre)
        return {"id_asunto": id_asunto, "nombre": nombre}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/autorizadores")
def crear_autorizador(
    nombre: str = Form(...),
    puesto: str = Form(...),
    id_departamento: int = Form(...),
    correo: str = Form(...),
    telefono: str = Form(...),
    sesion: dict = Depends(verificar_sesion)
):
    id_autorizador = insertar_autorizador(nombre, puesto, id_departamento, correo, telefono)
    return {"id_autorizador": id_autorizador, "nombre": nombre}

@app.get("/auditoria")
def ver_auditoria(sesion: dict = Depends(verificar_sesion)):
    registros = obtener_toda_la_auditoria()
    return {"auditoria": [dict(fila) for fila in registros]}

@app.get("/reglamento-vigente")
def ver_reglamento_vigente(sesion: dict = Depends(verificar_sesion)):
    reglamento = obtener_reglamento_vigente()

    if reglamento is None:
        return {"reglamento": None}

    return {
        "reglamento": {
            "id_reglamento": reglamento[0],
            "ruta_pdf": reglamento[1],
            "nombre_version": reglamento[2]
        }
    }
@app.get("/qr-firma/{token}")
def generar_qr_firma(token: str):
    url = f"{URL_BASE}/firmar/{token}"
    img = qrcode.make(url)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")   

@app.get("/firmar/{token}", response_class=HTMLResponse)
def pagina_firma(token: str):
    firma = obtener_firma_por_token(token)
    if firma is None:
        return HTMLResponse("<h1>Enlace inválido</h1>", status_code=404)
    if datetime.now() > datetime.strptime(firma["token_expira"], "%Y-%m-%d %H:%M:%S"):
        return HTMLResponse("<h1>Este enlace ha expirado</h1>", status_code=410)
    with open("api/static/firma.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/firma", response_class=HTMLResponse)
def firma_page():
    with open("api/static/firma.html", "r", encoding="utf-8") as f:
        return f.read()
@app.get("/firma-estado/{token}")
def firma_estado(token: str):
    firma = obtener_firma_por_token(token)
    if firma is None:
        raise HTTPException(404, "Token inválido")
    firmado = firma["ruta_firma"] is not None
    return {"firmado": firmado}
@app.post("/reglamentos")
async def subir_reglamento(
    nombre_version: str = Form(...),
    archivo: UploadFile = File(...),
    sesion: dict = Depends(verificar_sesion)
):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo un admin puede subir reglamentos")

    if not archivo.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Solo se permiten archivos PDF")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nombre_seguro = nombre_version.strip().replace(" ", "_")
    nombre_seguro = "".join(
    c for c in nombre_seguro 
    if c.isalnum() or c in ("_", "-")
)

    nombre_archivo = f"{timestamp}_{nombre_seguro}.pdf"
    ruta_guardado = os.path.join(REGLAMENTOS_DIR, nombre_archivo)

    contenido = await archivo.read()

    with open(ruta_guardado, "wb") as f:
        f.write(contenido)

    ruta_relativa = os.path.join("documentos", "reglamentos", nombre_archivo)

    id_reglamento = insertar_reglamento(
        ruta_pdf_reglamento=ruta_relativa,
        nombre_version_reglamento=nombre_version,
        id_usuario=sesion["id_usuario"]
    )
    notificar_nuevo_reglamento(id_reglamento, nombre_version)
    return {
        "mensaje": "Reglamento subido correctamente",
        "id_reglamento": id_reglamento,
        "nombre_version": nombre_version,
        "ruta_pdf": ruta_relativa
    }
@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    with open("api/static/admin.html", "r", encoding="utf-8") as f:
        return f.read()
    
@app.get("/usuarios")
def ver_usuarios(sesion: dict = Depends(verificar_sesion)):
    usuarios = obtener_todos_los_usuarios()
    return {"usuarios": [dict(fila) for fila in usuarios]}
@app.get("/admin/bd")
def ver_base_de_datos(sesion: dict = Depends(verificar_sesion)):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo admin")

    tablas = obtener_todas_las_tablas_con_registros()
    return {"tablas": tablas}

@app.delete("/admin/bd")
def reiniciar_bd(sesion: dict = Depends(verificar_sesion)):
    if os.getenv("MODO_DEV") != "true":
        raise HTTPException(status_code=403, detail="Operación no permitida en producción")
    
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo admin")
    
    reiniciar_base_de_datos()
    return {"mensaje": "Base de datos reiniciada correctamente"}

@app.get("/setup/operadores", response_class=HTMLResponse)
def setup_operadores_page():
    with open("api/static/setup_operadores.html", "r", encoding="utf-8") as f:
        return f.read()
    
@app.post("/setup/operadores/camara/iniciar")
def iniciar_camara_operador(sesion: dict = Depends(verificar_sesion)):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo admin puede registrar operadores")

    resultado = captura_operadores.iniciar()

    print("RESULTADO INICIAR CAMARA:", resultado)

    if not resultado["ok"]:
        raise HTTPException(status_code=400, detail=resultado["mensaje"])

    return resultado

@app.post("/firmas-pendientes/{id_firma}/regenerar")
def regenerar_qr(id_firma: int, sesion: dict = Depends(verificar_sesion)):
    token = regenerar_token(id_firma)
    return {"token": token}
@app.post("/setup/operadores/camara/rostro")
def tomar_rostro_operador(
    nombre_operador: str = Form(...),
    sesion: dict = Depends(verificar_sesion)
):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo admin puede registrar operadores")

    resultado = captura_operadores.tomar_foto_rostro(nombre_operador)

    if not resultado["ok"]:
        raise HTTPException(status_code=400, detail=resultado["mensaje"])

    return resultado

@app.post("/setup/operadores/camara/cancelar")
def cancelar_camara_operador(sesion: dict = Depends(verificar_sesion)):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo admin puede registrar operadores")

    return captura_operadores.cancelar()

@app.post("/setup/operadores/registrar")
def registrar_operador_setup(
    nombre: str = Form(...),
    rol: str = Form(...),
    username: str = Form(...),
    correo: str = Form(...),
    password: str = Form(...),
    pin: str = Form(...),
    sesion: dict = Depends(verificar_sesion)
):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo admin puede registrar operadores")

    if rol not in ["admin", "operador"]:
        raise HTTPException(status_code=400, detail="Rol inválido")
    try:
        validar_pin(pin)
        validar_pin_unico(pin)
        validar_password(password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    pin_hash = bcrypt.hashpw(pin.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    embedding_blob = captura_operadores.obtener_embedding_promedio_blob()

    if embedding_blob is None:
        raise HTTPException(status_code=400, detail="Debes capturar 5 fotos de rostro")

    usuario = DatosUsuario(
        nombre=nombre,
        rol=rol,
        username=username,
        correo=correo,
        contrasena_hash=password_hash,
        pin_hash=pin_hash,
        rostro=embedding_blob
    )
    id_usuario = registrar_usuario(usuario, sesion["id_usuario"])
    captura_operadores.confirmar_y_guardar(nombre)

    captura_operadores.cerrar()

    return {
        "mensaje": "Operador registrado correctamente",
        "id_usuario": id_usuario
    }

@app.get("/setup/personas", response_class=HTMLResponse)
def setup_persona_page():
    with open("api/static/setup_persona.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/gestionar-visita", response_class=HTMLResponse)
def gestionar_visita_page():
    with open("api/static/gestionar_visita.html", "r", encoding="utf-8") as f:
        return f.read()

@app.post("/setup/personas/camara/iniciar")
def iniciar_camara_persona(sesion: dict = Depends(verificar_sesion)):
    resultado = captura_personas.iniciar()

    print("RESULTADO INICIAR CAMARA:", resultado)

    if not resultado["ok"]:
        raise HTTPException(status_code=400, detail=resultado["mensaje"])

    return resultado

@app.post("/setup/personas/camara/rostro")
def tomar_rostro_persona(
    nombre_persona: str = Form(...),
    sesion: dict = Depends(verificar_sesion)
):  
    resultado = captura_personas.tomar_foto_rostro(nombre_persona)

    if not resultado["ok"]:
        raise HTTPException(status_code=400, detail=resultado["mensaje"])

    return resultado

@app.post("/setup/personas/camara/cancelar")
def cancelar_camara_persona(sesion: dict = Depends(verificar_sesion)):
    return captura_personas.cancelar()

@app.post("/setup/personas/registrar")
def registrar_persona_setup(
    nombre: str = Form(...),
    id_departamento: int | None = Form(None),
    id_proveedor: int | None = Form(None),
    tipo: str = Form(...),
    telefono: str = Form(...),
    id_autorizador: int = Form(...),
    correo: str = Form(...),
    sesion: dict = Depends(verificar_sesion)
):
    if tipo == "gobierno":
        id_proveedor = None
    elif tipo == "proveedor":
        id_departamento = None
    else:
        raise HTTPException(400, "Tipo inválido")
    embedding_blob = captura_personas.obtener_embedding_promedio_blob()

    if embedding_blob is None:
        raise HTTPException(status_code=400, detail="Debes capturar 5 fotos de rostro")

    persona = DatosPersona(
        nombre=nombre,
        id_departamento=id_departamento,
        id_proveedor=id_proveedor,
        tipo=tipo,
        telefono=telefono,
        id_autorizador=id_autorizador,
        rostro=embedding_blob,
        correo=correo, 
        firma="pendiente",
        ine="pendiente"
    )
    resultado = registrar_persona(persona, sesion["id_usuario"])
    captura_personas.confirmar_y_guardar(nombre)
    captura_personas.cerrar()
    return {
        "mensaje": "Persona registrada correctamente",
        "id_persona": resultado["id_persona"],
        "token": resultado["token"]
    }
@app.post("/gestionar-visita/login-operador")
def login_operador_fichaje(pin: str = Form(...)):
    resultado = login_operador_web(pin)
    if not resultado["ok"]:
        raise HTTPException(status_code=401, detail=resultado["mensaje"])
    return resultado

@app.post ("/gestionar-visita/logout-operador")
def logout_operador(id_operador: int = Form(...)):
    resultado = verificar_cierre_operador(id_operador)
    if not resultado["ok"]:
        raise HTTPException(401, detail=resultado["mensaje"] )
    return {"ok": True}
    
    
@app.post("/gestionar-visita/procesar")
def procesar_visita(
    id_operador: int = Form(...),
    id_asunto: int = Form(...),
    sesion: dict = Depends(verificar_sesion)
):
    # 1. reconocer al visitante (captura el frame)
    reconocimiento = reconocer_visitante_web()
    if not reconocimiento["ok"]:
        raise HTTPException(status_code=404, detail=reconocimiento["mensaje"])
    id_persona = reconocimiento["id_persona"]
    if not puede_procesar(id_persona, COOLDOWN_VISITA_SEGUNDOS ):
        return {"ok": True, "tipo": "cooldown"}
    frame = reconocimiento["frame"]
    # 2. guardar el frame como evidencia
    os.makedirs(ENTRADAS_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nombre_foto = f"visita_{id_persona}_{timestamp}.jpg"
    ruta_foto = os.path.join(ENTRADAS_DIR, nombre_foto)
    cv2.imwrite(ruta_foto, frame)

    # 3. decidir entrada o salida
    if reconocimiento["tiene_visita_abierta"]:
        # SALIDA
        try:
            id_visita = registrar_salida(id_persona, id_operador, ruta_foto, tipo_salida_visita="facial")
            return {"ok": True, "tipo": "salida",
                    "nombre": reconocimiento["nombre"], "id_visita": id_visita}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        # ENTRADA — verificar reglamento
        verificacion = persona_puede_entrar(id_persona)
        if verificacion["estado"] == "sin_reglamento":
            raise HTTPException(status_code=400, detail="No hay reglamento vigente")
        if verificacion["estado"] == "no_acepto":
            token = obtener_o_generar_token_firma(id_persona, verificacion["reglamento"]["id_reglamento"], id_operador)
            raise HTTPException(409, detail={"mensaje": "No se ha aceptado el reglamento, favor de firmar", "token": token})

        try:
            id_visita = registrar_entrada(id_persona= id_persona, id_usuario_entrada= id_operador ,id_asunto = id_asunto, ruta_foto=ruta_foto, tipo_entrada_visita="facial")
            return {"ok": True, "tipo": "entrada",
                    "nombre": reconocimiento["nombre"], "id_visita": id_visita}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

@app.post("/gestionar-visita/manual")
def procesar_visita_manual(
    id_operador: int = Form(...),
    id_persona: int = Form(...),
    motivo: str = Form(default=""),
    detalle: str = Form(default=""),
    id_asunto: str = Form(default=""),
    sesion: dict = Depends(verificar_sesion)
):
    # decisión 2: sin reconocimiento ni anti-spoofing, la identidad la valida
    # el operador visualmente — por eso el motivo es obligatorio.
    # decisión 1: la foto sigue siendo obligatoria; si la cámara no captura, 503.
    captura = capturar_frame()
    if not captura["ok"]:
        raise HTTPException(status_code=503, detail=captura["mensaje"])
    frame = captura["frame"]

    persona = obtener_persona(id_persona)
    if persona is None:
        raise HTTPException(status_code=400, detail="La persona no existe")

    motivo_manual = motivo or None
    detalle_manual = detalle or None

    # validar el motivo ANTES de escribir la foto a disco: un motivo inválido
    # no debe dejar evidencia huérfana (ni en ENTRADAS_DIR ni en SALIDAS_DIR)
    try:
        validar_motivo_manual(motivo_manual, detalle_manual)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nombre_foto = f"visita_{id_persona}_{timestamp}.jpg"

    # decisión 5: el sistema decide entrada o salida igual que el facial
    if tiene_visita_abierta(id_persona):
        os.makedirs(SALIDAS_DIR, exist_ok=True)
        ruta_foto = os.path.join(SALIDAS_DIR, nombre_foto)
        cv2.imwrite(ruta_foto, frame)
        try:
            id_visita = registrar_salida(
                id_persona=id_persona, id_usuario_salida=id_operador, fotografia_salida_visita=ruta_foto,
                tipo_salida_visita="manual", motivo_manual=motivo_manual, detalle_manual=detalle_manual,
            )
            return {"ok": True, "tipo": "salida", "nombre": persona["nombre_persona"], "id_visita": id_visita}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        # ENTRADA — id_asunto obligatorio solo aquí; mismo chequeo de reglamento que el facial
        try:
            id_asunto_valor = int(id_asunto) if id_asunto else None
        except ValueError:
            raise HTTPException(status_code=400, detail="El asunto no es válido")
        if id_asunto_valor is None:
            raise HTTPException(status_code=400, detail="El asunto es obligatorio para registrar una entrada")

        verificacion = persona_puede_entrar(id_persona)
        if verificacion["estado"] == "sin_reglamento":
            raise HTTPException(status_code=400, detail="No hay reglamento vigente")
        if verificacion["estado"] == "no_acepto":
            token = obtener_o_generar_token_firma(id_persona, verificacion["reglamento"]["id_reglamento"], id_operador)
            raise HTTPException(409, detail={"mensaje": "No se ha aceptado el reglamento, favor de firmar", "token": token})

        os.makedirs(ENTRADAS_DIR, exist_ok=True)
        ruta_foto = os.path.join(ENTRADAS_DIR, nombre_foto)
        cv2.imwrite(ruta_foto, frame)
        try:
            id_visita = registrar_entrada(
                id_persona=id_persona, id_usuario_entrada=id_operador, ruta_foto=ruta_foto,
                tipo_entrada_visita="manual", id_asunto=id_asunto_valor,
                motivo_manual=motivo_manual, detalle_manual=detalle_manual,
            )
            return {"ok": True, "tipo": "entrada", "nombre": persona["nombre_persona"], "id_visita": id_visita}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))


# --- Contrato 03b: captura retroactiva (caídas del sistema) ---

def _opt_int(valor: str | None) -> int | None:
    if not valor:
        return None
    try:
        return int(valor)
    except ValueError:
        raise HTTPException(status_code=400, detail="Valor numérico inválido")


@app.get("/motivos-retroactiva")
def listar_motivos_retroactiva(sesion: dict = Depends(verificar_sesion)):
    return {"motivos": MOTIVOS_RETROACTIVA}


@app.get("/capturas-retroactivas/visitas-corregibles")
def listar_visitas_corregibles_endpoint(sesion: dict = Depends(verificar_sesion)):
    # decisión 6c: el selector del operador ya no filtra en el cliente
    # (GET /visitas no expone el motivo manual); aquí el servidor es quien
    # de verdad decide qué visitas califican.
    return {"visitas": listar_visitas_corregibles()}


@app.get("/capturas-retroactivas", response_class=HTMLResponse)
def capturas_retroactivas_page():
    # misma ruta que la decisión 1 pide para la página; el listado JSON vive
    # en /capturas-retroactivas/lista (mismo patrón que /admin vs /admin/bd)
    # para no chocar con esta misma ruta GET.
    with open("api/static/capturas_retroactivas.html", "r", encoding="utf-8") as f:
        return f.read()


@app.get("/capturas-retroactivas/lista")
def listar_capturas_retroactivas(estado: str | None = None, sesion: dict = Depends(verificar_sesion)):
    # decisión 1: los admins ven todas, un operador ve solo las suyas
    id_usuario_captura = None if sesion["rol"] == "admin" else sesion["id_usuario"]
    capturas = obtener_capturas(estado=estado, id_usuario_captura=id_usuario_captura)
    return {"capturas": [dict(fila) for fila in capturas]}


@app.post("/capturas-retroactivas")
async def crear_captura_retroactiva(
    tipo_captura: str = Form(...),
    archivo: UploadFile = File(...),
    motivo: str = Form(default=""),
    detalle: str = Form(default=""),
    id_usuario_atendio: str = Form(default=""),
    id_persona: str = Form(default=""),
    id_asunto: str = Form(default=""),
    fecha_visita: str = Form(default=""),
    hora_entrada: str = Form(default=""),
    hora_salida: str = Form(default=""),
    id_visita_a_cerrar: str = Form(default=""),
    id_visita_a_corregir: str = Form(default=""),
    sesion: dict = Depends(verificar_sesion),
):
    if sesion["rol"] != "operador":
        raise HTTPException(status_code=403, detail="Solo un operador puede capturar")

    motivo_val = motivo or None
    detalle_val = detalle or None
    id_usuario_atendio_val = _opt_int(id_usuario_atendio)
    id_persona_val = _opt_int(id_persona)
    id_asunto_val = _opt_int(id_asunto)
    id_visita_a_cerrar_val = _opt_int(id_visita_a_cerrar)
    id_visita_a_corregir_val = _opt_int(id_visita_a_corregir)
    fecha_visita_val = fecha_visita or None
    hora_entrada_val = hora_entrada or None
    hora_salida_val = hora_salida or None

    # validar TODO antes de tocar disco (integridad de evidencia: un
    # archivo huérfano no debe quedar en HOJAS_PAPEL_DIR si la captura
    # no procede)
    try:
        if tipo_captura == "visita_completa":
            if id_usuario_atendio_val is None:
                raise ValueError("El operador que atendió es obligatorio")
            if not hora_salida_val:
                raise ValueError("La hora de salida es obligatoria para una visita completa")
            validar_captura_visita_completa(
                id_persona_val, id_asunto_val, fecha_visita_val, hora_entrada_val, hora_salida_val,
                motivo_val, detalle_val,
            )
        elif tipo_captura == "cierre":
            if id_usuario_atendio_val is None:
                raise ValueError("El operador que atendió es obligatorio")
            validar_captura_cierre(id_visita_a_cerrar_val, hora_salida_val, motivo_val, detalle_val)
        elif tipo_captura == "correccion_entrada":
            validar_captura_correccion(id_visita_a_corregir_val, fecha_visita_val, hora_entrada_val, motivo_val, detalle_val)
        else:
            raise ValueError("Tipo de captura no válido")
    except CapturaNoPendienteError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    extension = os.path.splitext(archivo.filename or "")[1].lower()
    if extension not in EXTENSIONES_HOJA_PERMITIDAS:
        raise HTTPException(status_code=400, detail="Solo se permiten archivos jpg, png o pdf")
    contenido = await archivo.read()
    if len(contenido) > TAMANO_MAXIMO_HOJA_BYTES:
        raise HTTPException(status_code=400, detail="El archivo no puede pesar más de 10 MB")

    # nombre generado por el sistema, nunca el que mandó el usuario (decisión 3)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S%f")
    nombre_archivo = f"hoja_{timestamp}{extension}"
    with open(os.path.join(HOJAS_PAPEL_DIR, nombre_archivo), "wb") as f:
        f.write(contenido)
    ruta_hoja = os.path.join("documentos", "hojas_papel", nombre_archivo)

    try:
        id_captura = registrar_captura(
            tipo_captura=tipo_captura, id_usuario_captura=sesion["id_usuario"], motivo=motivo_val,
            ruta_hoja=ruta_hoja, detalle=detalle_val, id_usuario_atendio=id_usuario_atendio_val,
            id_persona=id_persona_val, id_asunto=id_asunto_val, fecha_visita=fecha_visita_val,
            hora_entrada=hora_entrada_val, hora_salida=hora_salida_val,
            id_visita_a_cerrar=id_visita_a_cerrar_val, id_visita_a_corregir=id_visita_a_corregir_val,
        )
    except CapturaNoPendienteError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {"id_captura_retroactiva": id_captura, "estado": "pendiente"}


@app.post("/capturas-retroactivas/{id_captura_retroactiva}/aprobar")
def aprobar_captura_retroactiva_endpoint(id_captura_retroactiva: int, sesion: dict = Depends(verificar_sesion)):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo un admin puede aprobar")
    try:
        resultado = aprobar_captura(id_captura_retroactiva, sesion["id_usuario"])
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except CapturaNoPendienteError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "id_visita": resultado["id_visita"]}


@app.post("/capturas-retroactivas/{id_captura_retroactiva}/rechazar")
def rechazar_captura_retroactiva_endpoint(
    id_captura_retroactiva: int,
    motivo_rechazo: str = Form(default=""),
    sesion: dict = Depends(verificar_sesion),
):
    if sesion["rol"] != "admin":
        raise HTTPException(status_code=403, detail="Solo un admin puede rechazar")
    try:
        rechazar_captura(id_captura_retroactiva, sesion["id_usuario"], motivo_rechazo or None)
    except CapturaNoPendienteError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True}


@app.get("/capturas-retroactivas/{id_captura_retroactiva}/hoja")
def ver_hoja_captura_retroactiva(id_captura_retroactiva: int, sesion: dict = Depends(verificar_sesion)):
    captura = obtener_captura(id_captura_retroactiva)
    if captura is None:
        raise HTTPException(status_code=404, detail="La captura no existe")
    if sesion["rol"] != "admin" and sesion["id_usuario"] != captura["id_usuario_captura"]:
        raise HTTPException(status_code=403, detail="No puedes ver esta hoja")
    # se reconstruye con el HOJAS_PAPEL_DIR actual (no con BASE_DIR + la ruta
    # relativa guardada): así sigue sirviendo bien aunque HOJAS_PAPEL_DIR se
    # reconfigure, y es lo que permite mockearlo limpio en las pruebas.
    ruta_absoluta = os.path.join(HOJAS_PAPEL_DIR, os.path.basename(captura["ruta_hoja"]))
    return FileResponse(ruta_absoluta)


class FirmaData(BaseModel):
    firma: str

@app.post("/firmar/{token}")
def guardar_firma(token: str, datos: FirmaData, background_tasks: BackgroundTasks):
    firma = obtener_firma_por_token(token)
    if firma is None:
        raise HTTPException(404, "Token inválido")
    if datetime.now() > datetime.strptime(firma["token_expira"], "%Y-%m-%d %H:%M:%S"):
        raise HTTPException(410, "El enlace ha expirado")
    if firma["ruta_firma"] is not None:
        raise HTTPException(409, "La firma ya fue registrada")
    # obtener datos para el acuse
    persona = obtener_persona(firma["id_persona"])
    reglamento = obtener_reglamento_vigente()

    # generar el PDF de acuse firmado
    ruta_acuse = generar_acuse_firmado(
        ruta_reglamento_pdf=reglamento["ruta_pdf_reglamento"],
        firma_base64=datos.firma,
        nombre_persona=persona["nombre_persona"],
        version_reglamento=reglamento["nombre_version_reglamento"],
        id_persona=firma["id_persona"]
    )

    # guardar la ruta del acuse (ya no un PNG suelto)
    actualizar_ruta_firma(token, ruta_acuse)

    # avisarle a la persona por correo, con el acuse adjunto
    background_tasks.add_task(notificar_acuse_firmado,
        id_persona=firma["id_persona"],
        id_reglamento=firma["id_reglamento"],
        correo_persona=persona["correo_persona"],
        nombre_persona=persona["nombre_persona"],
        ruta_acuse=ruta_acuse)
    return {"ok": True}