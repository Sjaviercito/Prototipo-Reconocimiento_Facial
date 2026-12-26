from datos.conexion import obtener_conexion
import sqlite3


def insertar_site(nombre: str, conexion: sqlite3.Connection | None = None) -> int:
    if not nombre.strip():
        raise ValueError("El nombre del site no puede estar vacío")
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        try:
            cursor.execute("INSERT INTO site(nombre_site) VALUES (?)", (nombre.strip(),))
        except sqlite3.IntegrityError:
            raise ValueError("Ese site ya existe")
        if propia:
            conexion.commit()
        return cursor.lastrowid
    finally:
        if propia:
            conexion.close()


def obtener_site_por_nombre(nombre: str, conexion: sqlite3.Connection | None = None) -> sqlite3.Row | None:
    propia = conexion is None
    if propia:
        conexion = obtener_conexion()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT * FROM site WHERE nombre_site = ? COLLATE NOCASE", (nombre,))
        return cursor.fetchone()
    finally:
        if propia:
            conexion.close()


def obtener_o_crear_site_actual(nombre: str) -> int:
    """
    Idempotente (decisión 8): si el site ya existe regresa su id, si no
    lo crea. Se llama al crear el esquema y al arrancar la app, y
    también la usa registrar_entrada por si ninguna de las dos corrió.
    """
    conexion = obtener_conexion()
    try:
        existente = obtener_site_por_nombre(nombre, conexion=conexion)
        if existente is not None:
            return existente["id_site"]
        id_site = insertar_site(nombre, conexion=conexion)
        conexion.commit()
        return id_site
    finally:
        conexion.close()
