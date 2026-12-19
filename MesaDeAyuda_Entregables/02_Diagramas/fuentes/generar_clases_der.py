"""Genera 03_diagrama_clases.dot y 04_DER.dot a partir de UNA sola definición
de tablas (idéntica a BASE_DATOS.sql), para que clases, DER y SQL coincidan.
Uso:  python generar_clases_der.py && dot -Tpng -Gdpi=200 03_diagrama_clases.dot -o ../03_diagrama_clases.png
                                     && dot -Tpng -Gdpi=200 04_DER.dot -o ../04_DER.png
"""
import pathlib

# tabla -> (Clase, [(columna, tipo, marca)], [operaciones del código])
# marca: PK, FK, UQ, N (admite NULL)
TABLAS = {
    "usuarios": ("Usuario", [
        ("id", "integer", "PK"), ("nombre_completo", "varchar(120)", ""), ("email", "varchar(120)", "UQ"),
        ("password_hash", "varchar(100)", ""), ("activo", "boolean", ""), ("fecha_creacion", "timestamp", "")],
        ["buscar_por_email()", "verificar_password()", "roles_vigentes()", "tiene_rol_vigente()"]),
    "roles": ("Rol", [
        ("id", "smallint", "PK"), ("nombre", "varchar(20)", "UQ"), ("descripcion", "varchar(200)", "")], []),
    "rol_usuario": ("RolUsuario", [
        ("id", "integer", "PK"), ("usuario_id", "integer", "FK"), ("rol_id", "smallint", "FK"),
        ("fecha_inicio", "date", ""), ("fecha_fin", "date", "N"), ("activo", "boolean", "")], []),
    "ubicaciones": ("Ubicacion", [("id", "integer", "PK"), ("nombre", "varchar(100)", "UQ")], []),
    "equipos": ("Equipo", [
        ("id", "integer", "PK"), ("nombre", "varchar(60)", "UQ"), ("ubicacion_id", "integer", "FK")], []),
    "categorias": ("Categoria", [
        ("id", "integer", "PK"), ("nombre", "varchar(80)", "UQ"), ("padre_id", "integer", "FK N"),
        ("activo", "boolean", "")], ["categorias_activas()"]),
    "prioridades": ("Prioridad", [
        ("id", "smallint", "PK"), ("nombre", "varchar(20)", "UQ"), ("nivel_orden", "smallint", "UQ"),
        ("sla_horas", "integer", "N")], []),
    "incidencias": ("Incidencia", [
        ("id", "integer", "PK"), ("ticket", "varchar(15)", "UQ"), ("titulo", "varchar(150)", ""),
        ("descripcion", "text", ""), ("categoria_id", "integer", "FK"), ("prioridad_id", "smallint", "FK"),
        ("equipo_id", "integer", "FK N"), ("estado", "estado_incidencia", ""), ("solicitante_id", "integer", "FK"),
        ("fecha_registro", "timestamp", ""), ("fecha_clasificacion", "timestamp", "N"), ("fecha_cierre", "timestamp", "N")],
        ["registrar()", "clasificar()", "reabrir()", "listar_por_solicitante()"]),
    "asignaciones": ("Asignacion", [
        ("id", "integer", "PK"), ("incidencia_id", "integer", "FK"), ("tecnico_id", "integer", "FK"),
        ("asignado_por_id", "integer", "FK"), ("tipo", "varchar(12)", ""), ("motivo", "text", "N"),
        ("fecha_asignacion", "timestamp", ""), ("fecha_inicio_atencion", "timestamp", "N"),
        ("fecha_fin", "timestamp", "N"), ("vigente", "boolean", "")],
        ["asignar()", "escalar()", "iniciar_atencion()", "asignadas_a()"]),
    "soluciones": ("Solucion", [
        ("id", "integer", "PK"), ("incidencia_id", "integer", "FK"), ("asignacion_id", "integer", "FK UQ"),
        ("descripcion", "text", ""), ("fecha_registro", "timestamp", ""), ("estado", "varchar(10)", ""),
        ("comentario_solicitante", "text", "N"), ("fecha_decision", "timestamp", "N")],
        ["registrar()", "confirmar()", "rechazar()"]),
    "historial": ("Historial", [
        ("id", "bigint", "PK"), ("incidencia_id", "integer", "FK"), ("accion", "varchar(30)", ""),
        ("actor_id", "integer", "FK"), ("detalle", "text", ""), ("fecha_hora", "timestamp", "")],
        ["(solo inserción por triggers)"]),
    "transiciones": ("Transicion", [
        ("id", "smallint", "PK"), ("estado_origen", "estado_incidencia", ""),
        ("estado_destino", "estado_incidencia", ""), ("rol_permitido", "varchar(20)", "FK"),
        ("evento", "varchar(60)", "")], []),
}

# (tabla_hija, tabla_padre, columna FK, multiplicidad lado padre, lado hijo, rol)
RELACIONES = [
    ("rol_usuario", "usuarios", "usuario_id", "1", "0..*", ""),
    ("rol_usuario", "roles", "rol_id", "1", "0..*", ""),
    ("transiciones", "roles", "rol_permitido", "1", "0..*", "rol permitido"),
    ("equipos", "ubicaciones", "ubicacion_id", "1", "0..*", ""),
    ("categorias", "categorias", "padre_id", "0..1", "0..*", "padre / hijas"),
    ("incidencias", "categorias", "categoria_id", "1", "0..*", ""),
    ("incidencias", "prioridades", "prioridad_id", "1", "0..*", ""),
    ("incidencias", "equipos", "equipo_id", "0..1", "0..*", ""),
    ("incidencias", "usuarios", "solicitante_id", "1", "0..*", "solicitante"),
    ("asignaciones", "incidencias", "incidencia_id", "1", "0..*\n{máx. 1 vigente}", ""),
    ("asignaciones", "usuarios", "tecnico_id", "1", "0..*", "técnico"),
    ("asignaciones", "usuarios", "asignado_por_id", "1", "0..*", "asignado por"),
    ("soluciones", "asignaciones", "asignacion_id", "1", "0..1", "intento"),
    ("soluciones", "incidencias", "incidencia_id", "1", "0..*", ""),
    ("historial", "incidencias", "incidencia_id", "1", "0..*", ""),
    ("historial", "usuarios", "actor_id", "1", "0..*", "actor"),
]

AZUL = "#1f3a5f"
CABECERA = ('graph [rankdir=TB, fontname="DejaVu Sans", nodesep=0.45, ranksep=0.9, pad=0.3, bgcolor=white, '
            'splines=true, labelloc=t, fontsize=16];\n'
            '  node [shape=plaintext, fontname="DejaVu Sans", fontsize=10];\n'
            '  edge [fontname="DejaVu Sans", fontsize=9, color="#444444", penwidth=1.1];\n')


def nodo_clase(tabla):
    clase, columnas, ops = TABLAS[tabla]
    filas = []
    for nombre, tipo, marca in columnas:
        mult = " [0..1]" if "N" in marca.split() else ""
        estereo = []
        if "PK" in marca:
            estereo.append("PK")
        if "FK" in marca:
            estereo.append("FK")
        if "UQ" in marca:
            estereo.append("único")
        sufijo = f' <FONT COLOR="#777777">{{{", ".join(estereo)}}}</FONT>' if estereo else ""
        filas.append(f"- {nombre}: {tipo}{mult}{sufijo}")
    atributos = '<BR ALIGN="LEFT"/>'.join(filas) + '<BR ALIGN="LEFT"/>'
    operaciones = ('<BR ALIGN="LEFT"/>'.join("+ " + o for o in ops) + '<BR ALIGN="LEFT"/>') if ops else " "
    return (f'  {tabla} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="4" COLOR="{AZUL}">'
            f'<TR><TD BGCOLOR="{AZUL}"><FONT COLOR="white"><B>{clase}</B></FONT></TD></TR><HR/>'
            f'<TR><TD ALIGN="LEFT" BGCOLOR="#f5f8fc">{atributos}</TD></TR><HR/>'
            f'<TR><TD ALIGN="LEFT" BGCOLOR="white">{operaciones}</TD></TR></TABLE>>];\n')


def nodo_tabla(tabla):
    _, columnas, _ = TABLAS[tabla]
    filas = []
    for nombre, tipo, marca in columnas:
        clave = "PK" if "PK" in marca else ("FK" if "FK" in marca else "")
        nulo = "NULL" if "N" in marca.split() else ""
        uq = "UQ" if "UQ" in marca else ""
        marcas = " ".join(x for x in (clave, uq, nulo) if x)
        celda_marcas = f'<FONT COLOR="{AZUL}">{marcas}</FONT>' if marcas else " "
        negrita = ("<B>", "</B>") if "PK" in marca else ("", "")
        filas.append(f'<TR><TD ALIGN="LEFT" PORT="{nombre}">{negrita[0]}{nombre}{negrita[1]}</TD>'
                     f'<TD ALIGN="LEFT"><FONT COLOR="#555555">{tipo}</FONT></TD>'
                     f'<TD ALIGN="LEFT">{celda_marcas}</TD></TR>')
    return (f'  {tabla} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" COLOR="{AZUL}">'
            f'<TR><TD COLSPAN="3" BGCOLOR="{AZUL}"><FONT COLOR="white"><B>{tabla}</B></FONT></TD></TR>'
            + "".join(filas) + "</TABLE>>];\n")


def generar_clases():
    salida = ["// Diagrama de clases (generado por generar_clases_der.py; coincide con BASE_DATOS.sql)\n",
              "digraph Clases {\n  ", CABECERA,
              '  label=<<B>Diagrama de clases — Sistema de Mesa de Ayuda</B>>;\n']
    for tabla in TABLAS:
        salida.append(nodo_clase(tabla))
    for hija, padre, _col, m_padre, m_hija, rol in RELACIONES:
        rombo = ', arrowtail=diamond, dir=back' if (hija, padre) in {("asignaciones", "incidencias"), ("historial", "incidencias")} else ', arrowhead=none'
        if rombo.startswith(", arrowtail"):
            salida.append(f'  {padre} -> {hija} [taillabel="{m_padre}", headlabel="{m_hija}", label="{rol}", '
                          f'labeldistance=1.6, arrowtail=diamond, dir=back];\n')
        else:
            salida.append(f'  {padre} -> {hija} [taillabel="{m_padre}", headlabel="{m_hija}", label="{rol}", '
                          f'labeldistance=1.6{rombo}];\n')
    salida.append("}\n")
    pathlib.Path("03_diagrama_clases.dot").write_text("".join(salida), encoding="utf-8")


def generar_der():
    salida = ["// Diagrama Entidad-Relación (generado por generar_clases_der.py; = tablas de BASE_DATOS.sql)\n",
              "digraph DER {\n  ", CABECERA.replace("nodesep=0.45", "nodesep=0.35"),
              '  label=<<B>Modelo Entidad-Relación (PostgreSQL)</B><BR/><FONT POINT-SIZE="10">'
              'pata de gallo = muchos · barra = uno · círculo = opcional</FONT>>;\n']
    for tabla in TABLAS:
        salida.append(nodo_tabla(tabla))
    for hija, padre, col, m_padre, m_hija, _rol in RELACIONES:
        cola = "teeodot" if m_padre == "0..1" else "teetee"
        cabeza = "crowodot" if m_hija.startswith("0..*") else ("teeodot" if m_hija == "0..1" else "crowtee")
        salida.append(f'  {padre} -> {hija} [dir=both, arrowtail={cola}, arrowhead={cabeza}, '
                      f'label="{col}", fontcolor="#1f3a5f", arrowsize=1.1];\n')
    salida.append("}\n")
    pathlib.Path("04_DER.dot").write_text("".join(salida), encoding="utf-8")


if __name__ == "__main__":
    generar_clases()
    generar_der()
    print("03_diagrama_clases.dot y 04_DER.dot generados")
