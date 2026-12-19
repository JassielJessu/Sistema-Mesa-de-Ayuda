"""Módulo COORDINADOR: RF-03, RF-04, RF-09, RF-12 y RF-14."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..db import ReglaNegocioError
from ..models import asignaciones, catalogos, incidencias, reportes, usuarios
from ..seguridad import requiere_rol
from ..validaciones import entero, fecha_iso, texto
from . import manejar_error_regla

bp = Blueprint("coordinador", __name__)


@bp.route("/pendientes-clasificar")
@requiere_rol("COORDINADOR")
def pendientes_clasificar():
    return render_template(
        "coordinador/pendientes_clasificar.html",
        incidencias=incidencias.pendientes_clasificar(),
        categorias=catalogos.categorias_activas(),
        prioridades=catalogos.prioridades(),
    )


@bp.route("/clasificar", methods=["POST"])
@requiere_rol("COORDINADOR")
def clasificar():
    """RF-03 | CU-06 Clasificar y priorizar incidencia. RN-03."""
    incidencia_id = entero(request.form.get("incidencia_id"))
    categoria_id = entero(request.form.get("categoria_id"))
    prioridad_id = entero(request.form.get("prioridad_id"))
    if not (categoria_id and catalogos.categoria_existe(categoria_id)):
        flash("Seleccione una categoría válida.", "danger")
        return redirect(request.referrer or url_for("coordinador.pendientes_clasificar"))
    if not (prioridad_id and catalogos.prioridad_existe(prioridad_id)):
        flash("Seleccione una prioridad válida.", "danger")
        return redirect(request.referrer or url_for("coordinador.pendientes_clasificar"))
    try:
        ticket = incidencias.clasificar(g.usuario["id"], incidencia_id, categoria_id, prioridad_id)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"Incidencia {ticket} clasificada. Ya puede asignarse.", "success")
    return redirect(url_for("coordinador.pendientes_asignar"))


@bp.route("/pendientes-asignar")
@requiere_rol("COORDINADOR")
def pendientes_asignar():
    return render_template(
        "coordinador/pendientes_asignar.html",
        incidencias=incidencias.pendientes_asignar(),
        tecnicos=usuarios.tecnicos_disponibles(),
    )


@bp.route("/asignar", methods=["POST"])
@requiere_rol("COORDINADOR")
def asignar():
    """RF-04 | CU-05 Asignar técnico (también reasignación). RN-03, RN-06."""
    incidencia_id = entero(request.form.get("incidencia_id"))
    tecnico_id = entero(request.form.get("tecnico_id"))
    if tecnico_id is None:
        flash("Seleccione un técnico.", "danger")
        return redirect(request.referrer or url_for("coordinador.pendientes_asignar"))
    try:
        ticket = asignaciones.asignar(g.usuario["id"], incidencia_id, tecnico_id)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"Incidencia {ticket} asignada. Estado: EN PROCESO.", "success")
    return redirect(request.referrer or url_for("coordinador.pendientes_asignar"))


@bp.route("/incidencia/<int:incidencia_id>/reabrir", methods=["POST"])
@requiere_rol("COORDINADOR")
def reabrir(incidencia_id):
    """RF-12 | CU-12 Reabrir incidencia cerrada (decisión documentada: solo coordinador)."""
    motivo = texto(request.form.get("motivo"))
    if not motivo:
        flash("Indique el motivo de la reapertura.", "danger")
        return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))
    try:
        ticket = incidencias.reabrir(g.usuario["id"], incidencia_id, motivo)
    except ReglaNegocioError as error:
        return manejar_error_regla(error, incidencia_id)
    flash(f"Incidencia {ticket} REABIERTA. Asigne un técnico.", "warning")
    return redirect(url_for("comun.detalle_incidencia", incidencia_id=incidencia_id))


@bp.route("/todas-incidencias")
@requiere_rol("COORDINADOR")
def todas_incidencias():
    """RF-14 | CU-13 Consultar todas las incidencias con filtros (estado, técnico, fechas)."""
    estado = texto(request.args.get("estado"))
    if estado not in incidencias.ESTADOS:
        estado = None
    filtros = {
        "estado": estado,
        "tecnico_id": entero(request.args.get("tecnico_id")),
        "desde": fecha_iso(request.args.get("desde")),
        "hasta": fecha_iso(request.args.get("hasta")),
    }
    return render_template(
        "coordinador/todas.html",
        incidencias=incidencias.listar_todas(**filtros),
        filtros=filtros,
        estados=incidencias.ESTADOS,
        tecnicos=usuarios.tecnicos_disponibles(),
    )


@bp.route("/reportes")
@requiere_rol("COORDINADOR")
def reportes_vista():
    """RF-09 | CU-09 Generar reporte."""
    return render_template(
        "coordinador/reportes.html",
        resumen=reportes.resumen(),
        por_estado=reportes.por_estado(),
        por_tecnico=reportes.por_tecnico(),
        por_categoria=reportes.por_categoria(),
        por_prioridad=reportes.por_prioridad(),
    )
