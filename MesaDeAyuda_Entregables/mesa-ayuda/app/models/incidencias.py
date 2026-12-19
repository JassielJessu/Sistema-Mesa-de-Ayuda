"""Consultas y operaciones sobre incidencias (tabla incidencias, vista v_incidencias)."""
from ..db import NoEncontradoError, ReglaNegocioError, consultar, transaccion

ESTADOS = ("REGISTRADA", "EN_PROCESO", "RESUELTA", "REABIERTA", "CERRADA")


# ---------------------------------------------------------------------
# Ayudantes usados dentro de una transacción
# ---------------------------------------------------------------------
def bloquear(cur, incidencia_id):
    """Lee la incidencia con SELECT ... FOR UPDATE para evitar dobles clics
    o acciones simultáneas sobre la misma fila."""
    cur.execute(
        """SELECT id, ticket, estado, solicitante_id, fecha_clasificacion
             FROM incidencias
            WHERE id = %s
              FOR UPDATE""",
        (incidencia_id,),
    )
    fila = cur.fetchone()
    if fila is None:
        raise NoEncontradoError("La incidencia no existe.")
    return fila


def asignacion_vigente(cur, incidencia_id):
    """Asignación vigente bloqueada (o None)."""
    cur.execute(
        """SELECT id, tecnico_id, fecha_inicio_atencion
             FROM asignaciones
            WHERE incidencia_id = %s AND vigente
              FOR UPDATE""",
        (incidencia_id,),
    )
    return cur.fetchone()


# ---------------------------------------------------------------------
# RF-01 Registrar incidencia (CU-01, incluye CU-15 Generar ticket)
# ---------------------------------------------------------------------
def registrar(actor_id, titulo, descripcion, categoria_id, prioridad_id, equipo_id):
    """Inserta la incidencia en estado REGISTRADA. El ticket lo genera el
    trigger trg_incidencias_antes_insertar y el historial lo escribe
    trg_incidencias_historial."""
    with transaccion(actor_id) as cur:
        cur.execute(
            """INSERT INTO incidencias
                   (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
               VALUES (%s, %s, %s, %s, %s, %s)
               RETURNING id, ticket""",
            (titulo, descripcion, categoria_id, prioridad_id, equipo_id, actor_id),
        )
        return cur.fetchone()


# ---------------------------------------------------------------------
# RF-03 Clasificar y priorizar (CU-06)
# ---------------------------------------------------------------------
def clasificar(actor_id, incidencia_id, categoria_id, prioridad_id):
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["estado"] != "REGISTRADA":
            raise ReglaNegocioError("Solo se clasifican incidencias en estado REGISTRADA.")
        cur.execute(
            """UPDATE incidencias
                  SET categoria_id = %s,
                      prioridad_id = %s,
                      fecha_clasificacion = COALESCE(fecha_clasificacion, NOW())
                WHERE id = %s""",
            (categoria_id, prioridad_id, incidencia_id),
        )
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# RF-12 Reabrir incidencia cerrada (CU-12) — solo coordinador
# ---------------------------------------------------------------------
def reabrir(actor_id, incidencia_id, motivo):
    with transaccion(actor_id) as cur:
        incidencia = bloquear(cur, incidencia_id)
        if incidencia["estado"] != "CERRADA":
            raise ReglaNegocioError("Solo se puede reabrir una incidencia CERRADA.")
        # La asignación que cerró la incidencia deja de estar vigente: su
        # aceptación ya no sirve para cerrar el nuevo intento (RN-04).
        cur.execute(
            "UPDATE asignaciones SET vigente = FALSE, fecha_fin = NOW() WHERE incidencia_id = %s AND vigente",
            (incidencia_id,),
        )
        # El motivo viaja al trigger de historial mediante app.detalle
        cur.execute("SELECT set_config('app.detalle', %s, true)", (motivo,))
        cur.execute("UPDATE incidencias SET estado = 'REABIERTA' WHERE id = %s", (incidencia_id,))
        cur.execute("SELECT set_config('app.detalle', '', true)")
        return incidencia["ticket"]


# ---------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------
def obtener_detalle(incidencia_id):
    return consultar(
        """SELECT v.*, i.descripcion, i.equipo_id,
                  e.nombre AS equipo, ub.nombre AS ubicacion
             FROM v_incidencias v
             JOIN incidencias i       ON i.id = v.id
             LEFT JOIN equipos e      ON e.id = i.equipo_id
             LEFT JOIN ubicaciones ub ON ub.id = e.ubicacion_id
            WHERE v.id = %s""",
        (incidencia_id,),
        uno=True,
    )


def puede_ver(usuario_id, rol, incidencia):
    """Coordinador: todas. Solicitante: solo las suyas. Técnico: las que tiene
    o tuvo asignadas."""
    if rol == "COORDINADOR":
        return True
    if rol == "SOLICITANTE":
        return incidencia["solicitante_id"] == usuario_id
    if rol == "TECNICO":
        return (
            consultar(
                "SELECT 1 AS ok FROM asignaciones WHERE incidencia_id = %s AND tecnico_id = %s LIMIT 1",
                (incidencia["id"], usuario_id),
                uno=True,
            )
            is not None
        )
    return False


def historial(incidencia_id):
    return consultar(
        """SELECT h.fecha_hora, h.accion, h.detalle, u.nombre_completo AS actor
             FROM historial h
             JOIN usuarios u ON u.id = h.actor_id
            WHERE h.incidencia_id = %s
            ORDER BY h.id""",
        (incidencia_id,),
    )


def asignaciones_de(incidencia_id):
    return consultar(
        """SELECT a.id, a.tipo, a.motivo, a.vigente, a.fecha_asignacion,
                  a.fecha_inicio_atencion, a.fecha_fin,
                  t.nombre_completo AS tecnico, p.nombre_completo AS asignado_por
             FROM asignaciones a
             JOIN usuarios t ON t.id = a.tecnico_id
             JOIN usuarios p ON p.id = a.asignado_por_id
            WHERE a.incidencia_id = %s
            ORDER BY a.id""",
        (incidencia_id,),
    )


def soluciones_de(incidencia_id):
    return consultar(
        """SELECT s.id, s.descripcion, s.estado, s.comentario_solicitante,
                  s.fecha_registro, s.fecha_decision, a.vigente,
                  t.nombre_completo AS tecnico
             FROM soluciones s
             JOIN asignaciones a ON a.id = s.asignacion_id
             JOIN usuarios t     ON t.id = a.tecnico_id
            WHERE s.incidencia_id = %s
            ORDER BY s.id""",
        (incidencia_id,),
    )


def listar_por_solicitante(solicitante_id):
    """RF-02 Consultar mis incidencias (CU-02)."""
    return consultar(
        "SELECT * FROM v_incidencias WHERE solicitante_id = %s ORDER BY fecha_registro DESC, id DESC",
        (solicitante_id,),
    )


def pendientes_clasificar():
    return consultar(
        """SELECT * FROM v_incidencias
            WHERE estado = 'REGISTRADA' AND fecha_clasificacion IS NULL
            ORDER BY fecha_registro, id"""
    )


def pendientes_asignar():
    return consultar(
        """SELECT * FROM v_incidencias
            WHERE (estado = 'REGISTRADA' AND fecha_clasificacion IS NOT NULL)
               OR estado = 'REABIERTA'
            ORDER BY nivel_orden DESC, fecha_registro, id"""
    )


def listar_todas(estado=None, tecnico_id=None, desde=None, hasta=None):
    """RF-14 | CU-13 Consultar todas las incidencias, con filtros opcionales."""
    condiciones, parametros = [], []
    if estado:
        condiciones.append("estado = %s")
        parametros.append(estado)
    if tecnico_id:
        condiciones.append("tecnico_id = %s")
        parametros.append(tecnico_id)
    if desde:
        condiciones.append("fecha_registro >= %s")
        parametros.append(desde)
    if hasta:
        condiciones.append("fecha_registro < %s::date + 1")
        parametros.append(hasta)
    where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    return consultar(
        f"SELECT * FROM v_incidencias {where} ORDER BY fecha_registro DESC, id DESC",
        tuple(parametros),
    )
