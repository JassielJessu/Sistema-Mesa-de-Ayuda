"""RF-09 Generar reporte (CU-09): consultas GROUP BY con datos reales."""
from ..db import consultar


def por_estado():
    return consultar(
        """SELECT estado, COUNT(*) AS total
             FROM incidencias
            GROUP BY estado
            ORDER BY ARRAY_POSITION(
                ARRAY['REGISTRADA','EN_PROCESO','RESUELTA','REABIERTA','CERRADA']::VARCHAR[],
                estado::VARCHAR)"""
    )


def por_tecnico():
    """Incidencias por técnico responsable actual (asignación vigente)."""
    return consultar(
        """SELECT u.nombre_completo AS tecnico,
                  COUNT(*) FILTER (WHERE i.estado = 'EN_PROCESO') AS en_proceso,
                  COUNT(*) FILTER (WHERE i.estado = 'RESUELTA')   AS resueltas,
                  COUNT(*) FILTER (WHERE i.estado = 'CERRADA')    AS cerradas,
                  COUNT(*)                                         AS total,
                  ROUND(AVG(EXTRACT(EPOCH FROM (i.fecha_cierre - i.fecha_registro)) / 3600)
                        FILTER (WHERE i.estado = 'CERRADA')::NUMERIC, 1) AS horas_promedio
             FROM asignaciones a
             JOIN incidencias i ON i.id = a.incidencia_id
             JOIN usuarios u    ON u.id = a.tecnico_id
            WHERE a.vigente
            GROUP BY u.nombre_completo
            ORDER BY total DESC, u.nombre_completo"""
    )


def por_categoria():
    return consultar(
        """SELECT c.nombre AS categoria, COUNT(i.id) AS total
             FROM categorias c
             JOIN incidencias i ON i.categoria_id = c.id
            GROUP BY c.nombre
            ORDER BY total DESC, c.nombre"""
    )


def por_prioridad():
    return consultar(
        """SELECT p.nombre AS prioridad, p.sla_horas, COUNT(i.id) AS total
             FROM prioridades p
             LEFT JOIN incidencias i ON i.prioridad_id = p.id
            GROUP BY p.nombre, p.sla_horas, p.nivel_orden
            ORDER BY p.nivel_orden DESC"""
    )


def resumen():
    """Totales, promedio de resolución (horas) y cumplimiento del SLA."""
    return consultar(
        """SELECT COUNT(*)                                        AS total,
                  COUNT(*) FILTER (WHERE i.estado = 'CERRADA')    AS cerradas,
                  ROUND(AVG(EXTRACT(EPOCH FROM (i.fecha_cierre - i.fecha_registro)) / 3600)
                        FILTER (WHERE i.estado = 'CERRADA')::NUMERIC, 1) AS horas_promedio,
                  COUNT(*) FILTER (WHERE i.estado = 'CERRADA'
                                     AND i.fecha_cierre - i.fecha_registro
                                         <= MAKE_INTERVAL(hours => p.sla_horas)) AS dentro_sla
             FROM incidencias i
             JOIN prioridades p ON p.id = i.prioridad_id""",
        uno=True,
    )
