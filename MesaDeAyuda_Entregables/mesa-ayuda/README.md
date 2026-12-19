# Sistema de Mesa de Ayuda y Gestión de Incidencias

Aplicación web para registrar, clasificar, asignar, atender, confirmar y cerrar
incidencias de soporte técnico, con historial completo de cada paso.

**Stack:** Python 3.11+ · Flask 3 · PostgreSQL 14+ · HTML + Bootstrap 5
**Responsable del proyecto:** Jassiel

---

## 1. Requisitos previos

| Programa | Versión | Comprobar con |
|----------|---------|---------------|
| Python | 3.11 o superior | `python --version` |
| PostgreSQL | 14 o superior (incluye pgAdmin) | `psql --version` |
| Git | cualquiera | `git --version` |

## 2. Instalación paso a paso

### 2.1 Crear la base de datos

**Con pgAdmin:** clic derecho en *Databases* → *Create* → *Database…* → nombre `mesa_ayuda` → *Save*.
Luego, con la base `mesa_ayuda` seleccionada: *Tools* → *Query Tool* → abrir `BASE_DATOS.sql` → **Ejecutar (F5)**.

**Con consola:**

```bash
createdb -U postgres mesa_ayuda
psql -U postgres -d mesa_ayuda -f BASE_DATOS.sql
```

El script corre en una sola transacción: o se crea todo o no se crea nada.
Debe terminar con `COMMIT` sin errores.

### 2.2 Preparar Python

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux / macOS
python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

### 2.3 Configurar el archivo .env

Copie `.env.example` como `.env` y cambie:

- `SECRET_KEY`: una clave larga (genérela con `python -c "import secrets; print(secrets.token_hex(32))"`).
- `DATABASE_URL`: su usuario y contraseña de PostgreSQL.

### 2.4 Ejecutar

```bash
python run.py
```

Abra **http://127.0.0.1:5000** en el navegador.

## 3. Usuarios de prueba

Contraseña de **todos**: `Demo2026!` (guardada como hash bcrypt, nunca en texto plano).

| Correo | Rol | Para qué sirve |
|--------|-----|----------------|
| coordinador@demo.com | Coordinador | Clasificar, asignar, reabrir, reportes |
| tecnico1@demo.com | Técnico | Atender y resolver incidencias |
| tecnico2@demo.com | Técnico (tuvo rol coordinador, ya vencido) | Escalamientos; prueba de rol vencido |
| usuario@demo.com | Solicitante | Registrar, confirmar o rechazar |
| usuario2@demo.com | Solicitante | Prueba "otro usuario no puede confirmar" |
| mixto@demo.com | Técnico + Solicitante | Muestra la pantalla de elección de rol |
| tecnico.inactivo@demo.com | Técnico (usuario inactivo) | Prueba "cuenta deshabilitada" |

### Datos de ejemplo cargados

| Ticket | Estado | Para demostrar |
|--------|--------|----------------|
| INC-0001 | Registrada, sin clasificar | Pantalla *Por clasificar* |
| INC-0002 | Registrada y clasificada | Pantalla *Por asignar* |
| INC-0003 | En proceso (técnico 1) | Pantalla del técnico |
| INC-0004 | Resuelta | Aceptar / rechazar como `usuario@demo.com` |
| INC-0005 | Cerrada | Ciclo normal y reapertura |
| INC-0006 | Cerrada tras un rechazo | Historial con reintento |

> Los datos semilla se crean en la misma transacción, por eso su tiempo de
> resolución aparece como 0 h en los reportes. Las incidencias que registre
> después muestran tiempos reales.

## 4. Estructura del código

```
mesa-ayuda/
├── app/
│   ├── __init__.py        Fábrica de la app, errores 403/404/500, filtros
│   ├── config.py          Configuración (lee .env)
│   ├── db.py              Pool de conexiones y transacciones (fija app.usuario_id)
│   ├── seguridad.py       Sesión, @requiere_rol, re-verificación del rol en BD
│   ├── validaciones.py    Validación de formularios
│   ├── models/            Consultas SQL por entidad
│   │   ├── usuarios.py    catalogos.py    incidencias.py
│   │   └── asignaciones.py soluciones.py  reportes.py
│   ├── routes/            Endpoints por rol (blueprints)
│   │   ├── auth.py        comun.py
│   │   └── solicitante.py tecnico.py      coordinador.py
│   ├── templates/         Pantallas HTML (Jinja + Bootstrap)
│   └── static/css/        Estilos
├── tests/                 Pruebas automáticas (pytest) y guía de pruebas de humo
├── BASE_DATOS.sql         Script único de instalación de la BD
├── requirements.txt
├── .env.example
└── run.py
```

## 5. Rutas y trazabilidad

| Ruta | Método | Rol | RF | CU |
|------|--------|-----|----|----|
| /login, /logout, /elegir-rol | GET/POST | Todos | RF-13 | CU-14 |
| /nueva-incidencia | GET/POST | Solicitante | RF-01 | CU-01 (+CU-15) |
| /mis-incidencias | GET | Solicitante | RF-02 | CU-02 |
| /incidencia/&lt;id&gt; | GET | Todos (según permiso) | RF-02 | CU-02 |
| /confirmar-solucion | POST | Solicitante | RF-07 | CU-03 |
| /rechazar-solucion | POST | Solicitante | RF-08 | CU-04 |
| /asignadas | GET | Técnico | RF-11 | CU-10 |
| /incidencia/&lt;id&gt;/atender | POST | Técnico | RF-05 | CU-11 |
| /registrar-solucion | POST | Técnico | RF-06 | CU-07 |
| /escalar | POST | Técnico | RF-10 | CU-08 |
| /pendientes-clasificar, /clasificar | GET/POST | Coordinador | RF-03 | CU-06 |
| /pendientes-asignar, /asignar | GET/POST | Coordinador | RF-04 | CU-05 |
| /incidencia/&lt;id&gt;/reabrir | POST | Coordinador | RF-12 | CU-12 |
| /todas-incidencias | GET | Coordinador | RF-14 | CU-13 |
| /reportes | GET | Coordinador | RF-09 | CU-09 |

## 6. Seguridad aplicada

- Contraseñas con **bcrypt**; la tabla rechaza cualquier valor que no sea un hash bcrypt.
- La identidad y el rol viven **solo en la sesión firmada del servidor**; nunca se toma un id de usuario desde un formulario.
- `@requiere_rol(...)` en cada ruta protegida y **re-verificación en la BD en cada petición** (usuario activo + rol vigente).
- Cada transacción fija `app.usuario_id` desde la sesión; los **triggers** vuelven a validar permisos, transiciones y reglas, aunque alguien escriba SQL directo.
- Protección **CSRF** en todos los formularios, sesión que **expira** (30 min por defecto) y cookie `HttpOnly`.

## 7. Pruebas

- **Automáticas:** configure `TEST_ADMIN_DATABASE_URL` en `.env` y ejecute `pytest -v`. Las pruebas crean la base `mesa_ayuda_test` desde cero con `BASE_DATOS.sql` (no tocan `mesa_ayuda`).
- **De humo (manuales):** siga `tests/PRUEBAS_HUMO.md` y guarde las capturas para el expediente.

> Estado actual: el código y las pruebas están escritos pero **todavía no se han ejecutado**.

## 8. Subir a GitHub (un commit por módulo)

```bash
git init
git add BASE_DATOS.sql && git commit -m "Base de datos: tablas, triggers y datos semilla"
git add app/__init__.py app/config.py app/db.py app/seguridad.py app/validaciones.py app/models/__init__.py app/models/usuarios.py app/routes/__init__.py app/routes/auth.py app/templates/base.html app/templates/_macros.html app/templates/auth app/templates/errores app/static run.py requirements.txt .env.example .gitignore
git commit -m "Autenticación y estructura base"
git add app/models/catalogos.py app/models/incidencias.py app/models/soluciones.py app/routes/solicitante.py app/routes/comun.py app/templates/solicitante app/templates/incidencia app/validaciones.py
git commit -m "Módulo solicitante"
git add app/models/asignaciones.py app/routes/tecnico.py app/templates/tecnico
git commit -m "Módulo técnico"
git add app/models/reportes.py app/routes/coordinador.py app/templates/coordinador
git commit -m "Módulo coordinador y reportes"
git add tests pytest.ini README.md
git commit -m "Pruebas y documentación"
git branch -M main
git remote add origin https://github.com/USUARIO/mesa-ayuda.git
git push -u origin main
```

Verifique que el repositorio sea **público** (o que el profesor tenga acceso) y que el archivo `.env` **no** se haya subido.
