"""Módulo SOLICITANTE: RF-01, RF-02, RF-07, RF-08."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..db import ReglaNegocioError
from ..models import catalogos, incidencias, soluciones
from ..seguridad import requiere_rol
from ..validaciones import entero, texto, validar_incidencia
from . import manejar_error_regla

bp = Blueprint("solicitante", __name__)


def _catalogos_formulario():
    return {
        "categorias": catalogos.categorias_activas(),
        "prioridades": catalogos.prioridades(),
        "equipos": catalogos.equipos(),
    }


@bp.route("/nueva-incidencia", methods=["GET", "POST"])
@requiere_rol("SOLICITANTE")
def nueva_incidencia():
    """RF-01 | CU-01 Registrar incidencia (incluye CU-15 Generar ticket)."""
    if request.method == "GET":
        return render_template("solicitante/nueva_incidencia.html", datos={}, **_catalogos_formulario())

    datos, errores = validar_incidencia(request.form)
    if errores:
        for error in errores:
            flash(error, "danger")
        return render_template(
            "solicitante/nueva_incidencia.html", datos=request.form, **_catalogos_formulario()
        ), 400
    try:
        nueva = incidencias.registrar(g.usuario["id"], **datos)
    except ReglaNegocioError as error:
        flash(str(error), "danger")
        return render_template(
            "solicitante/nueva_incidencia.html", datos=request.form, **_catalogos_formulario()
        ), 400

    flash(f"Incidencia {nueva['ticket']} registrada.", "success")
    return redirect(url_for("comun.detalle_incidencia", incidencia_id=nueva["id"]))


@bp.route("/mis-incidencias")
@requiere_rol("SOLICITANTE")
def mis_incidencias():
    """RF-02 | CU-02 Consultar mis incidencias."""
    return render_template(
        "solicitante/mis_incidencias.html",
        incidencias=incidencias.listar_por_solicitante(g.usuario["id"]),
    )


@bp.route("/confirmar-solucion", methods=["POST"])
@requiere_rol("SOLICITANTE")
def confirmar_solucion():
    """RF-07 | CU-03 Confirmar solución. RN-01, RN-04."""
    incidencia_id = entero(request.form.get("incidencia_id"))
    try:
        ticket = soluciones.confirmar(g.usuario["id"], incidencia_id)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"Gracias por confirmar. La incidencia {ticket} quedó CERRADA.", "success")
    return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))


@bp.route("/rechazar-solucion", methods=["POST"])
@requiere_rol("SOLICITANTE")
def rechazar_solucion():
    """RF-08 | CU-04 Rechazar solución. RN-01, RN-05 (comentario obligatorio)."""
    incidencia_id = entero(request.form.get("incidencia_id"))
    comentario = texto(request.form.get("comentario"))
    if not comentario:
        flash("El comentario es obligatorio para rechazar la solución.", "danger")
        return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))
    try:
        ticket, nuevo_estado = soluciones.rechazar(g.usuario["id"], incidencia_id, comentario)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    if nuevo_estado == "EN_PROCESO":
        flash(f"Solución rechazada. La incidencia {ticket} volvió a EN PROCESO con el mismo técnico.", "warning")
    else:
        flash(f"Solución rechazada. La incidencia {ticket} quedó REABIERTA para asignar otro técnico.", "warning")
    return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))
