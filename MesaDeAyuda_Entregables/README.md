# Entregables — Sistema de Mesa de Ayuda y Gestión de Incidencias

Responsable del proyecto: **Jassiel**

| Carpeta / archivo | Contenido |
|-------------------|-----------|
| `01_Expediente/EXPEDIENTE_FINAL_MesaDeAyuda.pdf` | Expediente final (18 páginas): análisis, requisitos, reglas, riesgos, trazabilidad, diseño, diagramas, manual de usuario y plan de pruebas |
| `01_Expediente/EXPEDIENTE_FINAL_MesaDeAyuda.docx` | Versión editable del expediente, para completar los datos resaltados en amarillo y pegar las capturas reales |
| `02_Diagramas/` | Diagramas en PNG: casos de uso, máquina de estados, clases, DER y arquitectura. Sus fuentes están en `fuentes/` |
| `mesa-ayuda/` | Código del sistema (Flask + PostgreSQL), `BASE_DATOS.sql`, pruebas y README de instalación |

## Antes de entregar (pendientes)

1. Ejecutar `mesa-ayuda/BASE_DATOS.sql` en una base PostgreSQL **vacía** y confirmar que termina sin errores.
2. Levantar el sistema (`mesa-ayuda/README.md`) y recorrer las 7 pruebas de humo de `mesa-ayuda/tests/PRUEBAS_HUMO.md`.
3. Ejecutar `pytest -v` y anotar los resultados.
4. En el `.docx`: completar los textos en amarillo (universidad, curso, docente, apellidos, fecha, URL del repositorio), pegar las 7 capturas reales en la sección 4, llenar las columnas Obtenido / Estado / Evidencia de la sección 6 y actualizar el estado del proyecto en el resumen ejecutivo. Luego exportar a PDF con el mismo nombre.
5. Subir el código a GitHub con un commit por módulo (comandos en `mesa-ayuda/README.md`, sección 8).

> El código y las pruebas se entregan **escritos pero sin ejecutar**: ninguna prueba ha corrido todavía.
