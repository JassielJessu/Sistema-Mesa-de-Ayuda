"""RF-13 Iniciar sesión (CU-14): login, elección de rol y logout."""
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from ..models import usuarios
from ..seguridad import PANTALLA_INICIO, destino_seguro, iniciar_sesion
from ..validaciones import EMAIL_RE

bp = Blueprint("auth", __name__)


@bp.route("/")
def inicio():
    if g.usuario is None:
        return redirect(url_for("auth.login"))
    if g.usuario["rol"] is None:
        return redirect(url_for("auth.elegir_rol"))
    return redirect(url_for(PANTALLA_INICIO[g.usuario["rol"]]))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if g.usuario is not None:
            return redirect(url_for("auth.inicio"))
        return render_template("auth/login.html", email="")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not EMAIL_RE.match(email) or not password:
        flash("Ingrese un correo válido y su contraseña.", "danger")
        return render_template("auth/login.html", email=email), 400

    usuario = usuarios.buscar_por_email(email)
    # 1) verificar el hash bcrypt
    if usuario is None or not usuarios.verificar_password(password, usuario["password_hash"]):
        flash("Credenciales inválidas.", "danger")
        return render_template("auth/login.html", email=email), 401
    # 2) verificar que la cuenta esté activa
    if not usuario["activo"]:
        flash("Cuenta deshabilitada. Comuníquese con el coordinador de soporte.", "danger")
        return render_template("auth/login.html", email=email), 403
    # 3) verificar que tenga al menos un rol vigente
    roles = usuarios.roles_vigentes(usuario["id"])
    if not roles:
        flash("Su usuario no tiene un rol vigente asignado.", "danger")
        return render_template("auth/login.html", email=email), 403

    iniciar_sesion(usuario, roles)
    flash(f"Bienvenido(a), {usuario['nombre_completo']}.", "success")
    if session["rol"] is None:
        return redirect(url_for("auth.elegir_rol"))
    destino = destino_seguro(request.args.get("next"))
    return redirect(destino or url_for(PANTALLA_INICIO[session["rol"]]))


@bp.route("/elegir-rol", methods=["GET", "POST"])
def elegir_rol():
    """Para usuarios con más de un rol vigente (riesgo R-04)."""
    if g.usuario is None:
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        rol = request.form.get("rol")
        # el rol elegido debe estar en la sesión Y seguir vigente en la BD
        if rol in session.get("roles", []) and usuarios.tiene_rol_vigente(g.usuario["id"], rol):
            session["rol"] = rol
            flash("Rol seleccionado.", "success")
            return redirect(url_for(PANTALLA_INICIO[rol]))
        flash("Rol no válido.", "danger")
    return render_template("auth/elegir_rol.html", roles=session.get("roles", []))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()  # destruye la sesión
    flash("Sesión cerrada.", "info")
    return redirect(url_for("auth.login"))
