-- ==============================================================
-- Dreamco POP — Schema de base de datos (Supabase / PostgreSQL)
-- ==============================================================
-- Se ejecuta una sola vez en el SQL Editor de Supabase.
-- Crea las 5 tablas que necesita el sistema de auth.
-- Es idempotente: si ya existen, no las rompe.
-- ==============================================================

-- Extensión para UUIDs
CREATE EXTENSION IF NOT EXISTS pgcrypto;


-- --------------------------------------------------------------
-- 1. whitelist
-- Pre-aprobacion del admin. El registro solo se permite si el
-- mail ya esta aca. El nombre + telefono sugeridos son opcionales
-- (si el user los sobrescribe al registrarse, se respeta lo suyo).
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS whitelist (
    mail TEXT PRIMARY KEY,
    nombre_sugerido TEXT DEFAULT '',
    telefono_sugerido TEXT DEFAULT '',
    admin BOOLEAN DEFAULT false,
    canales JSONB DEFAULT '[]'::jsonb,
    notas TEXT DEFAULT '',
    agregado_en TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE whitelist
    ADD COLUMN IF NOT EXISTS depositos_operador JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE whitelist
    ADD COLUMN IF NOT EXISTS tipos JSONB NOT NULL DEFAULT '[]'::jsonb;


-- --------------------------------------------------------------
-- 2. users
-- Usuarios registrados con credenciales.
-- password_hash es bcrypt (nunca plaintext).
-- verified = true solo cuando el OTP fue validado.
-- Los datos de admin/canales se copian desde whitelist al
-- registrarse — la whitelist es la fuente de verdad.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mail TEXT UNIQUE NOT NULL,
    nombre TEXT NOT NULL DEFAULT '',
    telefono TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    admin BOOLEAN DEFAULT false,
    canales JSONB DEFAULT '[]'::jsonb,
    verified BOOLEAN DEFAULT false,
    registrado_en TIMESTAMPTZ DEFAULT NOW(),
    ultimo_login TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS users_mail_lower_idx ON users (lower(mail));

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS depositos_operador JSONB NOT NULL DEFAULT '[]'::jsonb;


-- --------------------------------------------------------------
-- 3. otp_codes
-- Codigos de 6 digitos para verificar mail en registro.
-- Expiran en 15 min. Hasta 3 intentos por codigo.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS otp_codes (
    id SERIAL PRIMARY KEY,
    mail TEXT NOT NULL,
    codigo TEXT NOT NULL,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    expira_en TIMESTAMPTZ NOT NULL,
    usado BOOLEAN DEFAULT false,
    intentos INT DEFAULT 0
);

CREATE INDEX IF NOT EXISTS otp_mail_activo_idx ON otp_codes (lower(mail)) WHERE usado = false;


-- --------------------------------------------------------------
-- 4. password_resets
-- Tokens de 32 bytes urlsafe para links de recupero.
-- Expiran en 1 hora, unico uso.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS password_resets (
    token TEXT PRIMARY KEY,
    mail TEXT NOT NULL,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    expira_en TIMESTAMPTZ NOT NULL,
    usado BOOLEAN DEFAULT false
);

CREATE INDEX IF NOT EXISTS password_resets_mail_idx ON password_resets (lower(mail));


-- --------------------------------------------------------------
-- 5. login_attempts
-- Rate limiting: maximo 5 intentos fallidos por mail en 15 min.
-- Se limpian periódicamente (o se dejan para auditoría).
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS login_attempts (
    id SERIAL PRIMARY KEY,
    mail TEXT NOT NULL,
    ip TEXT DEFAULT '',
    exito BOOLEAN NOT NULL,
    fecha TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS login_attempts_mail_fecha_idx ON login_attempts (lower(mail), fecha);


-- --------------------------------------------------------------
-- 6. pedido_counters
-- Contador atomico por fecha para generar numero_pedido.
-- Evita duplicados por concurrencia: cada pedido reserva su numero
-- con INSERT ... ON CONFLICT ... DO UPDATE ... RETURNING.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pedido_counters (
    fecha TEXT PRIMARY KEY,                           -- "YYYYMMDD"
    ultimo INT NOT NULL DEFAULT 0,
    actualizado_en TIMESTAMPTZ DEFAULT NOW()
);


-- ==============================================================
-- SEED inicial: whitelist con los 3 admins actuales
-- ==============================================================
-- Inserta los mails actuales de usuarios.json como admin en la
-- whitelist. Cuando Javier (u otros) se registre con cualquiera
-- de estos mails, queda automaticamente como admin.
-- ON CONFLICT DO NOTHING para no romper si ya existen.
-- ==============================================================

INSERT INTO whitelist (mail, nombre_sugerido, admin, canales, notas) VALUES
    ('jfensterseifer@gmail.com',       'Javier Fensterseifer',         true, '[]'::jsonb, 'Admin principal del sistema.'),
    ('jfensterseifer@outlook.com',     'Javier Fensterseifer (Outlook)', true, '[]'::jsonb, 'Backup — mismo Javier en su outlook.'),
    ('jfensterseifer@dreamco.com.ar',  'Javier Fensterseifer (Dreamco)', true, '[]'::jsonb, 'Backup — mismo Javier en su mail corporativo.')
ON CONFLICT (mail) DO NOTHING;


-- --------------------------------------------------------------
-- 7. pedidos
-- Persistencia de pedidos (reemplaza a data/pedidos/*.json que
-- se pierde en cada redeploy de Render).
-- El JSON en disco se mantiene como backup redundante, pero la
-- fuente de verdad vive aca.
-- estado: 'pendiente' | 'aprobado' | 'rechazado' | 'editado'
-- prefijo_evento: 'P' (nuevo) | 'E' (edicion de otro pedido)
-- items: array JSONB con la forma [{c,d,m,t,e,qty}, ...]
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS pedidos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pedido_id TEXT UNIQUE NOT NULL,                  -- nombre de archivo (ex "20260422_065021_COTO_MORENO")
    numero_pedido TEXT UNIQUE NOT NULL,              -- "YYYYMMDD-NNN"
    cliente TEXT NOT NULL DEFAULT '',                -- PDV / destinatario
    notas TEXT DEFAULT '',
    direccion TEXT DEFAULT '',
    contacto_nombre TEXT DEFAULT '',
    contacto_tel TEXT DEFAULT '',
    dias_entrega TEXT DEFAULT '',
    franja_desde TEXT DEFAULT '',
    franja_hasta TEXT DEFAULT '',
    solicitante_mail TEXT DEFAULT '',
    solicitante_nombre TEXT DEFAULT '',
    solicitante_tel TEXT DEFAULT '',
    solicitante_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    editado_de TEXT DEFAULT '',                      -- numero_pedido original si es edicion
    prefijo_evento TEXT DEFAULT 'P',
    items JSONB NOT NULL DEFAULT '[]'::jsonb,
    total_unidades INT NOT NULL DEFAULT 0,
    total_items INT NOT NULL DEFAULT 0,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    estado_mensaje TEXT DEFAULT '',                  -- motivo de rechazo / mensaje de aprobacion
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    aprobado_en TIMESTAMPTZ,
    rechazado_en TIMESTAMPTZ,
    editado_en TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS pedidos_numero_unique_idx ON pedidos (numero_pedido);
CREATE INDEX IF NOT EXISTS pedidos_estado_idx ON pedidos (estado);
CREATE INDEX IF NOT EXISTS pedidos_creado_idx ON pedidos (creado_en DESC);
CREATE INDEX IF NOT EXISTS pedidos_solicitante_idx ON pedidos (lower(solicitante_mail));
CREATE INDEX IF NOT EXISTS pedidos_cliente_idx ON pedidos (lower(cliente));

ALTER TABLE pedidos
    ADD COLUMN IF NOT EXISTS cliente_id INT NOT NULL DEFAULT 2,
    ADD COLUMN IF NOT EXISTS deposito_id INT NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS reserva_estado TEXT NOT NULL DEFAULT 'sin_reserva';

-- Fase 6K-C: ampliar el CHECK para aceptar reserva_estado='consumido' (despacho).
-- Idempotente: si la version vieja del CHECK existe, la dropea y agrega la nueva.
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS pedidos_reserva_estado_check;
ALTER TABLE pedidos ADD CONSTRAINT pedidos_reserva_estado_check
    CHECK (reserva_estado IN ('sin_reserva', 'reservado', 'liberado', 'consumido'));

-- Fase 6K-C: nueva columna despachado_en para auditar el momento del despacho fisico.
ALTER TABLE pedidos
    ADD COLUMN IF NOT EXISTS despachado_en TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS despachado_por TEXT DEFAULT '';

CREATE INDEX IF NOT EXISTS pedidos_cliente_deposito_idx
    ON pedidos (cliente_id, deposito_id, creado_en DESC);

CREATE INDEX IF NOT EXISTS pedidos_reserva_estado_idx
    ON pedidos (reserva_estado);


-- --------------------------------------------------------------
-- 8. audit_log
-- Registro append-only de eventos relevantes del sistema.
-- No debe guardar secretos, tokens, OTPs, cookies, passwords,
-- payloads completos de pedido ni datos sensibles innecesarios.
--
-- event_type ejemplos:
--   auth.login_success
--   auth.login_failed
--   pedido.created
--   pedido.edited
--   pedido.approved
--   pedido.rejected
--   workflow.token_invalid
--   admin.pedidos_listed
--
-- action_status:
--   success | failed | denied | blocked | info
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    event_type TEXT NOT NULL,
    action_status TEXT NOT NULL DEFAULT 'success'
        CHECK (action_status IN ('success', 'failed', 'denied', 'blocked', 'info')),

    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_mail TEXT DEFAULT '',
    actor_role TEXT DEFAULT '',

    actor_ip TEXT DEFAULT '',
    user_agent TEXT DEFAULT '',

    entity_type TEXT DEFAULT '',
    entity_id TEXT DEFAULT '',
    entity_ref TEXT DEFAULT '',

    reason TEXT DEFAULT '',

    correlation_id TEXT DEFAULT '',
    request_method TEXT DEFAULT '',
    request_path TEXT DEFAULT '',

    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS audit_log_created_idx ON audit_log (created_at DESC);
CREATE INDEX IF NOT EXISTS audit_log_event_type_idx ON audit_log (event_type);
CREATE INDEX IF NOT EXISTS audit_log_status_idx ON audit_log (action_status);
CREATE INDEX IF NOT EXISTS audit_log_actor_mail_idx ON audit_log (lower(actor_mail));
CREATE INDEX IF NOT EXISTS audit_log_actor_user_idx ON audit_log (actor_user_id);
CREATE INDEX IF NOT EXISTS audit_log_entity_idx ON audit_log (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS audit_log_entity_ref_idx ON audit_log (entity_ref);
CREATE INDEX IF NOT EXISTS audit_log_correlation_idx ON audit_log (correlation_id) WHERE correlation_id <> '';


-- --------------------------------------------------------------
-- 9. depositos
-- Depositos/logical warehouses para stock POP.
-- Mantiene DEPOSITO_ID = 1 como deposito principal actual.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS depositos (
    id INT PRIMARY KEY,
    cliente_id INT NOT NULL,
    nombre TEXT NOT NULL,
    codigo TEXT NOT NULL DEFAULT '',
    activo BOOLEAN NOT NULL DEFAULT true,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (id, cliente_id),
    UNIQUE (cliente_id, codigo)
);

CREATE SEQUENCE IF NOT EXISTS depositos_id_seq START WITH 2;
ALTER TABLE depositos
    ALTER COLUMN id SET DEFAULT nextval('depositos_id_seq');
SELECT setval(
    'depositos_id_seq',
    GREATEST(
        COALESCE((SELECT MAX(id) FROM depositos), 1),
        1
    )
);

INSERT INTO depositos (id, cliente_id, nombre, codigo, activo)
VALUES
    (1, 2, 'DEPOSITO BUENOS AIRES', 'BUENOS_AIRES', true),
    (2, 2, 'DEPOSITO CORDOBA', 'CORDOBA', true),
    (3, 2, 'DEPOSITO ROSARIO', 'ROSARIO', true),
    (4, 2, 'DEPOSITO MENDOZA', 'MENDOZA', true)
ON CONFLICT (id) DO UPDATE
SET nombre = EXCLUDED.nombre,
    codigo = EXCLUDED.codigo,
    activo = EXCLUDED.activo,
    actualizado_en = NOW();

SELECT setval(
    'depositos_id_seq',
    GREATEST(
        COALESCE((SELECT MAX(id) FROM depositos), 1),
        1
    )
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'pedidos_deposito_fk'
    ) THEN
        ALTER TABLE pedidos
            ADD CONSTRAINT pedidos_deposito_fk
            FOREIGN KEY (deposito_id, cliente_id)
            REFERENCES depositos(id, cliente_id);
    END IF;
END $$;


-- --------------------------------------------------------------
-- 10. productos_pop
-- Maestro liviano de productos POP.
-- codigo_externo = codigo actual del catalogo/SULG (campo c).
-- id UUID interno evita depender de codigos externos mutables.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS productos_pop (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id INT NOT NULL,
    codigo_externo TEXT NOT NULL,
    sku_interno TEXT DEFAULT '',
    sulg_articulo_id INT,
    descripcion TEXT NOT NULL DEFAULT '',
    marca TEXT DEFAULT '',
    tipo TEXT DEFAULT '',
    categoria TEXT DEFAULT '',
    rubro TEXT DEFAULT '',
    subrubro TEXT DEFAULT '',
    medidas TEXT DEFAULT '',
    canal TEXT DEFAULT '',
    unidad TEXT DEFAULT 'Unidades',
    activo BOOLEAN NOT NULL DEFAULT true,
    estado_producto TEXT NOT NULL DEFAULT 'ACTIVO' CHECK (estado_producto IN ('BORRADOR', 'ACTIVO', 'INACTIVO')),
    origen_codigo TEXT NOT NULL DEFAULT 'INTERNO_DREAMCO' CHECK (origen_codigo IN ('PROVEEDOR_PEDEVE', 'PROVEEDOR_SULG', 'INTERNO_DREAMCO')),
    foto_url TEXT DEFAULT '',
    foto_ext TEXT DEFAULT '',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (id, cliente_id),
    UNIQUE (cliente_id, codigo_externo)
);

CREATE INDEX IF NOT EXISTS productos_pop_cliente_idx ON productos_pop (cliente_id);
CREATE INDEX IF NOT EXISTS productos_pop_codigo_lower_idx ON productos_pop (cliente_id, lower(codigo_externo));
CREATE INDEX IF NOT EXISTS productos_pop_sku_lower_idx ON productos_pop (cliente_id, lower(sku_interno)) WHERE sku_interno <> '';
CREATE INDEX IF NOT EXISTS productos_pop_sulg_articulo_idx ON productos_pop (cliente_id, sulg_articulo_id) WHERE sulg_articulo_id IS NOT NULL;

ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS estado_producto TEXT NOT NULL DEFAULT 'ACTIVO';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS origen_codigo TEXT NOT NULL DEFAULT 'INTERNO_DREAMCO';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS foto_url TEXT DEFAULT '';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS foto_ext TEXT DEFAULT '';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS categoria TEXT DEFAULT '';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS rubro TEXT DEFAULT '';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS subrubro TEXT DEFAULT '';
ALTER TABLE productos_pop
    ADD COLUMN IF NOT EXISTS medidas TEXT DEFAULT '';
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'productos_pop_estado_producto_chk'
    ) THEN
        ALTER TABLE productos_pop
            ADD CONSTRAINT productos_pop_estado_producto_chk
            CHECK (estado_producto IN ('BORRADOR', 'ACTIVO', 'INACTIVO'));
    END IF;
END $$;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'productos_pop_origen_codigo_chk'
    ) THEN
        ALTER TABLE productos_pop
            ADD CONSTRAINT productos_pop_origen_codigo_chk
            CHECK (origen_codigo IN ('PROVEEDOR_PEDEVE', 'PROVEEDOR_SULG', 'INTERNO_DREAMCO'));
    END IF;
END $$;


-- --------------------------------------------------------------
-- 11. stock_actual
-- Estado actual de stock por cliente/deposito/producto.
-- stock_disponible se calcula: stock_total - stock_reservado.
-- RESERVA no baja stock_total; aumenta stock_reservado.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_actual (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id INT NOT NULL,
    deposito_id INT NOT NULL,
    producto_id UUID NOT NULL,
    stock_total INT NOT NULL DEFAULT 0 CHECK (stock_total >= 0),
    stock_reservado INT NOT NULL DEFAULT 0 CHECK (stock_reservado >= 0),
    stock_disponible INT GENERATED ALWAYS AS (stock_total - stock_reservado) STORED,
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (cliente_id, deposito_id, producto_id),
    FOREIGN KEY (deposito_id, cliente_id) REFERENCES depositos(id, cliente_id),
    FOREIGN KEY (producto_id, cliente_id) REFERENCES productos_pop(id, cliente_id),
    CHECK (stock_reservado <= stock_total)
);

CREATE INDEX IF NOT EXISTS stock_actual_cliente_deposito_idx ON stock_actual (cliente_id, deposito_id);
CREATE INDEX IF NOT EXISTS stock_actual_producto_idx ON stock_actual (producto_id);
CREATE INDEX IF NOT EXISTS stock_actual_disponible_idx ON stock_actual (cliente_id, deposito_id, stock_disponible);


-- --------------------------------------------------------------
-- 12. movimientos_stock
-- Libro append-only de movimientos.
-- Todo movimiento debe tener cliente, producto, cantidad, tipo,
-- motivo, usuario y fecha.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS movimientos_stock (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id INT NOT NULL,
    deposito_id INT NOT NULL,
    producto_id UUID NOT NULL,

    tipo_movimiento TEXT NOT NULL CHECK (
        tipo_movimiento IN (
            'ENTRADA',
            'AJUSTE_POSITIVO',
            'AJUSTE_NEGATIVO',
            'RESERVA',
            'LIBERACION_RESERVA',
            'SALIDA'
        )
    ),

    cantidad INT NOT NULL CHECK (cantidad > 0),
    motivo TEXT NOT NULL CHECK (length(trim(motivo)) > 0),
    usuario TEXT NOT NULL CHECK (length(trim(usuario)) > 0),
    fecha TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    pedido_ref TEXT DEFAULT '',
    referencia_externa TEXT DEFAULT '',

    stock_total_antes INT NOT NULL,
    stock_total_despues INT NOT NULL,
    stock_reservado_antes INT NOT NULL,
    stock_reservado_despues INT NOT NULL,

    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,

    CHECK (stock_total_antes >= 0),
    CHECK (stock_total_despues >= 0),
    CHECK (stock_reservado_antes >= 0),
    CHECK (stock_reservado_despues >= 0),
    FOREIGN KEY (deposito_id, cliente_id) REFERENCES depositos(id, cliente_id),
    FOREIGN KEY (producto_id, cliente_id) REFERENCES productos_pop(id, cliente_id),
    CHECK (stock_reservado_despues <= stock_total_despues)
);

CREATE INDEX IF NOT EXISTS movimientos_stock_fecha_idx ON movimientos_stock (fecha DESC);
CREATE INDEX IF NOT EXISTS movimientos_stock_producto_fecha_idx ON movimientos_stock (producto_id, fecha DESC);
CREATE INDEX IF NOT EXISTS movimientos_stock_cliente_deposito_fecha_idx ON movimientos_stock (cliente_id, deposito_id, fecha DESC);
CREATE INDEX IF NOT EXISTS movimientos_stock_tipo_idx ON movimientos_stock (tipo_movimiento);
CREATE INDEX IF NOT EXISTS movimientos_stock_pedido_ref_idx ON movimientos_stock (pedido_ref) WHERE pedido_ref <> '';


-- --------------------------------------------------------------
-- 13. transferencias_stock
-- Header trazable para transferencias entre depositos.
-- Los movimientos contables quedan en movimientos_stock:
-- SALIDA en origen + ENTRADA en destino, vinculados por esta tabla.
-- --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transferencias_stock (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cliente_id INT NOT NULL,
    producto_id UUID NOT NULL,
    deposito_origen_id INT NOT NULL,
    deposito_destino_id INT NOT NULL,
    cantidad INT NOT NULL CHECK (cantidad > 0),
    motivo TEXT NOT NULL CHECK (length(trim(motivo)) > 0),
    usuario TEXT NOT NULL CHECK (length(trim(usuario)) > 0),
    fecha TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    movimiento_salida_id UUID REFERENCES movimientos_stock(id) ON DELETE SET NULL,
    movimiento_entrada_id UUID REFERENCES movimientos_stock(id) ON DELETE SET NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    FOREIGN KEY (producto_id, cliente_id) REFERENCES productos_pop(id, cliente_id),
    FOREIGN KEY (deposito_origen_id, cliente_id) REFERENCES depositos(id, cliente_id),
    FOREIGN KEY (deposito_destino_id, cliente_id) REFERENCES depositos(id, cliente_id),
    CHECK (deposito_origen_id <> deposito_destino_id)
);

CREATE INDEX IF NOT EXISTS transferencias_stock_fecha_idx ON transferencias_stock (fecha DESC);
CREATE INDEX IF NOT EXISTS transferencias_stock_producto_fecha_idx ON transferencias_stock (producto_id, fecha DESC);
CREATE INDEX IF NOT EXISTS transferencias_stock_origen_idx ON transferencias_stock (cliente_id, deposito_origen_id, fecha DESC);
CREATE INDEX IF NOT EXISTS transferencias_stock_destino_idx ON transferencias_stock (cliente_id, deposito_destino_id, fecha DESC);


-- ==============================================================
-- Vista util para dashboard (opcional)
-- ==============================================================
CREATE OR REPLACE VIEW usuarios_activos AS
SELECT
    u.id, u.mail, u.nombre, u.telefono, u.admin, u.canales,
    u.registrado_en, u.ultimo_login,
    EXTRACT(DAY FROM NOW() - u.ultimo_login) AS dias_desde_ultimo_login
FROM users u
WHERE u.verified = true
ORDER BY u.ultimo_login DESC NULLS LAST;


-- ==============================================================
-- Vista para dashboard de pedidos (Power BI / interno)
-- ==============================================================
-- Join con users para enriquecer con datos del solicitante.
-- Power BI conecta via Postgres connector con credencial read-only
-- y lee directo de esta vista.
-- ==============================================================
CREATE OR REPLACE VIEW pedidos_dashboard AS
SELECT
    p.id,
    p.pedido_id,
    p.numero_pedido,
    p.cliente,
    p.direccion,
    p.dias_entrega,
    p.franja_desde,
    p.franja_hasta,
    p.solicitante_mail,
    COALESCE(NULLIF(p.solicitante_nombre, ''), u.nombre) AS solicitante_nombre,
    p.solicitante_tel,
    u.admin AS solicitante_admin,
    p.editado_de,
    p.prefijo_evento,
    p.total_unidades,
    p.total_items,
    p.estado,
    p.estado_mensaje,
    p.creado_en,
    p.aprobado_en,
    p.rechazado_en,
    p.editado_en,
    DATE(p.creado_en)                                            AS fecha,
    EXTRACT(EPOCH FROM (COALESCE(p.aprobado_en, p.rechazado_en) - p.creado_en)) / 60.0 AS minutos_hasta_decision
FROM pedidos p
LEFT JOIN users u ON u.id = p.solicitante_user_id
ORDER BY p.creado_en DESC;

-- ================================================================
-- config_alertas_stock — umbrales de alerta por tipo de artículo
-- Migración idempotente: se puede correr más de una vez sin error.
-- ================================================================
CREATE TABLE IF NOT EXISTS config_alertas_stock (
    cliente_id    INT  NOT NULL DEFAULT 2,
    tipo          TEXT NOT NULL,
    stock_minimo  INT  NOT NULL DEFAULT 0 CHECK (stock_minimo >= 0),
    stock_critico INT  NOT NULL DEFAULT 0 CHECK (stock_critico >= 0),
    notas         TEXT NOT NULL DEFAULT '',
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (cliente_id, tipo)
);
