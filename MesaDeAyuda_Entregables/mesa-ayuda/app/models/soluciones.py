"""Registro, confirmación y rechazo de soluciones (tabla soluciones)."""
from ..db import PermisoDenegadoError, ReglaNegocioError, consultar, transaccion
from .incidencias import asignacion_vigente, bloquear


def _solucion_pendiente(cur, incidencia_id):
    """Solución PENDIENTE de la asignación VIGENTE, bloqueada."""
    cur.execute(
        """SELECT s.id, s.asignacion_id, a.tecnico_id
             FROM soluciones s
             JOIN asignaciones a ON a.id = s.asignacion_id
            WHERE s.incidencia_id = %s AND a.vigente AND s.estado = 'PENDIENTE'
              FOR UPDATE OF s""",
        (incidencia_id,),
    )
    return cur.fetchone()


# ---------------------------------------------------------------------
# RF-06 Registrar solución (CU-07) — RN-02
# ---------------------------------------------------------------------
def registrar(actor_id, incidencia_id, descripcion):
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["estado"] != "EN_PROCESO":
            raise ReglaNegocioError("Solo se registra una solución cuando la incidencia está EN_PROCESO.")
        actual = asignacion_vigente(cur, incidencia_id)
        if actual is None or actual["tecnico_id"] != actor_id:
            raise PermisoDenegadoError("Solo el técnico con asignación vigente puede registrar la solución.")
        if actual["fecha_inicio_atencion"] is None:
            # registrar la solución implica que la atención empezó
            cur.execute(
                "UPDATE asignaciones SET fecha_inicio_atencion = NOW() WHERE id = %s",
                (actual["id"],),
            )
        cur.execute(
            """INSERT INTO soluciones (incidencia_id, asignacion_id, descripcion)
               VALUES (%s, %s, %s)""",
            (incidencia_id, actual["id"], descripcion),
        )
        cur.execute("UPDATE incidencias SET estado = 'RESUELTA' WHERE id = %s", (incidencia_id,))
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# RF-07 Confirmar solución (CU-03) — RN-01, RN-04, confirmación única
# ---------------------------------------------------------------------
def confirmar(actor_id, incidencia_id):
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["solicitante_id"] != actor_id:
            raise PermisoDenegadoError("Esta incidencia no le pertenece.")
        if incidencia["estado"] != "RESUELTA":
            raise ReglaNegocioError("Solo se puede confirmar una incidencia en estado RESUELTA.")
        solucion = _solucion_pendiente(cur, incidencia_id)
        if solucion is None:
            raise ReglaNegocioError("No hay una solución pendiente de confirmación.")
        cur.execute(
            "UPDATE soluciones SET estado = 'ACEPTADA' WHERE id = %s AND estado = 'PENDIENTE'",
            (solucion["id"],),
        )
        if cur.rowcount != 1:
            raise ReglaNegocioError("Esta solución ya fue decidida.")
        cur.execute("UPDATE incidencias SET estado = 'CERRADA' WHERE id = %s", (incidencia_id,))
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# RF-08 Rechazar solución (CU-04) — RN-01, RN-05
# ---------------------------------------------------------------------
def rechazar(actor_id, incidencia_id, comentario):
    """Rechaza la solución y abre un nuevo intento:
    - la solución pasa a RECHAZADA con el comentario obligatorio;
    - se cierra la asignación del intento rechazado;
    - si el técnico sigue vigente se crea una asignación REINTENTO para él y
      la incidencia vuelve a EN_PROCESO; si ya no está vigente, la incidencia
      queda REABIERTA para que el coordinador asigne a otro técnico."""
    if not comentario:
        raise ReglaNegocioError("El comentario es obligatorio para rechazar la solución.")
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["solicitante_id"] != actor_id:
            raise PermisoDenegadoError("Esta incidencia no le pertenece.")
        if incidencia["estado"] != "RESUELTA":
            raise ReglaNegocioError("Solo se puede rechazar la solución de una incidencia RESUELTA.")
        solucion = _solucion_pendiente(cur, incidencia_id)
        if solucion is None:
            raise ReglaNegocioError("No hay una solución pendiente de confirmación.")

        cur.execute(
            """UPDATE soluciones
                  SET estado = 'RECHAZADA', comentario_solicitante = %s
                WHERE id = %s AND estado = 'PENDIENTE'""",
            (comentario, solucion["id"]),
        )
        if cur.rowcount != 1:
            raise ReglaNegocioError("Esta solución ya fue decidida.")
        cur.execute(
            "UPDATE asignaciones SET vigente = FALSE, fecha_fin = NOW() WHERE id = %s",
            (solucion["asignacion_id"],),
        )
        cur.execute("SELECT fn_tiene_rol_vigente(%s, 'TECNICO') AS ok", (solucion["tecnico_id"],))
        if cur.fetchone()["ok"]:
            cur.execute(
                """INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo, motivo)
                   VALUES (%s, %s, %s, 'REINTENTO', %s)""",
                (incidencia_id, solucion["tecnico_id"], actor_id, comentario),
            )
            nuevo_estado = "EN_PROCESO"
        else:
            nuevo_estado = "REABIERTA"
        cur.execute("UPDATE incidencias SET estado = %s WHERE id = %s", (nuevo_estado, incidencia_id))
        return incidencia["ticket"], nuevo_estado


def pendiente(incidencia_id):
    """Solución pendiente de la asignación vigente (para la pantalla de detalle)."""
    return consultar(
        """SELECT s.id, s.descripcion, s.fecha_registro, t.nombre_completo AS tecnico
             FROM soluciones s
             JOIN asignaciones a ON a.id = s.asignacion_id
             JOIN usuarios t     ON t.id = a.tecnico_id
            WHERE s.incidencia_id = %s AND a.vigente AND s.estado = 'PENDIENTE'""",
        (incidencia_id,),
        uno=True,
    )
