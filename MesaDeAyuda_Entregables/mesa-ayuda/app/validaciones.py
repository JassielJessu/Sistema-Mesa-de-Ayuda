"""Validación de formularios en el servidor (RNF-03: mensajes claros)."""
import re
from datetime import date

from .models import catalogos

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def entero(valor):
    """Convierte a int o devuelve None si no es un número válido."""
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return None


def texto(valor):
    return (valor or "").strip()


def fecha_iso(valor):
    """'2026-12-18' -> date, o None si está vacío o es inválido."""
    valor = texto(valor)
    if not valor:
        return None
    try:
        return date.fromisoformat(valor)
    except ValueError:
        return None


def validar_incidencia(formulario):
    """Valida el formulario de nueva incidencia (RF-01). Devuelve (datos, errores)."""
    errores = []
    datos = {
        "titulo": texto(formulario.get("titulo")),
        "descripcion": texto(formulario.get("descripcion")),
        "categoria_id": entero(formulario.get("categoria_id")),
        "prioridad_id": entero(formulario.get("prioridad_id")),
        "equipo_id": entero(formulario.get("equipo_id")) if texto(formulario.get("equipo_id")) else None,
    }

    if not 5 <= len(datos["titulo"]) <= 150:
        errores.append("El título es obligatorio (entre 5 y 150 caracteres).")
    if not 10 <= len(datos["descripcion"]) <= 4000:
        errores.append("La descripción es obligatoria (entre 10 y 4000 caracteres).")
    if datos["categoria_id"] is None or not catalogos.categoria_existe(datos["categoria_id"]):
        errores.append("Seleccione una categoría válida.")
    if datos["prioridad_id"] is None or not catalogos.prioridad_existe(datos["prioridad_id"]):
        errores.append("Seleccione una prioridad válida.")
    if texto(formulario.get("equipo_id")) and (
        datos["equipo_id"] is None or not catalogos.equipo_existe(datos["equipo_id"])
    ):
        errores.append("El equipo seleccionado no existe.")
    return datos, errores
