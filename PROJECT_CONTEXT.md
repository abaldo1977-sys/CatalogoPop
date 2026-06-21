# PROJECT_CONTEXT.md

## 1. Resumen del proyecto

Sistema de Gestión POP para administrar productos, materiales POP, pedidos, stock, depósitos, transferencias y trazabilidad operativa.

El objetivo del sistema es ordenar el flujo de solicitud, control, administración y seguimiento de materiales/productos POP, diferenciando usuarios comunes y administradores.

El proyecto ya cuenta con una versión beta funcional y viene evolucionando por fases técnicas y funcionales.

---

## 2. Estado actual del repositorio

Rama actual:

```text
master
```

La rama local está alineada con:

```text
origin/master
origin/HEAD
```

Último commit base del clone activo en Workspace:

```text
bc5bd90 Renombra boton historial pedidos
```

Estado actual:

- Repo activo migrado a `C:\Users\Javo\OneDrive\04_IA\_Workspace\01_Proyectos_Activos\Sistema_Gestion_POP`.
- `C:\Users\Javo\Projects` queda descartado como raíz operativa.
- No se creó ni modificó `.env` durante la consolidación en Workspace.
- Validaciones de migración: backend `107 passed` con venv temporal, frontend `npm install` OK y `npm run build` OK.
- Smoke local posterior: backend `/api/health` OK en `127.0.0.1:5174` y frontend Vite HTTP 200 en `127.0.0.1:5173`.
- Pendiente del Sprint 4: versionar los documentos operativos útiles y definir el próximo frente productivo.

---

## 3. Historial reciente de fases

```text
2e3e543 Fix: pagina de confirmacion no renderizaba HTML del mensaje
518e60e Fix: SALIDA del despacho debe pasar desde_reserva=True
e40badc Mostrar n° de pedido en mail de cambio de estado
6a7936b Fase 6K-C despacho con rol operador de deposito
f14c1e7 Fase 6K-B selector de deposito en el catalogo (rev2)
7858884 Fase 6K-B selector de deposito en pedidos
20783ac Fase 6K-A reservas de stock por pedido
1d17f29 Fase 6J-B historial transferencias
06ca851 Fase 6J-B depositos y transferencias
e2dc799 Fase 6J-A admin multideposito
9dca950 Fase 6I cierre operativo 6H
b2a8b93 Fase 6H producto avanzado
42f0547 Fase 6G alta edicion basica productos POP
b4ff2ef Fase 6F UI admin ajustes stock
7424f6e Fase 6E backend ajustes stock admin
626479d Fase 6D UI admin stock read-only
ea2e1d4 Fase 6C endpoints admin stock read-only
9358094 Fase 6B importador inicial stock WMS
27a4982 Fase 6A base stock movimientos
a8d8455 Fase 5C base audit log
eaaa587 Fase 5B P2 - Agrega panel admin minimo de pedidos
c9f4129 Fase 5B P1 mejora flujo edicion pedido
a81b73c P0/P1: asegurar workflow links y numeracion unica de pedidos
e6ef758 Fase 4 - Cierra auditoria tecnica
6deef0f Fase 3C - Extrae helpers puros del backend
7bb5a3c Fase 3A - Extraer schemas Pydantic del backend
2983174 Fase 2B - Documenta manejo de exports PEDEVE SULG
```

---

## 4. Fases implementadas

### Fase 2B
Documentación y manejo de exports operativos PEDEVE SULG.

### Fase 3A
Separación de schemas Pydantic del backend.

### Fase 3C
Extracción de helpers puros del backend.

### Fase 4
Cierre de auditoría técnica.

### P0 / P1
Aseguramiento de links de workflow y numeración única de pedidos.

### Fase 5B P1
Mejora del flujo de edición de pedidos.

### Fase 5B P2
Panel admin mínimo de pedidos.

### Fase 5C
Base de audit log.

### Fase 6A
Base de stock y movimientos.

### Fase 6B
Importador inicial de stock WMS.

### Fase 6C
Endpoints admin de stock read-only.

### Fase 6D
UI admin de stock read-only.

### Fase 6E
Backend para ajustes de stock admin.

### Fase 6F
UI admin para ajustes de stock.

### Fase 6G
Alta y edición básica de productos POP.

### Fase 6H
Producto avanzado.

### Fase 6I
Cierre operativo de producto avanzado.

### Fase 6J-A
Administración multi-depósito.

### Fase 6J-B
Depósitos, transferencias e historial de transferencias.

### Fase 6K-A
Reservas de stock por pedido. Al crear un pedido se registra una RESERVA por cada item; al rechazar o reemplazar (edición) se libera con LIBERACION_RESERVA. Schema agrega `pedidos.cliente_id`, `pedidos.deposito_id`, `pedidos.reserva_estado` con FK compuesta a `depositos`.

### Fase 6K-B
Selector de depósito en el catálogo público. Endpoint `GET /api/catalogo/stock?deposito_id=X` devuelve stock por depósito desde Supabase en shape slim compatible con `stock.json` (que queda como fallback). Slicer arriba de los filtros del catálogo; cambiar depósito con carrito no vacío pide confirmación. El depósito de origen del pedido es implícito (el del slicer activo) y se muestra como badge read-only en el carrito.

### Fase 6K-C
Despacho físico con rol "operador de depósito". Schema agrega `whitelist.depositos_operador` y `users.depositos_operador` (JSONB array de ids), amplía `reserva_estado` a aceptar `'consumido'` y agrega `pedidos.despachado_en/despachado_por`. Nuevo `POST /api/pedido/{id}/despachar` que registra SALIDA (consume reserva) y marca el pedido como despachado. Solo el admin o el operador del depósito puede ejecutarlo. Login y verify-otp sincronizan rol desde whitelist así el admin puede agregar/revocar permisos sin re-registro. Panel admin de pedidos abierto a operadores con scope server-side a sus depósitos.

---

## 5. Funcionalidades existentes inferidas

El sistema ya contempla:

- Creación de pedidos.
- Edición de pedidos.
- Persistencia de pedidos.
- Histórico de pedidos.
- Numeración única de pedidos.
- Links de workflow.
- Roles admin / usuario.
- Panel admin mínimo.
- Audit log.
- Gestión de stock.
- Movimientos de stock.
- Importación inicial de stock WMS.
- Consulta admin de stock.
- Ajustes manuales de stock.
- UI admin para stock.
- Alta y edición básica de productos POP.
- Gestión avanzada de productos.
- Administración multi-depósito.
- Transferencias entre depósitos.
- Historial de transferencias.
- Reservas de stock atómicas asociadas a pedidos (RESERVA al crear, LIBERACION_RESERVA al rechazar/editar, SALIDA al despachar).
- Selector de depósito en el catálogo público (lee stock por depósito desde Supabase).
- Despacho físico con flujo aprobar → despachar y rol "operador de depósito" con scope server-side.
- Sincronización automática de rol whitelist → users en cada login.

---

## 6. Stack técnico y estructura real del proyecto

### Backend

El backend está en la raíz del proyecto y usa Python.

Archivos principales detectados:

```text
backend.py
auth.py
audit_log.py
pedidos_db.py
stock_db.py
stock_depositos.py
stock_movimientos.py
stock_productos.py
stock_reservas.py
stock_transferencias.py
sulg_sync.py
importar_stock_inicial.py
migrate_pedidos_to_db.py
refresh_cookies.py
```

Interpretación:

- `backend.py`: backend principal / endpoints.
- `auth.py`: autenticación / roles / permisos.
- `audit_log.py`: trazabilidad y auditoría.
- `pedidos_db.py`: persistencia y lógica de pedidos.
- `stock_db.py`: base de stock.
- `stock_depositos.py`: lógica de depósitos.
- `stock_movimientos.py`: movimientos de stock.
- `stock_productos.py`: gestión de productos POP.
- `stock_reservas.py`: nueva lógica local de reservas de stock.
- `stock_transferencias.py`: transferencias entre depósitos.
- `sulg_sync.py`: sincronización con SULG / PEDEVE.
- `importar_stock_inicial.py`: importador inicial de stock.
- `migrate_pedidos_to_db.py`: migración de pedidos.
- `refresh_cookies.py`: utilitario de cookies/sesión.

### Backend app modular

Carpeta detectada:

```text
backend_app/
```

Contenido:

```text
backend_app/schemas.py
backend_app/utils.py
backend_app/workflow_tokens.py
backend_app/__init__.py
```

Interpretación:

- `schemas.py`: modelos / schemas Pydantic.
- `utils.py`: utilidades compartidas.
- `workflow_tokens.py`: lógica de tokens de workflow.

### Stack backend real

El backend usa Python con estas dependencias principales:

```text
requests==2.33.1
pandas==3.0.2
openpyxl==3.1.5
python-dotenv==1.2.2
playwright==1.58.0
fastapi==0.136.0
uvicorn[standard]==0.44.0
python-multipart==0.0.26
psycopg[binary]==3.3.3
bcrypt==5.0.0
PyJWT==2.12.1
```

Interpretación técnica:

- `fastapi` + `uvicorn`: API backend.
- `psycopg`: conexión a PostgreSQL / Supabase.
- `python-dotenv`: carga de variables de entorno.
- `bcrypt`: manejo de hashes de contraseña.
- `PyJWT`: autenticación con tokens JWT.
- `python-multipart`: soporte para formularios / uploads.
- `requests`: llamadas HTTP externas.
- `pandas` + `openpyxl`: lectura/procesamiento de Excel.
- `playwright`: automatización web / extracción / sincronización operativa.

### Frontend

El frontend está en:

```text
catalogo/
```

Stack detectado desde `catalogo/package.json`:

```json
{
  "name": "catalogo",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "lint": "eslint .",
    "preview": "vite preview"
  },
  "dependencies": {
    "lucide-react": "^1.8.0",
    "react": "^19.2.5",
    "react-dom": "^19.2.5",
    "react-markdown": "^10.1.0",
    "remark-gfm": "^4.0.1"
  },
  "devDependencies": {
    "@eslint/js": "^9.39.4",
    "@types/react": "^19.2.14",
    "@types/react-dom": "^19.2.3",
    "@vitejs/plugin-react": "^6.0.1",
    "eslint": "^9.39.4",
    "eslint-plugin-react-hooks": "^7.1.1",
    "eslint-plugin-react-refresh": "^0.5.2",
    "globals": "^17.5.0",
    "vite": "^8.0.9"
  }
}
```

Interpretación técnica:

- Frontend en React.
- Build tool: Vite.
- Lenguaje: JavaScript moderno con módulos ES.
- Íconos: `lucide-react`.
- Markdown render: `react-markdown` + `remark-gfm`.
- Linting: ESLint.
- Build generado en `catalogo/dist/`.

Comandos frontend desde `catalogo/`:

```bash
npm run dev
npm run build
npm run lint
npm run preview
```

### Deploy / runtime

Archivos detectados:

```text
Procfile
render.yaml
requirements.txt
```

Interpretación:

- Backend preparado para deploy en Render.
- Dependencias Python declaradas en `requirements.txt`.

### Base de datos

Archivo principal:

```text
supabase_schema.sql
```

Interpretación:

- El proyecto usa o prepara estructura SQL compatible con Supabase.
- Cualquier cambio en modelos de datos debe validarse contra este archivo.

### Documentación funcional y técnica

Archivos relevantes:

```text
README.md
CLAUDE.md
AGENTS.md
MANUAL_USUARIO.md
SUPABASE_SETUP.md
Resumen_de_contexto — Sistema_Gestión_POP.md
Detalle funcional comentarios Javier.docx
Propuesta Sistema Gestion POP.pdf
Sistema_Gestion_POP_Dreamco.pptx
```

Interpretación:

- `README.md`: documentación general.
- `CLAUDE.md`: instrucciones actuales para Claude Code.
- `AGENTS.md`: instrucciones previas para agentes/Codex.
- `MANUAL_USUARIO.md`: documentación funcional para usuarios.
- `SUPABASE_SETUP.md`: guía de setup Supabase.
- `Resumen_de_contexto — Sistema_Gestión_POP.md`: contexto funcional/técnico previo.
- `Detalle funcional comentarios Javier.docx`: comentarios funcionales del owner del proyecto.
- `Propuesta Sistema Gestion POP.pdf`: propuesta original.
- `Sistema_Gestion_POP_Dreamco.pptx`: presentación del sistema.

### Datos / archivos operativos

Carpetas y archivos detectados:

```text
data/
REPORTES PEDEVE SULG/
preview GET DATA PEDEVE.txt
```

Precaución:

- Pueden contener datos operativos reales.
- No deben modificarse ni versionarse sin instrucción explícita.

---

## 7. Tests disponibles

Carpeta principal:

```text
tests/
```

Tests detectados:

```text
test_audit_log.py
test_crear_pedido_endpoint.py
test_html_escape.py
test_importar_stock_inicial.py
test_pedido_numbers.py
test_stock_admin_endpoints.py
test_stock_db.py
test_stock_depositos.py
test_stock_movimientos.py
test_stock_productos.py
test_stock_reservas.py
test_stock_transferencias.py
test_workflow_tokens.py
```

Interpretación:

El proyecto ya tiene cobertura sobre:

- Audit log.
- Creación de pedidos.
- Escape HTML / seguridad básica de render.
- Importador inicial de stock.
- Numeración de pedidos.
- Endpoints admin de stock.
- Base de stock.
- Depósitos.
- Movimientos.
- Productos POP.
- Reservas de stock.
- Transferencias.
- Workflow tokens.

Tests prioritarios para la fase actual:

```bash
pytest tests/test_stock_reservas.py
pytest tests/test_crear_pedido_endpoint.py
```

Luego ejecutar:

```bash
pytest tests/test_stock_admin_endpoints.py
pytest tests/test_stock_db.py
pytest tests/test_stock_movimientos.py
pytest tests/test_stock_transferencias.py
```

Finalmente, si todo pasa:

```bash
pytest
```

---

## 8. Estado actual del working tree

Working tree limpio. Todos los cambios de la Fase 6K están commiteados y pusheados a `origin/master`.

### Archivos sin seguimiento residuales (locales, no se versionan)

```text
docs/superpowers/
estructura_proyecto.txt
PROJECT_CONTEXT.md
```

Estos quedaron como artefactos locales: `docs/superpowers/` y `estructura_proyecto.txt` son borradores; `PROJECT_CONTEXT.md` (este documento) es contexto del operador y se mantiene fuera del repo.

### Advertencia de Git observada

Git muestra advertencias de conversión de saltos de línea:

```text
LF will be replaced by CRLF the next time Git touches it
```

Esto no debe tratarse como error funcional. No normalizar line endings salvo decisión explícita.

---

## 9. Fase 6K cerrada — Reservas, selector de depósito y despacho

Cerrada y validada en producción el 2026-04-27. Tres sub-fases:

### 6K-A — Reservas de stock por pedido

- `stock_reservas.reservar_pedido()` registra una `RESERVA` por cada item al crear un pedido.
- `stock_reservas.liberar_reserva_pedido()` registra `LIBERACION_RESERVA` al rechazar el pedido o cuando se reemplaza por una edición.
- Schema: `pedidos.cliente_id`, `pedidos.deposito_id`, `pedidos.reserva_estado` (`sin_reserva|reservado|liberado|consumido`) + FK compuesta `(deposito_id, cliente_id) → depositos`.
- Todo el flujo (guardar pedido + reservar) corre en una sola transacción Postgres con rollback automático si falla algún item.

### 6K-B — Selector de depósito en el catálogo

- `GET /api/catalogo/stock?deposito_id=X` devuelve stock por depósito desde Supabase en el shape slim que ya consumía el catálogo (`id/c/d/s/a/m/t/r/u/f/x/n/k/e`). `id` es estable cross-depósito (sulg_articulo_id o derivado del UUID para productos internos sin SULG).
- Frontend lee de la API cuando hay sesión + depósito elegido. `stock.json` queda como fallback offline.
- Slicer arriba de los filtros del catálogo (oculto si hay un solo depósito activo). Cambiar depósito con carrito no vacío pide confirmación.
- El `deposito_id` del pedido es implícito (el del slicer activo) y se muestra read-only en el carrito.

### 6K-C — Despacho con rol operador

- Nuevo `POST /api/pedido/{id}/despachar`: registra `SALIDA` con `desde_reserva=True` (consume la reserva sin dejar fantasmas) y marca el pedido como `despachado` + `reserva_estado='consumido'`. Mail al solicitante con prefijo `D`.
- Validaciones: estado debe ser `'aprobado'`, reserva `'reservado'` (defensa contra doble despacho).
- Permisos: admin OK siempre; operador OK solo si `deposito_id ∈ user.depositos_operador`. Helper `requerir_operador_de_deposito()`.
- Schema: `whitelist.depositos_operador JSONB`, `users.depositos_operador JSONB`, `pedidos.despachado_en/despachado_por`.
- `auth.sincronizar_rol_desde_whitelist()` se ejecuta en login y verify-otp para que el admin pueda agregar/revocar rol vía SQL sin requerir re-registro.
- `_user_to_public_dict` y JWT exponen `depositos_operador`.
- Panel admin de pedidos abierto a operadores con scope server-side a sus depósitos (filtro `deposito_ids` en `pedidos_db.listar`). Operador filtrando un depósito ajeno → 403.

### Bugs detectados y arreglados durante el smoke

- `stock_reservas.consumir_reserva_pedido` no pasaba `desde_reserva=True` → la SALIDA bajaba `stock_total` pero dejaba `stock_reservado` intacto. Fixed en `518e60e`. Una unidad fantasma reservada en `PLU0572`/dep 1 quedó saneada con un `LIBERACION_RESERVA` manual de auditoría.
- `_pagina_confirmacion` escapaba el HTML completo del mensaje, los callers que pasaban `<b>` los veían literales en pantalla. Fixed en `2e3e543` haciendo que el helper acepte HTML y los callers escapen solo las partes dinámicas con `html_escape()`.
- Mail de cambio de estado mostraba el n° de pedido solo en el subject, no en el cuerpo. Fixed en `e40badc`.

---

## 10. Archivos importantes del proyecto

### Backend / lógica principal

```text
backend.py
pedidos_db.py
audit_log.py
auth.py
stock_db.py
stock_depositos.py
stock_movimientos.py
stock_productos.py
stock_reservas.py
stock_transferencias.py
importar_stock_inicial.py
migrate_pedidos_to_db.py
sulg_sync.py
```

### Schemas / modelos

```text
backend_app/schemas.py
```

### Base de datos

```text
supabase_schema.sql
```

### Tests

```text
tests/test_crear_pedido_endpoint.py
tests/test_stock_reservas.py
tests/test_stock_admin_endpoints.py
tests/test_stock_db.py
tests/test_stock_movimientos.py
tests/test_stock_transferencias.py
```

### Documentación

```text
README.md
CLAUDE.md
AGENTS.md
MANUAL_USUARIO.md
SUPABASE_SETUP.md
Resumen_de_contexto — Sistema_Gestión_POP.md
Detalle funcional comentarios Javier.docx
Propuesta Sistema Gestion POP.pdf
Sistema_Gestion_POP_Dreamco.pptx
```

### No tocar sin autorización

```text
.env
catalogo/.env.production
backend_local.err.log
backend_local.out.log
vite_local.err.log
vite_local.out.log
```

---

## 11. Objetivos siguientes (no urgentes)

La Fase 6K está cerrada. No hay deuda técnica bloqueante. Los próximos posibles caminos, en orden de prioridad sugerido:

### Fase 6K-D (opcional) — UI de gestión de whitelist y rol operador

Hoy agregar un usuario a la whitelist o asignarle `depositos_operador` requiere SQL manual en Supabase. Una pantalla admin que liste la whitelist y permita CRUD básico sería útil cuando el sistema empiece a tener usuarios reales fuera del owner.

Alcance mínimo:

- Endpoint `GET/POST/PUT /api/admin/whitelist` (CRUD).
- Tab nueva en el panel admin con formulario simple (mail, nombre, admin checkbox, canales/tipos/depositos_operador como multi-select).
- Sincronización inmediata a `users` si el usuario ya estaba registrado.

### Validación con usuarios reales

El sistema se desarrolla como producto para vender (no es tool interno solo de Dreamco). Si aparece un primer cliente piloto distinto de Dreamco, conviene priorizar ese onboarding sobre nuevas features.

### Multi-tenancy (deuda técnica anotada)

`CLIENTE_ID = 2` está hardcodeado en backend, sync, frontend y tests. Sacarlo a una columna `cliente_id` con scope por sesión es trabajo grande pero inevitable cuando entren clientes nuevos. No urgente. Mientras tanto, no agregar más hardcodes nuevos.

### Hardcodes Dreamco-specific a flagear

Cuando se toquen estos archivos por otro motivo, ir migrando a configuración por tenant:

- Logo y assets en `catalogo/public/LOGO_DREAMCO.png`.
- Paleta `MARCA_COLORS` en `catalogo/src/App.jsx`.
- Textos UI con la palabra "Dreamco" en mails, header, footer.
- Mails admin en seed de `supabase_schema.sql`.

No hacerlo como sprint dedicado — se hace incrementalmente.

---

## 12. Consideraciones de dependencias

Claude Code no debe instalar, actualizar ni cambiar versiones de dependencias sin autorización explícita.

El proyecto ya tiene versiones fijadas en `requirements.txt`.

Cualquier cambio de dependencia debe justificar:

1. motivo,
2. impacto,
3. riesgo,
4. comando exacto,
5. archivos afectados.

---

## 13. Reglas de trabajo para Claude Code

Claude Code debe trabajar como copiloto técnico controlado.

### Reglas obligatorias

- No modificar archivos antes de diagnosticar.
- No borrar archivos.
- No ejecutar comandos destructivos.
- No instalar dependencias sin autorización.
- No tocar `.env`.
- No leer, imprimir ni copiar secretos.
- No modificar logs.
- No normalizar line endings en esta fase.
- No hacer refactor general.
- No reescribir backend ni frontend.
- No mezclar reservas de stock con newsletter, CRM o e-TMS.
- No avanzar con nuevas features hasta cerrar los cambios locales.
- No modificar frontend en esta fase salvo que sea necesario para visualizar reservas de stock.

### Flujo esperado

Para cada tarea:

1. Diagnóstico.
2. Plan técnico.
3. Archivos a tocar.
4. Implementación mínima.
5. Tests.
6. Resumen de diff.
7. Commit sugerido.

---

## 14. Prompt inicial recomendado para Claude Code

Para retomar el proyecto en una sesión nueva:

```text
Leé PROJECT_CONTEXT.md, CLAUDE.md, AGENTS.md y README.md.

Sintetizame en 5 bullets:
1. En qué fase quedó cerrado el proyecto (referencias técnicas).
2. Qué deuda técnica conocida hay (qué está hardcodeado y por qué).
3. Qué objetivos siguientes están propuestos pero no decididos.
4. Qué archivos tocaría primero si me decís "arrancá la siguiente fase".
5. Qué evitar tocar sin instrucción.

Reglas:
- No edites archivos.
- No instales dependencias.
- No leas ni muestres .env.
- Respuesta breve, técnica y accionable.
```

---

## 15. Pendientes futuros fuera de alcance inmediato

No avanzar todavía con:

- Newsletter.
- Alertas automáticas.
- CRM.
- e-TMS.
- App de campo.
- Automatizaciones externas.
- Cambios de arquitectura.
- Refactor general.

Primero cerrar la consistencia de stock, pedidos, depósitos, transferencias y reservas.
