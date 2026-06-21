> Resumen de contexto — Sistema Gestión POP

> Sistema interno de gestión de material POP para Dreamco S.A. (Argentina). Tiene 3 patas integradas:

> 

> Sync (sulg_sync.py): baja stock + fotos desde SULG (pdv.sulg.com.ar), genera XLSX + JSON + JSON slim para el catálogo. Auto-refresh de cookies con Playwright. Corre local en la laptop del admin (Task Scheduler).

> Catálogo web (React + Vite en catalogo/): Trade Marketing navega, filtra (marca/tipo/canal), arma pedidos con datos de entrega estructurados.

> Backend + auth (FastAPI en backend.py + auth.py): recibe pedidos, manda mails con workflow APROBAR/EDITAR/RECHAZAR, maneja auth completa (Supabase + JWT + bcrypt + OTP + reset).

> 🌐 URLs de producción

> Frontend: https://dreamco-pop-catalogo.pages.dev (Cloudflare Pages)

> Backend: https://dreamco-pop-backend.onrender.com (Render free tier, cold start ~30s)

> Supabase: https://imwpwexzyziurwwhhshu.supabase.co (Postgres, São Paulo)

> Repo: https://github.com/jfensterseifer-dot/Sistema_Gestion_POP (privado)

> Stack

> Python 3.14 global sin venv. Deps pineadas en requirements.txt: requests, pandas, openpyxl, python-dotenv, playwright+Chromium, fastapi, uvicorn, python-multipart, psycopg[binary] 3.3.3, bcrypt, PyJWT.

> Node 24 + Vite 8 + React 18, lucide-react, react-markdown+remark-gfm, estilos inline (no Tailwind).

> Supabase Postgres con 5 tablas: whitelist, users, otp_codes, password_resets, login_attempts. Data API deshabilitada; solo el backend conecta via psycopg con SUPABASE_DB_URL (Transaction Pooler puerto 6543, prepare_threshold=None).

> Gmail SMTP con App Password para mails de pedidos, OTP, reset.

> Estado actual (Sprint 15 cerrado)

> Todo deployado y funcionando en prod excepto un problema activo:

> 

> ⚠️ Circuit breaker de Supabase abierto en Render por password mal tipeada en SUPABASE_DB_URL. Resultado: endpoints /api/auth/* que tocan DB tiran 500. Health check y endpoints que no tocan DB (ej /api/auth/me con token fake) funcionan OK.

> Pendiente de resolver: el usuario tiene que corregir SUPABASE_DB_URL en el dashboard de Render (copiar exactamente el string de su .env local) y esperar ~10 min para que el circuit breaker se resetee. Después testear de nuevo /api/auth/login → debería dar 404 (mail no registrado) en vez de 500.

> Funciona verificado end-to-end en local:

> 

> Flujo completo: register → OTP al mail → verify → JWT → login → pedido → forgot-password → reset → login con nueva pass (17/17 checks OK).

> Paleta de marcas alineada a logos oficiales (ARIEL verde, MAGISTRAL amarillo con texto azul, OKEBON rojo, PLUSBELLE negro, ZORRO navy, ACE naranja, etc.).

> Multi-select chips para días de entrega, dropdowns de franja horaria.

> Numeración de pedidos YYYYMMDD-NNN con prefijos P (nuevo), E (edición), A (aprobado), R (rechazado) en subjects y logs.

> Mails corporativos: logo Dreamco, miniaturas de items, datos de entrega, SOLICITANTE, botones APROBAR/EDITAR/RECHAZAR funcionales, footer "Dreamco S.A. · Trade Marketing · Documento interno confidencial — N° XXX", sin líneas blancas en Outlook dark mode.

> Rechazo con motivo obligatorio (form con textarea, min 5 chars).

> Login con password + OTP al mail (15 min, 3 intentos) + reset por link único (1h expiración).

> Rate limit 5 fallos en 15 min.

> Funcionalidades del catálogo

> Login obligatorio (sin auth no se ve nada). 5 pantallas: Login / Register / Verify OTP / Forgot / Reset.

> Filtros: Marca, Tipo, Canal, Ordenar (default "recientes" por ult_fecha_ingreso).

> Oculta items con stock=0 o disponible=0 + canales no permitidos.

> Carrito con 7 campos obligatorios (PDV/destinatario, dirección, contacto nombre/tel, días, franja desde/hasta) + observaciones.

> Pestaña "Novedades" (altas/bajas/cambios vs corrida anterior) desde archivo estático.

> Footer institucional con aviso legal argentino (Leyes 26.388 / 25.326 / 24.766) + modales de Política de Uso y Manual de Usuario (renderizado con react-markdown dentro de la app, no linkea a GitHub).

> Modo EDITAR: al clickear el botón del mail, abre el catálogo con el carrito pre-cargado, el original queda marcado como estado=editado con referencia al nuevo.

> Configuración crítica

> .env local (root del proyecto)

> Contiene: credenciales SULG (cookies + user/pass), SMTP Gmail, FRONTEND_PUBLIC_URL, BACKEND_PUBLIC_URL, SUPABASE_URL/ANON_KEY/SERVICE_KEY/DB_URL, JWT_SECRET.

> 

> Env vars en Render (producción)

> Las mismas excepto SULG_* (el sync corre solo en la laptop local, no en Render). Importante: JWT_SECRET tiene que ser el mismo en local y Render (sino tokens emitidos en dev no valen en prod).

> 

> Env vars en Cloudflare Pages

> Solo VITE_API_URL=https://dreamco-pop-backend.onrender.com (inyectado en build via catalogo/.env.production que está versionado).

> 

> Cómo agregar un usuario nuevo

> Supabase SQL Editor: INSERT INTO whitelist (mail, nombre_sugerido, admin, canales, notas) VALUES ('nuevo@dreamco.com.ar', 'Nombre', false, '["SIN CANAL"]'::jsonb, 'Trade');

> El usuario abre el catálogo → Crear cuenta con ese mail → recibe OTP → verifica → entra.

> Archivos críticos

> sulg_sync.py (sync completo con auto-refresh cookies)

> refresh_cookies.py (Playwright standalone)

> backend.py (FastAPI — endpoints auth + pedido + diff + health)

> auth.py (bcrypt + JWT + OTP + reset + rate limit + mails)

> supabase_schema.sql (schema de 5 tablas + seed de admins)

> SUPABASE_SETUP.md (guía paso a paso de setup)

> MANUAL_USUARIO.md (manual para usuarios finales, se renderiza dentro de la app)

> CLAUDE.md (doc técnica completa, 262 líneas, actualizada al Sprint 15)

> catalogo/src/App.jsx (~2000 líneas: AuthScreen + CatalogoPOP + sidebars + modales + footer)

> catalogo/src/usuarios.json (legacy — solo tiene admin_mail_contacto, whitelist real está en Supabase)

> Procfile + render.yaml (deploy backend)

> run_sync.bat (wrapper Task Scheduler)

> Próximo paso inmediato

> Resolver circuit breaker de Supabase: el usuario tiene que:

> 

> Abrir Render dashboard → dreamco-pop-backend → Environment.

> Editar SUPABASE_DB_URL → pegar exactamente el string del .env local (el que terminó funcionando en los tests E2E):

> Save Changes (Render redeploya).

> Esperar ~10 min para que el circuit breaker se desbloquee.

> Avisarle al nuevo Claude para que retestee los endpoints /api/auth/* en producción.

> Una vez que eso ande, el sistema queda 100% live en prod con auth real.

> 

> Pendientes a futuro

> Validar con Trade Marketing (registrar 2-3 usuarios reales + feedback iterativo).

> Cargar las 20 fotos faltantes en SULG (items con tiene_foto: N).

> Automatizar redeploy post-sync con wrangler CLI.

> Cruce con inventario interno Dreamco (fuente pendiente).

> Alertas del sync programado (SMTP/Slack si falla).

> Dashboard de pedidos históricos (requiere persistencia — hoy Render es efímero).

> UI para gestionar whitelist (evitar SQL manual).

> Comandos frecuentes

> Resumen de contexto — Sistema Gestión POP

> Sistema interno de gestión de material POP para Dreamco S.A. (Argentina). Tiene 3 patas integradas:

> 

> Sync (sulg_sync.py): baja stock + fotos desde SULG (pdv.sulg.com.ar), genera XLSX + JSON + JSON slim para el catálogo. Auto-refresh de cookies con Playwright. Corre local en la laptop del admin (Task Scheduler).

> Catálogo web (React + Vite en catalogo/): Trade Marketing navega, filtra (marca/tipo/canal), arma pedidos con datos de entrega estructurados.

> Backend + auth (FastAPI en backend.py + auth.py): recibe pedidos, manda mails con workflow APROBAR/EDITAR/RECHAZAR, maneja auth completa (Supabase + JWT + bcrypt + OTP + reset).

> 🌐 URLs de producción

> Frontend: https://dreamco-pop-catalogo.pages.dev (Cloudflare Pages)

> Backend: https://dreamco-pop-backend.onrender.com (Render free tier, cold start ~30s)

> Supabase: https://imwpwexzyziurwwhhshu.supabase.co (Postgres, São Paulo)

> Repo: https://github.com/jfensterseifer-dot/Sistema_Gestion_POP (privado)

> Stack

> Python 3.14 global sin venv. Deps pineadas en requirements.txt: requests, pandas, openpyxl, python-dotenv, playwright+Chromium, fastapi, uvicorn, python-multipart, psycopg[binary] 3.3.3, bcrypt, PyJWT.

> Node 24 + Vite 8 + React 18, lucide-react, react-markdown+remark-gfm, estilos inline (no Tailwind).

> Supabase Postgres con 5 tablas: whitelist, users, otp_codes, password_resets, login_attempts. Data API deshabilitada; solo el backend conecta via psycopg con SUPABASE_DB_URL (Transaction Pooler puerto 6543, prepare_threshold=None).

> Gmail SMTP con App Password para mails de pedidos, OTP, reset.

> Estado actual (Sprint 15 cerrado)

> Todo deployado y funcionando en prod excepto un problema activo:

> 

> ⚠️ Circuit breaker de Supabase abierto en Render por password mal tipeada en SUPABASE_DB_URL. Resultado: endpoints /api/auth/* que tocan DB tiran 500. Health check y endpoints que no tocan DB (ej /api/auth/me con token fake) funcionan OK.

> Pendiente de resolver: el usuario tiene que corregir SUPABASE_DB_URL en el dashboard de Render (copiar exactamente el string de su .env local) y esperar ~10 min para que el circuit breaker se resetee. Después testear de nuevo /api/auth/login → debería dar 404 (mail no registrado) en vez de 500.

> Funciona verificado end-to-end en local:

> 

> Flujo completo: register → OTP al mail → verify → JWT → login → pedido → forgot-password → reset → login con nueva pass (17/17 checks OK).

> Paleta de marcas alineada a logos oficiales (ARIEL verde, MAGISTRAL amarillo con texto azul, OKEBON rojo, PLUSBELLE negro, ZORRO navy, ACE naranja, etc.).

> Multi-select chips para días de entrega, dropdowns de franja horaria.

> Numeración de pedidos YYYYMMDD-NNN con prefijos P (nuevo), E (edición), A (aprobado), R (rechazado) en subjects y logs.

> Mails corporativos: logo Dreamco, miniaturas de items, datos de entrega, SOLICITANTE, botones APROBAR/EDITAR/RECHAZAR funcionales, footer "Dreamco S.A. · Trade Marketing · Documento interno confidencial — N° XXX", sin líneas blancas en Outlook dark mode.

> Rechazo con motivo obligatorio (form con textarea, min 5 chars).

> Login con password + OTP al mail (15 min, 3 intentos) + reset por link único (1h expiración).

> Rate limit 5 fallos en 15 min.

> Funcionalidades del catálogo

> Login obligatorio (sin auth no se ve nada). 5 pantallas: Login / Register / Verify OTP / Forgot / Reset.

> Filtros: Marca, Tipo, Canal, Ordenar (default "recientes" por ult_fecha_ingreso).

> Oculta items con stock=0 o disponible=0 + canales no permitidos.

> Carrito con 7 campos obligatorios (PDV/destinatario, dirección, contacto nombre/tel, días, franja desde/hasta) + observaciones.

> Pestaña "Novedades" (altas/bajas/cambios vs corrida anterior) desde archivo estático.

> Footer institucional con aviso legal argentino (Leyes 26.388 / 25.326 / 24.766) + modales de Política de Uso y Manual de Usuario (renderizado con react-markdown dentro de la app, no linkea a GitHub).

> Modo EDITAR: al clickear el botón del mail, abre el catálogo con el carrito pre-cargado, el original queda marcado como estado=editado con referencia al nuevo.

> Configuración crítica

> .env local (root del proyecto)

> Contiene: credenciales SULG (cookies + user/pass), SMTP Gmail, FRONTEND_PUBLIC_URL, BACKEND_PUBLIC_URL, SUPABASE_URL/ANON_KEY/SERVICE_KEY/DB_URL, JWT_SECRET.

> 

> Env vars en Render (producción)

> Las mismas excepto SULG_* (el sync corre solo en la laptop local, no en Render). Importante: JWT_SECRET tiene que ser el mismo en local y Render (sino tokens emitidos en dev no valen en prod).

> 

> Env vars en Cloudflare Pages

> Solo VITE_API_URL=https://dreamco-pop-backend.onrender.com (inyectado en build via catalogo/.env.production que está versionado).

> 

> Cómo agregar un usuario nuevo

> Supabase SQL Editor: INSERT INTO whitelist (mail, nombre_sugerido, admin, canales, notas) VALUES ('nuevo@dreamco.com.ar', 'Nombre', false, '["SIN CANAL"]'::jsonb, 'Trade');

> El usuario abre el catálogo → Crear cuenta con ese mail → recibe OTP → verifica → entra.

> Archivos críticos

> sulg_sync.py (sync completo con auto-refresh cookies)

> refresh_cookies.py (Playwright standalone)

> backend.py (FastAPI — endpoints auth + pedido + diff + health)

> auth.py (bcrypt + JWT + OTP + reset + rate limit + mails)

> supabase_schema.sql (schema de 5 tablas + seed de admins)

> SUPABASE_SETUP.md (guía paso a paso de setup)

> MANUAL_USUARIO.md (manual para usuarios finales, se renderiza dentro de la app)

> CLAUDE.md (doc técnica completa, 262 líneas, actualizada al Sprint 15)

> catalogo/src/App.jsx (~2000 líneas: AuthScreen + CatalogoPOP + sidebars + modales + footer)

> catalogo/src/usuarios.json (legacy — solo tiene admin_mail_contacto, whitelist real está en Supabase)

> Procfile + render.yaml (deploy backend)

> run_sync.bat (wrapper Task Scheduler)

> Próximo paso inmediato

> Resolver circuit breaker de Supabase: el usuario tiene que:

> 

> Abrir Render dashboard → dreamco-pop-backend → Environment.

> Editar SUPABASE_DB_URL → pegar exactamente el string del .env local (el que terminó funcionando en los tests E2E):

> Save Changes (Render redeploya).

> Esperar ~10 min para que el circuit breaker se desbloquee.

> Avisarle al nuevo Claude para que retestee los endpoints /api/auth/* en producción.

> Una vez que eso ande, el sistema queda 100% live en prod con auth real.

> 

> Pendientes a futuro

> Validar con Trade Marketing (registrar 2-3 usuarios reales + feedback iterativo).

> Cargar las 20 fotos faltantes en SULG (items con tiene_foto: N).

> Automatizar redeploy post-sync con wrangler CLI.

> Cruce con inventario interno Dreamco (fuente pendiente).

> Alertas del sync programado (SMTP/Slack si falla).

> Dashboard de pedidos históricos (requiere persistencia — hoy Render es efímero).

> UI para gestionar whitelist (evitar SQL manual).

> Comandos frecuentes

