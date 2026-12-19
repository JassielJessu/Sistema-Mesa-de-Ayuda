"""Configuración de pytest.

Crea desde cero la base de datos de PRUEBAS (por defecto "mesa_ayuda_test"),
ejecuta BASE_DATOS.sql completo sobre ella —igual que hará el profesor— y
levanta la aplicación apuntando a esa base. Nunca toca la base "mesa_ayuda".
"""
import os
import pathlib

import psycopg2
import psycopg2.extensions
import pytest
from dotenv import load_dotenv
from psycopg2 import sql

load_dotenv()

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ADMIN_DSN = os.environ.get(
    "TEST_ADMIN_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres"
)
NOMBRE_BD = os.environ.get("TEST_DB_NAME", "mesa_ayuda_test")


class BD:
    """Acceso directo a la BD de pruebas para preparar datos y verificar resultados."""

    def __init__(self, dsn):
        self.dsn = dsn

    def _ejecutar(self, consulta, parametros=None, email_actor=None, traer=None):
        conexion = psycopg2.connect(self.dsn)
        try:
            with conexion, conexion.cursor() as cur:
                if email_actor:
                    cur.execute(
                        "SELECT set_config('app.usuario_id', (SELECT id::TEXT FROM usuarios WHERE email = %s), true)",
                        (email_actor,),
                    )
                cur.execute(consulta, parametros)
                if traer == "uno":
                    return cur.fetchone()
                if traer == "todos":
                    return cur.fetchall()
                return None
        finally:
            conexion.close()

    def valor(self, consulta, parametros=None):
        fila = self._ejecutar(consulta, parametros, traer="uno")
        return fila[0] if fila else None

    def filas(self, consulta, parametros=None):
        return self._ejecutar(consulta, parametros, traer="todos")

    def ejecutar(self, consulta, parametros=None):
        self._ejecutar(consulta, parametros)

    def ejecutar_como(self, email, consulta, parametros=None):
        """Ejecuta SQL fijando app.usuario_id con ese usuario, como hace la aplicación."""
        self._ejecutar(consulta, parametros, email_actor=email)

    def id_usuario(self, email):
        return self.valor("SELECT id FROM usuarios WHERE email = %s", (email,))

    def estado(self, incidencia_id):
        return self.valor("SELECT estado FROM incidencias WHERE id = %s", (incidencia_id,))


@pytest.fixture(scope="session")
def dsn_prueba():
    if NOMBRE_BD in ("mesa_ayuda", "postgres"):
        raise RuntimeError("TEST_DB_NAME debe ser una base exclusiva para pruebas.")
    admin = psycopg2.connect(ADMIN_DSN)
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(NOMBRE_BD)))
        cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(NOMBRE_BD)))
    admin.close()

    dsn = psycopg2.extensions.make_dsn(ADMIN_DSN, dbname=NOMBRE_BD)
    conexion = psycopg2.connect(dsn)
    conexion.autocommit = True  # el script trae su propio BEGIN/COMMIT
    with conexion.cursor() as cur:
        cur.execute((RAIZ / "BASE_DATOS.sql").read_text(encoding="utf-8"))
    conexion.close()
    return dsn


@pytest.fixture(scope="session")
def app(dsn_prueba):
    from app import create_app

    return create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SECRET_KEY": "clave-solo-para-pruebas",
            "DATABASE_URL": dsn_prueba,
        }
    )


@pytest.fixture
def cliente(app):
    return app.test_client()


@pytest.fixture(scope="session")
def bd(dsn_prueba):
    return BD(dsn_prueba)
