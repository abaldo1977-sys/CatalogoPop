# Manual de usuario — Dreamco POP Catálogo

> Última actualización: **2026-04-22** · Versión del sistema: **Sprint 15**

---

## Tabla de contenidos

1. [Qué es este sistema](#1-qué-es-este-sistema)
2. [Cómo ingresar](#2-cómo-ingresar)
3. [Navegar el catálogo](#3-navegar-el-catálogo)
4. [Armar un pedido](#4-armar-un-pedido)
5. [Aprobar / Rechazar / Editar pedidos](#5-aprobar--rechazar--editar-pedidos)
6. [Pestaña "Novedades"](#6-pestaña-novedades)
7. [Preguntas frecuentes](#7-preguntas-frecuentes)
8. [Contacto / soporte](#8-contacto--soporte)

---

## 1. Qué es este sistema

**Dreamco POP Catálogo** es la herramienta interna de Trade Marketing de Dreamco S.A. para:

- **Ver el stock actualizado** de todo el material POP (Point of Purchase) del depósito.
- **Armar pedidos** de manera estructurada con todos los datos de entrega que logística necesita.
- **Aprobar, rechazar o editar pedidos** desde un mail, con trazabilidad completa.
- **Ver qué cambió** respecto a la corrida anterior (altas, bajas, movimientos de stock).

### URLs

| Qué | Dónde |
|---|---|
| Catálogo (lo que usás día a día) | [dreamco-pop-catalogo.pages.dev](https://dreamco-pop-catalogo.pages.dev) |

### Qué NO es este sistema

- **NO es PEDEVE.** El stock que ves viene sincronizado de PEDEVE pero los pedidos que generás salen por mail — no se cargan automáticamente en PEDEVE. Cuando se apruebe un pedido, quien opera PEDEVE es quien ejecuta la salida del material.
- **NO es un sistema de facturación.** No hay precios, ni remitos, ni clientes en el sentido comercial. Es interno y operativo.

---

## 2. Cómo ingresar

El sistema tiene **autenticación con contraseña + verificación por mail**. La primera vez te registrás, después ingresás con mail + contraseña.

### 2.1 Primera vez: Registro (con código de verificación)

1. Abrí [dreamco-pop-catalogo.pages.dev](https://dreamco-pop-catalogo.pages.dev) en el navegador.
2. Vas a ver la pantalla de **Iniciar sesión**. Clickeá **"Crear cuenta"** (link abajo a la derecha).
3. Completá:
   - **Nombre completo**.
   - **Mail** — tiene que estar **autorizado por el admin** (whitelist).
   - **Teléfono** — tu contacto directo.
   - **Contraseña** — mínimo 8 caracteres, al menos 1 mayúscula y 1 número.
   - **Repetir contraseña** — tiene que coincidir.
4. Apretá **CREAR CUENTA** → te llega un mail con un **código de 6 dígitos**.
5. En la pantalla siguiente ingresás el código y apretás **VERIFICAR**. Si el código es correcto, entrás al catálogo.

> Tenés 15 minutos y hasta 3 intentos por código. Si se vence, apretás **"Reenviar código"** para recibir uno nuevo.

### 2.2 Usos siguientes: Login

1. Abrís la app → pantalla de **Iniciar sesión**.
2. Completás **mail + contraseña** → **INGRESAR**.
3. Entrás al catálogo. La sesión dura **7 días**; después hay que loguearse de nuevo.

### 2.3 Olvidé mi contraseña

1. En la pantalla de login, clickeá **"¿Olvidaste tu contraseña?"**.
2. Escribís tu mail → **ENVIAR LINK DE RECUPERO**.
3. Te llega un mail con un botón **"RESTABLECER CONTRASEÑA"**. El link **expira en 1 hora** y **se usa una sola vez**.
4. El link te abre la app en modo **"Elegí tu nueva contraseña"** → ingresás la nueva + confirmás → **CAMBIAR CONTRASEÑA**.
5. Volvés al login y entrás con la nueva.

### 2.4 No tengo acceso (mail no autorizado)

Si tu mail no está en la whitelist, el sistema rechaza el registro con el mensaje: **"Tu mail no está autorizado. Pedí acceso al administrador antes de registrarte."**

En la misma pantalla de registro aparece un link con el mail del admin — abre un mail prellenado con tus datos para que el admin te agregue a la lista blanca.

Una vez que el admin te apruebe, volvés a la pantalla y hacés el registro normal.

### 2.5 Intentos fallidos bloqueados

Por seguridad contra fuerza bruta, si errás la contraseña **5 veces en 15 minutos**, el sistema te bloquea esos intentos. Mensaje: "Demasiados intentos fallidos. Esperá X min antes de volver a intentar."

Si sospechás que alguien está intentando entrar con tu mail, usá "Olvidé mi contraseña" para cambiarla preventivamente.

### 2.6 Cerrar sesión

Hay 2 formas:
- **Botón de logout** (ícono de flecha saliendo) al lado de tu nombre en el header.
- **Link "Cerrar sesión"** en el footer del catálogo.

Al cerrar sesión, el carrito actual se descarta y el token se invalida.

### 2.7 Seguridad — cómo se protegen tus datos

- **Contraseñas**: se guardan **hasheadas con bcrypt**, nunca en texto plano. Ni el administrador puede verlas.
- **Sesión**: se maneja con **tokens JWT firmados** por el servidor. El token vive en tu navegador (localStorage) y se envía en cada request al backend para identificarte.
- **Control de acceso**: el backend valida el token en **cada pedido** — nadie puede falsificar quién lo envió editando la sesión en el navegador.
- **Recupero**: los links de reset son **tokens aleatorios únicos** que **solo llegan a tu mail** y expiran en 1 hora.
- **Whitelist**: solo mails pre-aprobados por el admin pueden registrarse. Self-registration abierto → bloqueado.

---

## 3. Navegar el catálogo

### 3.1 Header

- **Logo Dreamco** a la izquierda.
- **Título** "Catálogo Material POP" + contador: `X / Y items · stock PEDEVE · DD/MM/YYYY`.
  - X = items que coinciden con tus filtros actuales.
  - Y = total de items que podés ver (según tus permisos).
- **Tu nombre + mail + rol** (en la caja con ícono de persona). Si sos admin aparece un badge rojo `ADMIN`.
- **Botón NOVEDADES** (solo si hay cambios desde la corrida anterior). Ver [sección 6](#6-pestaña-novedades).
- **Botón PEDIDO** con contador (cantidad de items en tu carrito).

### 3.2 Filtros

Debajo del header hay 4 filtros:

| Filtro | Para qué sirve |
|---|---|
| **Buscar** | Busca por código, descripción o marca (libre, letra por letra). |
| **Marca** | Filtra por marca (ARIEL, PLUSBELLE, etc.). |
| **Tipo** | Filtra por tipo de material (POP LIVIANO, POP PESADO, MERCHANDISING, etc.). |
| **Canal** | Filtra por canal comercial. |
| **Ordenar** | Cómo ordenás la grilla: recientes (default), stock, código o marca. |

Los filtros se combinan (AND). Si tenés Marca=ARIEL y Tipo=POP LIVIANO, ves solo los que cumplen **ambas** condiciones. Usás el botón **× LIMPIAR** para resetear todos.

### 3.3 Qué NO aparece en el catálogo

- **Items con stock = 0 o disponible = 0**: no los ves porque no podés pedirlos. El contador del header te indica cuántos quedaron ocultos por este motivo.
- **Items de canales que no tenés habilitados**: si no sos admin, sólo ves los canales asignados a tu usuario.

### 3.4 Tarjeta de producto

Cada tarjeta muestra:

- **Header de color** con la marca y el tipo (colores oficiales de cada marca).
- **Foto del producto** (o placeholder "IMG SYNC PEND" si todavía no se cargó en PEDEVE).
- **Código y descripción** debajo.
- **Stock disponible** con indicador **⚠ STOCK BAJO** si quedan menos de 20 unidades.
- **Botón AGREGAR** para sumar al carrito.

Si clickeás la tarjeta se abre un modal con más detalles (dimensiones, unidad de medida, etc.) y un campo para elegir la cantidad exacta.

---

## 4. Armar un pedido

### 4.1 Agregar items al carrito

1. Desde cualquier tarjeta, apretá **+ AGREGAR**. Se suma 1 unidad al carrito.
2. Para agregar varias unidades de una, abrí el modal (click en la tarjeta) y escribí la cantidad exacta.
3. Cuando tenés al menos 1 item, el botón **PEDIDO** del header se pone rojo con el contador de items.

### 4.2 Abrir el carrito

Click en el botón **PEDIDO** del header. Se abre un panel lateral (**"PEDIDO EN PREPARACIÓN"**) con:

- Los items agregados, con sus cantidades y botón para ajustar (+/−) o quitar.
- **Formulario con 7 campos de entrega** (todos obligatorios, marcados con `*`):

### 4.3 Los 7 campos obligatorios

| Campo | Ejemplo | Detalle |
|---|---|---|
| **PDV / DESTINATARIO** * | Carrefour San Isidro | El punto de venta o comercio que recibe el material. |
| **DIRECCIÓN DE ENTREGA** * | Av. Libertador 1234, San Isidro, CABA | Dirección física completa. |
| **NOMBRE CONTACTO** * | Juan Pérez | Persona que recibe en el PDV. |
| **TELÉFONO** * | 11 1234-5678 | Contacto directo de esa persona. |
| **DÍAS DE ENTREGA** * | LUN · MIÉ · VIE | Chips clickeables — elegí uno o varios días. |
| **FRANJA HORARIA** * | 09:00 a 13:00 | Hora desde + hasta (cada 1 h, de 06:00 a 22:00). |
| OBSERVACIONES | "Tocar timbre, entregar en depósito" | Opcional (único campo no obligatorio). |

> **Hasta que no completes los 7 con `*`, el botón ENVIAR PEDIDO queda deshabilitado** y aparece un texto rojo guía "COMPLETÁ TODOS LOS CAMPOS CON * PARA ENVIAR".

### 4.4 Enviar el pedido

Apretás **ENVIAR PEDIDO POR EMAIL**. Lo que pasa:

1. El carrito se manda al backend.
2. El backend valida tu identidad, guarda el pedido con un número único (formato `YYYYMMDD-NNN`, por ejemplo `20260422-001`).
3. Se arma un mail HTML profesional con todos los datos y se envía a los destinatarios configurados.
4. Ves la pantalla verde **"Pedido enviado"** por 2.5 segundos y el carrito se vacía.

> **Si algo falla**: aparece un cuadro rojo con el error. El pedido queda guardado como backup aunque el mail no haya salido — nunca se pierde.

---

## 5. Aprobar / Rechazar / Editar pedidos

Cuando alguien envía un pedido, el mail llega a la casilla de aprobadores con **3 botones clickeables**:

| Botón | Color | Qué hace |
|---|---|---|
| **✓ APROBAR** | Verde | Marca el pedido como aprobado y notifica al equipo. |
| **✎ EDITAR** | Azul | Abre el catálogo con el pedido pre-cargado para modificar cantidades / items. |
| **✗ RECHAZAR** | Rojo | Abre un formulario para ingresar el motivo del rechazo antes de confirmar. |

### 5.1 Aprobar un pedido

1. Click en **✓ APROBAR** → abre una página del navegador confirmando la acción.
2. El pedido queda con estado `aprobado` + timestamp.
3. Se dispara un **mail de notificación** al equipo con subject `[Dreamco POP] A · APROBADO: Pedido n° XXXXXXXXXX`.
4. Si alguien clickea el mismo link 2 veces, el sistema detecta que ya estaba aprobado y no duplica el mail.

### 5.2 Rechazar un pedido

1. Click en **✗ RECHAZAR** → abre un formulario web con:
   - Resumen del pedido (cliente, cantidad de items).
   - Lista de los items con sus cantidades.
   - **Campo obligatorio "Motivo del rechazo"** (mínimo 5 caracteres).
   - Botones **Cancelar** / **Confirmar rechazo**.
2. Escribís el motivo (ej: "Stock insuficiente, sugiero reemplazar ARI137 por PLU0460") y confirmás.
3. El pedido queda con estado `rechazado` + el motivo registrado.
4. Se dispara un **mail de notificación** con subject `[Dreamco POP] R · RECHAZADO: Pedido n° XXXXXXXXXX` y el motivo dentro del cuerpo.

### 5.3 Editar un pedido

1. Click en **✎ EDITAR** → abre el catálogo con el carrito pre-cargado con los items del pedido original.
2. Modificás cantidades, agregás items, quitás lo que no va, cambiás datos de entrega.
3. Apretás **ENVIAR PEDIDO** como un pedido normal.
4. El pedido original queda marcado como `editado` y con mensaje "Reemplazado por `YYYYMMDD-NNN`".
5. El pedido nuevo se numera como siempre, pero su subject lleva el prefijo **E** y la referencia: `[Dreamco POP] E · Pedido n° 20260422-005 (edita 20260422-001)`.

### 5.4 Cómo interpretar los prefijos en mails y logs

| Prefijo | Significado | Cuándo aparece |
|---|---|---|
| **P** | Pedido nuevo | Se crea desde cero. |
| **E** | Edición | Es un pedido que reemplaza a otro anterior (botón EDITAR). |
| **A** | Aprobado | Notificación tras clickear APROBAR. |
| **R** | Rechazado | Notificación tras clickear RECHAZAR. |

Con estos prefijos podés filtrar en Outlook/Gmail: una búsqueda `A ·` te da todos los aprobados, `R ·` todos los rechazados, etc.

---

## 6. Pestaña "Novedades"

El botón **NOVEDADES** (azul, en el header) aparece solo si hay cambios desde la última corrida del sync.

Al abrirlo se despliega un panel lateral con 3 pestañas:

| Pestaña | Qué muestra |
|---|---|
| **CAMBIOS** (naranja) | Items cuyo stock **disponible cambió** desde ayer. Ordenados por magnitud del cambio. Ej: "ARI137 ARIEL: 500 → 350 (−150 MENOS STOCK)". |
| **ALTAS** (verde) | Items **nuevos** que aparecieron en PEDEVE desde la corrida anterior. |
| **BAJAS** (gris) | Items que **estaban antes pero ya no** (se agotaron, se discontinuaron, etc.). |

Cada fila tiene miniatura del item, código, marca, descripción y el delta numérico.

Al pie del panel se indica contra qué corrida se comparó y cuándo se generó el diff.

---

## 7. Preguntas frecuentes

### ¿Por qué algunos items muestran "IMG SYNC PEND"?

Porque el producto **no tiene foto cargada en PEDEVE**. Cuando el admin de PEDEVE sube la foto al backoffice, en la siguiente corrida del sync aparece automáticamente.

### ¿Qué pasa si pierdo la sesión?

Simplemente ingresás de nuevo con tu mail. Mientras tu mail siga en la lista blanca, tenés acceso.

### ¿Por qué el primer pedido del día tarda 30 segundos?

El backend corre en plan gratuito (Render) que "duerme" el servidor tras 15 minutos sin tráfico. El primer request del día lo despierta (`cold start`). Todos los requests posteriores son instantáneos. Si esto se vuelve un problema, se puede migrar a un plan pago (~USD 7/mes) que elimina el sleep.

### ¿Cómo sé cuántos items tengo visibles vs ocultos?

El contador del header lo indica: `X / Y items`. Si además aparece "N sin disponibilidad", esos son items con stock=0 o todos reservados que no se muestran. Si sos no-admin también ves "canales: X, Y" indicando a qué canales tenés acceso.

### ¿Puedo hacer más de un pedido por día?

Sí, sin límite. Cada pedido obtiene un número único `YYYYMMDD-NNN` (el contador arranca en `001` cada día).

### ¿Los pedidos se guardan en algún lado si el mail falla?

Sí. **Antes** de intentar enviar el mail, el sistema guarda un backup JSON del pedido en el servidor. Si el mail falla por cualquier motivo (SMTP caído, credencial expirada, etc.), el backup queda y el administrador puede reenviarlo. El frontend muestra el error al usuario.

### ¿Por qué no veo precios?

Este catálogo es para **gestión operativa de material POP**, no es comercial. Los precios no son parte del flujo.

### ¿Qué navegadores funcionan?

Chrome, Edge, Firefox, Safari modernos (últimos 2 años). Funciona bien en celular también.

### Pasé un link `?edit=XXX` a alguien, ¿puede entrar sin estar autorizado?

**No.** Aunque reciba el link, tiene que estar logueado con un mail de la whitelist para que el catálogo le muestre algo. Es una defensa en profundidad: el backend valida el mail del solicitante en cada pedido enviado.

---

## 8. Contacto / soporte

- **Trade Marketing**: [jfensterseifer@dreamco.com.ar](mailto:jfensterseifer@dreamco.com.ar)

Para pedir acceso, reportar un bug o sugerir una mejora, escribile directo al admin con una captura de pantalla del problema si aplica.
