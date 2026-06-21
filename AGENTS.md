# AGENTS.md

Instrucciones para Codex al trabajar en esta copia del proyecto `Sistema_Gestion_POP`.

## Idioma y comunicación

- Responder siempre en español rioplatense.
- Explicar brevemente los comandos antes de ejecutarlos.
- Si aparece un error técnico en inglés, traducirlo y explicar su impacto en español.
- Pedir confirmación antes de comandos sensibles: borrados, sobrescrituras masivas, cambios de credenciales, pushes, deploys o acciones sobre servicios externos.
- Ser directo y práctico: primero hechos, después riesgos y próximos pasos.

## Alcance de trabajo

- Esta carpeta es una copia de trabajo:
  `C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP`
- No modificar archivos fuera de esa carpeta.
- No tocar la carpeta original:
  `C:\Users\Javo\Projects\Sistema_Gestion_POP`
- No subir cambios a repositorios remotos sin autorización explícita.
- No cambiar credenciales, tokens, cookies ni variables sensibles.
- No borrar archivos ni carpetas completas sin confirmación.
- Antes de cambios grandes, proponer plan.
- Después de cambios, listar archivos modificados y validaciones ejecutadas.

## Flujo de trabajo esperado

1. Analizar primero el contexto local.
2. Proponer plan cuando el cambio sea grande o tenga riesgo.
3. Modificar de a pasos chicos y reversibles.
4. Validar con comandos concretos.
5. Documentar cambios relevantes en `README.md` cuando corresponda.

## Objetivo del proyecto

Sistema de gestión de material POP para Dreamco. Tiene tres partes integradas:

1. Sync de stock (`sulg_sync.py`): descarga inventario desde SULG/PEDEVE, genera outputs en `data/`, baja fotos y produce JSON slim para el catálogo.
2. Catálogo web (`catalogo/`): frontend React/Vite para navegar stock, filtrar por marca/tipo/canal y armar pedidos internos.
3. Backend + auth (`backend.py` + `auth.py`): API FastAPI con autenticación, pedidos, mails corporativos, aprobaciones/rechazos y diff de stock.

Identificadores fijos:

- `CLIENTE_ID = 2` para Dreamco.
- `DEPOSITO_ID = 1`.

## URLs y servicios

- Catálogo producción: `https://dreamco-pop-catalogo.pages.dev`
- Backend producción: `https://dreamco-pop-backend.onrender.com`
- Health check: `https://dreamco-pop-backend.onrender.com/api/health`
- Repo GitHub original: `https://github.com/jfensterseifer-dot/Sistema_Gestion_POP` privado.
- Supabase project: `https://imwpwexzyziurwwhhshu.supabase.co`

No ejecutar deploys, pushes ni cambios remotos sin autorización.

## Stack técnico

### Backend y sync

- Python global, sin venv según el contexto histórico del proyecto.
- Dependencias en `requirements.txt`:
  - `requests`
  - `pandas`
  - `openpyxl`
  - `python-dotenv`
  - `playwright`
  - `fastapi`
  - `uvicorn[standard]`
  - `python-multipart`
  - `psycopg[binary]`
  - `bcrypt`
  - `PyJWT`

### Frontend

- React + Vite en `catalogo/`.
- Dependencias principales:
  - `lucide-react`
  - `react-markdown`
  - `remark-gfm`
- Estilos mayormente inline dentro de `catalogo/src/App.jsx`.
- Dev server esperado: `http://localhost:5173`.
- Backend local esperado: `http://127.0.0.1:5174`.
- `catalogo/vite.config.js` proxya `/api` al backend local.
- `catalogo/.env.production` contiene `VITE_API_URL`; es versionable porque no contiene secretos.

### Base de datos

- Supabase PostgreSQL.
- El backend conecta con `SUPABASE_DB_URL` usando `psycopg`.
- El Transaction Pooler requiere `prepare_threshold=None`.
- La Data API de Supabase está desactivada; el backend es la única superficie esperada.

Tablas principales definidas en `supabase_schema.sql`:

- `whitelist`
- `users`
- `otp_codes`
- `password_resets`
- `login_attempts`
- `pedidos` si ya se aplicó la migración correspondiente.

## Archivos críticos

- `backend.py`: FastAPI, endpoints de auth, pedidos, diff, mails y páginas HTML de aprobación/rechazo.
- `auth.py`: DB, bcrypt, JWT, OTP, reset password, rate limiting y mails de auth.
- `pedidos_db.py`: persistencia y consulta de pedidos en base de datos.
- `sulg_sync.py`: sync de stock, fotos, JSON slim, diffs y logs.
- `refresh_cookies.py`: Playwright para renovar cookies SULG.
- `migrate_pedidos_to_db.py`: migración de backups JSON a DB.
- `supabase_schema.sql`: schema de Supabase.
- `requirements.txt`: dependencias Python.
- `render.yaml` y `Procfile`: deploy backend en Render.
- `run_sync.bat`: wrapper para Windows Task Scheduler.
- `catalogo/src/App.jsx`: frontend completo; archivo grande y sensible.
- `catalogo/package.json`: scripts y dependencias frontend.
- `catalogo/vite.config.js`: proxy de desarrollo.
- `MANUAL_USUARIO.md`: manual que se renderiza dentro de la app.
- `SUPABASE_SETUP.md`: setup de Supabase.
- `.env`: credenciales locales, no versionar ni modificar sin pedido explícito.
- `.env.example`: template versionable sin secretos.
- `.gitignore`: protege `data/`, `.env`, `node_modules/`, `dist/`, fotos y datos generados.

## Datos y artefactos generados

Estos archivos o carpetas suelen ser regenerables y/o ignorados por git:

- `data/`
- `data/fotos/`
- `data/pedidos/`
- `data/sulg_sync.log`
- `data/scheduler.log`
- `catalogo/public/fotos/`
- `catalogo/public/data/stock.json`
- `catalogo/public/data/diff_latest.json`
- `catalogo/dist/`
- `catalogo/node_modules/`

No borrar artefactos generados sin confirmar, porque pueden ser útiles para debugging o para operar localmente.

## Backend: comportamiento importante

Endpoints de auth bajo `/api/auth/*`:

- `POST /api/auth/register`
- `POST /api/auth/verify-otp`
- `POST /api/auth/resend-otp`
- `POST /api/auth/login`
- `POST /api/auth/forgot-password`
- `POST /api/auth/reset-password`
- `GET /api/auth/me`

Endpoints de pedidos y stock:

- `POST /api/pedido`: requiere JWT.
- `GET /api/pedido/{id}`: obtiene backup/pedido para edición.
- `GET /api/pedido/{id}/aprobar`: aprobación por link.
- `GET /api/pedido/{id}/rechazar`: formulario de rechazo.
- `POST /api/pedido/{id}/rechazar`: registra motivo y rechaza.
- `GET /api/pedidos`: listado.
- `GET /api/diff/latest`: último diff.
- `GET /api/health`: liveness.

Seguridad actual:

- JWT HS256 con `JWT_SECRET`.
- bcrypt para passwords.
- Registro restringido por `whitelist`.
- OTP de 6 dígitos, expiración corta e intentos limitados.
- Reset password por token de un solo uso.
- Rate limit de login.

## Sync SULG

`sulg_sync.py` orquesta:

1. Crear sesión con cookies y headers.
2. Descargar HTML de stock desde `https://pdv.sulg.com.ar/StockReporte/GetData`.
3. Detectar cookies vencidas y refrescarlas con `refresh_cookies.py`.
4. Parsear `myData = [...]`.
5. Normalizar datos con pandas.
6. Guardar XLSX/JSON/CSV.
7. Descargar fotos.
8. Copiar fotos al catálogo.
9. Exportar `catalogo/public/data/stock.json`.
10. Generar `diff_latest.json`.

Síntomas conocidos:

- Respuesta de aprox. 1 MB: OK.
- Respuesta de aprox. 9 KB: página de login, cookies vencidas.
- Respuesta muy chica: redirect o cookie inconsistente.

No modificar credenciales SULG ni `.env` sin pedido explícito.

## Frontend: estructura clave

`catalogo/src/App.jsx` concentra:

- `CatalogoPOP`: componente raíz.
- `AuthScreen`: login, registro, OTP, forgot y reset password.
- `apiCall()` / `authFetch()`: llamadas con JWT.
- `MaterialCard`, `DetalleModal`, `ItemImage`, `MaterialPlaceholder`.
- `CarritoSidebar`, `CarritoRow`.
- `NovedadesSidebar`.
- `AppFooter`.
- `PolicyModal`.
- `ManualModal`.

Reglas para tocar el frontend:

- Hacer cambios localizados.
- Evitar refactors grandes sin plan.
- Mantener el diseño corporativo y sobrio.
- Usar `lucide-react` si hacen falta íconos.
- Cuidar mobile y desktop.
- Verificar que los textos no se superpongan ni rompan botones/cards.

## Operación local

Backend:

```powershell
cd C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP
python backend.py
```

Frontend:

```powershell
cd C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\catalogo
npm run dev
```

Build frontend:

```powershell
cd C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\catalogo
npm run build
```

Validación Python básica:

```powershell
cd C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP
python -m py_compile backend.py auth.py pedidos_db.py sulg_sync.py refresh_cookies.py migrate_pedidos_to_db.py
```

Sync manual:

```powershell
cd C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP
python sulg_sync.py
```

El sync puede tocar datos, fotos, cookies y servicios externos. Pedir confirmación antes de ejecutarlo si no fue pedido explícitamente.

## Deploy

Frontend:

```powershell
cd C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\catalogo
npm run build
```

Después se sube `catalogo/dist/` manualmente a Cloudflare Pages. No hacerlo sin autorización.

Backend:

- Render redeploya desde GitHub al hacer push a `master`.
- No ejecutar `git push`, crear PR ni hacer deploy sin autorización explícita.

Variables esperadas en Render:

- SMTP: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `PEDIDO_FROM`, `PEDIDO_TO`
- URLs: `FRONTEND_PUBLIC_URL`, `BACKEND_PUBLIC_URL`, `FRONTEND_URL`
- Supabase: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_DB_URL`
- Auth: `JWT_SECRET`

## Decisiones de diseño a respetar

- Supabase se usa porque Render free tiene disco efímero.
- JWT stateless evita sesiones server-side.
- Registro solo por whitelist.
- Data API de Supabase desactivada.
- `catalogo/.env.production` se versiona porque solo contiene URL pública.
- Las fotos se descargan con Python y se sirven estáticas desde Vite/Cloudflare.
- El campo `e` en el JSON slim define extensión real de foto (`jpg`, `png`, `jpeg`).
- Los pedidos usan numeración legible por fecha.
- El rechazo exige motivo.
- El modo edición usa `editado_de`.
- El manual se renderiza dentro de la app, no como link a GitHub.

## Pendientes conocidos

- Validar el flujo real con Trade Marketing.
- Cargar fotos faltantes en SULG.
- Automatizar redeploy post-sync.
- Identificar fuente de inventario interno POP/Dreamco.
- Alertas si falla el sync programado.
- Dashboard de pedidos históricos.
- UI admin para gestionar whitelist.
- Auto-refresh del catálogo cuando cambia `stock.json`.

## Regla universal: sincronizar los 4 archivos de contexto

Siempre que se modifique cualquiera de estos archivos, actualizar los cuatro al mismo tiempo:

- `CLAUDE.md` — contexto para Claude Code
- `GEMINI.md` — copia idéntica de `CLAUDE.md`
- `CODEX.md` — copia idéntica de `CLAUDE.md`
- `AGENTS.md` — este archivo; estructura propia, actualizar equivalentemente

## Riesgos y cuidados

- `catalogo/src/App.jsx` es grande: evitar cambios masivos sin tests.
- `backend.py` mezcla API, HTML y mails: tocar con cuidado.
- `.env` contiene secretos: no imprimir, no commitear, no modificar sin permiso.
- `data/` puede tener evidencia útil de sync y pedidos.
- Render free tiene cold start.
- El scraping de SULG puede romperse si cambia el HTML o el login.
- Antes de afirmar que algo quedó listo, ejecutar validación acorde al cambio.

## Estado Git

Esta copia puede estar sin commit inicial. Si git falla por permisos al crear `.git/index.lock`, explicarlo y pedir autorización antes de reintentar con permisos elevados.

No hacer commits, pushes ni resets sin pedido explícito.
