"""Diagrama de casos de uso - Sistema de Mesa de Ayuda.
Generar:  python 01_casos_de_uso.py   ->  ../01_casos_de_uso.png
Cada caso de uso (CU-xx) coincide con el expediente y con las rutas del código.
"""
import math
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyArrowPatch, FancyBboxPatch

AZUL, RELLENO, GRIS = "#1f3a5f", "#eef3fa", "#333333"
plt.rcParams["font.family"] = "DejaVu Sans"

fig = plt.figure(figsize=(15, 10))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 15)
ax.set_ylim(0, 10)
ax.set_aspect("equal")
ax.axis("off")

# ---------------- límite del sistema ----------------
ax.add_patch(FancyBboxPatch((2.55, 0.25), 10.15, 9.35, boxstyle="round,pad=0,rounding_size=0.25",
                            fill=False, edgecolor=AZUL, linewidth=1.8))
ax.text(7.62, 9.3, "Sistema de Mesa de Ayuda y Gestión de Incidencias",
        ha="center", va="center", fontsize=14, fontweight="bold", color=AZUL)

# ---------------- casos de uso: código -> (x, y, ancho, texto) ----------------
ALTO = 0.64
CU = {
    # Solicitante (columna izquierda)
    "CU-01": (4.35, 8.55, 2.6, "Registrar incidencia"),
    "CU-02": (4.35, 7.65, 2.6, "Consultar mis incidencias"),
    "CU-03": (4.35, 6.75, 2.6, "Confirmar solución"),
    "CU-04": (4.35, 5.3, 2.6, "Rechazar solución"),
    # columna central
    "CU-15": (7.65, 8.55, 2.4, "Generar ticket automático"),
    "CU-08": (7.65, 6.65, 2.4, "Escalar incidencia"),
    # Técnico (columna derecha, arriba)
    "CU-10": (10.95, 8.55, 3.05, "Consultar incidencias asignadas"),
    "CU-11": (10.95, 7.7, 3.05, "Atender incidencia"),
    "CU-07": (10.95, 6.85, 3.05, "Registrar solución"),
    # común a los tres actores
    "CU-14": (10.95, 5.55, 3.05, "Iniciar sesión"),
    # Coordinador (columna derecha, abajo)
    "CU-06": (10.95, 4.25, 3.05, "Clasificar y priorizar incidencia"),
    "CU-05": (10.95, 3.4, 3.05, "Asignar técnico"),
    "CU-12": (10.95, 2.55, 3.05, "Reabrir incidencia"),
    "CU-13": (10.95, 1.7, 3.05, "Consultar todas las incidencias"),
    "CU-09": (10.95, 0.85, 3.05, "Generar reporte"),
}

for codigo, (x, y, ancho, texto) in CU.items():
    ax.add_patch(Ellipse((x, y), ancho, ALTO, facecolor=RELLENO, edgecolor=AZUL, linewidth=1.3, zorder=3))
    ax.text(x, y + 0.11, codigo, ha="center", va="center", fontsize=9.5, color=AZUL, fontweight="bold", zorder=4)
    ax.text(x, y - 0.12, texto, ha="center", va="center", fontsize=10, zorder=4)


def borde(codigo, hacia):
    """Punto del borde de la elipse en dirección al punto 'hacia'."""
    x, y, ancho, _ = CU[codigo]
    a, b = ancho / 2, ALTO / 2
    dx, dy = hacia[0] - x, hacia[1] - y
    t = 1 / math.sqrt((dx / a) ** 2 + (dy / b) ** 2)
    return x + t * dx, y + t * dy


# ---------------- actores (fuera del sistema) ----------------
def actor(x, y, nombre):
    ax.add_patch(plt.Circle((x, y + 0.62), 0.17, fill=False, edgecolor=AZUL, linewidth=2.2))
    ax.plot([x, x], [y + 0.45, y - 0.05], color=AZUL, linewidth=2.2)
    ax.plot([x - 0.3, x + 0.3], [y + 0.28, y + 0.28], color=AZUL, linewidth=2.2)
    ax.plot([x, x - 0.25], [y - 0.05, y - 0.45], color=AZUL, linewidth=2.2)
    ax.plot([x, x + 0.25], [y - 0.05, y - 0.45], color=AZUL, linewidth=2.2)
    ax.text(x, y - 0.72, nombre, ha="center", va="center", fontsize=11.5, fontweight="bold")
    return (x, y + 0.2)


SOLICITANTE = actor(1.25, 6.4, "Solicitante")
TECNICO = actor(13.85, 7.55, "Técnico\nde soporte")
COORDINADOR = actor(13.85, 2.55, "Coordinador\nde soporte")


def asociacion(punto_actor, codigo):
    """Une el actor con el extremo lateral de la elipse (así ninguna línea
    atraviesa otro caso de uso de la misma columna)."""
    x, y, ancho, _ = CU[codigo]
    izquierda = punto_actor[0] < x
    inicio = (punto_actor[0] + (0.38 if izquierda else -0.38), punto_actor[1])
    fin = (x - ancho / 2, y) if izquierda else (x + ancho / 2, y)
    ax.plot([inicio[0], fin[0]], [inicio[1], fin[1]], color=GRIS, linewidth=1.2, zorder=2)


for c in ("CU-01", "CU-02", "CU-03", "CU-04", "CU-14"):
    asociacion(SOLICITANTE, c)
for c in ("CU-10", "CU-11", "CU-07", "CU-14"):
    asociacion(TECNICO, c)
for c in ("CU-14", "CU-06", "CU-05", "CU-12", "CU-13", "CU-09"):
    asociacion(COORDINADOR, c)


# ---------------- «include» y «extend» ----------------
def dependencia(origen, destino, etiqueta, desplazamiento=(0, 0.22)):
    x1, y1 = borde(origen, CU[destino][:2])
    x2, y2 = borde(destino, CU[origen][:2])
    ax.plot([x1, x2], [y1, y2], color=GRIS, linewidth=1.2, linestyle=(0, (5, 4)), zorder=2)
    ax.add_patch(FancyArrowPatch((x2 - (x2 - x1) * 0.05, y2 - (y2 - y1) * 0.05), (x2, y2),
                                 arrowstyle="->", mutation_scale=18, color=GRIS, linewidth=1.2, zorder=5))
    ax.text((x1 + x2) / 2 + desplazamiento[0], (y1 + y2) / 2 + desplazamiento[1], etiqueta,
            ha="center", va="center", fontsize=9.5, style="italic", color=GRIS,
            bbox=dict(facecolor="white", edgecolor="none", pad=1))


dependencia("CU-01", "CU-15", "«include»")
dependencia("CU-08", "CU-11", "«extend»\n[no puede resolverlo en su nivel]", desplazamiento=(-1.35, 0.42))

salida = pathlib.Path(__file__).resolve().parent.parent / "01_casos_de_uso.png"
fig.savefig(salida, dpi=200, facecolor="white")
print("Generado:", salida)
