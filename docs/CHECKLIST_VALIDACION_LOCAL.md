# Checklist de validacion local

Checklist operativo para validar cambios sin tocar servicios externos ni datos productivos.

## 1. Estado del repo

```powershell
git status --short --branch
```

Esperado:

- Rama actual visible.
- Sin cambios inesperados.

## 2. Validacion Python estatica basica

Desde la raiz del proyecto:

```powershell
py -m py_compile backend.py auth.py pedidos_db.py sulg_sync.py refresh_cookies.py migrate_pedidos_to_db.py
```

Impacto:

- No ejecuta el backend.
- No conecta a Supabase.
- No corre el sync.
- Solo valida sintaxis/importacion de bytecode.

Nota Windows:

- En algunas sesiones `python` puede no estar en el PATH. Si el launcher de Python esta disponible, usar `py`.

## 3. Validacion frontend

Desde `catalogo/`:

```powershell
npm.cmd run lint
npm.cmd run build
```

Impacto:

- `npm.cmd run lint` revisa reglas configuradas de ESLint.
- `npm.cmd run build` genera `catalogo/dist/`.
- `dist/` es un artefacto local ignorado por git.

Notas Windows / Codex Desktop:

- PowerShell puede bloquear `npm.ps1` por politica de ejecucion de scripts. Usar `npm.cmd` evita ese problema.
- Dentro de Codex Desktop, `npm.cmd run build` puede fallar con `spawn EPERM` al cargar `vite.config.js`. Si pasa eso, validar el build manualmente desde un PowerShell normal.

## 4. Backend local

Desde la raiz:

```powershell
py backend.py
```

URL esperada:

- `http://127.0.0.1:5174`

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:5174/api/health
```

Esperado:

```json
{"status":"ok","service":"dreamco-pop-backend"}
```

Notas:

- Endpoints de auth y pedidos pueden requerir `.env` completo y Supabase accesible.
- Errores de SMTP no deberian bloquear validacion de health.

## 5. Frontend local

Desde `catalogo/`:

```powershell
npm.cmd run dev
```

URL esperada:

- `http://localhost:5173`

Notas:

- `vite.config.js` proxya `/api` a `http://127.0.0.1:5174`.
- Si no existe `catalogo/public/data/stock.json`, el catalogo puede mostrar error de carga de stock.

## 6. Validaciones manuales sugeridas

- Abrir login.
- Confirmar que la app no muestra pantallas rotas si falta `stock.json`.
- Con usuario valido, revisar filtros de marca/tipo/canal.
- Abrir carrito.
- Revisar responsive desktop/mobile si se tocaron estilos.
- Verificar que el manual abre dentro de la app.

## 7. Comandos con efectos o servicios externos

No incluir en validacion basica:

```powershell
python sulg_sync.py
python refresh_cookies.py
python migrate_pedidos_to_db.py
git push
```

Motivos:

- `sulg_sync.py` toca SULG, descarga datos/fotos y escribe outputs.
- `refresh_cookies.py` usa Playwright y reescribe `.env`.
- `migrate_pedidos_to_db.py` escribe en Supabase.
- `git push` afecta repos remotos/deploys.

Ejecutar esos comandos solo con confirmacion explicita.
