# Pruebas de humo (manuales) — ejecutar ANTES de entregar

Estas siete pruebas recorren el sistema desde el navegador. Cada una tiene su
equivalente automático en `test_reglas_negocio.py` (columna **PT**), que se
ejecuta con `pytest -v`.

> **Importante:** ninguna de estas pruebas se ha ejecutado todavía. Al
> realizarlas, llene las columnas *Obtenido*, *Estado* y *Evidencia* de la tabla
> de la sección 6 del expediente y guarde una captura de cada paso marcado con 📸.

Contraseña de todos los usuarios demo: `Demo2026!`

| # | Prueba de humo | PT |
|---|----------------|----|
| 1 | Flujo completo hasta CERRADA | PT-05 |
| 2 | Rechazo → reintento → CERRADA | PT-06 |
| 3 | Otro usuario intenta confirmar | PT-08 |
| 4 | Técnico NO asignado intenta registrar solución | PT-09 |
| 5 | Cerrar sin solución aceptada | PT-10 |
| 6 | Técnico inactivo no puede recibir asignación | PT-12 |
| 7 | El historial registra cada paso con actor y fecha | PT-18 |

---

## 1. Flujo completo (PT-05)

1. Entrar como `usuario@demo.com` → **Nueva incidencia** → completar y registrar. 📸 mensaje "Incidencia INC-00XX registrada."
2. Salir. Entrar como `coordinador@demo.com` → **Por clasificar** → elegir categoría y prioridad → **Guardar**.
3. **Por asignar** → elegir `Luis Paredes Soto` (técnico 1) → **Asignar**. 📸
4. Salir. Entrar como `tecnico1@demo.com` → **Mis asignadas** → la incidencia aparece. 📸
5. Abrir la incidencia → **Iniciar atención** → escribir la solución → **Enviar solución**.
6. Salir. Entrar como `usuario@demo.com` → **Mis incidencias** → aparece **Resuelta** con botón *Revisar solución*. 📸
7. **Aceptar solución** → el estado queda **Cerrada**. 📸

Verificación en la base de datos:

```sql
SELECT ticket, estado, fecha_cierre FROM incidencias ORDER BY id DESC LIMIT 1;
```

## 2. Rechazo y reintento (PT-06)

Repetir los pasos 1 a 6 de la prueba 1. En el paso 7:

1. Escribir un comentario ("Sigue fallando") → **Rechazar solución**. 📸 estado **En proceso**.
2. Entrar como `tecnico1@demo.com` → la incidencia vuelve a estar en *Mis asignadas* → registrar una nueva solución.
3. Entrar como `usuario@demo.com` → **Aceptar solución** → **Cerrada**. 📸 tabla "Soluciones registradas" con 2 intentos (Rechazada / Aceptada).

```sql
SELECT a.id, a.tipo, a.vigente, s.estado
  FROM asignaciones a LEFT JOIN soluciones s ON s.asignacion_id = a.id
 WHERE a.incidencia_id = (SELECT MAX(id) FROM incidencias)
 ORDER BY a.id;
```

## 3. Otro usuario intenta confirmar (PT-08)

1. Dejar una incidencia de `usuario@demo.com` en estado **Resuelta** (por ejemplo, `INC-0004` de los datos semilla).
2. Entrar como `usuario2@demo.com` y abrir `http://127.0.0.1:5000/incidencia/4`.
3. Resultado esperado: página **No tiene permisos — Esta incidencia no le pertenece** (403). 📸

## 4. Técnico no asignado (PT-09)

1. Con `INC-0003` (asignada a técnico 1), entrar como `tecnico2@demo.com`.
2. Abrir `http://127.0.0.1:5000/incidencia/3` → 403 (nunca tuvo esa asignación). 📸
3. Si se envía el formulario `/registrar-solucion` de todas formas (por ejemplo con las herramientas del navegador), la respuesta también es 403 y la base de datos no cambia.

## 5. Cerrar sin solución aceptada (PT-10)

En pgAdmin o psql, simular un cierre directo:

```sql
BEGIN;
SELECT set_config('app.usuario_id', (SELECT id::text FROM usuarios WHERE email='usuario@demo.com'), true);
UPDATE incidencias SET estado = 'CERRADA' WHERE ticket = 'INC-0004';
ROLLBACK;
```

Resultado esperado: `ERROR: No se puede cerrar: la solución de la asignación vigente no ha sido aceptada por el solicitante.` 📸

## 6. Técnico inactivo (PT-12)

1. Entrar como `coordinador@demo.com` → **Por asignar**: `Jorge Vega Medina` (inactivo) **no aparece** en la lista. 📸
2. En la base de datos, intentar la asignación directa:

```sql
BEGIN;
SELECT set_config('app.usuario_id', (SELECT id::text FROM usuarios WHERE email='coordinador@demo.com'), true);
INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
VALUES (2, (SELECT id FROM usuarios WHERE email='tecnico.inactivo@demo.com'),
           (SELECT id FROM usuarios WHERE email='coordinador@demo.com'), 'ASIGNACION');
ROLLBACK;
```

Resultado esperado: `ERROR: El técnico … no existe, está inactivo o no tiene rol TECNICO vigente.` 📸

## 7. Historial completo (PT-18)

Abrir cualquier incidencia cerrada (por ejemplo `INC-0006`): la sección **Historial de cambios**
muestra cada paso con fecha, acción y actor. 📸

```sql
SELECT h.fecha_hora, h.accion, u.nombre_completo AS actor, h.detalle
  FROM historial h JOIN usuarios u ON u.id = h.actor_id
 WHERE h.incidencia_id = 6 ORDER BY h.id;
```
