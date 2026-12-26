import sqlite3
import os
from config import BD_DIR, SITE_ACTUAL
from datos.conexion import obtener_conexion
from datos.site_datos import obtener_o_crear_site_actual

def crear_tablas():
    os.makedirs(BD_DIR, exist_ok=True)
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.executescript("""
        CREATE TABLE IF NOT EXISTS usuario (
            id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_usuario TEXT NOT NULL,
            rol_usuario TEXT NOT NULL,
            username_usuario TEXT NOT NULL,
            correo_usuario TEXT NOT NULL,
            pin_hash_usuario TEXT,
            contrasena_usuario TEXT NOT NULL,
            rostro_embedding_usuario BLOB
        );
        CREATE TABLE IF NOT EXISTS autorizador (
            id_autorizador INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_autorizador TEXT NOT NULL,
            puesto_autorizador TEXT NOT NULL,
            id_departamento INTEGER NOT NULL,
            correo_autorizador TEXT NOT NULL,
            telefono_autorizador TEXT NOT NULL,
            FOREIGN KEY (id_departamento) REFERENCES departamento(id_departamento)
        );
        CREATE TABLE IF NOT EXISTS departamento(
            id_departamento INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_departamento TEX NOT NULL UNIQUE COLLATE NOCASE
        );
        CREATE TABLE IF NOT EXISTS asunto(
            id_asunto INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_asunto TEXT NOT NULL UNIQUE COLLATE NOCASE
        );
        CREATE TABLE IF NOT EXISTS proveedor(
            id_proveedor INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_proveedor TEXT NOT NULL UNIQUE COLLATE NOCASE
        );
        CREATE TABLE IF NOT EXISTS site(
            id_site INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_site TEXT NOT NULL UNIQUE COLLATE NOCASE
        );
        CREATE TABLE IF NOT EXISTS persona (
            id_persona INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre_persona TEXT NOT NULL,
            id_departamento,
            id_proveedor,
            tipo_persona TEXT NOT NULL,
            id_autorizador INTEGER,
            rostro_embedding_persona BLOB NOT NULL,
            correo_persona TEXT NOT NULL,
            firma_persona TEXT NOT NULL,
            ine_persona TEXT NOT NULL,
            telefono_persona TEXT NOT NULL,
            FOREIGN KEY (id_autorizador) REFERENCES autorizador(id_autorizador),
            FOREIGN KEY (id_departamento) REFERENCES departamento(id_departamento),
            FOREIGN KEY (id_proveedor) REFERENCES proveedor(id_proveedor),
            CHECK (
            (tipo_persona = 'gobierno'  AND id_departamento IS NOT NULL AND id_proveedor IS NULL) OR
            (tipo_persona = 'proveedor' AND id_proveedor    IS NOT NULL AND id_departamento IS NULL)
            )
        );
        CREATE TABLE IF NOT EXISTS auditoria (
            id_auditoria INTEGER PRIMARY KEY AUTOINCREMENT,
            id_usuario INTEGER NOT NULL,
            fecha_auditoria TEXT NOT NULL,
            accion_auditoria TEXT NOT NULL,
            tabla_afectada_auditoria TEXT NOT NULL,
            id_registro_afectado_auditoria INTEGER NOT NULL,
            hora_auditoria TEXT NOT NULL,
            FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        );
        CREATE TABLE IF NOT EXISTS visita (
            id_visita INTEGER PRIMARY KEY AUTOINCREMENT,
            id_persona INTEGER NOT NULL,
            id_usuario_entrada INTEGER NOT NULL,
            id_usuario_salida INTEGER,
            id_autorizador INTEGER,
            fecha_visita TEXT NOT NULL,
            hora_entrada_visita TEXT NOT NULL,
            hora_salida_visita TEXT,
            fotografia_entrada_visita BLOB NOT NULL,
            fotografia_salida_visita BLOB,
            tipo_entrada_visita TEXT NOT NULL,
            tipo_salida_visita TEXT,
            autorizador_nombre_copiado TEXT NOT NULL,
            id_asunto INTEGER NOT NULL,
            fecha_hora_registro_visita TEXT NOT NULL,
            motivo_manual_entrada_visita TEXT,
            detalle_manual_entrada_visita TEXT,
            motivo_manual_salida_visita TEXT,
            detalle_manual_salida_visita TEXT,
            id_site INTEGER NOT NULL,
            id_captura_retroactiva INTEGER,
            FOREIGN KEY (id_usuario_entrada) REFERENCES usuario(id_usuario),
            FOREIGN KEY (id_usuario_salida) REFERENCES usuario(id_usuario),
            FOREIGN KEY (id_autorizador) REFERENCES autorizador(id_autorizador),
            FOREIGN KEY (id_persona) REFERENCES persona(id_persona),
            FOREIGN KEY (id_asunto) REFERENCES asunto(id_asunto),
            FOREIGN KEY (id_site) REFERENCES site(id_site),
            FOREIGN KEY (id_captura_retroactiva) REFERENCES captura_retroactiva(id_captura_retroactiva)
        );
        CREATE TABLE IF NOT EXISTS captura_retroactiva (
            id_captura_retroactiva INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo_captura TEXT NOT NULL CHECK (tipo_captura IN ('visita_completa', 'cierre', 'correccion_entrada')),

            -- visita_completa (fecha_visita/hora_entrada también representan, para
            -- correccion_entrada, la fecha/hora de entrada NUEVA que se pide)
            id_persona INTEGER,
            id_asunto INTEGER,
            fecha_visita TEXT,
            hora_entrada TEXT,
            hora_salida TEXT,

            -- cierre
            id_visita_a_cerrar INTEGER,

            -- correccion_entrada
            id_visita_a_corregir INTEGER,
            fecha_entrada_original TEXT,
            hora_entrada_original TEXT,

            -- comunes a los tres tipos
            id_site INTEGER NOT NULL,
            id_usuario_atendio INTEGER,
            id_usuario_captura INTEGER NOT NULL,
            fecha_hora_captura TEXT NOT NULL,
            motivo TEXT NOT NULL,
            detalle TEXT,
            ruta_hoja TEXT NOT NULL,

            estado TEXT NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'aprobada', 'rechazada')),
            id_usuario_resolucion INTEGER,
            fecha_hora_resolucion TEXT,
            motivo_rechazo TEXT,
            sin_firma_reglamento INTEGER,

            -- contrato 03b (corrección): aviso de empalme para visita_completa,
            -- no bloquea capturar ni aprobar; se recalcula al aprobar
            empalme_detectado INTEGER NOT NULL DEFAULT 0,
            descripcion_empalme TEXT,

            FOREIGN KEY (id_persona) REFERENCES persona(id_persona),
            FOREIGN KEY (id_asunto) REFERENCES asunto(id_asunto),
            FOREIGN KEY (id_site) REFERENCES site(id_site),
            FOREIGN KEY (id_visita_a_cerrar) REFERENCES visita(id_visita),
            FOREIGN KEY (id_visita_a_corregir) REFERENCES visita(id_visita),
            FOREIGN KEY (id_usuario_atendio) REFERENCES usuario(id_usuario),
            FOREIGN KEY (id_usuario_captura) REFERENCES usuario(id_usuario),
            FOREIGN KEY (id_usuario_resolucion) REFERENCES usuario(id_usuario)
        );
        CREATE TABLE IF NOT EXISTS reglamento(
            id_reglamento INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha_subida_reglamento TEXT NOT NULL,
            ruta_pdf_reglamento TEXT NOT NULL,
            nombre_version_reglamento TEXT NOT NULL,
            id_usuario INTEGER NOT NULL,
            FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario)
        );
        CREATE TABLE IF NOT EXISTS firma(
            id_firma INTEGER PRIMARY KEY AUTOINCREMENT,
            id_persona INTEGER NOT NULL,
            id_reglamento INTEGER NOT NULL,
            fecha_firma TEXT NOT NULL,
            hora_firma TEXT NOT NULL,
            tipo_firma TEXT NOT NULL,
            ruta_firma TEXT,
            id_usuario INTEGER NOT NULL,
            token_firma TEXT UNIQUE,
            token_expira TEXT,
            FOREIGN KEY (id_usuario) REFERENCES usuario(id_usuario),
            FOREIGN KEY (id_persona) REFERENCES persona(id_persona),
            FOREIGN KEY (id_reglamento) REFERENCES reglamento(id_reglamento)
        );
        CREATE TABLE IF NOT EXISTS correo_pendiente(
            id_correo_pendiente INTEGER PRIMARY KEY AUTOINCREMENT,
            id_persona INTEGER NOT NULL,
            id_reglamento INTEGER NOT NULL,
            fecha_fallo_correo_pendiente TEXT NOT NULL,
            hora_fallo_correo_pendiente TEXT NOT NULL,
            error_correo_pendiente TEXT NOT NULL,
            intentos_correo_pendiente INTEGER NOT NULL,
            FOREIGN KEY (id_persona) REFERENCES persona(id_persona),
            FOREIGN KEY (id_reglamento) REFERENCES reglamento(id_reglamento)  

        );
        """)
        
        
        conexion.commit()
    finally:
        conexion.close()

    # decisión 8: si el site de esta instancia no existe, se crea (idempotente)
    obtener_o_crear_site_actual(SITE_ACTUAL)


if __name__ == "__main__":
    crear_tablas()
print("Base de datos creada correctamente.")