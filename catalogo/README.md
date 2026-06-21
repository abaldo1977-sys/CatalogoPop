# Catalogo POP - Frontend

Frontend React/Vite del sistema Dreamco POP. Permite navegar stock disponible, filtrar por marca/tipo/canal, armar pedidos internos, editar pedidos desde links de mail y consultar novedades de stock.

## Stack

- React + Vite.
- `lucide-react` para iconos.
- `react-markdown` + `remark-gfm` para renderizar `MANUAL_USUARIO.md`.
- Estilos mayormente inline en `src/App.jsx`.

## Archivos principales

- `src/App.jsx`: componente principal y pantallas del catalogo.
- `src/main.jsx`: punto de entrada React.
- `src/index.css`: estilos globales minimos.
- `src/usuarios.json`: contacto publico interno mostrado por el frontend. No contiene whitelist ni usuarios autorizados.
- `vite.config.js`: proxy local de `/api` hacia `http://127.0.0.1:5174`.
- `.env.production`: URL publica del backend para builds de produccion.

## Datos de runtime

El catalogo espera archivos generados por `sulg_sync.py`:

- `public/data/stock.json`
- `public/data/diff_latest.json`
- `public/fotos/`

Estos archivos son generados/locales y no deberian editarse manualmente salvo debugging puntual.

## Desarrollo local

Desde `catalogo/`:

```powershell
npm install
npm run dev
```

URL esperada:

- `http://localhost:5173`

El backend local esperado es:

- `http://127.0.0.1:5174`

Durante desarrollo, las llamadas a `/api/*` se proxian al backend local por `vite.config.js`.

## Acceso y whitelist

La autenticacion y la whitelist real viven en Supabase y se validan desde el backend.
`src/usuarios.json` no participa del control de acceso: solo expone el mail de contacto
interno que ve el usuario cuando necesita pedir autorizacion.

## Build y validacion

Desde `catalogo/`:

```powershell
npm run lint
npm run build
```

`npm run build` genera `dist/`, que es un artefacto local ignorado por git.

## Produccion

`catalogo/.env.production` define:

```env
VITE_API_URL=https://dreamco-pop-backend.onrender.com
```

Esta variable es publica porque se inyecta en el bundle del navegador. No agregar secretos en archivos `VITE_*`.

## Cuidados al modificar

- Evitar refactors grandes de `src/App.jsx` sin plan.
- Mantener contratos con `backend.py`: rutas `/api/auth/*`, `/api/pedido`, `/api/diff/latest`.
- Verificar desktop y mobile cuando se toquen layout, modales o carrito.
- No depender del backend para cargar stock si existen archivos estaticos generados.
