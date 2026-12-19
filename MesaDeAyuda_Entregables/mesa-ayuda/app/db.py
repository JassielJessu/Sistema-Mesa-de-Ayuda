"""Acceso a PostgreSQL: pool de conexiones, consultas y transacciones.

Regla de seguridad clave: toda transacción de escritura fija
``app.usuario_id`` con el id del usuario de la SESIÓN DEL SERVIDOR. Los
triggers de la base de datos usan ese valor como actor y vuelven a validar
el rol vigente; nunca se toma la identidad desde un formulario.
"""
from contextlib import contextmanager

import psycopg2
import psycopg2.errors
import psycopg2.extras
from flask import current_app, g
from psycopg2.pool import ThreadedConnectionPool


class ReglaNegocioError(Exception):
    """Se incumple una regla de negocio. El mensaje se muestra al usuario."""


class PermisoDenegadoError(ReglaNegocioError):
    """El usuario autenticado no puede hacer esta acción (HTTP 403)."""


class NoEncontradoError(ReglaNegocioError):
    """El recurso solicitado no existe (HTTP 404)."""


# Mensajes amigables para restricciones conocidas del esquema
_MENSAJES_RESTRICCIONES = {
    "ux_asignaciones_una_vigente": "La incidencia ya tiene una asignación vigente. Recargue la página e intente de nuevo.",
    "uq_soluciones_asignacion": "Ya se registró una solución para esta asignación.",
    "ck_soluciones_rechazo": "El comentario es obligatorio para rechazar una solución.",
    "ck_asignaciones_motivo": "Debe indicar el motivo.",
}


def init_app(app):
    app.teardown_appcontext(_liberar_conexion)


def _pool():
    pool = current_app.extensions.get("pool_bd")
    if pool is None:
        pool = ThreadedConnectionPool(
            minconn=1,
            maxconn=current_app.config.get("BD_MAX_CONEXIONES", 10),
            dsn=current_app.config["DATABASE_URL"],
        )
        current_app.extensions["pool_bd"] = pool
    return pool


def obtener_conexion():
    """Una conexión por petición HTTP, guardada en ``g``."""
    if "conexion_bd" not in g:
        g.conexion_bd = _pool().getconn()
    return g.conexion_bd


def _liberar_conexion(_error=None):
    conexion = g.pop("conexion_bd", None)
    if conexion is not None:
        if not conexion.closed:
            conexion.rollback()  # descarta cualquier cosa no confirmada
        _pool().putconn(conexion)


def consultar(sql, parametros=None, uno=False):
    """Ejecuta una consulta de LECTURA y devuelve filas como diccionarios."""
    conexion = obtener_conexion()
    try:
        with conexion.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, parametros)
            resultado = cur.fetchone() if uno else cur.fetchall()
        conexion.commit()
        return resultado
    except psycopg2.Error:
        conexion.rollback()
        raise


@contextmanager
def transaccion(actor_id):
    """Abre UNA transacción (BEGIN ... COMMIT) para el actor de la sesión.

    Uso::

        with transaccion(g.usuario["id"]) as cur:
            cur.execute(...)
            cur.execute(...)

    Si algo falla se hace ROLLBACK de todo (reasignación atómica, RN-06).
    Los errores de los triggers se convierten en ``ReglaNegocioError``.
    """
    if actor_id is None:
        raise PermisoDenegadoError("Debe iniciar sesión.")
    conexion = obtener_conexion()
    try:
        with conexion.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT set_config('app.usuario_id', %s, true)", (str(int(actor_id)),))
            yield cur
        conexion.commit()
    except ReglaNegocioError:
        conexion.rollback()
        raise
    except psycopg2.Error as error:
        conexion.rollback()
        traducido = _traducir_error(error)
        if traducido is None:
            raise
        raise traducido from error
    except Exception:
        conexion.rollback()
        raise


def _traducir_error(error):
    """Convierte errores de PostgreSQL en mensajes entendibles."""
    if isinstance(error, psycopg2.errors.RaiseException):
        # RAISE EXCEPTION de un trigger: el mensaje ya está en español
        return ReglaNegocioError(error.diag.message_primary)
    restriccion = getattr(error.diag, "constraint_name", None)
    if restriccion in _MENSAJES_RESTRICCIONES:
        return ReglaNegocioError(_MENSAJES_RESTRICCIONES[restriccion])
    if isinstance(
        error,
        (
            psycopg2.errors.CheckViolation,
            psycopg2.errors.UniqueViolation,
            psycopg2.errors.ForeignKeyViolation,
            psycopg2.errors.NotNullViolation,
        ),
    ):
        return ReglaNegocioError("Los datos no cumplen las reglas del sistema.")
    return None
