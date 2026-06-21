# Sistema Gestión POP — Contexto del proyecto

> Memoria persistente para futuras sesiones de Claude Code (o de cualquier humano que retome). Última actualización: 2026-05-20 (Sprint 7 cerrado: módulo alertas de stock + filtro "Ult. Ingreso" + tabla config_alertas_stock + campos v/o en slim JSON + UI/UX — RUBRO→FAMILIA, UNIDAD→UNIDAD DE MEDIDA, quitar ID del DetalleModal, título/subtítulo header, botón XLS en carrito y AlertasSidebar, imagen al click en alertas, tab "Incompletos" con sin foto/sin marca + descarga XLSX, GEMINI.md/CODEX.md creados con regla de sync de 4 archivos).
>
> **Importante**: el sistema se desarrolla como producto comercial para vender a varios clientes. Dreamco es el primer cliente piloto. Hay deuda técnica de multi-tenancy hardcodeada (`CLIENTE_ID = 2`, mails admin de Javier en seed, paleta `MARCA_COLORS`, etc). No agregar nuevos hardcodes específicos de cliente sin marcarlos como deuda; cuando se toquen archivos por otro motivo, ir migrando a configuración por tenant gradualmente.

## 🌐 URLs de producción

- **Catálogo (frontend)**: https://dreamco-pop-catalogo.pages.dev (Cloudflare Pages)
- **Backend (API)**: https://dreamco-pop-backend.onrender.com (Render free tier)
- **Health check**: https://dreamco-pop-backend.onrender.com/api/health
- **Repo GitHub**: https://github.com/jfensterseifer-dot/Sistema_Gestion_POP (privado)
- **Supabase project**: https://imwpwexzyziurwwhhshu.supabase.co (PostgreSQL gestionado, región São Paulo)

**Estado del acceso**: sistema de auth completo con registro + OTP + password + recupero. Solo mails pre-aprobados en la whitelist (Supabase `whitelist` table) pueden registrarse. El catálogo es público por URL **pero sin login no se ve ningún item**.

## 1. Objetivo del proyecto

Sistema de gestión de material POP para **Dreamco**. Tres patas integradas:

1. **Sync de stock** (`sulg_sync.py`): baja el inventario del PDV de **SULG** (`https://pdv.sulg.com.ar`) y lo deja en `data/` como Excel + JSON + fotos descargadas.
2. **Catálogo web** (`catalogo/`): app React (Vite) para que Trade Marketing navegue el stock, filtre por marca/tipo/canal y arme pedidos internos con datos de entrega estructurados.
3. **Backend + auth** (`backend.py` + `auth.py`): API FastAPI que maneja autenticación (Supabase + JWT + bcrypt), recibe pedidos, manda mails corporativos con workflow de aprobación, expone diff de stock.

Contexto funcional completo en `Propuesta Sistema Gestion POP.pdf` y `Detalle funcional comentarios Javier.docx` (en el root, gitignored).

Identificadores fijos del cliente:
- `CLIENTE_ID = 2` (Dreamco)
- `DEPOSITO_ID = 1`

## 2. Stack técnico

### Backend + Sync (Python 3.14)

- **Python 3.14** global en `C:\Users\Javo\AppData\Local\Programs\Python\Python314\` (sin venv).
- Dependencias pineadas en `requirements.txt`:
  - `requests==2.33.1` — HTTP (sync + fotos)
  - `pandas==3.0.2` — DataFrame/normalización del stock
  - `openpyxl==3.1.5` — writer de Excel
  - `python-dotenv==1.2.2` — carga `.env` con todas las credenciales
  - `playwright==1.58.0` — login headless para renovar cookies SULG (+ Chromium ~150 MB)
  - `fastapi==0.136.0`, `uvicorn[standard]==0.44.0` — API HTTP
  - `python-multipart==0.0.26` — para `Form()` del rechazo con motivo
  - `psycopg[binary]==3.3.3` — conector Postgres (Supabase)
  - `bcrypt==5.0.0` — hashing de passwords (cost factor 12)
  - `PyJWT==2.12.1` — generación/validación de tokens de sesión

### Frontend / Catálogo (React + Vite)

- **Node 24.15.0 / npm 11.12.1** (global).
- **Vite 8** + **React 18** (scaffold `npm create vite@latest catalogo -- --template react`).
- **lucide-react** para íconos; estilos 100% inline (no Tailwind); fuentes Google (Space Grotesk + JetBrains Mono) cargadas por `<link>` desde el propio componente.
- **react-markdown** + **remark-gfm** para renderizar `MANUAL_USUARIO.md` dentro de la app (modal en lugar de linkear a GitHub).
- Assets estáticos en `catalogo/public/`; logo `/LOGO_DREAMCO.png`.
- Dev server en `http://localhost:5173` (config para Claude Preview en `.claude/launch.json`).
- `vite.config.js` proxy `/api` → `127.0.0.1:5174` (sin CORS manual en dev).
- En build Vite inyecta `VITE_API_URL` (URL del backend en prod) vía `catalogo/.env.production` (sí versionado — no tiene secrets, solo URL pública).

### Backend de pedidos + auth (`backend.py` + `auth.py`)

- **FastAPI + uvicorn** en `127.0.0.1:5174` (dev) o `$PORT` (Render).
- **Endpoints de auth** (`/api/auth/*`):
  - `POST /register` — valida whitelist + crea user pending + manda OTP al mail.
  - `POST /verify-otp` — valida código 6 dígitos + marca `verified=true` + devuelve JWT.
  - `POST /resend-otp` — regenera OTP si expiró.
  - `POST /login` — mail + password → JWT (7 días de expiración).
  - `POST /forgot-password` — manda link único al mail (expira 1h).
  - `POST /reset-password` — token + new_password → password actualizado.
  - `GET /me` — devuelve datos del user autenticado (para validar JWT en el frontend).
- **Endpoints de pedido**:
  - `POST /api/pedido` — **requiere JWT**. Extrae solicitante del token firmado (no falsificable). Guarda backup inmutable + envía mail HTML. Numero `YYYYMMDD-NNN` con prefijos P (nuevo) / E (edición).
  - `GET /api/pedido/{id}` — devuelve backup (para pre-cargar modo EDITAR en el catálogo).
  - `GET /api/pedido/{id}/aprobar` — un click = aprobado. Manda mail `[A]` a todos.
  - `GET /api/pedido/{id}/rechazar` — muestra form; `POST` con `motivo` registra el rechazo + manda mail `[R]`.
  - `GET /api/diff/latest` — último diff del stock (altas/bajas/cambios) shape slim.
  - `GET /api/health` — liveness.
- **Seguridad**: bcrypt hashing, JWT HS256 firmado con `JWT_SECRET` random 64+ chars, rate-limit 5 intentos login fallidos en 15 min, OTP 6 dígitos con 3 intentos + 15 min expiración, reset tokens 32 bytes urlsafe con 1h expiración.
- Config por `.env`: `SMTP_HOST/PORT/USER/PASSWORD`, `PEDIDO_FROM/TO`, `FRONTEND_PUBLIC_URL`, `BACKEND_PUBLIC_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_DB_URL`, `JWT_SECRET`.
- `.env` es local + en el dashboard de Render se replica manualmente.

### Base de datos: Supabase (PostgreSQL gestionado)

- Plan **Free** (500 MB), región **São Paulo** (`aws-1-sa-east-1`).
- Se accede desde el backend via `SUPABASE_DB_URL` (Transaction Pooler, puerto 6543) con `psycopg`. `prepare_threshold=None` desactiva prepared statements (requerido por el pooler). **Data API de Supabase está desactivada** — cero superficie pública.
- **6 tablas** (schema en `supabase_schema.sql`):
  - `whitelist` — mails pre-aprobados por el admin. El registro solo procede si el mail está acá. Contiene `admin` (bool) y `canales` (JSONB) que se copian al `users` al registrarse.
  - `users` — usuarios registrados con `password_hash` (bcrypt), `verified` (bool), `admin`, `canales`, `ultimo_login`.
  - `otp_codes` — códigos de verificación pendientes.
  - `password_resets` — tokens de recupero pendientes.
  - `login_attempts` — auditoría para rate limiting.
  - `config_alertas_stock` — umbrales de alerta por tipo de producto. PK `(cliente_id, tipo)`. Campos: `stock_minimo` (alerta naranja), `stock_critico` (alerta roja), `notas`. Gestionado desde la UI admin (tab ALERTAS → Configurar). RLS habilitado.
- Seed inicial en el SQL: los 3 mails admin de Javier (gmail, outlook, dreamco) → quedan pre-aprobados al correr el schema una sola vez.
- Doc completa de setup en `SUPABASE_SETUP.md`.

### Repo / Tooling

- **Git** en GitHub privado (`jfensterseifer-dot/Sistema_Gestion_POP`).
- Auto-deploy: push a `master` → Render rebuilda el backend automáticamente.
- Cloudflare Pages: deploy del frontend via drag-drop manual de `catalogo/dist/` (no git-based).
- `.gitignore` excluye `data/`, docs `.pdf`/`.docx`, `preview GET DATA PEDEVE.txt`, `node_modules/`, `dist/`, `.env*` (excepto `.env.example` y `catalogo/.env.production`), `catalogo/public/fotos/`, `catalogo/public/data/`, `.claude/settings.local.json`.

## 3. Estado actual

### Funciona

#### Sync (`sulg_sync.py`)

- Script ≈22 KB. Flujo end-to-end: descarga stock (con auto-refresh cookies) → parseo → normalización → export XLSX+JSON raw → **descarga fotos** → **copia fotos al catálogo** → **export slim JSON** → **diff vs corrida anterior** → export diff al catálogo → resumen.
- Última corrida exitosa el **22/04/2026**: 232 artículos, 713.280 u totales, 212 con foto (29 PNG + 197 JPG + 6 JPEG).
- Auto-refresh de cookies con Playwright funcionando end-to-end (verificado corrompiendo `SULG_AUTH_TOKEN_COOKIE` y viendo que se auto-recupera en 6s).

#### Catálogo (`catalogo/src/App.jsx` ≈ 6200 líneas)

- Corre en [dreamco-pop-catalogo.pages.dev](https://dreamco-pop-catalogo.pages.dev) (Cloudflare Pages).
- **Sistema de auth real** con 5 pantallas (`AuthScreen`): Login / Register / Verify OTP / Forgot password / Reset password. Hash routing `#reset?token=XXX` desde el mail del link de recupero.
- Al mount valida JWT contra `GET /api/auth/me`; si expiró, limpia localStorage y muestra Login.
- Helper `apiCall()` inyecta `Authorization: Bearer <jwt>` en todos los requests al backend.
- **Header**: logo Dreamco + título + contador "X / Y items · stock PEDEVE · DD/MM/YYYY" + botón NOVEDADES (si hay diff) + caja de user con badge ADMIN + botón logout.
- **Filtros** (4): Buscar libre + Marca + Tipo + Canal + Ordenar (default "recientes" por `ult_fecha_ingreso`).
- **Grid de tarjetas**: header de color con **paleta oficial de marcas** (ARIEL verde del átomo, MAGISTRAL amarillo del envase con texto azul, OKEBON rojo, PLUSBELLE negro, ZORRO navy, ACE naranja, etc.); foto real o placeholder "IMG SYNC PEND".
- **Items ocultos**: stock=0, disponible=0, y canales no permitidos para el usuario no-admin.
- **Carrito** (`CarritoSidebar`) con 7 campos obligatorios (PDV/destinatario, dirección, contacto nombre + tel, días de entrega multi-select chips, franja desde/hasta) + observaciones opcional. Botón deshabilitado hasta completar todos los `*`.
- **Novedades** (`NovedadesSidebar`) con 3 tabs (Cambios / Altas / Bajas) desde `catalogo/public/data/diff_latest.json` (fallback a `/api/diff/latest`).
- **Selector de depósito** (Fase 6K-B): slicer arriba en la fila de filtros (oculto si hay un solo depósito activo). Al cambiar, refetch a `GET /api/catalogo/stock?deposito_id=X`. Stock por depósito viene de Supabase; `stock.json` queda como fallback offline. Cambiar de depósito con carrito no vacío pide confirmación. El `deposito_id` del pedido es implícito (el del slicer activo) y se muestra read-only en el carrito.
- **Modo EDITAR**: al entrar con `?edit={numero_pedido}`, el frontend trae el backup del backend y pre-carga el carrito. El pedido nuevo lleva `editado_de` → backend marca el original como `editado` y el mail usa prefijo `E` con referencia.
- **Panel de pedidos** abierto a admins y a operadores de depósito (Fase 6K-C). Operadores ven solo pedidos de sus depósitos asignados (scope server-side). Sobre pedidos `aprobado` con `reserva_estado='reservado'`, aparece botón **DESPACHAR** (en la fila y en el modal de detalle) que registra SALIDA física y cierra el pedido como `despachado`.
- **Footer** institucional (4 columnas: identidad + enlaces + contacto + sesión actual) + aviso legal (Ley 26.388 / 25.326 / 24.766) + link "Manual de uso" (abre modal con `MANUAL_USUARIO.md` renderizado dentro de la app) + link "Política de uso" (otro modal).
- Tests E2E verificados contra Supabase local: flujo completo register → OTP → verify → login → pedido con JWT → forgot-password → reset → login con nueva pass. Todo OK (17/17 checks).

### Funciones clave de `sulg_sync.py`

| Función | Propósito |
|---|---|
| `crear_session()` | `requests.Session` con cookies + headers. |
| `descargar_stock_html(session, fecha)` | POST a `/StockReporte/GetData`. Si detecta cookies vencidas (`<50 KB` o sin `myData`), llama a `refrescar_cookies_y_actualizar_env()` y reintenta. |
| `parsear_mydata(html)` | Extrae array JS `myData = [...]` con regex + balance de brackets. |
| `normalizar_datos(items)` | DataFrame + tipificación + mapeo `prop_N` → nombres legibles (47 campos). |
| `guardar_outputs(df, raw)` | XLSX + JSON + CSV histórico. |
| `descargar_fotos(session, items)` | Baja fotos de `sys.sulg.com.ar` (sin auth). Cache por tamaño. |
| `sincronizar_fotos_catalogo()` | Copia `data/fotos/` → `catalogo/public/fotos/` (idempotente). |
| `exportar_stock_slim_al_catalogo(items)` | Shape slim con 15 keys (id, c, d, s, a, m, t, r, u, f, x, n, k, e, v, o) → `catalogo/public/data/stock.json`. |
| `diff_vs_corrida_anterior(items)` | Compara contra snapshot anterior, logea altas/bajas/cambios, escribe `diff_YYYYMMDD.json` + copia slim a `catalogo/public/data/diff_latest.json`. |
| `main()` | Orquesta todo. |

### Funciones clave de `auth.py`

| Función | Propósito |
|---|---|
| `get_db()` | Conexión Postgres singleton con psycopg (`prepare_threshold=None` para Transaction Pooler). |
| `db_query(sql, params)` / `db_query_one(...)` | Helpers de queries parametrizadas (dict_row). |
| `hash_password(plain)` / `check_password(plain, hash)` | bcrypt wrappers. |
| `password_strength_error(pw)` | Valida min 8 chars + 1 mayúscula + 1 número. |
| `crear_jwt(user)` / `decode_jwt(token)` / `extraer_jwt_del_header(h)` | JWT HS256, 7 días exp. |
| `generar_otp()` / `crear_otp(mail)` / `verificar_otp(mail, codigo)` | Códigos 6 dígitos, 15 min, 3 intentos. |
| `crear_reset_token(mail)` / `usar_reset_token(token)` | 32 bytes urlsafe, 1h, único uso. |
| `rate_limit_login(mail, ip)` / `registrar_intento_login(...)` | 5 fallos en 15 min → bloqueo. |
| `buscar_en_whitelist(mail)` | El único gate al registro. |
| `crear_o_actualizar_usuario_pendiente(...)` | Copia admin/canales/tipos/depositos_operador desde whitelist. |
| `sincronizar_rol_desde_whitelist(user)` | Refresca admin/canales/tipos/depositos_operador en `users` desde whitelist. Se llama en login y verify-otp para que cambios del admin apliquen sin re-registro. |
| `marcar_usuario_verificado(mail)` / `actualizar_password(mail, new)` / `tocar_ultimo_login(id)` | DB mutations. |
| `mail_otp(to, codigo)` / `mail_reset_password(to, token)` | Templates HTML corporativos reusando SMTP. |

### Funciones clave de `stock_reservas.py` (Fase 6K)

| Función | Propósito |
|---|---|
| `reservar_pedido(conn, cliente_id, deposito_id, pedido_ref, items, usuario, ...)` | Registra una `RESERVA` por cada item del pedido en `movimientos_stock`. Atómico: si un item falla, rollback. |
| `liberar_reserva_pedido(...)` | Registra `LIBERACION_RESERVA` por item. Llamado al rechazar pedido o al reemplazarlo por una edición. Requiere `motivo`. |
| `consumir_reserva_pedido(...)` | Registra `SALIDA` con `desde_reserva=True` (baja `stock_total` y `stock_reservado` simultáneamente). Llamado desde el endpoint de despacho.

### Endpoints nuevos (Fase 6K)

| Endpoint | Auth | Propósito |
|---|---|---|
| `GET /api/depositos` | session | Lista depósitos activos para el slicer del catálogo y selectores. Devuelve `[{id, codigo, nombre}]`. |
| `GET /api/catalogo/stock?deposito_id=X` | session | Stock por depósito desde Supabase en shape slim compatible con `stock.json` (incluye items con stock=0 para que modo EDITAR pueda resolver IDs). |
| `POST /api/pedido/{id}/despachar` | admin u operador del depósito | Marca pedido como despachado: registra SALIDA por cada item, marca `reserva_estado='consumido'`, dispara mail con prefijo `D`. Valida `estado='aprobado'` y `reserva_estado='reservado'` antes (anti-doble-despacho). |

### Estructura del catálogo (`catalogo/src/App.jsx`)

| Pieza | Propósito |
|---|---|
| `MARCA_COLORS` | Paleta oficial de cada marca (bg/fg/accent alineados a logos). |
| `DIAS_SEMANA` + `HORAS_FRANJA_OPTIONS` | Constantes para los dropdowns del carrito. |
| `apiCall()` / `authFetch()` | Wrappers de fetch con JWT automático + error handling JSON. |
| `CatalogoPOP` (default export) | Raíz. Maneja: sesión (usuario/JWT), CATALOGO, filtros, carrito, modales. |
| `AuthScreen` | 5 modos: login / register / verify / forgot / reset. Hash routing `#reset?token=XXX`. |
| `MaterialPlaceholder` / `ItemImage` | Foto real o placeholder, `/fotos/{c}.{e}` (extensión dinámica). |
| `MaterialCard` / `DetalleModal` / `CarritoRow` | Grid + detalle + item del carrito. |
| `CarritoSidebar` | 7 campos obligatorios + chips multi-select días + dropdowns horario. |
| `NovedadesSidebar` (+ `CambioRow`, `NovedadItemRow`, `EmptyNovedad`) | Panel de altas/bajas/cambios con 3 tabs. |
| `AppFooter` | 4 columnas + aviso legal + enlaces a Manual/Política. |
| `PolicyModal` / `ManualModal` | Modales con disclaimer legal + manual renderizado con react-markdown. |
| `AlertasSidebar` | Panel de alertas de stock (Sprint 7). 4 tabs: Sin movimiento / Por vencer / Stock bajo / Configurar. Config por tipo vía `PUT /api/admin/config/alertas/{tipo}`. Solo visible para admin. |
| `Select` / `Chip` | Atomics reusables. |

### Shape del JSON slim (`catalogo/public/data/stock.json`)

Array plano de 232 objetos. Generado por `exportar_stock_slim_al_catalogo()`:

| Slim | Raw (sync) | Notas |
|---|---|---|
| `id` | `articulo_id` | int |
| `c` | `codigo` | str, usado como key de foto (`/fotos/{c}.{e}`) |
| `d` | `descripcion` | str |
| `s` | `stock` | int |
| `a` | `disponible` | int |
| `m` | `marca` | str (vacío → `"Sin marca"`) |
| `t` | `tipo` | str (vacío → `"Sin tipo"`) |
| `r` | `rubro` | str |
| `u` | `unidad_medida` | str |
| `f` | `foto_url` | URL original de SULG (informativo) |
| `x` | `dimensiones` | str (trim) |
| `n` | `ult_fecha_ingreso` | ISO `YYYY-MM-DDTHH:MM:SS` (para sort "recientes") |
| `k` | `canal` | str, control de acceso por usuario |
| `e` | — (derivado de `foto_url`) | Extensión del archivo (`jpg`/`png`/`jpeg`) |
| `v` | `fecha_vencimiento` | ISO `YYYY-MM-DD` o null — para alertas "por vencer" |
| `o` | `ult_fecha_salida` | ISO `YYYY-MM-DD` o null — para alertas "sin movimiento" |

### Endpoint SULG

- **URL**: `POST https://pdv.sulg.com.ar/StockReporte/GetData`
- **Respuesta**: HTML con array JS embebido (`myData = [...]`).
- Tamaños: ~1 MB si OK, ~9 KB página de login, ~0.1 KB redirect.

### Falta / pendiente

- **Módulo A — Despachos SULG** (bloqueado): incorporar el reporte de pedidos de salida de SULG al sistema. Bloqueado en capturar la URL + payload del endpoint interno de SULG (`POST` que genera el "Reporte de Pedidos con detalle"). Para capturar: abrir DevTools → Network → XHR/Fetch → ejecutar el reporte en SULG. Una vez obtenido: agregar `descargar_pedidos_sulg()` en `sulg_sync.py`, exportar slim JSON y construir panel en frontend con drill-down por pedido, SLA de despacho, análisis geográfico.
- **Multi-tenancy**: hay que sacar `CLIENTE_ID = 2` hardcodeado de backend, sync, frontend y tests. Inevitable cuando entren clientes nuevos. No urgente. Mientras tanto, no agregar más hardcodes específicos.
- **Hardcodes Dreamco** a migrar incrementalmente: logo, paleta `MARCA_COLORS`, textos UI con "Dreamco", mails admin del seed. No como sprint dedicado — al tocar esos archivos por otro motivo.
- **Validar con usuarios reales** el flujo end-to-end (cuando aparezca un primer cliente piloto distinto de Dreamco).
- **Cruce con inventario interno** (POP / Dreamco) — pendiente de identificar fuente interna.
- **Auto-refresh del catálogo** cuando cambia `stock.json` (hoy hay que F5).
- **Dashboard de pedidos históricos**: consumir `data/pedidos/*.json` en pestaña nueva. *Ojo*: en Render free disco efímero → en prod hay que levantar los backups de Supabase (tabla `users` los referencia por id) o pasar a disco persistente.
- **Automatizar redeploy** post-sync con `wrangler pages deploy` al final de `run_sync.bat`.
- **Alertas del sync programado**: si `exit != 0` en `scheduler.log`, mail/Slack al admin.
- **Cargar las 20 fotos faltantes en SULG** (lista disponible con `tiene_foto == "N"` en el JSON raw).

## 4. Decisiones tomadas y por qué

| Decisión | Razón |
|---|---|
| **Supabase free tier + psycopg** (vs SQLite local en Render) | Render free tier tiene disco efímero → SQLite se perdería en cada redeploy. Supabase da Postgres persistente, gratis (500 MB), con UI amigable, backups automáticos, y la Data API deshabilitada elimina superficie pública (solo el backend conecta con `SUPABASE_DB_URL`). |
| **Transaction Pooler (puerto 6543) + `prepare_threshold=None`** | El pooler de Supabase multiplexa conexiones → los prepared statements fallan. Desactivarlos en psycopg lo hace compatible y no impacta performance notablemente para nuestras queries simples. |
| **JWT HS256 con `JWT_SECRET` en env** (no sessions server-side) | Stateless: el backend no guarda sesiones, las valida decodificando el token. Scalea sin DB de sesiones. El secret en env var es rotable. |
| **bcrypt para passwords** (vs argon2) | Industry standard, muy probado, lib Python sólida. cost factor 12 = ~300ms por hash (suficiente contra brute force). argon2 es más moderno pero menos universal. |
| **Registro restringido a whitelist** (no self-registration abierto) | Mantiene el control del admin (coherente con política "acceso solo para usuarios autorizados por Dreamco"). Self-register sería inaceptable para un tool interno corporativo. |
| **OTP de 6 dígitos via mail** (vs SMS / TOTP) | Reusa el SMTP ya configurado (Gmail App Password). No requiere servicios SMS pagos ni apps extra en el celular del user. 15 min de expiración + 3 intentos son límites razonables. |
| **`catalogo/src/usuarios.json` deprecado tras Sprint 15** | El whitelist ahora vive en Supabase. El archivo JSON local ya no se usa para control de acceso (solo queda `admin_mail_contacto` para el mailto del login). Nuevos usuarios se agregan con `INSERT INTO whitelist` en el SQL Editor. |
| **Data API de Supabase desactivada** | No la usamos (conectamos directo con psycopg). Apagarla elimina un vector de ataque (nadie puede usar la anon key pública para leer tablas). La decisión se refuerza con "Enable RLS" en el schema para defensa en profundidad. |
| **Monorepo** con `sulg_sync.py` root + `catalogo/` subdir Vite | Dos runtimes (Python + Node) compartiendo `data/`. Subdir aislado evita conflictos de package managers. |
| **Vite + React puro** (sin Next/Remix/CRA) | El catálogo ya existía con estilos inline y lucide-react; Vite era el camino más corto. |
| **Colores de marcas oficiales** en `MARCA_COLORS` | Alineados a logos oficiales provistos por Dreamco (ARIEL verde del átomo, MAGISTRAL amarillo del envase, etc.). Mejora profesionalidad visual + reconocimiento inmediato. |
| **Numeración `YYYYMMDD-NNN` + prefijos P/E/A/R** | Human-friendly (ordena cronológicamente, contador por día) y grep-friendly en logs. Los prefijos permiten filtrar mails en Outlook por tipo de evento. |
| **Manual de usuario dentro de la app** (no link a GitHub) | Defensa en profundidad: el repo es privado pero los users de Trade no tienen cuenta GitHub; linkear a GitHub era mal UX y si el repo se volviera público, exponía docs. `react-markdown` renderiza el MD dentro de la app, visible solo para usuarios logueados. |
| **Rechazo con motivo obligatorio** (form en lugar de 1-click) | Accountability + documentación. Un pedido rechazado sin razón es frustrante para el solicitante. El motivo viaja en el mail de notificación y queda en el backup JSON. |
| **`editado_de` como campo explícito** (vs parsear notas) | En modo EDITAR el frontend setea `editado_de = numero_pedido_original` en el payload. El backend marca el original como `estado=editado` y el nuevo arranca con prefijo E. Limpio y trazable vs parsear strings. |
| **`catalogo/.env.production` versionado** (con `!catalogo/.env.production` en .gitignore) | Contiene solo `VITE_API_URL` (URL pública del backend) que se bakea en el build. No hay secrets → se puede commitear y así cada rebuild queda consistente. |
| **Fotos de producto se bajan desde Python, no desde el navegador** | `pdv.sulg.com.ar` (stock) requiere cookies + IP allowlist; pero `sys.sulg.com.ar` (fotos) es público. Python las baja en batch y Vite las sirve como estáticas. Catálogo queda offline-capable. |
| **Extensión de foto en campo `e` del slim** | Las fotos vienen como `.jpg`, `.png` o `.jpeg` desde SULG. Hardcodear `.jpg` en el JSX rompía 35 items (~15%). Agregando `e` al slim, el JSX arma `/fotos/{c}.{e}` dinámicamente. |
| **Footer corporativo con ley argentina** (26.388, 25.326, 24.766) | Blinda el carácter confidencial del sistema explícitamente. El modal de Política de Uso detalla las 5 reglas de acceso + confidencialidad + trazabilidad. |
| **Auto-refresh de cookies con Playwright** (no replicar `chequearLogin()` JS en Python) | El form de login de SULG transforma el password antes de enviarlo con JS. Replicarlo sería frágil. Playwright ejecuta el JS real del navegador → robusto ante cambios del lado de SULG. Costo: +Chromium (~150 MB). |
| **Backend propio FastAPI** (vs EmailJS / Formspree / mailto) | Stack coherente Python, credenciales SMTP en server, control total, auditoría, extensible sin tocar frontend. |
| **Gmail SMTP con App Password** | Estable desde hace 20+ años, 500 mails/día free, token revocable desde UI Google. Outlook personal tenía más fricción (Microsoft empuja OAuth2). |
| **Backup JSON de cada pedido antes del envío** | Si el mail falla, el pedido queda en `data/pedidos/{ts}_{cliente}.json` y se puede reenviar. Backend devuelve 502 al frontend, que muestra el error al usuario para reintentar. |
| **Vite proxy `/api` → `localhost:5174` en dev** | Evita CORS manual en desarrollo; en prod `VITE_API_URL` apunta al backend Render. |
| **Parsing por regex + balance de brackets** sobre `myData` | El endpoint SULG devuelve HTML con JS embebido; balance de brackets alcanza sin dependencias extras. |
| **Sin venv** en Python | Simplicidad inicial; revisitable si llegan más deps pesadas. |
| **Reservas de stock atómicas por pedido** (Fase 6K-A, vs sin tracking) | Al crear pedido se hace RESERVA por cada item; al rechazar/editar se libera. Evita oversell cuando varios pedidos compiten por el mismo stock. Todo dentro de una transacción Postgres con rollback si falla algún item. |
| **`stock.json` como fallback, API como fuente de verdad** (Fase 6K-B) | El catálogo prioriza `GET /api/catalogo/stock?deposito_id=X` (multi-depósito real); cae a `stock.json` solo si la API falla (cold start de Render free, sin sesión). Permite multi-depósito sin romper el flujo offline. |
| **`id` numérico estable cross-depósito en shape slim** (Fase 6K-B) | `_row_stock_a_slim` usa `sulg_articulo_id` (estable por producto, no por fila stock) y para productos sin SULG deriva un int de los primeros 12 hex del UUID. Garantiza que el carrito mantenga IDs válidos al cambiar de depósito o editar pedidos. |
| **Rol "operador de depósito" como JSONB array de ids** (Fase 6K-C, vs tabla aparte) | Coherente con patrón existente de `canales`/`tipos`. Asignación: `UPDATE whitelist SET depositos_operador='[1,2]'::jsonb`. Admin override-a el rol siempre. |
| **`sincronizar_rol_desde_whitelist` en login** (Fase 6K-C) | Cambios del admin sobre whitelist (agregar/revocar `depositos_operador`, hacer admin) aplican en el próximo login del user, sin re-registro ni invalidación manual de JWTs. JWT existente sigue válido pero stale hasta que expire o el user re-loguee. |
| **Aprobar y despachar son acciones separadas** (Fase 6K-C) | Hay tiempo entre aprobar el pedido y que el material salga físicamente del depósito. Aprobado mantiene la reserva; despachado registra SALIDA con `desde_reserva=True` (baja `stock_total` y `stock_reservado` simultáneamente). El operador del depósito es quien confirma el despacho. |
| **Scope server-side de pedidos para operador** (Fase 6K-C) | El listado de pedidos para un operador se filtra por `deposito_id IN user.depositos_operador` en SQL. No es solo UI: si un operador intenta filtrar por un depósito ajeno via query string, el endpoint responde 403. Defense in depth. |

## 5. Operación

### Regla universal: sincronizar los 4 archivos de contexto

Siempre que se modifique cualquiera de estos archivos, actualizar los cuatro al mismo tiempo:

- `CLAUDE.md` — contexto para Claude Code
- `GEMINI.md` — contexto para Gemini CLI (copia idéntica de CLAUDE.md)
- `CODEX.md` — contexto para Codex (copia idéntica de CLAUDE.md)
- `AGENTS.md` — instrucciones para Codex (estructura propia, actualizar equivalentemente)

```powershell
# Después de editar CLAUDE.md, sincronizar las copias:
Copy-Item CLAUDE.md GEMINI.md
Copy-Item CLAUDE.md CODEX.md
# AGENTS.md se edita a mano si aplica un cambio estructural equivalente
```

### Sync de stock + fotos (manual o agendado)

```bash
cd C:\Users\Javo\Projects\Sistema_Gestion_POP
python sulg_sync.py
```

Baja el HTML de stock (auto-refresh cookies si hace falta), parsea 232 items, exporta XLSX+JSON raw, baja las fotos nuevas a `data/fotos/`, las copia a `catalogo/public/fotos/`, exporta `stock.json` slim para el catálogo, calcula diff vs corrida anterior, genera `catalogo/public/data/diff_latest.json`.

### Sync programado (Windows Task Scheduler)

`run_sync.bat` es el wrapper. Registrar 1 vez:

```cmd
schtasks /Create /TN "Sistema_Gestion_POP_Sync" /TR "C:\Users\Javo\Projects\Sistema_Gestion_POP\run_sync.bat" /SC DAILY /ST 07:00 /F
```

Otros:
- `schtasks /Query /TN "Sistema_Gestion_POP_Sync" /V /FO LIST` — ver estado.
- `schtasks /Run /TN "Sistema_Gestion_POP_Sync"` — correr ya.
- `schtasks /Delete /TN "Sistema_Gestion_POP_Sync" /F` — borrar.

**Caveats**: solo corre si el usuario está logueado en Windows. Si la laptop está apagada a las 7 AM, el sync se saltea. Para correr en miss: `taskschd.msc` → propiedades → Settings → "Run task as soon as possible after a scheduled start is missed".

### Catálogo (dev local)

2 procesos en paralelo:

```bash
# Terminal 1 — backend
cd C:\Users\Javo\Projects\Sistema_Gestion_POP
python backend.py   # http://127.0.0.1:5174

# Terminal 2 — frontend
cd C:\Users\Javo\Projects\Sistema_Gestion_POP\catalogo
npm run dev         # http://localhost:5173
```

Frontend llama al backend via proxy `/api` configurado en `vite.config.js`.

### Auth: agregar un usuario nuevo a la whitelist

Con el usuario admin ya registrado, la forma **más rápida** (y la única hoy) es hacer un INSERT directo a Supabase:

1. Supabase dashboard → **SQL Editor** → New query.
2. Ejecutar:
   ```sql
   INSERT INTO whitelist (mail, nombre_sugerido, admin, canales, depositos_operador, notas)
   VALUES (
     'nuevo@dreamco.com.ar', 'Nombre Apellido',
     false,
     '["SIN CANAL","ALIADOS"]'::jsonb,
     '[]'::jsonb,
     'Usuario nuevo'
   );
   ```
3. La persona abre el catálogo, va a **Crear cuenta**, se registra con ese mail + password. El registro funciona porque el mail está en whitelist. Después verifica OTP y entra al sistema.

### Auth: asignar rol de "operador de depósito" (Fase 6K-C)

El operador de un depósito puede despachar pedidos solo de los depósitos asignados. Admin override-a y puede despachar cualquier depósito. Ejemplo:

```sql
-- Asignar al user 'op1@dreamco.com.ar' como operador del deposito 1
UPDATE whitelist SET depositos_operador = '[1]'::jsonb, admin = false
 WHERE mail = 'op1@dreamco.com.ar';

-- Si el user ya estaba registrado, el cambio aplica al proximo login (sincronizacion automatica via auth.sincronizar_rol_desde_whitelist).
-- Para forzar inmediatamente sin esperar al login:
UPDATE users SET depositos_operador = '[1]'::jsonb, admin = false
 WHERE mail = 'op1@dreamco.com.ar';
```

Para revocar: `UPDATE ... SET depositos_operador = '[]'::jsonb`.

Para promover a admin después: `UPDATE whitelist SET admin = true WHERE mail = '...'` + `UPDATE users SET admin = true WHERE mail = '...'`.

### Refresh de cookies SULG

`sulg_sync.py` lo hace solo cuando detecta cookies vencidas. Forzar manual: `python refresh_cookies.py`.

**Síntomas**:
- ~9 KB de respuesta = página de login → cookies vencidas.
- ~0.1 KB = redirect → cookie inconsistente.
- ~1 MB+ = OK.

Si el auto-refresh falla: revisar `SULG_USER` / `SULG_PASS` en `.env`, confirmar que `pdv.sulg.com.ar` responde, o ajustar selectores en `refresh_cookies.py` si SULG cambió el form (raro).

### Deploy a producción

#### Frontend (Cloudflare Pages)

```bash
cd catalogo
npm run build
npx wrangler pages deploy dist --project-name dreamco-pop-catalogo --branch=main
```

> **Regla**: siempre usar `--branch=main`. Sin ese flag wrangler despliega en preview (URL temporal),
> no en producción (`dreamco-pop-catalogo.pages.dev`). La rama de producción del proyecto está
> configurada como `main` en Cloudflare Pages. El drag-drop ya no se usa.

#### Backend (Render — auto-deploy desde GitHub)

```bash
git push origin master
# Render detecta el push y redeploya automáticamente con las env vars ya configuradas
```

**Env vars que necesita Render**:
- SMTP: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `PEDIDO_FROM`, `PEDIDO_TO`
- URLs: `FRONTEND_PUBLIC_URL`, `BACKEND_PUBLIC_URL`
- Supabase: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_DB_URL`
- Auth: `JWT_SECRET` (el mismo que local — sino los JWTs emitidos en dev no valen en prod)

**NO** poner `SULG_*` en Render — el sync corre solo en la laptop local.

#### Supabase (setup único)

1. Crear proyecto en [supabase.com](https://supabase.com) (región São Paulo).
2. Ejecutar `supabase_schema.sql` en SQL Editor (crea 5 tablas + seed de admins).
3. Copiar credenciales a `.env` y Render (ver `SUPABASE_SETUP.md`).

### Troubleshooting

- **`auth.db_query` se llama siempre como `auth.db_query(sql, params)` — sin `conn` como primer argumento**. La función maneja la conexión internamente. Llamarla con `(conn, sql, params)` causa TypeError → 500 sin CORS headers (el browser ve "Failed to fetch"). Nunca usar el patrón `with auth.get_db() as conn: auth.db_query(conn, ...)`.
- **Backend Render devuelve 500 en endpoints de auth**: probablemente `SUPABASE_DB_URL` mal tipeada o con password incorrecta → circuit breaker de Supabase. Revisar logs en Render + verificar env var + esperar ~10 min para que el circuit breaker se resetee.
- **JWT inválido / sesión expira todo el tiempo**: `JWT_SECRET` distinto entre local y Render. Usar **el mismo string** en ambos.
- **"Mail no autorizado" para un usuario que sí debería estar**: confirmar con `SELECT * FROM whitelist WHERE lower(mail) = 'xxx'`. El match es case-insensitive pero exige que el mail esté en la tabla.
- **Item sin foto (IMG SYNC PEND)**: revisar `tiene_foto` y `foto_url` en el JSON raw. Si vienen vacíos → falta cargar foto en PEDEVE/SULG. Si vienen con URL pero el archivo no bajó → revisar `data/sulg_sync.log` por errores de descarga.
- **Cold start de ~30s en el primer pedido del día**: Render free tier duerme el servicio tras 15 min inactivo. Es lo esperado; el segundo request ya es instantáneo.
- **Botones del mail (APROBAR/EDITAR/RECHAZAR) llevan a `localhost`**: faltan `FRONTEND_PUBLIC_URL` y `BACKEND_PUBLIC_URL` en Render (son vars separadas de `FRONTEND_URL`, que solo se usa para CORS). Setear las 3 independientemente.
- **Miniatura del mail sale rota / cuadrado gris**: antes del fix del 2026-04-22 el template hardcodeaba `.jpg`; items PNG/JPEG salían rotos. Ahora `ItemPedido.e` lleva la extensión real y el template arma `/fotos/{c}.{e}`. Si seguís viendo rota: el cliente de mail bloqueó la carga de imágenes externas (Gmail/Outlook a veces requieren click-to-load) o el dominio frontend no resuelve.
- **Mail se ve en dark mode con fondos grises**: Gmail/Outlook aplican auto-dark agresivo sobre fondos `#FFFFFF`. El template usa `#FEFEFE` (near-white) + `color-scheme: light only` + backgrounds inline en cada `<td>` para evitarlo. Si seguís viendo dark mode invertido, es una limitación del cliente específico (Outlook.com web suele ser el peor).

## 6. Próximos pasos sugeridos (en orden)

Sprint 7 cerrado. No hay deuda técnica bloqueante. Próximos posibles caminos:

1. **Módulo A — Despachos SULG** (bloqueado): ver sección "Falta / pendiente". Desbloquear capturando el endpoint con DevTools.
2. **Automatizar redeploy post-sync**: agregar al final de `run_sync.bat` el comando `npx wrangler pages deploy catalogo\dist --project-name dreamco-pop-catalogo --branch=main`. Requiere `wrangler login` previo (1 sola vez).
3. **Dashboard de pedidos históricos**: consumir `data/pedidos/*.json` en una pestaña. Migrar a tabla `pedidos` en Supabase si queremos persistencia real en prod (Render efímero).
4. **Alertas del sync programado**: si `exit != 0` en `scheduler.log`, mail/Slack/Telegram. SMTP ya configurado, reusable.
5. **Validar con usuarios reales** end-to-end (cuando aparezca el primer cliente piloto distinto de Dreamco).
6. **Multi-tenancy**: sacar `CLIENTE_ID = 2` hardcodeado de backend, sync, frontend, tests. Inevitable cuando entren clientes nuevos. Trabajo grande, no urgente; mientras tanto NO agregar más hardcodes específicos.
7. **Hardcodes Dreamco a migrar incrementalmente** (cuando se toquen esos archivos por otro motivo, no como sprint dedicado): logo, paleta `MARCA_COLORS`, textos UI con "Dreamco", mails admin del seed.
8. **Cargar las 20 fotos faltantes en SULG**: items con `tiene_foto: N`. Al próximo sync aparecen solas en el catálogo.
9. **Cruce con inventario interno** (POP / Dreamco) — pendiente de identificar la fuente interna.
10. **Auto-refresh del catálogo** cuando cambia `stock.json` (hoy hay que F5).

## Archivos críticos

- `sulg_sync.py` — script de sync (root).
- `refresh_cookies.py` — script Playwright para renovar cookies SULG.
- `backend.py` — FastAPI con endpoints de auth + pedidos + diff. Puerto via `$PORT`, CORS via `FRONTEND_URL`.
- `auth.py` — módulo de autenticación (bcrypt + JWT + OTP + reset + rate limit + mails). Incluye `sincronizar_rol_desde_whitelist` para refrescar admin/canales/tipos/depositos_operador desde whitelist al login.
- `stock_reservas.py` — Fase 6K. Reservar / liberar / consumir reserva contra `movimientos_stock` con transacción atómica. Usado por backend en crear/rechazar/editar/despachar pedidos.
- `supabase_schema.sql` — schema de la DB. Se ejecuta 1 sola vez en Supabase y los `ALTER TABLE` con `IF NOT EXISTS` son idempotentes para los upgrades de fase posteriores.
- `SUPABASE_SETUP.md` — guía paso a paso de setup de Supabase.
- `MANUAL_USUARIO.md` — manual para usuarios finales. Se renderiza dentro de la app con react-markdown.
- `Procfile`, `render.yaml` — config de deploy del backend a Render.
- `run_sync.bat` — wrapper de Windows Task Scheduler.
- `requirements.txt` — deps Python pineadas.
- `.env` — todas las credenciales (SULG + SMTP + Supabase + JWT) NO versionado.
- `.env.example` — template sin secretos (versionado).
- `.gitignore` — filtra `data/`, docs, `.env*` (con excepción a `.env.example` y `catalogo/.env.production`), `node_modules/`, `dist/`, fotos, stock.json.
- `catalogo/src/App.jsx` — componente raíz (~6200 líneas, AuthScreen + CatalogoPOP + sidebars + modales + footer + AlertasSidebar).
- `catalogo/src/usuarios.json` — legacy (ya solo tiene `admin_mail_contacto`; whitelist real vive en Supabase).
- `catalogo/.env.production` — `VITE_API_URL` para el build (versionado, sin secrets).
- `catalogo/public/LOGO_DREAMCO.png` — logo usado en header y mails.
- `catalogo/package.json`, `catalogo/vite.config.js` — config del front.
- `.claude/launch.json` — config de Claude Preview (dev server).
- `data/sulg_stock_YYYYMMDD.{xlsx,json}` — snapshots por corrida.
- `data/diff_YYYYMMDD.json` — diff de altas/bajas/cambios.
- `data/fotos/{codigo}.{jpg,png,jpeg}` — fotos bajadas de SULG.
- `catalogo/public/fotos/{codigo}.{jpg,png,jpeg}` — copia para Vite.
- `catalogo/public/data/stock.json` — feed slim de 232 items.
- `catalogo/public/data/diff_latest.json` — último diff para la pestaña Novedades.
- `catalogo/dist/` — build de producción (drag-drop a Cloudflare Pages).
- `data/sulg_sync.log`, `data/sulg_sync_log.csv` — logs del sync.
- `data/scheduler.log` — log del wrapper `run_sync.bat`.
- `data/backend.log` — log del backend (pedidos, mails, auth).
- `data/pedidos/{timestamp}_{cliente}.json` — backup inmutable de cada pedido.
- `LOGO_DREAMCO.png` (root) — copia maestra del asset.
- `Propuesta Sistema Gestion POP.pdf`, `Detalle funcional comentarios Javier.docx` — contexto funcional.
