# Setup de Supabase — Sistema de auth Dreamco POP

> Guía paso a paso para crear la base de datos PostgreSQL gestionada que usa el
> backend para autenticación. Tarea única (5-10 min); después no hay que volver.

---

## 1. Crear cuenta en Supabase (si no tenés)

1. Abrí [https://supabase.com](https://supabase.com) → **Start your project**.
2. Sign up con **GitHub** (es lo más rápido — reusa tu cuenta existente).
3. Creás una **Organization**: podés usar el nombre `Dreamco` o tu propio nombre.

---

## 2. Crear el proyecto

1. En el dashboard: **New Project**.
2. Completá:
   - **Name**: `dreamco-pop`
   - **Database password**: generala random (Supabase te sugiere una) y **guardala en un gestor de passwords**. No la vas a usar todos los días pero la necesitás si algún día querés conectarte con herramientas externas.
   - **Region**: la más cercana (ej. `South America (São Paulo)` para Argentina — menor latencia desde Render).
   - **Plan**: **Free** (500 MB DB, más que suficiente).
3. **Create new project**. Tarda 1-2 min en provisionar.

---

## 3. Ejecutar el schema SQL

1. En el menú izquierdo: **SQL Editor** (ícono de terminal).
2. Click **+ New query**.
3. Abrí el archivo [`supabase_schema.sql`](supabase_schema.sql) de este repo, **copiá TODO el contenido**, y pegalo en el editor SQL.
4. Apretá **Run** (abajo a la derecha, o `Ctrl+Enter`).
5. Deberías ver el mensaje **"Success. No rows returned"**.

Si aparece algún error, copiá el mensaje y avisame. El script es idempotente (se puede correr varias veces sin romper).

### Verificación rápida

En el mismo SQL Editor, ejecutá:

```sql
SELECT mail, admin FROM whitelist;
```

Tenés que ver las 3 filas de los admins iniciales:

| mail | admin |
|---|---|
| jfensterseifer@gmail.com | true |
| jfensterseifer@outlook.com | true |
| jfensterseifer@dreamco.com.ar | true |

---

## 4. Copiar credenciales

Necesito 3 valores de Supabase que van al `.env`.

1. En el menú izquierdo: **Project Settings** (engranaje abajo) → **Data API**.
2. Copiá estos 3 valores:

| Etiqueta en Supabase | Nombre en `.env` | Ejemplo |
|---|---|---|
| **Project URL** | `SUPABASE_URL` | `https://xxxx.supabase.co` |
| **Project API Keys — `anon` / `publishable`** | `SUPABASE_ANON_KEY` | `eyJhbGciOi...` (JWT largo) |
| **Project API Keys — `service_role` / `secret`** ⚠️ | `SUPABASE_SERVICE_KEY` | `eyJhbGciOi...` (JWT largo, diferente) |

> ⚠️ El **service_role key** es secreto total (bypassa Row Level Security). Nunca lo expongas al cliente, solo al backend.

También necesito el **connection string directo** a Postgres:

3. En **Project Settings** → **Database** → buscá **"Connection String"** → tab **URI** → modo **Session** o **Transaction** (cualquiera sirve; si dudas, Session).
4. Copiá el string tipo:
   ```
   postgresql://postgres.xxxx:[YOUR-PASSWORD]@aws-0-sa-east-1.pooler.supabase.com:5432/postgres
   ```
5. Reemplazá `[YOUR-PASSWORD]` por la password que pusiste al crear el proyecto.

---

## 5. Pegar en `.env`

Abrí `C:\Users\Javo\Projects\Sistema_Gestion_POP\.env` y agregá al final:

```env
# Supabase (base de datos de usuarios)
SUPABASE_URL=https://xxxxxxx.supabase.co
SUPABASE_ANON_KEY=eyJhbGciOi...anon...key...aca
SUPABASE_SERVICE_KEY=eyJhbGciOi...service...key...aca
SUPABASE_DB_URL=postgresql://postgres.xxxx:TU-PASSWORD@aws-0-sa-east-1.pooler.supabase.com:5432/postgres

# JWT (para firmar tokens de sesión — generar uno random de 64+ chars)
JWT_SECRET=PONER_ACA_UN_SECRETO_RANDOM_DE_AL_MENOS_64_CARACTERES_XXXXXXXX
```

Para generar `JWT_SECRET`:
- En Windows (PowerShell):
  ```powershell
  [Convert]::ToBase64String((1..48 | ForEach-Object { Get-Random -Max 256 }))
  ```
- O usá este online (abierto en ventana incógnita): [random.org/strings](https://www.random.org/strings/) con 64 chars alfanuméricos.
- O yo te genero uno con Python cuando conecte.

---

## 6. Agregar las mismas vars en Render

Para que el backend en producción tenga acceso a Supabase:

1. [dashboard.render.com](https://dashboard.render.com) → `dreamco-pop-backend` → **Environment**.
2. Agregá las 5 variables con los mismos valores que en `.env`:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_KEY`
   - `SUPABASE_DB_URL`
   - `JWT_SECRET`
3. **Save Changes** → Render redeploya solo.

---

## 7. Cuando termines, avisame

Cuando tengas:
- ✅ Proyecto Supabase creado
- ✅ Schema SQL ejecutado sin errores
- ✅ Verificación de whitelist (3 filas visibles)
- ✅ Credenciales pegadas en `.env` local
- ✅ Variables agregadas en Render

Me avisás "listo" y arrancamos con los tests de integración del nuevo flujo de auth.

---

## Troubleshooting rápido

### "relation already exists"
El script es idempotente pero si ya corriste algo parcial, puede quejarse. En ese caso, dropeá todo y empezá limpio:
```sql
DROP TABLE IF EXISTS login_attempts, password_resets, otp_codes, users, whitelist CASCADE;
```
Y volvé a correr el script completo.

### No encuentro la "Connection String"
Está en **Project Settings** (engranaje) → **Database** → sección **Connection String**. Si la UI cambió, también podés armarla manualmente con:
```
postgresql://postgres.[PROJECT_REF]:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:5432/postgres
```
Donde `PROJECT_REF` sale de tu Project URL (`https://[PROJECT_REF].supabase.co`).

### Region de Supabase
Si elegís una región muy lejana, las queries del backend (Render en Oregon/US West) van a ser más lentas. Ideal: ambas en la misma región o al menos el mismo continente. São Paulo es fine desde Argentina y Oregon.
