# Sistema Gestion POP - Dreamco

Sistema interno para gestionar material POP de Dreamco. Integra tres piezas:

- Sync SULG/PEDEVE: descarga stock, fotos y diferencias de inventario.
- Catalogo web: frontend React/Vite para navegar stock y armar pedidos.
- Backend FastAPI: autenticacion, pedidos, mails de aprobacion/rechazo y consulta de novedades.

## Estructura principal

- `sulg_sync.py`: sincroniza stock desde SULG, genera archivos en `data/` y exporta datos slim para el catalogo.
- `refresh_cookies.py`: renueva cookies SULG con Playwright y actualiza `.env`.
- `backend.py`: app FastAPI, endpoints HTTP, mails y paginas HTML de aprobacion/rechazo.
- `auth.py`: autenticacion, JWT, bcrypt, OTP, reset password, rate limit y conexion a Supabase.
- `pedidos_db.py`: persistencia de pedidos en Supabase PostgreSQL.
- `catalogo/`: frontend React/Vite.
- `supabase_schema.sql`: schema esperado para Supabase.
- `MANUAL_USUARIO.md`: manual renderizado dentro del catalogo.

## Requisitos

Backend y sync:

- Python global.
- Dependencias en `requirements.txt`.
- Variables locales en `.env`, creado desde `.env.example`.

Frontend:

- Node.js/npm.
- Dependencias en `catalogo/package-lock.json`.

## Configuracion local

Crear `.env` desde `.env.example` y completar valores reales localmente. No commitear `.env`.

```powershell
Copy-Item .env.example .env
```

Instalar dependencias Python si hace falta:

```powershell
pip install -r requirements.txt
```

Instalar dependencias frontend:

```powershell
cd catalogo
npm install
```

## Uso local

Backend local:

```powershell
python backend.py
```

Frontend local:

```powershell
cd catalogo
npm run dev
```

URLs esperadas:

- Frontend: `http://localhost:5173`
- Backend: `http://127.0.0.1:5174`
- Health check local: `http://127.0.0.1:5174/api/health`

## Admin stock POP

El panel admin del catalogo permite operar inventario POP por deposito:

- Inventario: vista por deposito o consolidada, busqueda, ajustes manuales y export XLSX.
- Depositos: alta, edicion de nombre/codigo y activacion/desactivacion.
- Transferencias: movimiento de stock disponible entre depositos, con trazabilidad en movimientos.

Depositos base esperados para Dreamco:

- `BUENOS_AIRES`: DEPOSITO BUENOS AIRES.
- `CORDOBA`: DEPOSITO CORDOBA.
- `ROSARIO`: DEPOSITO ROSARIO.
- `MENDOZA`: DEPOSITO MENDOZA.

Las transferencias registran una salida en el deposito origen y una entrada en el deposito destino. Pedidos/reservas por deposito quedan fuera de esta fase.

## Validacion local

La checklist completa esta en `docs/CHECKLIST_VALIDACION_LOCAL.md`.

Comandos base:

```powershell
python -m py_compile backend.py auth.py pedidos_db.py sulg_sync.py refresh_cookies.py migrate_pedidos_to_db.py
cd catalogo
npm run lint
npm run build
```

## Sync SULG

`sulg_sync.py` toca datos locales, fotos, cookies y servicios externos. No ejecutarlo como validacion basica.

Ejecucion manual, solo cuando corresponda:

```powershell
python sulg_sync.py
```

Outputs habituales:

- `data/`
- `data/fotos/`
- `catalogo/public/data/stock.json`
- `catalogo/public/data/diff_latest.json`
- `catalogo/public/fotos/`

## Deploy

No hay deploy automatico desde esta copia local. No hacer `git push`, deploys ni cambios sobre servicios externos sin autorizacion explicita.

Frontend produccion:

- Build con `cd catalogo; npm run build`.
- Publicacion manual de `catalogo/dist/` en Cloudflare Pages.

Backend produccion:

- Render corre `uvicorn backend:app --host 0.0.0.0 --port $PORT`.
- Las variables sensibles viven en el dashboard de Render, no en git.

## Seguridad operativa

- No imprimir ni commitear `.env`.
- No hardcodear cookies, passwords, JWT secrets ni URLs privadas.
- `catalogo/.env.production` solo debe contener variables publicas `VITE_*`.
- `refresh_cookies.py` reescribe `.env`; usarlo con cuidado.
- El registro depende de whitelist en Supabase.

## Documentacion relacionada

- `AGENTS.md`: reglas de trabajo para Codex en esta copia.
- `SUPABASE_SETUP.md`: setup de Supabase.
- `MANUAL_USUARIO.md`: manual para usuarios finales.
- `docs/INVENTARIO_ARCHIVOS.md`: inventario operativo de archivos.
- `docs/CHECKLIST_VALIDACION_LOCAL.md`: validaciones recomendadas.
