# Threat Model - Sistema Gestion POP

Fecha: 2026-05-03

## Executive summary

El riesgo principal esta en los bordes entre mail, navegador y backend: links de workflow con tokens en URL, JWT persistido en browser storage y endpoints publicos de accion por mail. El backend tiene buenas defensas de base para auth y SQL, pero necesita hardening de produccion en CORS, docs, headers, vida util de tokens y controles de operacion.

## Scope and assumptions

In scope:
- Runtime backend: `backend.py`, `auth.py`, `pedidos_db.py`, `stock_*.py`, `backend_app/`.
- Frontend: `catalogo/src/App.jsx`, `catalogo/vite.config.js`, `catalogo/index.html`.
- Sync/import: `sulg_sync.py`, `refresh_cookies.py`, `importar_stock_inicial.py`.
- Config/deploy: `requirements.txt`, `render.yaml`, `Procfile`, `.env.example`, `supabase_schema.sql`.

Out of scope:
- Config real de Cloudflare/Render/Supabase fuera del repo.
- Validacion con credenciales reales de Trade Marketing.
- Pruebas de intrusion contra produccion.

Assumptions:
- Backend Render y frontend Cloudflare son publicos en internet.
- Usuarios son internos/whitelist, pero un atacante externo puede ver endpoints publicos y formularios.
- Links de aprobar/rechazar/editar viajan por mail y pueden ser reenviados.
- Supabase Data API sigue desactivada; backend es la superficie primaria de DB.

Open questions:
- Si Cloudflare/Render ya setean CSP, frame-ancestors, referrer-policy y nosniff.
- Si los links de workflow se consideran aprobacion delegada sin login por decision funcional.
- Cantidad real de usuarios/operadores y criticidad de pedidos erroneamente aprobados.

## System model

### Primary components

- Frontend React/Vite: login, catalogo, carrito, admin y manual. Evidencia: `catalogo/src/App.jsx`.
- Backend FastAPI: auth, pedidos, stock, admin, workflow por mail. Evidencia: `backend.py`.
- Auth/Supabase PostgreSQL: users, whitelist, OTP, reset, pedidos, stock. Evidencia: `auth.py`, `supabase_schema.sql`.
- Mail SMTP: envia OTP, reset y workflow de pedidos. Evidencia: `auth.py`, `backend.py`.
- Sync SULG: toma cookies/credenciales locales, descarga stock y fotos. Evidencia: `sulg_sync.py`, `refresh_cookies.py`.

### Data flows and trust boundaries

- Usuario -> Frontend: credenciales, pedidos, filtros; canal HTTPS; validacion primaria en React y backend.
- Frontend -> Backend: JSON + `Authorization: Bearer`; HTTP(S); auth JWT; Pydantic valida tipos basicos.
- Backend -> Supabase: SQL parametrizado; credencial `SUPABASE_DB_URL`; integridad depende de backend.
- Backend -> SMTP: OTP/reset/workflow; TLS SMTP; secretos en variables de entorno.
- Aprobador mail -> Backend/Frontend: token workflow en URL; HMAC + TTL; sin login obligatorio para aprobar/rechazar/editar.
- Sync local -> SULG/PEDEVE: cookies SULG y requests; datos externos tratados como inventario fuente.
- Backend -> filesystem local/Render: backups JSON y logs; en Render el disco puede ser efimero.

#### Diagram

```mermaid
flowchart LR
  U["Usuario interno"] --> F["Frontend React"]
  F --> B["Backend FastAPI"]
  B --> DB["Supabase Postgres"]
  B --> M["SMTP Mail"]
  M --> A["Aprobador por mail"]
  A --> B
  A --> F
  S["Sync local SULG"] --> P["SULG PEDEVE"]
  S --> FS["Stock JSON y fotos"]
  FS --> F
  B --> L["Backups y logs"]
```

## Assets and security objectives

| Asset | Why it matters | Security objective |
|---|---|---|
| JWT y workflow tokens | Permiten operar catalogo, pedidos y acciones de workflow | C/I |
| Password hashes y OTP/reset | Compromiso permite toma de cuenta | C/I |
| Whitelist, roles, canales, depositos | Define quien puede entrar y operar stock | I |
| Pedidos y estados | Aprobaciones/rechazos/despacho impactan operacion real | I/A |
| Stock por deposito | Integridad critica para pedidos y despachos | I/A |
| SMTP credentials | Envio de mails corporativos y reset | C/I |
| SULG cookies/credenciales | Acceso a fuente de stock/fotos | C/I |
| Logs/backups | Auditoria y recuperacion; pueden contener PII | C/I |

## Attacker model

### Capabilities

- Visitante externo puede alcanzar backend y frontend publicos.
- Usuario interno autenticado puede intentar abusar de filtros, pedidos, deposito y admin UI.
- Receptor/tercero con link de mail puede usar workflow si el token sigue vigente.
- Atacante con XSS o extension maliciosa puede leer `localStorage`.

### Non-capabilities

- No se asume acceso directo a Supabase ni `.env`.
- No se asume control del dominio Cloudflare/Render.
- No se asume credenciales validas de usuario salvo en amenazas internas.

## Entry points and attack surfaces

| Surface | How reached | Trust boundary | Notes | Evidence |
|---|---|---|---|---|
| Auth API | `/api/auth/*` | Internet -> backend | Registro whitelist, login, OTP, reset | `backend.py:780-920`, `auth.py` |
| Catalog stock | `/api/catalogo/stock` | Frontend -> backend | Requiere JWT | `backend.py:1303` |
| Pedido create | `/api/pedido` POST | Frontend -> backend -> DB/mail | Requiere JWT | `backend.py:1962` |
| Workflow approve/reject/edit | Mail link -> backend/frontend | Mail/browser -> backend | Token en URL | `backend.py:127-131`, `backend.py:1711`, `backend.py:1839` |
| Admin stock/depositos | `/api/admin/*` | Admin frontend -> backend | Requiere admin | `backend.py:942`, `backend.py:1342+` |
| Despacho | `/api/pedido/{id}/despachar` | Operador/admin -> backend | Requiere operador deposito | `backend.py:967`, `backend.py:1887` |
| Manual Markdown | bundled MD -> React | Repo content -> UI | Sin `rehype-raw` observado | `catalogo/src/App.jsx:4552` |
| Sync SULG | local script -> SULG | local secrets -> external | Cookies y scraping | `sulg_sync.py`, `refresh_cookies.py` |

## Top abuse paths

1. Atacante obtiene link de aprobacion reenviado -> usa token vigente -> aprueba/rechaza pedido pendiente -> altera workflow operativo.
2. Atacante logra XSS o extension maliciosa -> lee JWT de `localStorage` -> llama endpoints autenticados hasta 7 dias.
3. Sitio malicioso en `pages.dev` + JWT robado -> CORS permite lectura desde origen no Dreamco -> exfiltra datos API.
4. Visitante externo consulta `/docs`/`/openapi.json` -> descubre endpoints admin/workflow -> mejora ataques de enumeracion.
5. Usuario interno sin permiso intenta manipular `deposito_id` -> backend debe sostener validacion por deposito -> riesgo si falta check en endpoint nuevo.
6. Error o abuso de admin stock -> modifica stock/reservas -> pedidos y despachos quedan inconsistentes.
7. Falla de sync SULG o cookies vencidas -> stock desactualizado -> decisiones operativas incorrectas.
8. Compromiso SMTP -> envio de links falsos/reset -> phishing interno y toma de cuenta.

## Threat model table

| Threat ID | Threat source | Prerequisites | Threat action | Impact | Impacted assets | Existing controls | Gaps | Recommended mitigations | Detection ideas | Likelihood | Impact severity | Priority |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TM-001 | Tercero con link | Link reenviado/logueado; pedido pendiente | Usar token workflow | Aprobacion/rechazo/edicion no autorizada | Pedidos, stock reservado | HMAC + TTL + estado pendiente (`backend_app/workflow_tokens.py`) | Token en URL, TTL 72h, no un solo uso | TTL 24h, tokens hash server-side, optional login, no-referrer | Log de IP/user-agent por accion; alertas por acciones fuera de horario | Medium | High | High |
| TM-002 | XSS/extension | Codigo ejecuta en origen frontend | Robar JWT de localStorage | Acceso API como usuario | JWT, pedidos, stock | React escaping, sin raw HTML observado | Sin CSP visible; JWT 7 dias en localStorage | CSP, reducir TTL, evaluar HttpOnly cookie | Alertas por JWT usado desde IP/UA nuevo | Medium | High | High |
| TM-003 | Atacante web | Origen `*.pages.dev`; JWT disponible | Leer API via CORS | Exfiltracion de datos API | Pedidos, stock, usuarios publicos | Bearer no se adjunta automaticamente | Regex CORS amplio | Restringir CORS a dominio exacto/previews propias | Logs de Origin no esperado | Low/Medium | Medium | Medium |
| TM-004 | Visitante externo | Backend publico | Enumerar OpenAPI/docs | Reconocimiento de endpoints | API surface | Auth en endpoints sensibles | Docs default publicas | Deshabilitar/proteger docs prod | Requests a `/docs`, `/openapi.json` | Medium | Medium | Medium |
| TM-005 | Usuario interno | JWT valido | Mandar payload con campos extra | Confusion/abuso si endpoint futuro usa dict | Pedidos, stock | Pydantic modelos tipados | Extra fields ignorados | `extra="forbid"` en inputs | Logs de 422 por payload inesperado | Medium | Medium | Medium |
| TM-006 | Admin/operador o bug | Acceso privilegiado | Ajuste/transferencia incorrecta | Stock inconsistente | Stock, pedidos | Roles admin/operador, movimientos append-only | Falta doble aprobacion para cambios grandes | Umbrales, confirmaciones, auditoria visible | Alertas por ajustes grandes | Medium | High | High |
| TM-007 | Falla externa | SULG cambia HTML/cookies | Sync trae stock/fotos incompletos | Catalogo desactualizado | Stock, fotos | Logs y deteccion de respuesta chica | Sin alerta proactiva visible | Alertas scheduler/sync, dashboard estado | Mail/alerta si sync falla o baja cantidad | Medium | Medium | Medium |
| TM-008 | Compromiso SMTP | Credencial SMTP filtrada | Enviar mails/reset falsos | Phishing/toma de cuenta | SMTP, usuarios | App password revocable | Sin deteccion visible | Rotacion, 2FA, alertas Gmail, DKIM/SPF/DMARC | Alertas por volumen/destinos raros | Low | High | Medium |

## Criticality calibration

- Critical: auth bypass pre-login; lectura/escritura directa de Supabase; exposicion de `JWT_SECRET`/SMTP/SULG; aprobacion masiva sin token.
- High: uso no autorizado de workflow; robo de JWT; cambios de stock/pedidos por rol incorrecto.
- Medium: reconocimiento via docs; CORS amplio; campos extra ignorados; falta de headers defensivos.
- Low: problemas esteticos no bloqueantes; disclosure menor sin datos sensibles; hardening operativo pendiente.

## Focus paths for security review

| Path | Why it matters | Related Threat IDs |
|---|---|---|
| `backend.py` | Rutas, workflow HTML, CORS, pedidos, admin | TM-001, TM-003, TM-004, TM-006 |
| `auth.py` | JWT, OTP, reset, SMTP, DB auth | TM-002, TM-008 |
| `backend_app/workflow_tokens.py` | Firma y expiracion de links de mail | TM-001 |
| `backend_app/schemas.py` | Validacion de entradas | TM-005 |
| `catalogo/src/App.jsx` | Token storage, llamadas API, manual, admin UI | TM-002, TM-006 |
| `pedidos_db.py` | Persistencia y estados de pedidos | TM-001, TM-006 |
| `stock_reservas.py` | Reservas/liberacion de stock por pedido | TM-006 |
| `stock_movimientos.py` | Ajustes y auditoria de movimientos | TM-006 |
| `stock_transferencias.py` | Transferencias entre depositos | TM-006 |
| `sulg_sync.py` | Ingesta externa de stock/fotos | TM-007 |
| `refresh_cookies.py` | Manejo de credenciales/cookies SULG | TM-007 |
| `render.yaml` / `Procfile` | Config runtime backend | TM-004 |
| `catalogo/.env.production` | Config publica frontend | TM-003 |
| `supabase_schema.sql` | Controles de datos, roles y auditoria | TM-006 |

## Quality check

- Entry points descubiertos cubiertos: auth, pedidos, workflow, admin stock, sync, frontend manual.
- Trust boundaries cubiertos: browser/backend, backend/DB, backend/SMTP, mail/backend, sync/SULG.
- Runtime separado de tooling: si; `npm audit`, `pip-audit` y ownership map se reportan como verificaciones.
- Clarificaciones de usuario: se procedio con supuestos explicitos porque el pedido fue avanzar directo.
- Open questions listadas arriba.
