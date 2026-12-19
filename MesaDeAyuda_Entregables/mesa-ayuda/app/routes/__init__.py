"""Capa de lógica: endpoints agrupados por rol (blueprints)."""
from flask import abort, flash, redirect, url_for

from ..db import NoEncontradoError, PermisoDenegadoError, ReglaNegocioError


def manejar_error_regla(error, incidencia_id=None):
    """Respuesta uniforme ante una regla incumplida:
    - PermisoDenegadoError -> página 403 con el motivo
    - NoEncontradoError    -> página 404
    - otra ReglaNegocioError -> mensaje flash y vuelta al detalle
    """
    if isinstance(error, PermisoDenegadoError):
        abort(403, description=str(error))
    if isinstance(error, NoEncontradoError):
        abort(404)
    flash(str(error), "danger")
    if incidencia_id:
        return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))
    return redirect(url_for("auth.inicio"))


__all__ = ["manejar_error_regla", "ReglaNegocioError"]
