# Inventario de archivos

Inventario operativo para distinguir fuente, secretos, generados y artefactos que podrian limpiarse en etapas futuras.

## Archivos fuente criticos

- `backend.py`: app FastAPI, endpoints, mails, HTML de aprobacion/rechazo y backups locales.
- `auth.py`: autenticacion, JWT, bcrypt, OTP, reset password, rate limit y conexion a Supabase.
- `pedidos_db.py`: persistencia y consulta de pedidos en Supabase.
- `sulg_sync.py`: sync SULG/PEDEVE, normalizacion, fotos, stock slim y diff.
- `refresh_cookies.py`: renovacion de cookies SULG con Playwright.
- `migrate_pedidos_to_db.py`: migracion de backups JSON a Supabase.
- `supabase_schema.sql`: schema esperado de base de datos.
- `run_sync.bat`: wrapper para Windows Task Scheduler.
- `requirements.txt`: dependencias Python.
- `catalogo/src/App.jsx`: frontend principal del catalogo.
- `catalogo/src/main.jsx`: entrada React.
- `catalogo/src/index.css`: estilos globales minimos.
- `catalogo/package.json`: scripts y dependencias frontend.
- `catalogo/package-lock.json`: lockfile npm.
- `catalogo/vite.config.js`: proxy de desarrollo.
- `MANUAL_USUARIO.md`: manual renderizado dentro de la app.

## Archivos sensibles

- `.env`: credenciales locales, tokens, cookies, URLs privadas y secrets. Ignorado por git. No imprimir ni modificar sin pedido explicito.
- `.env.example`: template versionable sin valores reales.
- `catalogo/.env.production`: versionable solo porque contiene `VITE_API_URL`, una URL publica. No agregar secretos.
- `catalogo/src/usuarios.json`: contiene solo un contacto publico interno visible en el bundle frontend. No contiene whitelist, admins ni usuarios demo; la whitelist/auth real vive en Supabase y se valida desde el backend.
- `render.yaml`: no deberia contener secretos; usa `sync: false` para variables sensibles.
- `SUPABASE_SETUP.md`: documentacion operativa de base de datos. Revisar antes de publicar externamente.

## Archivos generados o locales

Estos archivos/carpetas suelen regenerarse o existir solo para operacion local:

- `data/`
- `data/REPORTES PEDEVE SULG/`
- `data/fotos/`
- `data/pedidos/`
- `data/sulg_sync.log`
- `data/scheduler.log`
- `catalogo/public/fotos/`
- `catalogo/public/data/stock.json`
- `catalogo/public/data/diff_latest.json`
- `catalogo/dist/`
- `catalogo/node_modules/`
- `__pycache__/`
- `.claude/settings.local.json`
- `.claude/worktrees/`

No borrar sin confirmacion: pueden servir para debugging, operacion local o evidencia de sync/pedidos.

## Artefactos operativos removidos del versionado

Los exports XLSX de PEDEVE/SULG fueron removidos del indice Git porque parecen artefactos operativos/regenerables y no son referenciados por scripts. Se conserva una copia local en `data/REPORTES PEDEVE SULG/`, cubierta por `.gitignore`.

La carpeta original `REPORTES PEDEVE SULG/` tambien queda protegida por `.gitignore` para archivos `*.xlsx`. Estos exports no deben volver a versionarse; si alguien necesita compartirlos, usar una ubicacion local/operativa fuera del indice Git.

- `REPORTES PEDEVE SULG/Reporte de Movimientos.xlsx`
- `REPORTES PEDEVE SULG/Reporte de Pedidos de Entrada.xlsx`
- `REPORTES PEDEVE SULG/Reporte de Pedidos.xlsx`
- `REPORTES PEDEVE SULG/Reporte de Stocks.xlsx`

Importante: esta remocion solo afecta el versionado hacia adelante. Si se requiere privacidad fuerte, falta una limpieza de historial Git en una fase separada y con confirmacion explicita.

## Artefactos pesados potencialmente removibles del repo en etapa futura

Estos archivos aparecen versionados o presentes como documentacion/artefactos de contexto. Antes de removerlos del repo hay que confirmar si siguen siendo fuente de verdad:

- `Detalle funcional comentarios Javier.docx`
- `Propuesta Sistema Gestion POP.pdf`
- `Sistema_Gestion_POP_Dreamco.pptx`
- `preview GET DATA PEDEVE.txt`
- `Resumen_de_contexto — Sistema_Gestión_POP.md`
- `CLAUDE.md`
- `LOGO_DREAMCO.png` y `catalogo/public/LOGO_DREAMCO.png` si se decide evitar duplicados.

Accion futura recomendada:

1. Confirmar cuales son fuente de verdad.
2. Mover docs funcionales a una ubicacion acordada o mantenerlos versionados con criterio.
3. Si corresponde, sacar artefactos generados del indice con `git rm --cached`, sin borrar copias locales.
4. Validar que `.gitignore` cubra nuevos artefactos similares.
