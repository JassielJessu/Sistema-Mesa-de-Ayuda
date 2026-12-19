-- =====================================================================
--  BASE_DATOS.sql
--  Sistema de Mesa de Ayuda y Gestión de Incidencias
--  Motor: PostgreSQL 14 o superior
--
--  Script de INSTALACIÓN. Crea toda la estructura (tablas, restricciones,
--  vistas, funciones y triggers) y carga los datos semilla en una base de
--  datos VACÍA. No contiene DROP DATABASE ni borrados masivos.
--
--  Uso desde consola:
--      createdb mesa_ayuda
--      psql -d mesa_ayuda -f BASE_DATOS.sql
--  Uso desde pgAdmin:
--      Crear la BD vacía > Query Tool > Abrir este archivo > Ejecutar (F5)
--
--  Todo el script corre dentro de UNA transacción: si una sentencia falla,
--  no queda nada a medias (se deshace todo).
--
--  Códigos usados en los comentarios (idénticos en el expediente y en el
--  código Python):  RF = requisito funcional, RN = regla de negocio.
-- =====================================================================

BEGIN;

-- pgcrypto aporta crypt() y gen_salt('bf'), es decir, hashes bcrypt para
-- las contraseñas de los usuarios semilla. Viene incluida con PostgreSQL y
-- desde la versión 13 es "extensión confiable" (la instala el dueño de la BD).
CREATE EXTENSION IF NOT EXISTS pgcrypto;


-- =====================================================================
-- 1. DOMINIOS
-- =====================================================================

-- Estados posibles de una incidencia. Las transiciones válidas entre ellos
-- están en la tabla "transiciones" (ver diagrama de máquina de estados).
CREATE DOMAIN estado_incidencia AS VARCHAR(12)
    CHECK (VALUE IN ('REGISTRADA', 'EN_PROCESO', 'RESUELTA', 'CERRADA', 'REABIERTA'));


-- =====================================================================
-- 2. TABLAS (en orden de creación por las claves foráneas)
-- =====================================================================

-- ---------------------------------------------------------------------
-- roles: catálogo cerrado de los tres actores del sistema.
-- ---------------------------------------------------------------------
CREATE TABLE roles (
    id          SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre      VARCHAR(20)  NOT NULL UNIQUE
                CHECK (nombre IN ('SOLICITANTE', 'TECNICO', 'COORDINADOR')),
    descripcion VARCHAR(200) NOT NULL
);
COMMENT ON TABLE roles IS 'Catálogo de roles del sistema: SOLICITANTE, TECNICO y COORDINADOR.';

-- ---------------------------------------------------------------------
-- usuarios: personas que pueden iniciar sesión. La contraseña se guarda
-- SOLO como hash bcrypt; la restricción ck_usuarios_hash rechaza cualquier
-- valor que no tenga formato bcrypt (impide texto plano).
-- ---------------------------------------------------------------------
CREATE TABLE usuarios (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_completo VARCHAR(120) NOT NULL,
    email           VARCHAR(120) NOT NULL UNIQUE,
    password_hash   VARCHAR(100) NOT NULL,
    activo          BOOLEAN      NOT NULL DEFAULT TRUE,
    fecha_creacion  TIMESTAMP    NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_usuarios_email
        CHECK (email = LOWER(email) AND email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
    CONSTRAINT ck_usuarios_hash
        CHECK (password_hash ~ '^\$2[aby]\$[0-9]{2}\$.{53}$')
);
COMMENT ON TABLE usuarios IS 'Usuarios que inician sesión. password_hash es bcrypt; activo = FALSE bloquea el acceso.';

-- ---------------------------------------------------------------------
-- rol_usuario: qué rol tiene cada usuario y DESDE / HASTA cuándo.
-- Un rol está vigente si activo = TRUE, fecha_inicio <= hoy y
-- (fecha_fin es NULL o fecha_fin > hoy). Una persona puede tener más de
-- un rol a la vez (riesgo R-04).
-- ---------------------------------------------------------------------
CREATE TABLE rol_usuario (
    id           INTEGER  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id   INTEGER  NOT NULL REFERENCES usuarios(id),
    rol_id       SMALLINT NOT NULL REFERENCES roles(id),
    fecha_inicio DATE     NOT NULL DEFAULT CURRENT_DATE,
    fecha_fin    DATE     NULL,
    activo       BOOLEAN  NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_rol_usuario_vigencia CHECK (fecha_fin IS NULL OR fecha_fin > fecha_inicio)
);
CREATE INDEX ix_rol_usuario_usuario ON rol_usuario (usuario_id);
COMMENT ON TABLE rol_usuario IS 'Asignación de roles a usuarios con vigencia real (fecha_inicio / fecha_fin), no solo un indicador.';

-- ---------------------------------------------------------------------
-- ubicaciones: lugares físicos de la organización (sede, piso, área).
-- ---------------------------------------------------------------------
CREATE TABLE ubicaciones (
    id     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE
);
COMMENT ON TABLE ubicaciones IS 'Ubicaciones físicas donde se encuentran los equipos.';

-- ---------------------------------------------------------------------
-- equipos: equipos o activos sobre los que se reporta una incidencia.
-- ---------------------------------------------------------------------
CREATE TABLE equipos (
    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre       VARCHAR(60) NOT NULL UNIQUE,
    ubicacion_id INTEGER     NOT NULL REFERENCES ubicaciones(id)
);
COMMENT ON TABLE equipos IS 'Equipos (PC, impresoras, laptops) que pueden asociarse a una incidencia.';

-- ---------------------------------------------------------------------
-- categorias: clasificación jerárquica (Hardware > Impresoras, etc.).
-- El trigger trg_categorias_sin_ciclos impide ciclos A -> B -> A.
-- ---------------------------------------------------------------------
CREATE TABLE categorias (
    id       INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre   VARCHAR(80) NOT NULL UNIQUE,
    padre_id INTEGER     NULL REFERENCES categorias(id),
    activo   BOOLEAN     NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_categorias_no_autopadre CHECK (padre_id IS NULL OR padre_id <> id)
);
COMMENT ON TABLE categorias IS 'Categorías jerárquicas de incidencias; padre_id NULL = categoría raíz.';

-- ---------------------------------------------------------------------
-- prioridades: Baja / Media / Alta con su orden y tiempo objetivo (SLA).
-- ---------------------------------------------------------------------
CREATE TABLE prioridades (
    id          SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre      VARCHAR(20) NOT NULL UNIQUE,
    nivel_orden SMALLINT    NOT NULL UNIQUE CHECK (nivel_orden > 0),
    sla_horas   INTEGER     NULL CHECK (sla_horas IS NULL OR sla_horas > 0)
);
COMMENT ON TABLE prioridades IS 'Catálogo de prioridades; nivel_orden mayor = más urgente; sla_horas = tiempo objetivo de cierre.';

-- ---------------------------------------------------------------------
-- incidencias: cada problema reportado por un solicitante.
-- RN-07: puede existir SIN asignación ni escalamiento (recién registrada).
-- RN-08: ticket único autogenerado (INC-0001) por el trigger
--        trg_incidencias_antes_insertar.
-- ---------------------------------------------------------------------
CREATE TABLE incidencias (
    id                  INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket              VARCHAR(15)       NOT NULL UNIQUE,
    titulo              VARCHAR(150)      NOT NULL CHECK (LENGTH(TRIM(titulo)) >= 5),
    descripcion         TEXT              NOT NULL CHECK (LENGTH(TRIM(descripcion)) >= 10),
    categoria_id        INTEGER           NOT NULL REFERENCES categorias(id),
    prioridad_id        SMALLINT          NOT NULL REFERENCES prioridades(id),
    equipo_id           INTEGER           NULL REFERENCES equipos(id),
    estado              estado_incidencia NOT NULL DEFAULT 'REGISTRADA',
    solicitante_id      INTEGER           NOT NULL REFERENCES usuarios(id),
    fecha_registro      TIMESTAMP         NOT NULL DEFAULT NOW(),
    fecha_clasificacion TIMESTAMP         NULL,
    fecha_cierre        TIMESTAMP         NULL,
    CONSTRAINT ck_incidencias_cierre CHECK ((estado = 'CERRADA') = (fecha_cierre IS NOT NULL))
);
CREATE INDEX ix_incidencias_estado      ON incidencias (estado);
CREATE INDEX ix_incidencias_solicitante ON incidencias (solicitante_id);
COMMENT ON TABLE incidencias IS 'Incidencias reportadas. Nace REGISTRADA; fecha_clasificacion marca la clasificación del coordinador.';

-- ---------------------------------------------------------------------
-- asignaciones: historial de responsables técnicos de cada incidencia.
--   tipo = ASIGNACION   -> la crea un coordinador (RF-04)
--   tipo = ESCALAMIENTO -> la crea el técnico que escala (RF-10)
--   tipo = REINTENTO    -> se crea al rechazar la solución (RF-08), para el
--                          mismo técnico; así cada intento tiene su propia
--                          asignación y su propia solución.
-- REGLA: como máximo UNA asignación vigente por incidencia (índice único
-- parcial ux_asignaciones_una_vigente).
-- ---------------------------------------------------------------------
CREATE TABLE asignaciones (
    id                    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incidencia_id         INTEGER     NOT NULL REFERENCES incidencias(id),
    tecnico_id            INTEGER     NOT NULL REFERENCES usuarios(id),
    asignado_por_id       INTEGER     NOT NULL REFERENCES usuarios(id),
    tipo                  VARCHAR(12) NOT NULL
                          CHECK (tipo IN ('ASIGNACION', 'ESCALAMIENTO', 'REINTENTO')),
    motivo                TEXT        NULL,
    fecha_asignacion      TIMESTAMP   NOT NULL DEFAULT NOW(),
    fecha_inicio_atencion TIMESTAMP   NULL,
    fecha_fin             TIMESTAMP   NULL,
    vigente               BOOLEAN     NOT NULL DEFAULT TRUE,
    CONSTRAINT uq_asignaciones_id_incidencia UNIQUE (id, incidencia_id),
    CONSTRAINT ck_asignaciones_vigencia CHECK (vigente = (fecha_fin IS NULL)),
    CONSTRAINT ck_asignaciones_motivo
        CHECK (tipo = 'ASIGNACION' OR LENGTH(TRIM(COALESCE(motivo, ''))) > 0)
);
CREATE UNIQUE INDEX ux_asignaciones_una_vigente ON asignaciones (incidencia_id) WHERE vigente;
CREATE INDEX ix_asignaciones_tecnico_vigente   ON asignaciones (tecnico_id)    WHERE vigente;
COMMENT ON TABLE asignaciones IS 'Asignaciones históricas de técnicos. Solo una vigente por incidencia; las anteriores se conservan.';

-- ---------------------------------------------------------------------
-- soluciones: cada intento de solución registrado por un técnico.
-- REGLA: una solución por asignación (UNIQUE asignacion_id). Al crearse una
-- nueva asignación, las soluciones viejas quedan ligadas a la suya.
-- La FK compuesta garantiza que la asignación pertenece a la misma incidencia.
-- ---------------------------------------------------------------------
CREATE TABLE soluciones (
    id                     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incidencia_id          INTEGER     NOT NULL REFERENCES incidencias(id),
    asignacion_id          INTEGER     NOT NULL,
    descripcion            TEXT        NOT NULL CHECK (LENGTH(TRIM(descripcion)) >= 10),
    fecha_registro         TIMESTAMP   NOT NULL DEFAULT NOW(),
    estado                 VARCHAR(10) NOT NULL DEFAULT 'PENDIENTE'
                           CHECK (estado IN ('PENDIENTE', 'ACEPTADA', 'RECHAZADA')),
    comentario_solicitante TEXT        NULL,
    fecha_decision         TIMESTAMP   NULL,
    CONSTRAINT uq_soluciones_asignacion UNIQUE (asignacion_id),
    CONSTRAINT fk_soluciones_asignacion FOREIGN KEY (asignacion_id, incidencia_id)
        REFERENCES asignaciones (id, incidencia_id),
    CONSTRAINT ck_soluciones_decision CHECK ((estado = 'PENDIENTE') = (fecha_decision IS NULL)),
    CONSTRAINT ck_soluciones_rechazo
        CHECK (estado <> 'RECHAZADA' OR LENGTH(TRIM(COALESCE(comentario_solicitante, ''))) > 0)
);
COMMENT ON TABLE soluciones IS 'Soluciones por asignación: PENDIENTE hasta que el solicitante dueño la ACEPTA o RECHAZA (una sola vez).';

-- ---------------------------------------------------------------------
-- historial: bitácora INMUTABLE de cada acción sobre una incidencia
-- (registro, clasificación, asignación, inicio de atención, solución,
-- confirmación, rechazo, reapertura, cierre). La escriben los triggers;
-- no admite UPDATE, DELETE ni TRUNCATE (RNF-04).
-- ---------------------------------------------------------------------
CREATE TABLE historial (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incidencia_id INTEGER     NOT NULL REFERENCES incidencias(id),
    accion        VARCHAR(30) NOT NULL CHECK (accion IN (
                      'REGISTRO', 'CLASIFICACION', 'ASIGNACION', 'ESCALAMIENTO',
                      'REINTENTO', 'FIN_ASIGNACION', 'INICIO_ATENCION',
                      'SOLUCION_REGISTRADA', 'SOLUCION_ACEPTADA', 'SOLUCION_RECHAZADA',
                      'CAMBIO_ESTADO')),
    actor_id      INTEGER     NOT NULL REFERENCES usuarios(id),
    detalle       TEXT        NOT NULL,
    fecha_hora    TIMESTAMP   NOT NULL DEFAULT CLOCK_TIMESTAMP()
);
CREATE INDEX ix_historial_incidencia ON historial (incidencia_id, id);
COMMENT ON TABLE historial IS 'Bitácora inmutable: quién hizo qué y cuándo sobre cada incidencia.';

-- ---------------------------------------------------------------------
-- transiciones: define qué cambio de estado puede hacer qué rol.
-- El trigger trg_incidencias_antes_actualizar rechaza cualquier cambio de
-- estado que no esté en esta tabla.
-- DECISIÓN DOCUMENTADA: la reapertura desde CERRADA SÍ se permite, pero
-- solo al COORDINADOR (CERRADA -> REABIERTA).
-- ---------------------------------------------------------------------
CREATE TABLE transiciones (
    id             SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    estado_origen  estado_incidencia NOT NULL,
    estado_destino estado_incidencia NOT NULL,
    rol_permitido  VARCHAR(20)       NOT NULL REFERENCES roles(nombre),
    evento         VARCHAR(60)       NOT NULL,
    CONSTRAINT uq_transiciones UNIQUE (estado_origen, estado_destino, rol_permitido),
    CONSTRAINT ck_transiciones_distintas CHECK (estado_origen <> estado_destino)
);
COMMENT ON TABLE transiciones IS 'Máquina de estados de la incidencia: transición permitida, rol que la dispara y evento.';


-- =====================================================================
-- 3. VISTAS
-- =====================================================================

-- v_roles_vigentes: roles efectivamente vigentes HOY de usuarios activos.
-- Es la ÚNICA definición de "rol vigente" que usan la aplicación y los triggers.
CREATE VIEW v_roles_vigentes AS
SELECT ru.usuario_id,
       r.nombre AS rol
  FROM rol_usuario ru
  JOIN roles       r ON r.id = ru.rol_id
  JOIN usuarios    u ON u.id = ru.usuario_id
 WHERE u.activo
   AND ru.activo
   AND ru.fecha_inicio <= CURRENT_DATE
   AND (ru.fecha_fin IS NULL OR ru.fecha_fin > CURRENT_DATE);

-- v_incidencias: incidencia + nombres de catálogo + técnico vigente.
-- Base de los listados de la aplicación.
CREATE VIEW v_incidencias AS
SELECT i.id,
       i.ticket,
       i.titulo,
       i.estado,
       i.fecha_registro,
       i.fecha_clasificacion,
       i.fecha_cierre,
       i.solicitante_id,
       us.nombre_completo     AS solicitante,
       i.categoria_id,
       c.nombre               AS categoria,
       i.prioridad_id,
       p.nombre               AS prioridad,
       p.nivel_orden,
       a.id                   AS asignacion_id,
       a.tecnico_id,
       ut.nombre_completo     AS tecnico,
       a.fecha_inicio_atencion
  FROM incidencias i
  JOIN usuarios    us ON us.id = i.solicitante_id
  JOIN categorias  c  ON c.id  = i.categoria_id
  JOIN prioridades p  ON p.id  = i.prioridad_id
  LEFT JOIN asignaciones a  ON a.incidencia_id = i.id AND a.vigente
  LEFT JOIN usuarios     ut ON ut.id = a.tecnico_id;


-- =====================================================================
-- 4. FUNCIONES DE APOYO
-- =====================================================================

-- fn_actor_actual: id del usuario autenticado. La aplicación lo fija al
-- inicio de CADA transacción con:
--     SELECT set_config('app.usuario_id', <id tomado de la sesión Flask>, true);
-- El valor sale siempre de la sesión del servidor, nunca de un formulario.
-- Además, cada regla vuelve a comprobar en la BD que ese usuario está activo
-- y tiene el rol vigente que la acción exige.
CREATE FUNCTION fn_actor_actual() RETURNS INTEGER
LANGUAGE plpgsql STABLE AS $$
DECLARE
    v_valor TEXT := NULLIF(current_setting('app.usuario_id', true), '');
BEGIN
    IF v_valor IS NULL THEN
        RAISE EXCEPTION 'Operación rechazada: no hay usuario autenticado en la transacción.';
    END IF;
    RETURN v_valor::INTEGER;
END;
$$;

-- fn_tiene_rol_vigente: TRUE si el usuario está activo y tiene ese rol vigente hoy.
CREATE FUNCTION fn_tiene_rol_vigente(p_usuario_id INTEGER, p_rol VARCHAR)
RETURNS BOOLEAN
LANGUAGE sql STABLE AS $$
    SELECT EXISTS (
        SELECT 1
          FROM v_roles_vigentes v
         WHERE v.usuario_id = p_usuario_id
           AND v.rol = p_rol
    );
$$;

-- fn_nombre_usuario: nombre para los textos del historial.
CREATE FUNCTION fn_nombre_usuario(p_usuario_id INTEGER) RETURNS VARCHAR
LANGUAGE sql STABLE AS $$
    SELECT u.nombre_completo FROM usuarios u WHERE u.id = p_usuario_id;
$$;

-- fn_registrar_historial: única puerta de escritura al historial.
CREATE FUNCTION fn_registrar_historial(p_incidencia_id INTEGER, p_accion VARCHAR, p_detalle TEXT)
RETURNS VOID
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO historial (incidencia_id, accion, actor_id, detalle)
    VALUES (p_incidencia_id, p_accion, fn_actor_actual(), p_detalle);
END;
$$;


-- =====================================================================
-- 5. TRIGGERS
-- =====================================================================

-- ---------------------------------------------------------------------
-- 5.1 Categorías sin ciclos: al insertar o cambiar padre_id se recorren
--     los ancestros del nuevo padre; si aparece la propia categoría, hay
--     ciclo (A -> B -> A, no solo padre = sí misma).
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_categorias_sin_ciclos() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.padre_id IS NULL THEN
        RETURN NEW;
    END IF;
    IF NEW.padre_id = NEW.id THEN
        RAISE EXCEPTION 'Una categoría no puede ser su propio padre.';
    END IF;
    IF EXISTS (
        WITH RECURSIVE ancestros (id, padre_id) AS (
            SELECT c.id, c.padre_id FROM categorias c WHERE c.id = NEW.padre_id
            UNION
            SELECT c.id, c.padre_id FROM categorias c JOIN ancestros a ON c.id = a.padre_id
        )
        SELECT 1 FROM ancestros WHERE ancestros.id = NEW.id
    ) THEN
        RAISE EXCEPTION 'Ciclo de categorías: la categoría % ya es ancestro de %.', NEW.id, NEW.padre_id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_categorias_sin_ciclos
    BEFORE INSERT OR UPDATE OF padre_id ON categorias
    FOR EACH ROW EXECUTE FUNCTION fn_categorias_sin_ciclos();

-- ---------------------------------------------------------------------
-- 5.2 Registro de incidencia (RF-01, RN-07, RN-08): solo el propio
--     solicitante con rol vigente; nace REGISTRADA; ticket automático.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_incidencias_antes_insertar() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_actor INTEGER := fn_actor_actual();
BEGIN
    IF v_actor <> NEW.solicitante_id THEN
        RAISE EXCEPTION 'Una incidencia solo puede registrarla el propio solicitante autenticado.';
    END IF;
    IF NOT fn_tiene_rol_vigente(NEW.solicitante_id, 'SOLICITANTE') THEN
        RAISE EXCEPTION 'El usuario no tiene el rol SOLICITANTE vigente.';
    END IF;
    IF NEW.estado <> 'REGISTRADA' THEN
        RAISE EXCEPTION 'Toda incidencia nace en estado REGISTRADA.';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM categorias c WHERE c.id = NEW.categoria_id AND c.activo) THEN
        RAISE EXCEPTION 'La categoría seleccionada no existe o está inactiva.';
    END IF;
    NEW.fecha_clasificacion := NULL;
    NEW.fecha_cierre        := NULL;
    -- RN-08: INC-0001, INC-0002, ... (crece a 5+ dígitos sin truncar)
    NEW.ticket := 'INC-' || LPAD(NEW.id::TEXT, GREATEST(4, LENGTH(NEW.id::TEXT)), '0');
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_incidencias_antes_insertar
    BEFORE INSERT ON incidencias
    FOR EACH ROW EXECUTE FUNCTION fn_incidencias_antes_insertar();

-- ---------------------------------------------------------------------
-- 5.3 Actualización de incidencia: clasificación (RN-03) y TRIGGER DE
--     ESTADOS. Todo cambio de estado debe existir en "transiciones" y lo
--     debe disparar un usuario con el rol permitido y vigente.
--     RN-01: solo el solicitante dueño confirma o rechaza.
--     RN-02: solo el técnico con asignación vigente resuelve.
--     RN-04: el cierre exige la solución ACEPTADA de la asignación VIGENTE
--            (una aceptación vieja no sirve para cerrar un reintento nuevo).
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_incidencias_antes_actualizar() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_actor INTEGER := fn_actor_actual();
    v_rol   VARCHAR(20);
BEGIN
    -- Campos que nunca cambian después del registro
    IF NEW.ticket         <> OLD.ticket
       OR NEW.solicitante_id <> OLD.solicitante_id
       OR NEW.fecha_registro <> OLD.fecha_registro
       OR NEW.titulo         <> OLD.titulo
       OR NEW.descripcion    <> OLD.descripcion THEN
        RAISE EXCEPTION 'El ticket, el solicitante, la fecha de registro, el título y la descripción no se pueden modificar.';
    END IF;

    -- Clasificación / priorización (RF-03, RN-03)
    IF NEW.categoria_id        IS DISTINCT FROM OLD.categoria_id
       OR NEW.prioridad_id     IS DISTINCT FROM OLD.prioridad_id
       OR NEW.equipo_id        IS DISTINCT FROM OLD.equipo_id
       OR NEW.fecha_clasificacion IS DISTINCT FROM OLD.fecha_clasificacion THEN
        IF NOT fn_tiene_rol_vigente(v_actor, 'COORDINADOR') THEN
            RAISE EXCEPTION 'Solo un coordinador activo con rol vigente puede clasificar o priorizar incidencias.';
        END IF;
        IF OLD.estado = 'CERRADA' THEN
            RAISE EXCEPTION 'No se puede reclasificar una incidencia CERRADA.';
        END IF;
        IF OLD.fecha_clasificacion IS NOT NULL AND NEW.fecha_clasificacion IS NULL THEN
            RAISE EXCEPTION 'Una incidencia clasificada no puede volver a "sin clasificar".';
        END IF;
        IF NEW.categoria_id IS DISTINCT FROM OLD.categoria_id
           AND NOT EXISTS (SELECT 1 FROM categorias c WHERE c.id = NEW.categoria_id AND c.activo) THEN
            RAISE EXCEPTION 'La categoría seleccionada no existe o está inactiva.';
        END IF;
    END IF;

    -- Cambio de estado: solo transiciones definidas en la tabla transiciones
    IF NEW.estado IS DISTINCT FROM OLD.estado THEN
        SELECT t.rol_permitido
          INTO v_rol
          FROM transiciones t
         WHERE t.estado_origen  = OLD.estado
           AND t.estado_destino = NEW.estado
           AND fn_tiene_rol_vigente(v_actor, t.rol_permitido)
         ORDER BY t.id
         LIMIT 1;

        IF v_rol IS NULL THEN
            IF EXISTS (SELECT 1 FROM transiciones t
                        WHERE t.estado_origen = OLD.estado AND t.estado_destino = NEW.estado) THEN
                RAISE EXCEPTION 'Su usuario no tiene un rol vigente autorizado para pasar la incidencia de % a %.',
                    OLD.estado, NEW.estado;
            ELSE
                RAISE EXCEPTION 'Transición de estado no permitida: % -> %.', OLD.estado, NEW.estado;
            END IF;
        END IF;

        -- RN-01
        IF v_rol = 'SOLICITANTE' AND v_actor <> NEW.solicitante_id THEN
            RAISE EXCEPTION 'Solo el solicitante dueño de la incidencia puede confirmar o rechazar la solución.';
        END IF;

        -- RN-02
        IF v_rol = 'TECNICO' AND NOT EXISTS (
               SELECT 1 FROM asignaciones a
                WHERE a.incidencia_id = NEW.id AND a.vigente AND a.tecnico_id = v_actor) THEN
            RAISE EXCEPTION 'Solo el técnico con la asignación vigente puede cambiar el estado de esta incidencia.';
        END IF;

        -- Una incidencia se asigna solo después de clasificarla
        IF OLD.estado = 'REGISTRADA' AND NEW.fecha_clasificacion IS NULL THEN
            RAISE EXCEPTION 'La incidencia debe clasificarse antes de asignarse.';
        END IF;

        -- EN_PROCESO y RESUELTA exigen un técnico responsable
        IF NEW.estado IN ('EN_PROCESO', 'RESUELTA') AND NOT EXISTS (
               SELECT 1 FROM asignaciones a WHERE a.incidencia_id = NEW.id AND a.vigente) THEN
            RAISE EXCEPTION 'El estado % exige una asignación vigente.', NEW.estado;
        END IF;

        -- RESUELTA exige una solución PENDIENTE de la asignación vigente
        IF NEW.estado = 'RESUELTA' AND NOT EXISTS (
               SELECT 1 FROM soluciones s
                 JOIN asignaciones a ON a.id = s.asignacion_id
                WHERE a.incidencia_id = NEW.id AND a.vigente AND s.estado = 'PENDIENTE') THEN
            RAISE EXCEPTION 'Para pasar a RESUELTA debe existir una solución pendiente de la asignación vigente.';
        END IF;

        -- RN-04: nadie cierra sin confirmación vigente
        IF NEW.estado = 'CERRADA' THEN
            IF NOT EXISTS (
                   SELECT 1 FROM soluciones s
                     JOIN asignaciones a ON a.id = s.asignacion_id
                    WHERE a.incidencia_id = NEW.id AND a.vigente AND s.estado = 'ACEPTADA') THEN
                RAISE EXCEPTION 'No se puede cerrar: la solución de la asignación vigente no ha sido aceptada por el solicitante.';
            END IF;
            NEW.fecha_cierre := NOW();
        ELSE
            NEW.fecha_cierre := NULL;
        END IF;

    ELSIF NEW.fecha_cierre IS DISTINCT FROM OLD.fecha_cierre THEN
        RAISE EXCEPTION 'La fecha de cierre la gestiona el sistema; no se modifica directamente.';
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_incidencias_antes_actualizar
    BEFORE UPDATE ON incidencias
    FOR EACH ROW EXECUTE FUNCTION fn_incidencias_antes_actualizar();

-- ---------------------------------------------------------------------
-- 5.4 Historial de incidencias: registro, clasificación y cada cambio de
--     estado (con el evento de la tabla transiciones). Si la aplicación
--     fijó app.detalle (p. ej. motivo de reapertura), se agrega al texto.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_incidencias_historial() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_evento  VARCHAR(60);
    v_detalle TEXT;
    v_extra   TEXT := NULLIF(current_setting('app.detalle', true), '');
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM fn_registrar_historial(NEW.id, 'REGISTRO',
            'Incidencia ' || NEW.ticket || ' registrada por ' || fn_nombre_usuario(NEW.solicitante_id));
        RETURN NEW;
    END IF;

    IF NEW.categoria_id        IS DISTINCT FROM OLD.categoria_id
       OR NEW.prioridad_id     IS DISTINCT FROM OLD.prioridad_id
       OR NEW.equipo_id        IS DISTINCT FROM OLD.equipo_id
       OR NEW.fecha_clasificacion IS DISTINCT FROM OLD.fecha_clasificacion THEN
        SELECT 'Clasificada como "' || c.nombre || '" con prioridad ' || p.nombre
          INTO v_detalle
          FROM categorias c, prioridades p
         WHERE c.id = NEW.categoria_id AND p.id = NEW.prioridad_id;
        PERFORM fn_registrar_historial(NEW.id, 'CLASIFICACION', v_detalle);
    END IF;

    IF NEW.estado IS DISTINCT FROM OLD.estado THEN
        SELECT t.evento INTO v_evento
          FROM transiciones t
         WHERE t.estado_origen = OLD.estado AND t.estado_destino = NEW.estado
         ORDER BY t.id
         LIMIT 1;
        v_detalle := COALESCE(v_evento, 'Cambio de estado') || ': ' || OLD.estado || ' -> ' || NEW.estado;
        IF v_extra IS NOT NULL THEN
            v_detalle := v_detalle || '. Motivo: ' || v_extra;
        END IF;
        PERFORM fn_registrar_historial(NEW.id, 'CAMBIO_ESTADO', v_detalle);
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_incidencias_historial
    AFTER INSERT OR UPDATE ON incidencias
    FOR EACH ROW EXECUTE FUNCTION fn_incidencias_historial();

-- ---------------------------------------------------------------------
-- 5.5 TRIGGER DE VALIDACIÓN DE ASIGNACIÓN (RF-04, RF-05, RF-08, RF-10).
--     Al insertar o actualizar una asignación VIGENTE se verifica que el
--     técnico existe, está activo y tiene rol TECNICO vigente.
--     CORRECCIÓN INC-03: cuando la actualización CIERRA la asignación
--     (vigente pasa a FALSE) NO se valida al técnico saliente: aunque esté
--     inactivo, su asignación debe poder cerrarse para reasignar.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_asignaciones_validar() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_actor       INTEGER := fn_actor_actual();
    v_estado      VARCHAR(12);
    v_solicitante INTEGER;
    v_ultimo_tec  INTEGER;
BEGIN
    SELECT i.estado, i.solicitante_id
      INTO v_estado, v_solicitante
      FROM incidencias i
     WHERE i.id = NEW.incidencia_id;

    IF TG_OP = 'UPDATE' THEN
        IF NEW.incidencia_id      <> OLD.incidencia_id
           OR NEW.tecnico_id       <> OLD.tecnico_id
           OR NEW.asignado_por_id  <> OLD.asignado_por_id
           OR NEW.tipo             <> OLD.tipo
           OR NEW.fecha_asignacion <> OLD.fecha_asignacion
           OR NEW.motivo IS DISTINCT FROM OLD.motivo THEN
            RAISE EXCEPTION 'Una asignación no cambia de incidencia, técnico, autor, tipo ni motivo: cree una nueva asignación.';
        END IF;
        IF NOT OLD.vigente THEN
            RAISE EXCEPTION 'La asignación % ya está cerrada y no puede modificarse.', OLD.id;
        END IF;

        -- Cierre (reasignación, escalamiento, rechazo o reapertura): INC-03
        IF NOT NEW.vigente THEN
            IF NOT (fn_tiene_rol_vigente(v_actor, 'COORDINADOR')
                    OR v_actor = OLD.tecnico_id
                    OR v_actor = v_solicitante) THEN
                RAISE EXCEPTION 'No tiene permiso para cerrar esta asignación.';
            END IF;
            NEW.fecha_fin := COALESCE(NEW.fecha_fin, NOW());
            RETURN NEW;
        END IF;

        -- Inicio de atención (RF-05): solo el técnico asignado y una sola vez
        IF NEW.fecha_inicio_atencion IS DISTINCT FROM OLD.fecha_inicio_atencion THEN
            IF OLD.fecha_inicio_atencion IS NOT NULL THEN
                RAISE EXCEPTION 'La atención de esta asignación ya fue iniciada.';
            END IF;
            IF v_actor <> NEW.tecnico_id THEN
                RAISE EXCEPTION 'Solo el técnico asignado puede iniciar la atención.';
            END IF;
        END IF;
    END IF;

    -- Asignación vigente (nueva o actualizada): el técnico debe ser válido
    IF NOT fn_tiene_rol_vigente(NEW.tecnico_id, 'TECNICO') THEN
        RAISE EXCEPTION 'El técnico % no existe, está inactivo o no tiene rol TECNICO vigente.', NEW.tecnico_id;
    END IF;

    IF TG_OP = 'INSERT' THEN
        IF NOT NEW.vigente THEN
            RAISE EXCEPTION 'Una asignación nueva debe registrarse como vigente.';
        END IF;
        IF v_estado = 'CERRADA' THEN
            RAISE EXCEPTION 'No se puede asignar una incidencia CERRADA; primero debe reabrirse.';
        END IF;
        IF NEW.asignado_por_id <> v_actor THEN
            RAISE EXCEPTION 'asignado_por_id debe ser el usuario autenticado.';
        END IF;
        NEW.fecha_fin             := NULL;
        NEW.fecha_inicio_atencion := NULL;

        IF NEW.tipo = 'ASIGNACION' THEN
            -- RN-03
            IF NOT fn_tiene_rol_vigente(v_actor, 'COORDINADOR') THEN
                RAISE EXCEPTION 'Solo un coordinador activo con rol vigente puede asignar técnicos.';
            END IF;
            IF v_estado = 'RESUELTA' THEN
                RAISE EXCEPTION 'No se puede reasignar mientras la solución espera la confirmación del solicitante.';
            END IF;

        ELSIF NEW.tipo = 'ESCALAMIENTO' THEN
            IF v_estado <> 'EN_PROCESO' THEN
                RAISE EXCEPTION 'Solo se puede escalar una incidencia EN_PROCESO.';
            END IF;
            SELECT a.tecnico_id INTO v_ultimo_tec
              FROM asignaciones a
             WHERE a.incidencia_id = NEW.incidencia_id
             ORDER BY a.id DESC
             LIMIT 1;
            IF v_ultimo_tec IS DISTINCT FROM v_actor OR NOT fn_tiene_rol_vigente(v_actor, 'TECNICO') THEN
                RAISE EXCEPTION 'Solo el técnico que tenía la asignación vigente puede escalar la incidencia.';
            END IF;
            IF NEW.tecnico_id = v_actor THEN
                RAISE EXCEPTION 'No puede escalar la incidencia a sí mismo.';
            END IF;

        ELSIF NEW.tipo = 'REINTENTO' THEN
            IF v_actor <> v_solicitante THEN
                RAISE EXCEPTION 'Solo el solicitante dueño genera un reintento al rechazar la solución.';
            END IF;
            IF v_estado <> 'RESUELTA' THEN
                RAISE EXCEPTION 'Un reintento solo se crea al rechazar una solución (incidencia RESUELTA).';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_asignaciones_validar
    BEFORE INSERT OR UPDATE ON asignaciones
    FOR EACH ROW EXECUTE FUNCTION fn_asignaciones_validar();

-- ---------------------------------------------------------------------
-- 5.6 Historial de asignaciones
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_asignaciones_historial() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM fn_registrar_historial(NEW.incidencia_id, NEW.tipo,
            CASE NEW.tipo
                WHEN 'ASIGNACION'   THEN 'Asignada al técnico ' || fn_nombre_usuario(NEW.tecnico_id)
                WHEN 'ESCALAMIENTO' THEN 'Escalada al técnico ' || fn_nombre_usuario(NEW.tecnico_id)
                                         || '. Motivo: ' || NEW.motivo
                ELSE 'Nuevo intento asignado a ' || fn_nombre_usuario(NEW.tecnico_id)
                     || ' tras el rechazo de la solución'
            END);
    ELSIF OLD.vigente AND NOT NEW.vigente THEN
        PERFORM fn_registrar_historial(NEW.incidencia_id, 'FIN_ASIGNACION',
            'Finaliza la asignación de ' || fn_nombre_usuario(NEW.tecnico_id));
    ELSIF OLD.fecha_inicio_atencion IS NULL AND NEW.fecha_inicio_atencion IS NOT NULL THEN
        PERFORM fn_registrar_historial(NEW.incidencia_id, 'INICIO_ATENCION',
            fn_nombre_usuario(NEW.tecnico_id) || ' inició la atención');
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_asignaciones_historial
    AFTER INSERT OR UPDATE ON asignaciones
    FOR EACH ROW EXECUTE FUNCTION fn_asignaciones_historial();

-- ---------------------------------------------------------------------
-- 5.7 Validación de soluciones (RF-06, RF-07, RF-08)
--     INSERT: solo el técnico con la asignación vigente, incidencia EN_PROCESO.
--     UPDATE: CONFIRMACIÓN ÚNICA — una solución PENDIENTE se decide una
--             sola vez y solo la decide el solicitante dueño (RN-01).
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_soluciones_validar() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
DECLARE
    v_actor       INTEGER := fn_actor_actual();
    v_tecnico     INTEGER;
    v_vigente     BOOLEAN;
    v_estado      VARCHAR(12);
    v_solicitante INTEGER;
BEGIN
    SELECT a.tecnico_id, a.vigente
      INTO v_tecnico, v_vigente
      FROM asignaciones a
     WHERE a.id = NEW.asignacion_id;

    SELECT i.estado, i.solicitante_id
      INTO v_estado, v_solicitante
      FROM incidencias i
     WHERE i.id = NEW.incidencia_id;

    IF TG_OP = 'INSERT' THEN
        IF v_vigente IS DISTINCT FROM TRUE THEN
            RAISE EXCEPTION 'La solución debe registrarse sobre la asignación vigente de la incidencia.';
        END IF;
        -- RN-02
        IF v_actor <> v_tecnico OR NOT fn_tiene_rol_vigente(v_actor, 'TECNICO') THEN
            RAISE EXCEPTION 'Solo el técnico con la asignación vigente puede registrar la solución.';
        END IF;
        IF v_estado <> 'EN_PROCESO' THEN
            RAISE EXCEPTION 'Solo se registra una solución cuando la incidencia está EN_PROCESO (estado actual: %).', v_estado;
        END IF;
        IF NEW.estado <> 'PENDIENTE' THEN
            RAISE EXCEPTION 'Una solución nueva siempre nace PENDIENTE.';
        END IF;
        NEW.comentario_solicitante := NULL;
        NEW.fecha_decision         := NULL;
        RETURN NEW;
    END IF;

    -- UPDATE
    IF NEW.incidencia_id     <> OLD.incidencia_id
       OR NEW.asignacion_id  <> OLD.asignacion_id
       OR NEW.descripcion    <> OLD.descripcion
       OR NEW.fecha_registro <> OLD.fecha_registro THEN
        RAISE EXCEPTION 'El contenido de una solución registrada no se puede modificar.';
    END IF;

    IF NEW.estado = OLD.estado THEN
        IF NEW.comentario_solicitante IS DISTINCT FROM OLD.comentario_solicitante
           OR NEW.fecha_decision IS DISTINCT FROM OLD.fecha_decision THEN
            RAISE EXCEPTION 'La decisión sobre una solución no se puede editar.';
        END IF;
        RETURN NEW;
    END IF;

    -- Confirmación única
    IF OLD.estado <> 'PENDIENTE' THEN
        RAISE EXCEPTION 'Esta solución ya fue % y no puede decidirse otra vez.', LOWER(OLD.estado);
    END IF;
    -- RN-01
    IF v_actor <> v_solicitante OR NOT fn_tiene_rol_vigente(v_actor, 'SOLICITANTE') THEN
        RAISE EXCEPTION 'Solo el solicitante dueño de la incidencia puede aceptar o rechazar la solución.';
    END IF;
    IF v_vigente IS DISTINCT FROM TRUE OR v_estado <> 'RESUELTA' THEN
        RAISE EXCEPTION 'La solución solo se decide con la incidencia RESUELTA y la asignación vigente.';
    END IF;

    NEW.fecha_decision := NOW();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_soluciones_validar
    BEFORE INSERT OR UPDATE ON soluciones
    FOR EACH ROW EXECUTE FUNCTION fn_soluciones_validar();

-- ---------------------------------------------------------------------
-- 5.8 Historial de soluciones
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_soluciones_historial() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM fn_registrar_historial(NEW.incidencia_id, 'SOLUCION_REGISTRADA',
            fn_nombre_usuario(fn_actor_actual()) || ' registró la solución: ' || NEW.descripcion);
    ELSIF NEW.estado <> OLD.estado THEN
        IF NEW.estado = 'ACEPTADA' THEN
            PERFORM fn_registrar_historial(NEW.incidencia_id, 'SOLUCION_ACEPTADA',
                'El solicitante aceptó la solución');
        ELSE
            PERFORM fn_registrar_historial(NEW.incidencia_id, 'SOLUCION_RECHAZADA',
                'Usuario rechazó solución: ' || NEW.comentario_solicitante);
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_soluciones_historial
    AFTER INSERT OR UPDATE ON soluciones
    FOR EACH ROW EXECUTE FUNCTION fn_soluciones_historial();

-- ---------------------------------------------------------------------
-- 5.9 Historial inmutable (RNF-04)
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_historial_inmutable() RETURNS TRIGGER
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'El historial es inmutable: no se permite % sobre la tabla historial.', TG_OP;
    RETURN NULL;
END;
$$;

CREATE TRIGGER trg_historial_inmutable
    BEFORE UPDATE OR DELETE ON historial
    FOR EACH ROW EXECUTE FUNCTION fn_historial_inmutable();

CREATE TRIGGER trg_historial_sin_truncate
    BEFORE TRUNCATE ON historial
    FOR EACH STATEMENT EXECUTE FUNCTION fn_historial_inmutable();


-- =====================================================================
-- 6. DATOS SEMILLA
-- =====================================================================

-- 6.1 Roles
INSERT INTO roles (nombre, descripcion) VALUES
    ('SOLICITANTE', 'Reporta incidencias, consulta su estado y confirma o rechaza la solución.'),
    ('TECNICO',     'Atiende las incidencias asignadas, registra la solución y puede escalar.'),
    ('COORDINADOR', 'Clasifica, prioriza y asigna incidencias, genera reportes y puede reabrir cerradas.');

-- 6.2 Transiciones permitidas (máquina de estados)
INSERT INTO transiciones (estado_origen, estado_destino, rol_permitido, evento) VALUES
    ('REGISTRADA', 'EN_PROCESO', 'COORDINADOR', 'Asignación de técnico'),
    ('EN_PROCESO', 'RESUELTA',   'TECNICO',     'Registro de solución'),
    ('RESUELTA',   'CERRADA',    'SOLICITANTE', 'Confirmación de solución'),
    ('RESUELTA',   'EN_PROCESO', 'SOLICITANTE', 'Rechazo de solución'),
    ('RESUELTA',   'REABIERTA',  'SOLICITANTE', 'Rechazo de solución sin técnico vigente'),
    ('CERRADA',    'REABIERTA',  'COORDINADOR', 'Reapertura'),
    ('REABIERTA',  'EN_PROCESO', 'COORDINADOR', 'Reasignación de técnico');

-- 6.3 Usuarios de prueba
--     Contraseña de TODOS los usuarios demo:  Demo2026!
--     Se guarda como hash bcrypt generado aquí mismo con pgcrypto
--     (crypt + gen_salt('bf', 12)); en la tabla no queda texto plano.
INSERT INTO usuarios (nombre_completo, email, password_hash, activo) VALUES
    ('Carla Mendoza Ríos',  'coordinador@demo.com',      crypt('Demo2026!', gen_salt('bf', 12)), TRUE),
    ('Luis Paredes Soto',   'tecnico1@demo.com',         crypt('Demo2026!', gen_salt('bf', 12)), TRUE),
    ('Rosa Quispe Huamán',  'tecnico2@demo.com',         crypt('Demo2026!', gen_salt('bf', 12)), TRUE),
    ('Mario Salazar Vega',  'usuario@demo.com',          crypt('Demo2026!', gen_salt('bf', 12)), TRUE),
    ('Ana Torres Lozano',   'usuario2@demo.com',         crypt('Demo2026!', gen_salt('bf', 12)), TRUE),
    ('Pedro Ramos Castillo','mixto@demo.com',            crypt('Demo2026!', gen_salt('bf', 12)), TRUE),
    ('Jorge Vega Medina',   'tecnico.inactivo@demo.com', crypt('Demo2026!', gen_salt('bf', 12)), FALSE);

-- 6.4 Roles con vigencia
--     - tecnico2 tuvo el rol COORDINADOR el año pasado (vencido -> NO puede asignar).
--     - mixto@demo.com tiene DOS roles vigentes (al iniciar sesión elige uno).
--     - tecnico.inactivo tiene rol TECNICO, pero su usuario está inactivo.
INSERT INTO rol_usuario (usuario_id, rol_id, fecha_inicio, fecha_fin, activo)
SELECT u.id, r.id, x.fecha_inicio, x.fecha_fin, TRUE
  FROM (VALUES
        ('coordinador@demo.com',      'COORDINADOR', CURRENT_DATE - 30,  NULL::DATE),
        ('tecnico1@demo.com',         'TECNICO',     CURRENT_DATE - 30,  NULL::DATE),
        ('tecnico2@demo.com',         'TECNICO',     CURRENT_DATE - 30,  NULL::DATE),
        ('tecnico2@demo.com',         'COORDINADOR', CURRENT_DATE - 400, CURRENT_DATE - 35),
        ('usuario@demo.com',          'SOLICITANTE', CURRENT_DATE - 30,  NULL::DATE),
        ('usuario2@demo.com',         'SOLICITANTE', CURRENT_DATE - 30,  NULL::DATE),
        ('mixto@demo.com',            'TECNICO',     CURRENT_DATE - 30,  NULL::DATE),
        ('mixto@demo.com',            'SOLICITANTE', CURRENT_DATE - 30,  NULL::DATE),
        ('tecnico.inactivo@demo.com', 'TECNICO',     CURRENT_DATE - 30,  NULL::DATE)
       ) AS x (email, rol, fecha_inicio, fecha_fin)
  JOIN usuarios u ON u.email  = x.email
  JOIN roles    r ON r.nombre = x.rol;

-- 6.5 Ubicaciones y equipos
INSERT INTO ubicaciones (nombre) VALUES
    ('Sede Central - Piso 1'),
    ('Sede Central - Piso 2'),
    ('Almacén');

INSERT INTO equipos (nombre, ubicacion_id)
SELECT x.nombre, ub.id
  FROM (VALUES
        ('PC-ADM-01',      'Sede Central - Piso 1'),
        ('IMP-PISO1',      'Sede Central - Piso 1'),
        ('LAPTOP-CONT-03', 'Sede Central - Piso 2'),
        ('PC-ALM-02',      'Almacén')
       ) AS x (nombre, ubicacion)
  JOIN ubicaciones ub ON ub.nombre = x.ubicacion;

-- 6.6 Categorías (primero raíces, luego hijas)
INSERT INTO categorias (nombre, padre_id) VALUES
    ('Hardware', NULL),
    ('Software', NULL),
    ('Redes', NULL),
    ('Accesos y cuentas', NULL);

INSERT INTO categorias (nombre, padre_id)
SELECT x.hija, c.id
  FROM (VALUES
        ('Impresoras',             'Hardware'),
        ('Computadoras',           'Hardware'),
        ('Correo electrónico',     'Software'),
        ('Ofimática',              'Software'),
        ('Internet / WiFi',        'Redes'),
        ('Restablecer contraseña', 'Accesos y cuentas')
       ) AS x (hija, padre)
  JOIN categorias c ON c.nombre = x.padre;

-- 6.7 Prioridades
INSERT INTO prioridades (nombre, nivel_orden, sla_horas) VALUES
    ('Baja',  1, 72),
    ('Media', 2, 24),
    ('Alta',  3, 4);

-- 6.8 Incidencias de ejemplo. Se crean recorriendo el flujo REAL (cada paso
--     con su actor), de modo que los triggers validan cada transición y el
--     historial queda completo. Si alguna regla fallara, el script entero
--     se deshace.
DO $$
DECLARE
    v_coord  INTEGER;  v_tec1 INTEGER;  v_tec2 INTEGER;
    v_usr    INTEGER;  v_usr2 INTEGER;
    v_inc    INTEGER;  v_asig INTEGER;
    c_impresoras INTEGER;  c_computadoras INTEGER;  c_correo INTEGER;
    c_wifi       INTEGER;  c_ofimatica    INTEGER;  c_password INTEGER;
    p_baja SMALLINT;  p_media SMALLINT;  p_alta SMALLINT;
BEGIN
    SELECT id INTO v_coord FROM usuarios WHERE email = 'coordinador@demo.com';
    SELECT id INTO v_tec1  FROM usuarios WHERE email = 'tecnico1@demo.com';
    SELECT id INTO v_tec2  FROM usuarios WHERE email = 'tecnico2@demo.com';
    SELECT id INTO v_usr   FROM usuarios WHERE email = 'usuario@demo.com';
    SELECT id INTO v_usr2  FROM usuarios WHERE email = 'usuario2@demo.com';

    SELECT id INTO c_impresoras   FROM categorias WHERE nombre = 'Impresoras';
    SELECT id INTO c_computadoras FROM categorias WHERE nombre = 'Computadoras';
    SELECT id INTO c_correo       FROM categorias WHERE nombre = 'Correo electrónico';
    SELECT id INTO c_wifi         FROM categorias WHERE nombre = 'Internet / WiFi';
    SELECT id INTO c_ofimatica    FROM categorias WHERE nombre = 'Ofimática';
    SELECT id INTO c_password     FROM categorias WHERE nombre = 'Restablecer contraseña';

    SELECT id INTO p_baja  FROM prioridades WHERE nombre = 'Baja';
    SELECT id INTO p_media FROM prioridades WHERE nombre = 'Media';
    SELECT id INTO p_alta  FROM prioridades WHERE nombre = 'Alta';

    -- INC-0001: recién REGISTRADA, sin clasificar ni asignar (RN-07)
    PERFORM set_config('app.usuario_id', v_usr::TEXT, true);
    INSERT INTO incidencias (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
    VALUES ('La impresora del piso 1 no imprime',
            'Desde esta mañana la impresora muestra "atasco de papel", pero no hay ninguna hoja atascada.',
            c_impresoras, p_media, (SELECT id FROM equipos WHERE nombre = 'IMP-PISO1'), v_usr);

    -- INC-0002: clasificada por la coordinadora, pendiente de asignar
    PERFORM set_config('app.usuario_id', v_usr2::TEXT, true);
    INSERT INTO incidencias (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
    VALUES ('No puedo entrar a mi correo',
            'Al iniciar sesión en el correo institucional aparece "contraseña incorrecta" aunque la acabo de cambiar.',
            c_correo, p_media, NULL, v_usr2)
    RETURNING id INTO v_inc;
    PERFORM set_config('app.usuario_id', v_coord::TEXT, true);
    UPDATE incidencias
       SET categoria_id = c_password, prioridad_id = p_alta, fecha_clasificacion = NOW()
     WHERE id = v_inc;

    -- INC-0003: EN_PROCESO, asignada a técnico 1, atención iniciada
    PERFORM set_config('app.usuario_id', v_usr::TEXT, true);
    INSERT INTO incidencias (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
    VALUES ('La PC de administración está muy lenta',
            'La computadora tarda más de diez minutos en encender y los programas se congelan.',
            c_computadoras, p_baja, (SELECT id FROM equipos WHERE nombre = 'PC-ADM-01'), v_usr)
    RETURNING id INTO v_inc;
    PERFORM set_config('app.usuario_id', v_coord::TEXT, true);
    UPDATE incidencias SET prioridad_id = p_media, fecha_clasificacion = NOW() WHERE id = v_inc;
    INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
    VALUES (v_inc, v_tec1, v_coord, 'ASIGNACION')
    RETURNING id INTO v_asig;
    UPDATE incidencias SET estado = 'EN_PROCESO' WHERE id = v_inc;
    PERFORM set_config('app.usuario_id', v_tec1::TEXT, true);
    UPDATE asignaciones SET fecha_inicio_atencion = NOW() WHERE id = v_asig;

    -- INC-0004: RESUELTA, esperando que usuario@demo.com acepte o rechace
    PERFORM set_config('app.usuario_id', v_usr::TEXT, true);
    INSERT INTO incidencias (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
    VALUES ('El WiFi se desconecta cada rato',
            'En el segundo piso la red inalámbrica se cae cada quince minutos aproximadamente.',
            c_wifi, p_media, (SELECT id FROM equipos WHERE nombre = 'LAPTOP-CONT-03'), v_usr)
    RETURNING id INTO v_inc;
    PERFORM set_config('app.usuario_id', v_coord::TEXT, true);
    UPDATE incidencias SET fecha_clasificacion = NOW() WHERE id = v_inc;
    INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
    VALUES (v_inc, v_tec1, v_coord, 'ASIGNACION')
    RETURNING id INTO v_asig;
    UPDATE incidencias SET estado = 'EN_PROCESO' WHERE id = v_inc;
    PERFORM set_config('app.usuario_id', v_tec1::TEXT, true);
    UPDATE asignaciones SET fecha_inicio_atencion = NOW() WHERE id = v_asig;
    INSERT INTO soluciones (incidencia_id, asignacion_id, descripcion)
    VALUES (v_inc, v_asig, 'Se actualizó el firmware del punto de acceso del piso 2 y se cambió al canal 6.');
    UPDATE incidencias SET estado = 'RESUELTA' WHERE id = v_inc;

    -- INC-0005: ciclo completo con aceptación -> CERRADA
    PERFORM set_config('app.usuario_id', v_usr2::TEXT, true);
    INSERT INTO incidencias (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
    VALUES ('Olvidé la contraseña del sistema contable',
            'Necesito restablecer mi contraseña del sistema contable para cerrar el mes.',
            c_password, p_alta, NULL, v_usr2)
    RETURNING id INTO v_inc;
    PERFORM set_config('app.usuario_id', v_coord::TEXT, true);
    UPDATE incidencias SET fecha_clasificacion = NOW() WHERE id = v_inc;
    INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
    VALUES (v_inc, v_tec2, v_coord, 'ASIGNACION')
    RETURNING id INTO v_asig;
    UPDATE incidencias SET estado = 'EN_PROCESO' WHERE id = v_inc;
    PERFORM set_config('app.usuario_id', v_tec2::TEXT, true);
    UPDATE asignaciones SET fecha_inicio_atencion = NOW() WHERE id = v_asig;
    INSERT INTO soluciones (incidencia_id, asignacion_id, descripcion)
    VALUES (v_inc, v_asig, 'Se restableció la contraseña y se envió una clave temporal al usuario.');
    UPDATE incidencias SET estado = 'RESUELTA' WHERE id = v_inc;
    PERFORM set_config('app.usuario_id', v_usr2::TEXT, true);
    UPDATE soluciones SET estado = 'ACEPTADA' WHERE asignacion_id = v_asig;
    UPDATE incidencias SET estado = 'CERRADA' WHERE id = v_inc;

    -- INC-0006: rechazo -> reintento del mismo técnico -> aceptación -> CERRADA
    PERFORM set_config('app.usuario_id', v_usr::TEXT, true);
    INSERT INTO incidencias (titulo, descripcion, categoria_id, prioridad_id, equipo_id, solicitante_id)
    VALUES ('Excel se cierra al abrir archivos grandes',
            'Cada vez que abro el reporte mensual (más de 20 MB) Excel se cierra sin mostrar ningún mensaje.',
            c_ofimatica, p_media, (SELECT id FROM equipos WHERE nombre = 'PC-ADM-01'), v_usr)
    RETURNING id INTO v_inc;
    PERFORM set_config('app.usuario_id', v_coord::TEXT, true);
    UPDATE incidencias SET fecha_clasificacion = NOW() WHERE id = v_inc;
    INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo)
    VALUES (v_inc, v_tec2, v_coord, 'ASIGNACION')
    RETURNING id INTO v_asig;
    UPDATE incidencias SET estado = 'EN_PROCESO' WHERE id = v_inc;
    PERFORM set_config('app.usuario_id', v_tec2::TEXT, true);
    INSERT INTO soluciones (incidencia_id, asignacion_id, descripcion)
    VALUES (v_inc, v_asig, 'Se reparó la instalación de Microsoft Office desde el panel de control.');
    UPDATE incidencias SET estado = 'RESUELTA' WHERE id = v_inc;
    -- el solicitante rechaza: se cierra la asignación y nace un REINTENTO
    PERFORM set_config('app.usuario_id', v_usr::TEXT, true);
    UPDATE soluciones
       SET estado = 'RECHAZADA',
           comentario_solicitante = 'Excel se sigue cerrando con el mismo archivo.'
     WHERE asignacion_id = v_asig;
    UPDATE asignaciones SET vigente = FALSE, fecha_fin = NOW() WHERE id = v_asig;
    INSERT INTO asignaciones (incidencia_id, tecnico_id, asignado_por_id, tipo, motivo)
    VALUES (v_inc, v_tec2, v_usr, 'REINTENTO', 'Excel se sigue cerrando con el mismo archivo.')
    RETURNING id INTO v_asig;
    UPDATE incidencias SET estado = 'EN_PROCESO' WHERE id = v_inc;
    -- segundo intento del técnico 2
    PERFORM set_config('app.usuario_id', v_tec2::TEXT, true);
    INSERT INTO soluciones (incidencia_id, asignacion_id, descripcion)
    VALUES (v_inc, v_asig, 'Se instaló Office de 64 bits, que abre archivos grandes sin cerrarse.');
    UPDATE incidencias SET estado = 'RESUELTA' WHERE id = v_inc;
    PERFORM set_config('app.usuario_id', v_usr::TEXT, true);
    UPDATE soluciones SET estado = 'ACEPTADA' WHERE asignacion_id = v_asig;
    UPDATE incidencias SET estado = 'CERRADA' WHERE id = v_inc;

    -- se limpia el actor para no dejarlo fijado en la sesión
    PERFORM set_config('app.usuario_id', '', true);
END;
$$;

COMMIT;

-- =====================================================================
-- Fin del script. Verificación rápida sugerida (opcional):
--   SELECT ticket, estado FROM incidencias ORDER BY id;
--   SELECT * FROM historial ORDER BY id;
-- =====================================================================
