# Security Best Practices Report

Fecha: 2026-05-03

## Resumen ejecutivo

El sistema tiene buenas bases: JWT firmado con allowlist de algoritmo, passwords con bcrypt, OTP con expiracion e intentos, SQL parametrizado, whitelist de registro y controles de rol para admin/operador. Los riesgos principales estan en hardening de produccion: tokens de workflow en URLs, docs OpenAPI publicas por default, CORS demasiado amplio para `*.pages.dev`, JWT en `localStorage`, falta visible de headers de seguridad y bus factor 1 en archivos sensibles.

## Hallazgos

### SEC-01 - High - Links de workflow con token en query string y TTL largo

Evidencia:
- `backend.py:80`: `WORKFLOW_LINK_TTL_SECONDS` default `259200` segundos (72 horas).
- `backend.py:127-131`: links de aprobar/rechazar/editar se construyen con `?token=...`.
- `backend.py:1697`, `backend.py:1711`, `backend.py:1820`, `backend.py:1839`: endpoints consumen `token` desde query/form URL.
- `catalogo/src/App.jsx:260`: modo editar llama `/api/pedido/{id}?token=...`.

Impacto:
Si un link se reenvia, queda en logs de proxy, historial, screenshots, correo o analytics, permite operar el workflow mientras el pedido siga pendiente y el token no haya expirado. El estado del pedido mitiga repeticion de aprobar/rechazar, pero no evita filtracion ni uso por terceros con acceso al link.

Fix recomendado:
- Bajar TTL default a algo mas corto para aprobacion, por ejemplo 24 horas.
- Guardar tokens de workflow server-side como hash de un solo uso o asociarlos a estado del pedido.
- Para rechazo, mover el token a un campo oculto POST despues de validar GET y usar `Referrer-Policy: no-referrer`.
- Considerar requerir login admin/operador para acciones sensibles, manteniendo el link solo como deep link.

### SEC-02 - Medium - OpenAPI/docs quedan habilitados por default

Evidencia:
- `backend.py:734`: `app = FastAPI(title=..., version=...)` sin `docs_url=None`, `redoc_url=None`, `openapi_url=None`.

Impacto:
En produccion expone rutas internas, shapes y endpoints admin a cualquier visitante del backend. No es auth bypass, pero ayuda al reconocimiento de ataque.

Fix recomendado:
- Configurar `docs_url`, `redoc_url` y `openapi_url` segun entorno.
- En prod: deshabilitar o proteger con auth/admin o allowlist.

### SEC-03 - Medium - CORS acepta cualquier subdominio `pages.dev`

Evidencia:
- `backend.py:745-754`: fallback `FRONTEND_URL_REGEX = r"https://.*\.pages\.dev$"`.

Impacto:
Cualquier sitio en Cloudflare Pages queda como origen CORS permitido. Como el backend usa `Authorization` header y no cookies, el riesgo requiere que el atacante obtenga o induzca uso de un JWT, pero sigue ampliando innecesariamente la superficie.

Fix recomendado:
- Restringir a `https://dreamco-pop-catalogo.pages.dev` y, si hacen falta previews, usar regex especifica del proyecto.
- Separar `FRONTEND_URL_REGEX` de prod y dev; default prod sin regex amplio.

### SEC-04 - Medium - JWT persistido en `localStorage`

Evidencia:
- `catalogo/src/App.jsx:23`: `localStorage.getItem(JWT_KEY)` para inyectar Bearer.
- `catalogo/src/App.jsx:557`: `localStorage.setItem(JWT_KEY, token)`.
- `auth.py:37`: sesion JWT dura 7 dias.

Impacto:
Ante cualquier XSS o extension maliciosa con acceso al origen, el token es exfiltrable y usable por 7 dias. No detecte `dangerouslySetInnerHTML` ni `rehype-raw`, lo cual baja probabilidad, pero el impacto de una XSS seria alto.

Fix recomendado:
- Agregar CSP fuerte en Cloudflare Pages y backend HTML.
- Reducir TTL o introducir rotacion/refresh server-side.
- A mediano plazo evaluar cookie `HttpOnly; Secure; SameSite=Lax` si el dominio/backend se puede alinear para evitar complejidad CORS/CSRF.

### SEC-05 - Medium - Modelos Pydantic aceptan campos extra por default

Evidencia:
- `backend_app/schemas.py:4-124`: modelos `BaseModel` sin `ConfigDict(extra="forbid")`.

Impacto:
Los campos extra son ignorados por defecto en Pydantic v2. Esto reduce riesgo de mass assignment porque no se escriben automaticamente, pero dificulta detectar payloads inesperados y errores de clientes. En endpoints admin o pedidos conviene fallar cerrado.

Fix recomendado:
- Crear base model local con `model_config = ConfigDict(extra="forbid")`.
- Aplicarlo a inputs de escritura: auth, pedidos, depositos, productos, movimientos y transferencias.
- Mantener excepciones solo si hay compatibilidad legacy documentada.

### SEC-06 - Low/Medium - Headers de seguridad no visibles en repo

Evidencia:
- `catalogo/index.html` y `catalogo/vite.config.js` no definen CSP/headers.
- `render.yaml`/`Procfile` no agregan headers en backend.

Impacto:
Faltan defensas de navegador contra XSS, clickjacking, MIME sniffing y fuga de referrer. Puede estar configurado en Cloudflare/Render, pero no es visible ni reproducible desde el repo.

Fix recomendado:
- Agregar `_headers` para Cloudflare Pages con CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` y `frame-ancestors`.
- Agregar middleware de headers para HTML backend o configurar en Render/edge.

### SEC-07 - Medium - Bus factor 1 en codigo sensible

Evidencia:
- `docs/security/ownership-map-out/summary.json`: `people=1`.
- Hotspots: `auth.py`, `backend.py`, `catalogo/src/App.jsx`, `pedidos_db.py`, `stock_*.py`, `supabase_schema.sql`, `render.yaml`.

Impacto:
Riesgo operativo y de seguridad: cambios en auth/stock/pedidos dependen de una sola persona historica, con poco control cruzado.

Fix recomendado:
- Crear checklist de review para cambios en archivos sensibles.
- Agregar `CODEOWNERS` o equivalente aunque sea interno.
- Documentar decisiones de auth/deploy en `docs/security/`.

## Controles positivos observados

- `auth.py:143`: JWT decodifica con `algorithms=[JWT_ALGO]` y valida `exp`.
- `auth.py:135`: tokens firmados; no se guardan secrets en JWT.
- `auth.py`: OTP con expiracion e intentos; rate limit de login.
- Password hashing con bcrypt segun `requirements.txt` y schema.
- SQL mayormente parametrizado (`cur.execute(sql, params)` / `db_query(sql, params)`).
- HTML de mails/paginas usa helpers de escape (`html_escape`, `html_escape_br`) en puntos sensibles.
- `npm audit --omit=dev`: 0 vulnerabilidades conocidas.
- `pip-audit -r requirements.txt`: 0 vulnerabilidades conocidas.

## Validaciones ejecutadas

- `npm run build` en `catalogo`: OK.
- `npm audit --omit=dev --json`: 0 vulnerabilidades prod.
- `pip-audit -r requirements.txt -f json`: 0 vulnerabilidades conocidas.
- Playwright screenshots login desktop/mobile: `output/playwright/login-desktop.png`, `output/playwright/login-mobile.png`.
- Ownership map: `docs/security/ownership-map-out/`.
