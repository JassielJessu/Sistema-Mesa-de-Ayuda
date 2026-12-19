"""Funciones reutilizables para recorrer los flujos desde el navegador simulado."""
PASSWORD_DEMO = "Demo2026!"


def entrar(cliente, email, password=PASSWORD_DEMO):
    """Cierra la sesión actual e inicia sesión con otro usuario."""
    cliente.post("/logout")
    return cliente.post("/login", data={"email": email, "password": password})


def id_desde_redireccion(respuesta):
    return int(respuesta.headers["Location"].rstrip("/").split("/")[-1])


def crear_incidencia(cliente, bd, email="usuario@demo.com", titulo="Prueba automática de incidencia"):
    entrar(cliente, email)
    respuesta = cliente.post(
        "/nueva-incidencia",
        data={
            "titulo": titulo,
            "descripcion": "Descripción generada por la prueba automática.",
            "categoria_id": bd.valor("SELECT id FROM categorias WHERE nombre = 'Computadoras'"),
            "prioridad_id": bd.valor("SELECT id FROM prioridades WHERE nombre = 'Media'"),
            "equipo_id": "",
        },
    )
    assert respuesta.status_code == 302, "El registro debería redirigir al detalle"
    return id_desde_redireccion(respuesta)


def clasificar(cliente, bd, incidencia_id):
    entrar(cliente, "coordinador@demo.com")
    respuesta = cliente.post(
        "/clasificar",
        data={
            "incidencia_id": incidencia_id,
            "categoria_id": bd.valor("SELECT id FROM categorias WHERE nombre = 'Computadoras'"),
            "prioridad_id": bd.valor("SELECT id FROM prioridades WHERE nombre = 'Alta'"),
        },
    )
    assert respuesta.status_code == 302


def asignar(cliente, bd, incidencia_id, tecnico_email):
    entrar(cliente, "coordinador@demo.com")
    return cliente.post(
        "/asignar",
        data={"incidencia_id": incidencia_id, "tecnico_id": bd.id_usuario(tecnico_email)},
    )


def incidencia_en_proceso(cliente, bd, tecnico_email="tecnico1@demo.com"):
    incidencia_id = crear_incidencia(cliente, bd)
    clasificar(cliente, bd, incidencia_id)
    asignar(cliente, bd, incidencia_id, tecnico_email)
    assert bd.estado(incidencia_id) == "EN_PROCESO"
    return incidencia_id


def registrar_solucion(cliente, incidencia_id, tecnico_email="tecnico1@demo.com",
                       descripcion="Se reinstaló el controlador y se reinició el equipo."):
    entrar(cliente, tecnico_email)
    return cliente.post(
        "/registrar-solucion", data={"incidencia_id": incidencia_id, "descripcion": descripcion}
    )


def incidencia_resuelta(cliente, bd, tecnico_email="tecnico1@demo.com"):
    incidencia_id = incidencia_en_proceso(cliente, bd, tecnico_email)
    registrar_solucion(cliente, incidencia_id, tecnico_email)
    assert bd.estado(incidencia_id) == "RESUELTA"
    return incidencia_id
