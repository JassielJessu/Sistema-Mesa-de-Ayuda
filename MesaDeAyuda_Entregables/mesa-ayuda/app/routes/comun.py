"""Detalle de incidencia, compartido por los tres roles (CU-02 / CU-10 / CU-13)."""
from flask import Blueprint, abort, g, render_template

from ..models import asignaciones, catalogos, incidencias, soluciones, usuarios
from ..seguridad import login_requerido

bp = Blueprint("comun", __name__)


@bp.route("/incidencia/<int:incidencia_id>")
@login_requerido
def detalle_incidencia(incidencia_id):
    incidencia = incidencias.obtener_detalle(incidencia_id)
    if incidencia is None:
        abort(404)

    usuario_id, rol = g.usuario["id"], g.usuario["rol"]
    if not incidencias.puede_ver(usuario_id, rol, incidencia):
        abort(403, description="Esta incidencia no le pertenece.")

    vigente = asignaciones.vigente(incidencia_id)
    contexto = {
        "incidencia": incidencia,
        "vigente": vigente,
        "pendiente": soluciones.pendiente(incidencia_id),
        "historial": incidencias.historial(incidencia_id),
        "asignaciones": incidencias.asignaciones_de(incidencia_id),
        "soluciones": incidencias.soluciones_de(incidencia_id),
        "es_duenio": rol == "SOLICITANTE" and incidencia["solicitante_id"] == usuario_id,
        "es_tecnico_vigente": rol == "TECNICO" and vigente is not None and vigente["tecnico_id"] == usuario_id,
    }
    if rol == "COORDINADOR":
        contexto["categorias"] = catalogos.categorias_activas()
        contexto["prioridades"] = catalogos.prioridades()
        contexto["tecnicos"] = usuarios.tecnicos_disponibles()
    if contexto["es_tecnico_vigente"]:
        contexto["tecnicos_escalar"] = usuarios.tecnicos_disponibles(excluir_id=usuario_id)

    return render_template("incidencia/detalle.html", **contexto)
