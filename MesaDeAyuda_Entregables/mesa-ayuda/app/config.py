"""Configuración de la aplicación. Los valores sensibles se leen del archivo .env."""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    # Clave para firmar la cookie de sesión. OBLIGATORIA (ver .env.example).
    SECRET_KEY = os.environ.get("SECRET_KEY")

    # Cadena de conexión a PostgreSQL
    DATABASE_URL = os.environ.get(
        "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/mesa_ayuda"
    )
    BD_MAX_CONEXIONES = int(os.environ.get("BD_MAX_CONEXIONES", "10"))

    # RNF-01: la sesión expira tras N minutos y la cookie no es accesible desde JS
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=int(os.environ.get("SESION_MINUTOS", "30")))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"

    # Protección CSRF en todos los formularios POST (Flask-WTF)
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = None
