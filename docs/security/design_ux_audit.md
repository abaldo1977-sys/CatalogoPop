# Design / UX Audit

Fecha: 2026-05-03

## Alcance

Revisado:
- Login desktop y mobile con Vite local.
- Estructura principal de `catalogo/src/App.jsx`.
- Build de produccion Vite.
- Patrones visuales y de seguridad UI relevantes para auth, manual, catalogo, carrito y admin.

No revisado visualmente:
- Catalogo logueado, carrito real y panel admin con credenciales validas. Queda pendiente una pasada con usuario real.

## Evidencia visual

Capturas generadas:
- `output/playwright/login-desktop.png`
- `output/playwright/login-mobile.png`

Resultado:
- Login desktop: card centrado, inputs y CTA sin solapamientos.
- Login mobile 390x844: card entra completo, botones y links se leen, no hay overflow horizontal visible.

## Hallazgos de diseño

### DES-01 - Medium - Falta validacion visual del flujo autenticado

El login esta bien, pero el riesgo real de UI esta en catalogo/carrito/admin: grillas, depositos, pedidos y modales. Sin credenciales reales no pude validar visualmente:
- orden default de productos,
- fotos PNG/JPEG dentro de grilla,
- cambio de deposito,
- carrito con pedido cargado,
- admin stock/pedidos.

Recomendacion:
- Crear usuario/test local o modo demo controlado que permita renderizar catalogo con `stock.json` sin tocar produccion.
- Agregar una prueba visual Playwright para login + catalogo mockeado.

### DES-02 - Medium - `catalogo/src/App.jsx` concentra demasiada UI sensible

Evidencia:
- Un solo archivo contiene auth, catalogo, carrito, admin, manual y modales.

Impacto:
Cambios de diseno o seguridad tienen alto riesgo de regresion visual. Esto ya se vio con el cambio de depositos afectando orden/fotos.

Recomendacion:
- Separar por componentes funcionales: `AuthScreen`, `CatalogoView`, `CarritoSidebar`, `AdminPanel`, `ManualModal`.
- Mantener estilos inline si se quiere, pero extraer tokens visuales y componentes base.

### DES-03 - Low/Medium - Dependencia visual de Google Fonts

Evidencia:
- `catalogo/src/App.jsx:603` y `catalogo/src/App.jsx:4757` inyectan Google Fonts.

Impacto:
Dependencia externa en un sistema interno; si falla o es bloqueada, cambia el render. Tambien complica una CSP estricta.

Recomendacion:
- Self-host de fuentes o fallback sobrio.
- Si se mantiene Google Fonts, incluirlo explicitamente en CSP.

### DES-04 - Low - Seguridad de links Markdown bien encaminada, pero conviene limitar esquemas

Evidencia:
- `catalogo/src/App.jsx:4494`: links del manual usan `target="_blank"` y `rel="noopener noreferrer"`.
- `react-markdown` usa `remark-gfm` sin `rehype-raw` observado.

Impacto:
Correcto contra tabnabbing y raw HTML. Falta una allowlist explicita de protocolos si el manual pudiera ser editado por terceros en el futuro.

Recomendacion:
- Mantener `rehype-raw` fuera.
- Si el manual pasa a ser editable por usuarios/admin, agregar sanitizacion/allowlist de URL.

## Validaciones

- `npm run build`: OK.
- Playwright screenshot desktop/mobile: OK despues de ejecutar fuera del sandbox por `spawn EPERM`.
- `npm audit --omit=dev`: 0 vulnerabilidades prod.

## Recomendacion de diseno prioritaria

Crear un modo de demo/test visual que renderice el catalogo autenticado con fixtures locales. Es la mejora con mas retorno porque permite validar orden, fotos, depositos y carrito sin depender de credenciales reales.
