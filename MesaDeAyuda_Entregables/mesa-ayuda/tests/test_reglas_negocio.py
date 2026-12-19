"""Pruebas automáticas de los flujos y reglas de negocio.

Los identificadores PT-xx coinciden con la tabla de casos de prueba del
expediente (sección 6). Ejecutar con:  pytest -v
"""
import re

import psycopg2
import psycopg2.errors
import pytest

from ayudantes import (
    asignar,
    clasificar,
    crear_incidencia,
    entrar,
    incidencia_en_proceso,
    incidencia_resuelta,
    registrar_solucion,
)


# ---------------------------------------------------------------- autenticación
def test_pt02_login_password_incorrecto(cliente):
    respuesta = entrar(cliente, "usuario@demo.com", "clave-equivocada")
    assert respuesta.status_code == 401
    assert "Credenciales inválidas".encode() in respuesta.data


def test_pt03_login_cuenta_deshabilitada(cliente):
    respuesta = entrar(cliente, "tecnico.inactivo@demo.com")
    assert respuesta.status_code == 403
    assert "Cuenta deshabilitada".encode() in respuesta.data


def test_pt04_ruta_protegida_por_rol(cliente):
    entrar(cliente, "usuario@demo.com")
    assert cliente.get("/reportes").status_code == 403


# ---------------------------------------------------------------- RF-01 / RN-08
def test_pt01_registro_genera_ticket_y_estado_registrada(cliente, bd):
    incidencia_id = crear_incidencia(cliente, bd)
    ticket, estado = bd.filas("SELECT ticket, estado FROM incidencias WHERE id = %s", (incidencia_id,))[0]
    assert re.fullmatch(r"INC-\d{4,}", ticket)
    assert estado == "REGISTRADA"
    assert bd.valor("SELECT COUNT(*) FROM asignaciones WHERE incidencia_id = %s", (incidencia_id,)) == 0  # RN-07


# ---------------------------------------------------------------- prueba de humo 1
def test_pt05_flujo_completo_hasta_cierre(cliente, bd):
    incidencia_id = incidencia_en_proceso(cliente, bd, "tecnico1@demo.com")
    ticket = bd.valor("SELECT ticket FROM incidencias WHERE id = %s", (incidencia_id,))

    entrar(cliente, "tecnico1@demo.com")
    assert ticket.encode() in cliente.get("/asignadas").data

    assert registrar_solucion(cliente, incidencia_id).status_code == 302
    assert bd.estado(incidencia_id) == "RESUELTA"

    entrar(cliente, "usuario@demo.com")
    assert cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id}).status_code == 302
    assert bd.estado(incidencia_id) == "CERRADA"
    assert bd.valor("SELECT fecha_cierre IS NOT NULL FROM incidencias WHERE id = %s", (incidencia_id,))


# ---------------------------------------------------------------- prueba de humo 2
def test_pt06_rechazo_reintento_y_cierre(cliente, bd):
    incidencia_id = incidencia_resuelta(cliente, bd, "tecnico1@demo.com")

    entrar(cliente, "usuario@demo.com")
    cliente.post("/rechazar-solucion", data={"incidencia_id": incidencia_id, "comentario": "Sigue fallando."})
    assert bd.estado(incidencia_id) == "EN_PROCESO"
    assert bd.valor(
        "SELECT estado FROM soluciones WHERE incidencia_id = %s ORDER BY id LIMIT 1", (incidencia_id,)
    ) == "RECHAZADA"
    assert bd.valor(
        "SELECT tipo FROM asignaciones WHERE incidencia_id = %s AND vigente", (incidencia_id,)
    ) == "REINTENTO"

    registrar_solucion(cliente, incidencia_id, descripcion="Se cambió el disco duro dañado por uno nuevo.")
    assert bd.estado(incidencia_id) == "RESUELTA"

    entrar(cliente, "usuario@demo.com")
    cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id})
    assert bd.estado(incidencia_id) == "CERRADA"
    assert bd.valor("SELECT COUNT(*) FROM soluciones WHERE incidencia_id = %s", (incidencia_id,)) == 2


def test_pt07_rechazo_sin_comentario_no_procede(cliente, bd):
    incidencia_id = incidencia_resuelta(cliente, bd)
    entrar(cliente, "usuario@demo.com")
    cliente.post("/rechazar-solucion", data={"incidencia_id": incidencia_id, "comentario": "   "})
    assert bd.estado(incidencia_id) == "RESUELTA"


# ---------------------------------------------------------------- RN-01
def test_pt08_otro_usuario_no_puede_confirmar(cliente, bd):
    incidencia_id = incidencia_resuelta(cliente, bd)
    entrar(cliente, "usuario2@demo.com")
    respuesta = cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id})
    assert respuesta.status_code == 403
    assert bd.estado(incidencia_id) == "RESUELTA"


# ---------------------------------------------------------------- RN-02
def test_pt09_tecnico_no_asignado_no_registra_solucion(cliente, bd):
    incidencia_id = incidencia_en_proceso(cliente, bd, "tecnico1@demo.com")
    respuesta = registrar_solucion(cliente, incidencia_id, tecnico_email="tecnico2@demo.com")
    assert respuesta.status_code == 403
    assert bd.estado(incidencia_id) == "EN_PROCESO"
    assert bd.valor("SELECT COUNT(*) FROM soluciones WHERE incidencia_id = %s", (incidencia_id,)) == 0


# ---------------------------------------------------------------- RN-04
def test_pt10_no_se_cierra_sin_solucion_aceptada(cliente, bd):
    # por la aplicación
    incidencia_id = incidencia_en_proceso(cliente, bd)
    entrar(cliente, "usuario@demo.com")
    cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id})
    assert bd.estado(incidencia_id) == "EN_PROCESO"
    # directo en la BD: salto EN_PROCESO -> CERRADA
    with pytest.raises(psycopg2.errors.RaiseException):
        bd.ejecutar_como("usuario@demo.com", "UPDATE incidencias SET estado = 'CERRADA' WHERE id = %s", (incidencia_id,))
    # directo en la BD: RESUELTA -> CERRADA sin aceptar la solución
    resuelta_id = incidencia_resuelta(cliente, bd)
    with pytest.raises(psycopg2.errors.RaiseException, match="no ha sido aceptada"):
        bd.ejecutar_como("usuario@demo.com", "UPDATE incidencias SET estado = 'CERRADA' WHERE id = %s", (resuelta_id,))


def test_pt11_salto_de_estado_invalido(cliente, bd):
    incidencia_id = crear_incidencia(cliente, bd)
    with pytest.raises(psycopg2.errors.RaiseException, match="no permitida"):
        bd.ejecutar_como("coordinador@demo.com", "UPDATE incidencias SET estado = 'CERRADA' WHERE id = %s", (incidencia_id,))


# ---------------------------------------------------------------- RN-03 / trigger de asignación
def test_pt12_tecnico_inactivo_no_recibe_asignacion(cliente, bd):
    incidencia_id = crear_incidencia(cliente, bd)
    clasificar(cliente, bd, incidencia_id)
    asignar(cliente, bd, incidencia_id, "tecnico.inactivo@demo.com")
    assert bd.estado(incidencia_id) == "REGISTRADA"
    assert bd.valor("SELECT COUNT(*) FROM asignaciones WHERE incidencia_id = %s", (incidencia_id,)) == 0
    with pytest.raises(psycopg2.errors.RaiseException, match="inactivo"):
        bd.ejecutar_como(
            "coordinador@demo.com",
            """INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
               VALUES (%s, (SELECT id FROM usuarios WHERE email = 'tecnico.inactivo@demo.com'),
                       (SELECT id FROM usuarios WHERE email = 'coordinador@demo.com'), 'ASIGNACION')""",
            (incidencia_id,),
        )


def test_pt13_coordinador_con_rol_vencido_no_asigna(cliente, bd):
    incidencia_id = crear_incidencia(cliente, bd)
    clasificar(cliente, bd, incidencia_id)
    with pytest.raises(psycopg2.errors.RaiseException, match="coordinador"):
        bd.ejecutar_como(
            "tecnico2@demo.com",  # tuvo rol COORDINADOR, pero ya venció
            """INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
               VALUES (%s, (SELECT id FROM usuarios WHERE email = 'tecnico1@demo.com'),
                       (SELECT id FROM usuarios WHERE email = 'tecnico2@demo.com'), 'ASIGNACION')""",
            (incidencia_id,),
        )


def test_pt14_reasignacion_atomica_con_tecnico_saliente_inactivo(cliente, bd):
    """Caso del bug INC-03: cerrar la asignación de un técnico que ya está
    inactivo NO debe bloquear la reasignación."""
    bd.ejecutar(
        """INSERT INTO usuarios (nombre_completo, email, password_hash)
           VALUES ('Técnico Temporal', 'tecnico.temporal@demo.com', crypt('Demo2026!', gen_salt('bf', 4)))"""
    )
    bd.ejecutar(
        """INSERT INTO rol_usuario (usuario_id, rol_id, fecha_inicio)
           SELECT u.id, r.id, CURRENT_DATE - 1 FROM usuarios u, roles r
            WHERE u.email = 'tecnico.temporal@demo.com' AND r.nombre = 'TECNICO'"""
    )
    incidencia_id = incidencia_en_proceso(cliente, bd, "tecnico.temporal@demo.com")
    bd.ejecutar("UPDATE usuarios SET activo = FALSE WHERE email = 'tecnico.temporal@demo.com'")

    asignar(cliente, bd, incidencia_id, "tecnico2@demo.com")
    assert bd.valor(
        "SELECT tecnico_id FROM asignaciones WHERE incidencia_id = %s AND vigente", (incidencia_id,)
    ) == bd.id_usuario("tecnico2@demo.com")
    assert bd.valor(
        "SELECT COUNT(*) FROM asignaciones WHERE incidencia_id = %s AND vigente", (incidencia_id,)
    ) == 1
    assert bd.estado(incidencia_id) == "EN_PROCESO"


def test_pt15_escalamiento_cierra_y_crea_asignacion(cliente, bd):
    incidencia_id = incidencia_en_proceso(cliente, bd, "tecnico1@demo.com")
    entrar(cliente, "tecnico1@demo.com")
    cliente.post(
        "/escalar",
        data={
            "incidencia_id": incidencia_id,
            "tecnico_destino_id": bd.id_usuario("tecnico2@demo.com"),
            "motivo": "Requiere cambio de placa madre.",
        },
    )
    filas = bd.filas(
        "SELECT tecnico_id, tipo, vigente FROM asignaciones WHERE incidencia_id = %s ORDER BY id", (incidencia_id,)
    )
    assert len(filas) == 2
    assert filas[0][2] is False
    assert filas[1] == (bd.id_usuario("tecnico2@demo.com"), "ESCALAMIENTO", True)
    assert bd.estado(incidencia_id) == "EN_PROCESO"


# ---------------------------------------------------------------- confirmación única
def test_pt16_confirmacion_unica(cliente, bd):
    incidencia_id = incidencia_resuelta(cliente, bd)
    entrar(cliente, "usuario@demo.com")
    cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id})
    with pytest.raises(psycopg2.errors.RaiseException, match="ya fue aceptada"):
        bd.ejecutar_como(
            "usuario@demo.com",
            "UPDATE soluciones SET estado = 'RECHAZADA', comentario_solicitante = 'x' WHERE incidencia_id = %s",
            (incidencia_id,),
        )


# ---------------------------------------------------------------- reapertura (decisión documentada)
def test_pt17_reapertura_solo_coordinador(cliente, bd):
    incidencia_id = incidencia_resuelta(cliente, bd)
    entrar(cliente, "usuario@demo.com")
    cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id})
    assert bd.estado(incidencia_id) == "CERRADA"

    with pytest.raises(psycopg2.errors.RaiseException):
        bd.ejecutar_como("usuario@demo.com", "UPDATE incidencias SET estado = 'REABIERTA' WHERE id = %s", (incidencia_id,))

    entrar(cliente, "coordinador@demo.com")
    cliente.post(f"/incidencia/{incidencia_id}/reabrir", data={"motivo": "El usuario reportó que volvió a fallar."})
    assert bd.estado(incidencia_id) == "REABIERTA"
    assert bd.valor(
        "SELECT COUNT(*) FROM asignaciones WHERE incidencia_id = %s AND vigente", (incidencia_id,)
    ) == 0


# ---------------------------------------------------------------- historial
def test_pt18_historial_registra_cada_paso(cliente, bd):
    incidencia_id = incidencia_resuelta(cliente, bd)
    entrar(cliente, "usuario@demo.com")
    cliente.post("/confirmar-solucion", data={"incidencia_id": incidencia_id})
    filas = bd.filas(
        "SELECT accion, actor_id, fecha_hora FROM historial WHERE incidencia_id = %s ORDER BY id", (incidencia_id,)
    )
    acciones = [fila[0] for fila in filas]
    for esperada in ("REGISTRO", "CLASIFICACION", "ASIGNACION", "INICIO_ATENCION", "SOLUCION_REGISTRADA",
                     "SOLUCION_ACEPTADA", "CAMBIO_ESTADO"):
        assert esperada in acciones
    assert all(fila[1] is not None and fila[2] is not None for fila in filas)


def test_pt19_historial_inmutable(bd):
    with pytest.raises(psycopg2.errors.RaiseException, match="inmutable"):
        bd.ejecutar("UPDATE historial SET detalle = 'alterado' WHERE id = 1")
    with pytest.raises(psycopg2.errors.RaiseException, match="inmutable"):
        bd.ejecutar("DELETE FROM historial WHERE id = 1")


# ---------------------------------------------------------------- categorías
def test_pt20_ciclo_de_categorias_rechazado(bd):
    bd.ejecutar("INSERT INTO categorias (nombre) VALUES ('Prueba A')")
    bd.ejecutar(
        "INSERT INTO categorias (nombre, padre_id) SELECT 'Prueba B', id FROM categorias WHERE nombre = 'Prueba A'"
    )
    with pytest.raises(psycopg2.errors.RaiseException, match="Ciclo"):
        bd.ejecutar(
            """UPDATE categorias SET padre_id = (SELECT id FROM categorias WHERE nombre = 'Prueba B')
                WHERE nombre = 'Prueba A'"""
        )
