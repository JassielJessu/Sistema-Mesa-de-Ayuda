"""Fábrica de la aplicación Flask: Sistema de Mesa de Ayuda y Gestión de Incidencias."""
from flask import Flask, flash, redirect, render_template, request, url_for
from flask_wtf import CSRFProtect
from flask_wtf.csrf import CSRFError

from . import db
from .config import Config

csrf = CSRFProtect()

ETIQUETA_ESTADO = {
    "REGISTRADA": ("Registrada", "secondary"),
    "EN_PROCESO": ("En proceso", "primary"),
    "RESUELTA": ("Resuelta", "warning text-dark"),
    "REABIERTA": ("Reabierta", "danger"),
    "CERRADA": ("Cerrada", "success"),
}

COLOR_PRIORIDAD = {"Alta": "danger", "Media": "warning text-dark", "Baja": "info text-dark"}


def create_app(config_extra=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_extra:
        app.config.update(config_extra)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Falta SECRET_KEY: copie .env.example como .env y complete los valores.")

    db.init_app(app)
    csrf.init_app(app)

    from .seguridad import NOMBRE_ROL, cargar_usuario_actual

    app.before_request(cargar_usuario_actual)

    from .routes.auth import bp as auth_bp
    from .routes.comun import bp as comun_bp
    from .routes.coordinador import bp as coordinador_bp
    from .routes.solicitante import bp as solicitante_bp
    from .routes.tecnico import bp as tecnico_bp

    for blueprint in (auth_bp, comun_bp, solicitante_bp, tecnico_bp, coordinador_bp):
        app.register_blueprint(blueprint)

    # ---------------- filtros y variables para las plantillas ----------------
    @app.template_filter("fecha")
    def formato_fecha(valor):
        return valor.strftime("%d/%m/%Y %H:%M") if valor else "—"

    # Globales de Jinja: también visibles dentro de las macros importadas
    app.jinja_env.globals.update(
        ETIQUETA_ESTADO=ETIQUETA_ESTADO,
        COLOR_PRIORIDAD=COLOR_PRIORIDAD,
        NOMBRE_ROL=NOMBRE_ROL,
    )

    # ---------------- páginas de error amigables ----------------
    @app.errorhandler(403)
    def prohibido(error):
        return render_template("errores/403.html", mensaje=error.description), 403

    @app.errorhandler(404)
    def no_encontrado(error):
        return render_template("errores/404.html"), 404

    @app.errorhandler(500)
    def error_interno(error):
        return render_template("errores/500.html"), 500

    @app.errorhandler(CSRFError)
    def csrf_invalido(error):
        flash("El formulario expiró. Vuelva a intentarlo.", "warning")
        return redirect(request.referrer or url_for("auth.inicio"))

    return app
