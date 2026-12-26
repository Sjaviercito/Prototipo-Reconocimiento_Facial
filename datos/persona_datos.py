from datos.conexion import obtener_conexion
from dominio import DatosPersona
import sqlite3


def obtener_persona(id_persona: int) -> sqlite3.Row | None:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM persona WHERE id_persona = ?", (id_persona,))
        resultado = cursor.fetchone()
        return resultado
    finally:
        conexion.close()

def obtener_personas_lista() -> list[sqlite3.Row]:
    """Lista mínima para selectores (fichaje manual, etc). Nunca incluye
    rostro_embedding_persona ni otros datos sensibles."""
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
            SELECT p.id_persona, p.nombre_persona, p.tipo_persona,
                   COALESCE(d.nombre_departamento, pr.nombre_proveedor) AS organizacion
            FROM persona p
            LEFT JOIN departamento d ON p.id_departamento = d.id_departamento
            LEFT JOIN proveedor pr ON p.id_proveedor = pr.id_proveedor
            ORDER BY p.nombre_persona
        """)
        resultado = cursor.fetchall()
        return resultado
    finally:
        conexion.close()

def obtener_todos_los_rostros() -> list[sqlite3.Row]:
    conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT id_persona, rostro_embedding_persona FROM persona")
        resultado = cursor.fetchall()
        return resultado
    finally:
        conexion.close()


def insertar_persona(persona: DatosPersona, conexion: sqlite3.Connection | None = None) -> int:
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("""
        INSERT INTO persona(
        nombre_persona,
        id_departamento,
        id_proveedor,
        tipo_persona,
        id_autorizador,
        rostro_embedding_persona,
        correo_persona,
        firma_persona,
        ine_persona,
        telefono_persona
    )VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            persona.nombre,
            persona.id_departamento,
            persona.id_proveedor,
            persona.tipo,
            persona.id_autorizador,
            persona.rostro,
            persona.correo,
            persona.firma,
            persona.ine,
            persona.telefono
        )
    )
        if propia:
            conexion.commit()
        id_persona = cursor.lastrowid
        return id_persona
    finally:
        if propia:
            conexion.close()
        
def obtener_correos_de_personas() -> list[sqlite3.Row]:
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    try:    
        cursor.execute("SELECT id_persona, nombre_persona, correo_persona FROM persona")
        resultado = cursor.fetchall()
        return resultado
    finally:
        conexion.close()