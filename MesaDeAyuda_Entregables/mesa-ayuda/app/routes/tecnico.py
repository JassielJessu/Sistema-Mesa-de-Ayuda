"""Módulo TÉCNICO: RF-05, RF-06, RF-10, RF-11."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..db import ReglaNegocioError
from ..models import asignaciones, soluciones
from ..seguridad import requiere_rol
from ..validaciones import entero, texto
from . import manejar_error_regla

bp = Blueprint("tecnico", __name__)


@bp.route("/asignadas")
@requiere_rol("TECNICO")
def asignadas():
    """RF-11 | CU-10 Consultar incidencias asignadas."""
    return render_template(
        "tecnico/asignadas.html", incidencias=asignaciones.asignadas_a(g.usuario["id"])
    )


@bp.route("/incidencia/<int:incidencia_id>/atender", methods=["POST"])
@requiere_rol("TECNICO")
def atender(incidencia_id):
    """RF-05 | CU-11 Atender incidencia (marca el inicio de la atención).
    Se implementa con POST porque modifica datos."""
    try:
        ticket = asignaciones.iniciar_atencion(g.usuario["id"], incidencia_id)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"Atención iniciada para {ticket}.", "info")
    return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))


@bp.route("/registrar-solucion", methods=["POST"])
@requiere_rol("TECNICO")
def registrar_solucion():
    """RF-06 | CU-07 Registrar solución. RN-02."""
    incidencia_id = entero(request.form.get("incidencia_id"))
    descripcion = texto(request.form.get("descripcion"))
    if len(descripcion) < 10:
        flash("Describa la solución (mínimo 10 caracteres).", "danger")
        return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))
    try:
        ticket = soluciones.registrar(g.usuario["id"], incidencia_id, descripcion)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"Solución de {ticket} enviada al solicitante para su confirmación.", "success")
    return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))


@bp.route("/escalar", methods=["POST"])
@requiere_rol("TECNICO")
def escalar():
    """RF-10 | CU-08 Escalar incidencia. RN-06 (transacción única)."""
    incidencia_id = entero(request.form.get("incidencia_id"))
    tecnico_destino_id = entero(request.form.get("tecnico_destino_id"))
    motivo = texto(request.form.get("motivo"))
    if tecnico_destino_id is None or not motivo:
        flash("Seleccione el técnico destino e indique el motivo del escalamiento.", "danger")
        return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))
    try:
        ticket = asignaciones.escalar(g.usuario["id"], incidencia_id, tecnico_destino_id, motivo)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"La incidencia {ticket} fue escalada.", "info")
    return redirect(url_for("tecnico.asignadas"))
