"""Autenticación y control de acceso por rol (RF-13, RNF-01).

- La identidad y el rol activo viven SOLO en la sesión firmada de Flask.
- En cada petición protegida se vuelve a verificar en la base de datos que el
  usuario siga activo y que su rol siga vigente (fn_tiene_rol_vigente).
"""
from functools import wraps
from urllib.parse import urlparse

from flask import abort, flash, g, redirect, request, session, url_for

from .models import usuarios

ROLES = ("SOLICITANTE", "TECNICO", "COORDINADOR")

NOMBRE_ROL = {
    "SOLICITANTE": "Solicitante",
    "TECNICO": "Técnico de soporte",
    "COORDINADOR": "Coordinador de soporte",
}

# Pantalla de inicio de cada rol
PANTALLA_INICIO = {
    "SOLICITANTE": "solicitante.mis_incidencias",
    "TECNICO": "tecnico.asignadas",
    "COORDINADOR": "coordinador.pendientes_clasificar",
}


def cargar_usuario_actual():
    """before_request: deja en ``g.usuario`` los datos de la sesión (o None)."""
    g.usuario = None
    usuario_id = session.get("usuario_id")
    if usuario_id is not None:
        g.usuario = {
            "id": usuario_id,
            "nombre": session.get("nombre"),
            "rol": session.get("rol"),
            "roles": session.get("roles", []),
        }


def iniciar_sesion(usuario, roles):
    """Crea una sesión nueva (evita fijación de sesión con session.clear())."""
    session.clear()
    session.permanent = True  # expira según PERMANENT_SESSION_LIFETIME
    session["usuario_id"] = usuario["id"]
    session["nombre"] = usuario["nombre_completo"]
    session["roles"] = roles
    session["rol"] = roles[0] if len(roles) == 1 else None


def destino_seguro(url):
    """Solo permite redirigir a rutas internas (evita redirecciones abiertas)."""
    if not url:
        return None
    partes = urlparse(url)
    if partes.scheme or partes.netloc or not url.startswith("/") or url.startswith("//"):
        return None
    return url


def requiere_rol(*roles_permitidos):
    """Decorador: exige sesión iniciada y uno de los roles indicados.

    Sin argumentos (``@requiere_rol()``) basta con cualquier rol vigente.
    """

    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if g.usuario is None:
                flash("Inicie sesión para continuar.", "warning")
                return redirect(url_for("auth.login", next=request.path))

            rol = g.usuario["rol"]
            if rol is None:
                return redirect(url_for("auth.elegir_rol"))

            # Re-verificación en BD en CADA petición protegida
            if not usuarios.tiene_rol_vigente(g.usuario["id"], rol):
                session.clear()
                flash("Su cuenta está deshabilitada o su rol ya no está vigente.", "danger")
                return redirect(url_for("auth.login"))

            if roles_permitidos and rol not in roles_permitidos:
                abort(403, description="No tiene permisos para acceder a esta pantalla.")
            return vista(*args, **kwargs)

        return envoltura

    return decorador


# Cualquier usuario autenticado con un rol vigente
login_requerido = requiere_rol()
