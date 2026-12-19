"""Consultas de usuarios y roles (tablas usuarios, rol_usuario, vista v_roles_vigentes)."""
import bcrypt

from ..db import consultar


def buscar_por_email(email):
    return consultar(
        """SELECT id, nombre_completo, email, password_hash, activo
             FROM usuarios
            WHERE email = %s""",
        (email.strip().lower(),),
        uno=True,
    )


def verificar_password(password, password_hash):
    """Compara la contraseña contra el hash bcrypt guardado (nunca texto plano)."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        # hash con formato inválido o contraseña de más de 72 bytes
        return False


def roles_vigentes(usuario_id):
    filas = consultar(
        "SELECT rol FROM v_roles_vigentes WHERE usuario_id = %s ORDER BY rol",
        (usuario_id,),
    )
    return [fila["rol"] for fila in filas]


def tiene_rol_vigente(usuario_id, rol):
    """Misma regla que usan los triggers: usuario activo + rol vigente hoy."""
    fila = consultar("SELECT fn_tiene_rol_vigente(%s, %s) AS ok", (usuario_id, rol), uno=True)
    return bool(fila and fila["ok"])


def tecnicos_disponibles(excluir_id=None):
    """Técnicos activos con rol TECNICO vigente y su carga de trabajo abierta."""
    return consultar(
        """SELECT u.id, u.nombre_completo, COUNT(i.id) AS carga
             FROM v_roles_vigentes v
             JOIN usuarios u          ON u.id = v.usuario_id
             LEFT JOIN asignaciones a ON a.tecnico_id = u.id AND a.vigente
             LEFT JOIN incidencias i  ON i.id = a.incidencia_id AND i.estado <> 'CERRADA'
            WHERE v.rol = 'TECNICO'
              AND (%s IS NULL OR u.id <> %s)
            GROUP BY u.id, u.nombre_completo
            ORDER BY u.nombre_completo""",
        (excluir_id, excluir_id),
    )
