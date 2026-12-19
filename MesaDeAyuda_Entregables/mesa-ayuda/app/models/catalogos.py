"""Catálogos: categorías (jerárquicas), prioridades y equipos."""
from ..db import consultar


def categorias_activas():
    """Categorías activas con su ruta completa, p. ej. 'Hardware > Impresoras'."""
    return consultar(
        """WITH RECURSIVE arbol AS (
               SELECT id, nombre, padre_id, nombre::TEXT AS ruta
                 FROM categorias
                WHERE padre_id IS NULL AND activo
               UNION ALL
               SELECT c.id, c.nombre, c.padre_id, a.ruta || ' > ' || c.nombre
                 FROM categorias c
                 JOIN arbol a ON c.padre_id = a.id
                WHERE c.activo
           )
           SELECT id, nombre, ruta FROM arbol ORDER BY ruta"""
    )


def prioridades():
    return consultar("SELECT id, nombre, nivel_orden, sla_horas FROM prioridades ORDER BY nivel_orden")


def equipos():
    return consultar(
        """SELECT e.id, e.nombre, ub.nombre AS ubicacion
             FROM equipos e
             JOIN ubicaciones ub ON ub.id = e.ubicacion_id
            ORDER BY ub.nombre, e.nombre"""
    )


def categoria_existe(categoria_id):
    return consultar(
        "SELECT 1 AS ok FROM categorias WHERE id = %s AND activo", (categoria_id,), uno=True
    ) is not None


def prioridad_existe(prioridad_id):
    return consultar("SELECT 1 AS ok FROM prioridades WHERE id = %s", (prioridad_id,), uno=True) is not None


def equipo_existe(equipo_id):
    return consultar("SELECT 1 AS ok FROM equipos WHERE id = %s", (equipo_id,), uno=True) is not None
