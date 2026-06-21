# Estado de auditoria tecnica

Documento de cierre de la auditoria tecnica local del proyecto
`Sistema_Gestion_POP`, copia de trabajo:

`C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP`

Fecha de cierre: 2026-04-24.

## 1. Estado actual del proyecto

El proyecto queda en estado apto para continuar con fases de mejora controlada.
La auditoria local confirmo que la estructura principal esta ordenada, que los
artefactos sensibles o regenerables estan identificados y que las validaciones
basicas de backend y frontend pueden ejecutarse sin tocar servicios externos.

Componentes principales auditados:

- Backend FastAPI: `backend.py`, `auth.py`, `pedidos_db.py`.
- Sync SULG/PEDEVE: `sulg_sync.py`, `refresh_cookies.py`.
- Frontend React/Vite: `catalogo/`.
- Documentacion operativa: `README.md`, `docs/`.
- Configuracion de despliegue: `render.yaml`, `Procfile`.
- Schema Supabase: `supabase_schema.sql`.

No se ejecutaron deploys, pushes, migraciones, sync SULG ni cambios sobre
credenciales.

## 2. Fases completadas

### Fase 0 documentacion operativa

Se consolidaron instrucciones de operacion local, alcance del proyecto,
cuidados sobre secretos, comandos de validacion y criterios para no tocar
servicios externos sin confirmacion.

### Fase 1 validacion local

Se definio y ejecuto una validacion local no destructiva para revisar el estado
del repositorio y los comandos basicos de salud tecnica.

### Fase 1B lint frontend

Se valido el frontend con ESLint usando el script versionado del proyecto.
Resultado: OK.

### Fase 1C validacion Windows

Se documentaron y aplicaron consideraciones especificas de Windows:

- Usar `npm.cmd` cuando PowerShell bloquea `npm.ps1`.
- Usar Python disponible por launcher o runtime controlado cuando `python` no
  esta en PATH.
- Distinguir errores del entorno, como `spawn EPERM`, de errores reales del
  codigo.

### Fase 2A usuarios.json

Se identifico `catalogo/src/usuarios.json` como archivo sensible de operacion
funcional para whitelist/permisos del frontend historico. Queda marcado como
archivo a tocar solo con criterio especifico y validacion posterior.

### Fase 2B exports PEDEVE/SULG

Se identificaron exports PEDEVE/SULG como artefactos operativos o regenerables,
no como fuente de codigo. Queda recomendado mantenerlos fuera del indice Git y
no borrarlos localmente sin confirmacion porque pueden servir para debugging.

### Fase 3A schemas Pydantic

Se reviso la separacion de schemas en `backend_app/schemas.py`. El backend usa
modelos Pydantic para entrada de pedidos y auth, con validaciones basicas como
cantidad positiva en items.

### Fase 3C helpers puros

Se reviso la existencia de helpers puros en `backend_app/utils.py`, usados para
normalizacion/transformacion sin acoplar logica secundaria al backend principal.

## 3. Validaciones logradas

Validaciones confirmadas en cierre de auditoria:

- `npm.cmd run lint`: OK.
- `npm.cmd run build`: OK.
- `py_compile` de backend/sync: OK.

Comando Python validado:

```powershell
C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m py_compile backend.py auth.py pedidos_db.py sulg_sync.py refresh_cookies.py migrate_pedidos_to_db.py
```

Comandos frontend validados:

```powershell
npm.cmd run lint
npm.cmd run build
```

Notas de entorno:

- `python` y `py` no estaban disponibles como Python global detectable en esta
  sesion.
- `npm.ps1` puede quedar bloqueado por la politica de ejecucion de PowerShell.
- `npm.cmd run build` puede requerir ejecucion fuera del sandbox si aparece
  `spawn EPERM`.

## 4. Riesgos pendientes

Riesgos tecnicos a tratar antes de cambios funcionales amplios:

- Links de aprobacion/rechazo de pedidos: hoy dependen del `pedido_id` y cambian
  estado desde endpoints publicos. Conviene agregar token aleatorio por accion o
  mecanismo equivalente.
- HTML generado por backend: hay interpolacion de datos de pedido, motivo,
  cliente, notas e items. Conviene aplicar escape HTML sistematico.
- Numeracion de pedidos: `numero_pedido` se genera por conteo diario y no tiene
  constraint `UNIQUE` en schema. Puede duplicarse con concurrencia o fallback.
- `catalogo/src/App.jsx` sigue siendo un archivo grande y sensible. Los cambios
  deben ser localizados.
- La validacion real de auth/pedidos depende de Supabase, SMTP y variables de
  entorno; no queda cubierta por lint/build/py_compile.
- El sync SULG depende de cookies, HTML externo y Playwright; puede romperse si
  cambia el sitio de SULG.
- `data/` y fotos son artefactos operativos utiles para debugging; no deben
  limpiarse sin decision explicita.

## 5. Que NO tocar todavia

No tocar todavia sin una fase especifica y confirmacion:

- `.env`, credenciales, cookies, tokens y variables sensibles.
- `sulg_sync.py` en ejecucion real contra SULG.
- `refresh_cookies.py` si no se busca renovar cookies explicitamente.
- `migrate_pedidos_to_db.py` sin plan de migracion y backup.
- Deploys a Render o Cloudflare Pages.
- `git push`, commits, resets o reescrituras de historial.
- Limpieza de `data/`, `catalogo/public/fotos/`, `catalogo/dist/` o exports
  PEDEVE/SULG sin validar impacto operativo.
- Refactors grandes de `catalogo/src/App.jsx` o `backend.py` sin plan y pruebas.

## 6. Proximas fases recomendadas

Fases recomendadas despues de este cierre:

1. Fase 4A: hardening de links de aprobacion/rechazo con token por pedido/accion.
2. Fase 4B: escape HTML centralizado para mails y paginas HTML del backend.
3. Fase 4C: constraint y estrategia robusta para `numero_pedido`.
4. Fase 4D: prueba local controlada de backend `/api/health` y endpoints auth con
   `.env` valido, sin modificar credenciales.
5. Fase 4E: smoke test frontend en navegador local, desktop y mobile.
6. Fase 5: plan de cambios funcionales priorizados con alcance chico y
   validacion por cada cambio.

## 7. Criterio para empezar cambios funcionales

Empezar cambios funcionales solo cuando se cumplan estas condiciones:

- La rama local esta clara y sin cambios inesperados.
- Existe objetivo funcional concreto, con alcance y archivos probables.
- Hay validacion minima definida antes de tocar codigo.
- No se mezclan cambios funcionales con limpieza, refactor o migraciones.
- Los riesgos de seguridad de links/HTML estan aceptados explicitamente o
  incluidos como primer bloque de trabajo.
- Cualquier accion externa, deploy, push, sync o cambio de credenciales tiene
  autorizacion explicita.

## 8. Git status confirmado

Estado observado antes de crear este documento:

```text
## master
```

Esto indicaba rama `master` sin cambios pendientes al inicio del cierre. Luego
de esta fase, el unico cambio esperado es este archivo:

`docs/ESTADO_AUDITORIA.md`
