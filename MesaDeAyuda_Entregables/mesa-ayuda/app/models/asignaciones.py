"""Asignación, reasignación, escalamiento e inicio de atención (tabla asignaciones)."""
from ..db import PermisoDenegadoError, ReglaNegocioError, consultar, transaccion
from .incidencias import asignacion_vigente, bloquear


def _tecnico_valido(cur, tecnico_id):
    cur.execute("SELECT fn_tiene_rol_vigente(%s, 'TECNICO') AS ok", (tecnico_id,))
    return cur.fetchone()["ok"]


# ---------------------------------------------------------------------
# RF-04 Asignar técnico (CU-05) — RN-03 y RN-06 (reasignación atómica)
# ---------------------------------------------------------------------
def asignar(actor_id, incidencia_id, tecnico_id):
    """Asigna o reasigna en UNA sola transacción:
    1) UPDATE de la asignación anterior (vigente = FALSE, fecha_fin = NOW())
    2) INSERT de la nueva asignación vigente
    3) la incidencia pasa a EN_PROCESO si venía de REGISTRADA o REABIERTA.
    Si algo falla, no se aplica nada."""
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        estado = incidencia["estado"]
        if estado in ("RESUELTA", "CERRADA"):
            raise ReglaNegocioError(f"No se puede asignar una incidencia en estado {estado}.")
        if estado == "REGISTRADA" and incidencia["fecha_clasificacion"] is None:
            raise ReglaNegocioError("Primero clasifique y priorice la incidencia.")
        if not _tecnico_valido(cur, tecnico_id):
            raise ReglaNegocioError("El técnico seleccionado está inactivo o no tiene rol técnico vigente.")

        actual = asignacion_vigente(cur, incidencia_id)
        if actual and actual["tecnico_id"] == tecnico_id:
            raise ReglaNegocioError("La incidencia ya está asignada a ese técnico.")
        if actual:
            cur.execute(
                "UPDATE asignaciones SET vigente = FALSE, fecha_fin = NOW() WHERE id = %s",
                (actual["id"],),
            )
        cur.execute(
            """INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
               VALUES (%s, %s, %s, 'ASIGNACION')""",
            (incidencia_id, tecnico_id, actor_id),
        )
        if estado in ("REGISTRADA", "REABIERTA"):
            cur.execute("UPDATE incidencias SET estado = 'EN_PROCESO' WHERE id = %s", (incidencia_id,))
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# RF-10 Escalar incidencia (CU-08) — RN-06
# ---------------------------------------------------------------------
def escalar(actor_id, incidencia_id, tecnico_destino_id, motivo):
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["estado"] != "EN_PROCESO":
            raise ReglaNegocioError("Solo se puede escalar una incidencia EN_PROCESO.")
        actual = asignacion_vigente(cur, incidencia_id)
        if actual is None or actual["tecnico_id"] != actor_id:
            raise PermisoDenegadoError("Solo el técnico con la asignación vigente puede escalar esta incidencia.")
        if tecnico_destino_id == actor_id:
            raise ReglaNegocioError("Seleccione un técnico distinto a usted.")
        if not _tecnico_valido(cur, tecnico_destino_id):
            raise ReglaNegocioError("El técnico destino está inactivo o no tiene rol técnico vigente.")

        cur.execute(
            "UPDATE asignaciones SET vigente = FALSE, fecha_fin = NOW() WHERE id = %s",
            (actual["id"],),
        )
        cur.execute(
            """INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo, motivo)
               VALUES (%s, %s, %s, 'ESCALAMIENTO', %s)""",
            (incidencia_id, tecnico_destino_id, actor_id, motivo),
        )
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# RF-05 Atender incidencia (CU-11)
# ---------------------------------------------------------------------
def iniciar_atencion(actor_id, incidencia_id):
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["estado"] != "EN_PROCESO":
            raise ReglaNegocioError("Solo se atiende una incidencia EN_PROCESO.")
        actual = asignacion_vigente(cur, incidencia_id)
        if actual is None or actual["tecnico_id"] != actor_id:
            raise PermisoDenegadoError("Solo el técnico con la asignación vigente puede atender esta incidencia.")
        if actual["fecha_inicio_atencion"] is not None:
            raise ReglaNegocioError("Ya había iniciado la atención de esta incidencia.")
        cur.execute(
            "UPDATE asignaciones SET fecha_inicio_atencion = NOW() WHERE id = %s",
            (actual["id"],),
        )
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------
def vigente(incidencia_id):
    return consultar(
        """SELECT a.id, a.tecnico_id, a.tipo, a.fecha_asignacion, a.fecha_inicio_atencion,
                  u.nombre_completo AS tecnico
             FROM asignaciones a
             JOIN usuarios u ON u.id = a.tecnico_id
            WHERE a.incidencia_id = %s AND a.vigente""",
        (incidencia_id,),
        uno=True,
    )


def asignadas_a(tecnico_id):
    """RF-11 Consultar incidencias asignadas (CU-10)."""
    return consultar(
        """SELECT * FROM v_incidencias
            WHERE tecnico_id = %s AND estado IN ('EN_PROCESO', 'RESUELTA')
            ORDER BY estado, nivel_orden DESC, fecha_registro""",
        (tecnico_id,),
    )
