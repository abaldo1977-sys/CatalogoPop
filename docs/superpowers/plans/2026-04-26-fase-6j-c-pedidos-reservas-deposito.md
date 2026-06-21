# Fase 6J-C Pedidos Reservas Por Deposito Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** implementar pedidos asociados a un unico deposito, con validacion de stock disponible y reserva transaccional al crear el pedido.

**Architecture:** El pedido pasa a llevar `deposito_id` y `reserva_estado`. El backend crea el pedido y registra movimientos `RESERVA` en una unica transaccion contra Supabase; rechazo y edicion liberan reservas con `LIBERACION_RESERVA`. El frontend permite elegir deposito antes de enviar el carrito y el admin muestra/filtra pedidos por deposito.

**Tech Stack:** FastAPI/Pydantic, psycopg/Supabase PostgreSQL, React/Vite, unittest.

---

## Decision Log

- Un pedido pertenece a un unico deposito.
- No se parten items entre depositos en 6J-C.
- La reserva se hace al crear el pedido, no al aprobar.
- La aprobacion no genera `SALIDA` todavia.
- El rechazo libera reservas.
- La edicion crea un pedido nuevo reservado y libera la reserva del pedido original si corresponde.
- Pedidos viejos quedan compatibles con `deposito_id = 1` y `reserva_estado = 'sin_reserva'`.

## File Structure

- Modify: `supabase_schema.sql`
  - Agrega columnas compatibles en `pedidos`.
  - Agrega indices para filtros por deposito y estado de reserva.
- Modify: `backend_app/schemas.py`
  - Agrega `deposito_id` al modelo `Pedido`.
- Modify: `pedidos_db.py`
  - Persiste y lista `cliente_id`, `deposito_id`, `deposito_codigo`, `deposito_nombre`, `reserva_estado`.
  - Permite filtrar pedidos por deposito.
  - Agrega helper transaccional para pedido + reservas.
- Create: `stock_reservas.py`
  - Centraliza reservas/liberaciones de pedidos.
  - Usa `stock_movimientos.registrar_movimiento_stock(..., conn=conn)` para cada item.
- Modify: `backend.py`
  - Valida deposito activo en `POST /api/pedido`.
  - Crea pedido con reservas.
  - Libera reservas en rechazo y edicion.
  - Expone filtro `deposito_id` en `/api/pedidos` y export.
- Modify: `catalogo/src/App.jsx`
  - Carga depositos activos para el carrito.
  - Permite seleccionar deposito del pedido.
  - Envia `deposito_id`.
  - Muestra deposito en admin pedidos y filtro por deposito.
- Test: `tests/test_stock_reservas.py`
  - Reserva atomica de items por pedido.
  - Liberacion idempotente.
  - Bloqueo por stock insuficiente.
- Test: `tests/test_crear_pedido_endpoint.py`
  - Validaciones endpoint pedido/deposito/reserva.
  - Rechazo/edicion liberan reserva.
- Test: `tests/test_pedidos_db.py` if not present; otherwise extend closest pedidos test.
  - SQL de insert/listado/filtro por deposito.
- Test: frontend build only for UI changes.

## Schema Contract

Apply to `supabase_schema.sql`:

```sql
ALTER TABLE pedidos
    ADD COLUMN IF NOT EXISTS cliente_id INT NOT NULL DEFAULT 2,
    ADD COLUMN IF NOT EXISTS deposito_id INT NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS reserva_estado TEXT NOT NULL DEFAULT 'sin_reserva'
        CHECK (reserva_estado IN ('sin_reserva', 'reservado', 'liberado'));

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'pedidos_deposito_fk'
    ) THEN
        ALTER TABLE pedidos
            ADD CONSTRAINT pedidos_deposito_fk
            FOREIGN KEY (deposito_id, cliente_id)
            REFERENCES depositos(id, cliente_id);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS pedidos_cliente_deposito_idx
    ON pedidos (cliente_id, deposito_id, creado_en DESC);

CREATE INDEX IF NOT EXISTS pedidos_reserva_estado_idx
    ON pedidos (reserva_estado);
```

Rollback manual if needed before production data depends on it:

```sql
ALTER TABLE pedidos DROP CONSTRAINT IF EXISTS pedidos_deposito_fk;
DROP INDEX IF EXISTS pedidos_cliente_deposito_idx;
DROP INDEX IF EXISTS pedidos_reserva_estado_idx;
ALTER TABLE pedidos DROP COLUMN IF EXISTS reserva_estado;
ALTER TABLE pedidos DROP COLUMN IF EXISTS deposito_id;
ALTER TABLE pedidos DROP COLUMN IF EXISTS cliente_id;
```

## Task 1: Schema + Pedido Model

**Files:**
- Modify: `supabase_schema.sql`
- Modify: `backend_app/schemas.py`

- [ ] **Step 1: Add failing schema/model expectations**

Add to `tests/test_crear_pedido_endpoint.py`:

```python
def test_pedido_model_acepta_deposito_id(self):
    pedido = self._pedido_valido()
    pedido.deposito_id = 2
    self.assertEqual(pedido.deposito_id, 2)
```

Expected before implementation: FAIL with attribute/model validation issue once instantiated from payload-style data.

- [ ] **Step 2: Update Pydantic model**

In `backend_app/schemas.py`, change `Pedido`:

```python
class Pedido(BaseModel):
    cliente: str
    notas: str = ""
    direccion: str = ""
    contacto_nombre: str = ""
    contacto_tel: str = ""
    dias_entrega: str = ""
    franja_desde: str = ""
    franja_hasta: str = ""
    deposito_id: int = Field(1, gt=0)
    solicitante_mail: str = ""
    solicitante_nombre: str = ""
    solicitante_tel: str = ""
    editado_de: str = ""
    items: list[ItemPedido]
```

- [ ] **Step 3: Update schema**

Add the SQL from "Schema Contract" immediately after the `pedidos` table indexes in `supabase_schema.sql`.

- [ ] **Step 4: Run focused validation**

Run:

```powershell
$env:PYTHONPATH='C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\.codex_pydeps'; C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest tests.test_crear_pedido_endpoint
```

Expected: existing tests may fail until later tasks wire persistence/reserva; model-specific test should pass after this task.

## Task 2: pedidos_db Persistence And Listing

**Files:**
- Modify: `pedidos_db.py`
- Test: `tests/test_crear_pedido_endpoint.py`
- Optional create: `tests/test_pedidos_db.py`

- [ ] **Step 1: Extend `guardar_pedido` insert/update fields**

Add to `pedidos_db.guardar_pedido(data)`:

```python
cliente_id = int(data.get("cliente_id") or 2)
deposito_id = int(data.get("deposito_id") or 1)
reserva_estado = (data.get("reserva_estado") or "sin_reserva").strip() or "sin_reserva"
```

Update SQL columns:

```sql
cliente_id, deposito_id, reserva_estado,
```

before `cliente`, and values:

```sql
%s, %s, %s,
```

with params:

```python
cliente_id, deposito_id, reserva_estado,
```

Update `ON CONFLICT` with:

```sql
cliente_id = EXCLUDED.cliente_id,
deposito_id = EXCLUDED.deposito_id,
reserva_estado = EXCLUDED.reserva_estado,
```

- [ ] **Step 2: Join depositos in reads**

Change `buscar_por_pedido_id`:

```python
return auth.db_query_one(
    """
    SELECT p.*, d.codigo AS deposito_codigo, d.nombre AS deposito_nombre
    FROM pedidos p
    LEFT JOIN depositos d
        ON d.id = p.deposito_id
       AND d.cliente_id = p.cliente_id
    WHERE p.pedido_id = %s
    """,
    (pedido_id,),
)
```

Change `buscar_por_numero` similarly filtering `p.numero_pedido = %s`.

- [ ] **Step 3: Extend listing filter**

Change signature:

```python
def listar(limit: int = 200, offset: int = 0, estado: str | None = None,
           solicitante_mail: str | None = None,
           deposito_id: int | None = None) -> list[dict]:
```

Add filter:

```python
if deposito_id:
    where.append("p.deposito_id = %s")
    params.append(int(deposito_id))
```

Change SQL:

```sql
SELECT p.*, d.codigo AS deposito_codigo, d.nombre AS deposito_nombre
FROM pedidos p
LEFT JOIN depositos d
    ON d.id = p.deposito_id
   AND d.cliente_id = p.cliente_id
{where_sql}
ORDER BY p.creado_en DESC
LIMIT %s OFFSET %s
```

Use `p.estado`, `lower(p.solicitante_mail)` in where clauses.

- [ ] **Step 4: Extend legacy conversion**

Add to `pedido_row_a_dict_legacy`:

```python
"cliente_id": int(row.get("cliente_id") or 2),
"deposito_id": int(row.get("deposito_id") or 1),
"deposito_codigo": row.get("deposito_codigo", ""),
"deposito_nombre": row.get("deposito_nombre", ""),
"reserva_estado": row.get("reserva_estado", "sin_reserva"),
```

- [ ] **Step 5: Update endpoint test expectation**

In `test_listar_pedidos_filtra_estado_y_normaliza_paginacion`, update expected call:

```python
listar.assert_called_once_with(
    limit=1000,
    offset=0,
    estado="pendiente",
    solicitante_mail=None,
    deposito_id=None,
)
```

- [ ] **Step 6: Add listing by deposito test**

Add:

```python
def test_listar_pedidos_filtra_deposito(self):
    with patch.object(backend, "requerir_admin", return_value={"admin": True}), \
            patch.object(backend.pedidos_db, "listar", return_value=[]) as listar:
        response = backend.listar_pedidos(
            authorization="Bearer admin",
            deposito_id=2,
        )

    listar.assert_called_once_with(
        limit=200,
        offset=0,
        estado=None,
        solicitante_mail=None,
        deposito_id=2,
    )
    self.assertEqual(response["count"], 0)
```

This will fail until Task 4 updates `backend.listar_pedidos`.

## Task 3: stock_reservas Helper

**Files:**
- Create: `stock_reservas.py`
- Test: `tests/test_stock_reservas.py`

- [ ] **Step 1: Write tests for reservation flow**

Create `tests/test_stock_reservas.py` with a fake connection similar to `tests/test_stock_movimientos.py`.

Core tests:

```python
def test_reservar_pedido_registra_reserva_por_item(self):
    conn = FakeConnection()
    result = stock_reservas.reservar_pedido(
        conn=conn,
        cliente_id=2,
        deposito_id=1,
        pedido_ref="20260426-001",
        items=[
            {"c": "PLU0460", "qty": 2},
            {"c": "ARI137", "qty": 1},
        ],
        usuario="tester@dreamco.com.ar",
    )
    self.assertEqual(result["reserva_estado"], "reservado")
    self.assertEqual(len(result["movimientos"]), 2)
    self.assertEqual(conn.stock["PLU0460"]["stock_reservado"], 2)
    self.assertEqual(conn.stock["ARI137"]["stock_reservado"], 1)
```

```python
def test_liberar_pedido_registra_liberacion_por_item(self):
    conn = FakeConnection(
        stock={
            "PLU0460": {"stock_total": 10, "stock_reservado": 4},
        }
    )
    result = stock_reservas.liberar_reserva_pedido(
        conn=conn,
        cliente_id=2,
        deposito_id=1,
        pedido_ref="20260426-001",
        items=[{"c": "PLU0460", "qty": 3}],
        usuario="tester@dreamco.com.ar",
        motivo="Rechazo pedido 20260426-001",
    )
    self.assertEqual(result["reserva_estado"], "liberado")
    self.assertEqual(conn.stock["PLU0460"]["stock_reservado"], 1)
```

```python
def test_reservar_pedido_bloquea_si_un_item_no_tiene_stock(self):
    conn = FakeConnection(
        stock={
            "PLU0460": {"stock_total": 10, "stock_reservado": 9},
        }
    )
    with self.assertRaisesRegex(ValueError, "stock_insuficiente"):
        stock_reservas.reservar_pedido(
            conn=conn,
            cliente_id=2,
            deposito_id=1,
            pedido_ref="20260426-001",
            items=[{"c": "PLU0460", "qty": 2}],
            usuario="tester@dreamco.com.ar",
        )
```

- [ ] **Step 2: Implement helper**

Create `stock_reservas.py`:

```python
from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import stock_movimientos

CLIENTE_ID_DEFAULT = 2


@contextmanager
def _transaction(conn):
    if hasattr(conn, "transaction"):
        with conn.transaction():
            yield
        return

    try:
        yield
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _clean_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned = []
    for item in items or []:
        codigo = str(item.get("c") or item.get("codigo_externo") or "").strip()
        qty = int(item.get("qty") or item.get("cantidad") or 0)
        if not codigo:
            raise ValueError("producto_requerido")
        if qty <= 0:
            raise ValueError("cantidad_invalida")
        cleaned.append({"codigo": codigo, "qty": qty})
    if not cleaned:
        raise ValueError("pedido_sin_items")
    return cleaned


def reservar_pedido(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int,
    pedido_ref: str,
    items: list[dict[str, Any]],
    usuario: str,
    conn: Any,
    actor_user: dict | None = None,
    request: Any | None = None,
) -> dict[str, Any]:
    movimientos = []
    clean = _clean_items(items)
    with _transaction(conn):
        for item in clean:
            movimientos.append(stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=cliente_id,
                deposito_id=int(deposito_id),
                producto_codigo=item["codigo"],
                tipo_movimiento="RESERVA",
                cantidad=item["qty"],
                motivo=f"Reserva pedido {pedido_ref}",
                usuario=usuario,
                pedido_ref=pedido_ref,
                referencia_externa="pedido_reserva",
                metadata={"source": "pedido", "pedido_ref": pedido_ref},
                actor_user=actor_user,
                request=request,
            ))
    return {"ok": True, "reserva_estado": "reservado", "movimientos": movimientos}


def liberar_reserva_pedido(
    *,
    cliente_id: int = CLIENTE_ID_DEFAULT,
    deposito_id: int,
    pedido_ref: str,
    items: list[dict[str, Any]],
    usuario: str,
    motivo: str,
    conn: Any,
    actor_user: dict | None = None,
    request: Any | None = None,
) -> dict[str, Any]:
    movimientos = []
    clean = _clean_items(items)
    with _transaction(conn):
        for item in clean:
            movimientos.append(stock_movimientos.registrar_movimiento_stock(
                conn=conn,
                cliente_id=cliente_id,
                deposito_id=int(deposito_id),
                producto_codigo=item["codigo"],
                tipo_movimiento="LIBERACION_RESERVA",
                cantidad=item["qty"],
                motivo=motivo,
                usuario=usuario,
                pedido_ref=pedido_ref,
                referencia_externa="pedido_liberacion_reserva",
                metadata={"source": "pedido", "pedido_ref": pedido_ref},
                actor_user=actor_user,
                request=request,
            ))
    return {"ok": True, "reserva_estado": "liberado", "movimientos": movimientos}
```

Implementation note: `stock_movimientos.registrar_movimiento_stock` currently opens its own transaction when called with `conn`. If nested fake transactions become noisy, add a `manage_transaction: bool = True` flag to `stock_movimientos.registrar_movimiento_stock` and pass `False` from `stock_reservas`; keep existing behavior unchanged for callers.

- [ ] **Step 3: Run focused helper tests**

Run:

```powershell
$env:PYTHONPATH='C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\.codex_pydeps'; C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest tests.test_stock_reservas tests.test_stock_movimientos
```

Expected: PASS.

## Task 4: Backend Pedido Creation With Reservation

**Files:**
- Modify: `backend.py`
- Modify: `pedidos_db.py`
- Modify: `tests/test_crear_pedido_endpoint.py`

- [ ] **Step 1: Import helper**

In `backend.py`:

```python
import stock_reservas
```

- [ ] **Step 2: Validate active deposito for pedidos**

Add:

```python
def _validar_deposito_pedido(deposito_id: int) -> dict:
    deposito_id = int(deposito_id or 0)
    if deposito_id <= 0:
        raise HTTPException(400, "Selecciona un deposito valido para el pedido.")

    depositos = stock_db.listar_depositos(cliente_id=2, solo_activos=True)
    for dep in depositos:
        if int(dep.get("id") or 0) == deposito_id:
            return dep
    raise HTTPException(400, f"Deposito {deposito_id} inexistente o inactivo.")
```

- [ ] **Step 3: Add transactional function**

In `pedidos_db.py`, add:

```python
from contextlib import contextmanager


@contextmanager
def transaction_conn():
    conn = auth.get_db()
    if hasattr(conn, "transaction"):
        with conn.transaction():
            yield conn
            return
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
```

If `auth.get_db` is unavailable in test stubs, tests should patch `pedidos_db.transaction_conn`.

- [ ] **Step 4: Split payload creation from disk backup**

Replace `guardar_backup(pedido)` usage with a new helper:

```python
def armar_payload_pedido(pedido: Pedido, pedido_id: str, numero_pedido: str, prefijo: str) -> dict:
    payload = pedido.model_dump()
    payload["cliente_id"] = 2
    payload["deposito_id"] = int(pedido.deposito_id or 1)
    payload["pedido_id"] = pedido_id
    payload["numero_pedido"] = numero_pedido
    payload["recibido_en"] = datetime.now().isoformat()
    payload["creado_en"] = payload["recibido_en"]
    payload["estado"] = "pendiente"
    payload["reserva_estado"] = "reservado"
    payload["prefijo_evento"] = prefijo
    payload["prefijo_evento_actual"] = prefijo
    return payload
```

Then let `guardar_backup` accept an already-built payload:

```python
def guardar_backup_payload(payload: dict) -> Path:
    path = PEDIDOS_DIR / f"{payload['pedido_id']}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path
```

Keep old `guardar_backup(pedido)` only if needed by tests, but route new endpoint through the explicit payload flow.

- [ ] **Step 5: Create pedido and reserva in one transaction**

Inside `crear_pedido` after validations:

```python
deposito = _validar_deposito_pedido(pedido.deposito_id)
numero_pedido = generar_numero_pedido()
ts = datetime.now().strftime("%Y%m%d_%H%M%S")
pedido_id = f"{ts}_{_slug(pedido.cliente)}"
prefijo = "E" if es_edicion else "P"
payload = armar_payload_pedido(pedido, pedido_id, numero_pedido, prefijo)

try:
    with pedidos_db.transaction_conn() as conn:
        pedidos_db.guardar_pedido(payload, conn=conn)
        stock_reservas.reservar_pedido(
            conn=conn,
            cliente_id=2,
            deposito_id=pedido.deposito_id,
            pedido_ref=numero_pedido,
            items=payload["items"],
            usuario=pedido.solicitante_mail,
            actor_user=user,
        )
except ValueError as exc:
    raise HTTPException(status_code=400, detail=str(exc))

backup = guardar_backup_payload(payload)
```

This requires changing `pedidos_db.guardar_pedido(data)` to accept `conn=None` and use `conn.cursor()` if provided, otherwise current `auth.db_query_one`.

- [ ] **Step 6: Tests for stock insufficient**

Add:

```python
def test_crear_pedido_rechaza_si_reserva_falla_por_stock(self):
    pedido = self._pedido_valido()
    pedido.deposito_id = 1

    with patch.object(backend, "requerir_usuario_jwt", return_value={
                "mail": "tester@dreamco.com.ar",
                "nombre": "Tester",
                "telefono": "1122334455",
                "admin": False,
            }), \
            patch.object(backend, "_validar_deposito_pedido", return_value={"id": 1, "codigo": "BUENOS_AIRES"}), \
            patch.object(backend, "generar_numero_pedido", return_value="20260426-001"), \
            patch.object(backend.pedidos_db, "guardar_pedido") as guardar_pedido, \
            patch.object(backend.stock_reservas, "reservar_pedido", side_effect=ValueError("stock_insuficiente")), \
            patch.object(backend.pedidos_db, "transaction_conn", return_value=FakeTransaction()):
        with self.assertRaises(HTTPExceptionStub) as ctx:
            backend.crear_pedido(pedido, authorization="Bearer test")

    self.assertEqual(ctx.exception.status_code, 400)
    self.assertIn("stock_insuficiente", ctx.exception.detail)
```

Define `FakeTransaction` in the test file:

```python
class FakeTransaction:
    def __enter__(self):
        return object()

    def __exit__(self, exc_type, exc, tb):
        return False
```

## Task 5: Release Reservations On Reject And Edit

**Files:**
- Modify: `backend.py`
- Modify: `pedidos_db.py`
- Test: `tests/test_crear_pedido_endpoint.py`

- [ ] **Step 1: Add reserva state update helper**

In `pedidos_db.py`:

```python
def actualizar_reserva_estado(pedido_id: str, reserva_estado: str, conn: Any | None = None) -> dict | None:
    sql = """
        UPDATE pedidos
        SET reserva_estado = %s
        WHERE pedido_id = %s
        RETURNING *
    """
    if conn is not None:
        with conn.cursor() as cur:
            cur.execute(sql, (reserva_estado, pedido_id))
            rows = cur.fetchall()
            return rows[0] if rows else None
    return auth.db_query_one(sql, (reserva_estado, pedido_id))
```

- [ ] **Step 2: Add backend helper**

In `backend.py`:

```python
def liberar_reserva_si_corresponde(data: dict, *, motivo: str, usuario: str, actor_user: dict | None = None) -> None:
    if (data.get("reserva_estado") or "") != "reservado":
        return
    pedido_id = data.get("pedido_id") or ""
    numero = data.get("numero_pedido") or pedido_id
    deposito_id = int(data.get("deposito_id") or 1)
    with pedidos_db.transaction_conn() as conn:
        stock_reservas.liberar_reserva_pedido(
            conn=conn,
            cliente_id=int(data.get("cliente_id") or 2),
            deposito_id=deposito_id,
            pedido_ref=numero,
            items=data.get("items") or [],
            usuario=usuario,
            motivo=motivo,
            actor_user=actor_user,
        )
        pedidos_db.actualizar_reserva_estado(pedido_id, "liberado", conn=conn)
    data["reserva_estado"] = "liberado"
```

- [ ] **Step 3: Wire rejection**

In `rechazar_pedido_post`, before `actualizar_estado_backup(...)`:

```python
liberar_reserva_si_corresponde(
    data,
    motivo=f"Rechazo pedido {data.get('numero_pedido', pedido_id)}: {motivo}",
    usuario=data.get("solicitante_mail") or "sistema@dreamco.com.ar",
)
```

- [ ] **Step 4: Wire edit original release**

When marking original as `editado`, call:

```python
liberar_reserva_si_corresponde(
    pedidos_db.pedido_row_a_dict_legacy(orig_row),
    motivo=f"Pedido reemplazado por {numero_pedido}",
    usuario=pedido.solicitante_mail or "sistema@dreamco.com.ar",
    actor_user={"mail": pedido.solicitante_mail},
)
```

- [ ] **Step 5: Add tests**

Add:

```python
def test_rechazar_pedido_libera_reserva_si_estaba_reservado(self):
    data = {
        "pedido_id": "pedido_1",
        "numero_pedido": "20260426-001",
        "cliente": "PDV Test",
        "estado": "pendiente",
        "reserva_estado": "reservado",
        "deposito_id": 1,
        "cliente_id": 2,
        "solicitante_mail": "tester@dreamco.com.ar",
        "items": [{"c": "MAT001", "qty": 2}],
    }
    with patch.object(backend, "_validar_workflow_token", return_value=(True, "")), \
            patch.object(backend, "cargar_pedido_backup", return_value=(Path("pedido_1.json"), data)), \
            patch.object(backend, "liberar_reserva_si_corresponde") as liberar, \
            patch.object(backend, "actualizar_estado_backup") as actualizar, \
            patch.object(backend, "enviar_mail_estado"), \
            patch("builtins.open", return_value=io.StringIO()):
        backend.rechazar_pedido_post("pedido_1", motivo="Sin necesidad")

    liberar.assert_called_once()
    actualizar.assert_called_once()
```

## Task 6: Backend Admin Pedido Filter And Export

**Files:**
- Modify: `backend.py`
- Test: `tests/test_crear_pedido_endpoint.py`

- [ ] **Step 1: Extend list endpoint**

Change signature:

```python
def listar_pedidos(
    authorization: str = Header(default=""),
    limit: int = 200,
    offset: int = 0,
    estado: str | None = None,
    solicitante: str | None = None,
    deposito_id: int | None = None,
):
```

Pass:

```python
deposito_id=int(deposito_id) if deposito_id else None,
```

- [ ] **Step 2: Extend export endpoint**

Add `deposito_id` param to `exportar_pedidos_xlsx`, pass it to `pedidos_db.listar`, and add columns:

```python
"Deposito", "Reserva",
```

Rows:

```python
p.get("deposito_nombre") or p.get("deposito_codigo") or f"Deposito {p.get('deposito_id', 1)}",
p.get("reserva_estado", "sin_reserva"),
```

- [ ] **Step 3: Run endpoint tests**

Run:

```powershell
$env:PYTHONPATH='C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\.codex_pydeps'; C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest tests.test_crear_pedido_endpoint
```

Expected: PASS.

## Task 7: Frontend Pedido Deposito Selection

**Files:**
- Modify: `catalogo/src/App.jsx`

- [ ] **Step 1: Add deposito state at root**

Near existing cart state:

```jsx
const [depositosPedido, setDepositosPedido] = useState([]);
const [depositoPedidoId, setDepositoPedidoId] = useState('1');
```

- [ ] **Step 2: Load active depositos**

Add effect after auth is known:

```jsx
useEffect(() => {
    if (!usuario) return;
    apiCall('/api/admin/depositos?solo_activos=true')
        .then(data => {
            const rows = Array.isArray(data.items) ? data.items : [];
            setDepositosPedido(rows);
            if (rows.length && !rows.some(dep => String(dep.id) === depositoPedidoId)) {
                setDepositoPedidoId(String(rows[0].id));
            }
        })
        .catch(() => {
            setDepositosPedido([{ id: 1, codigo: 'BUENOS_AIRES', nombre: 'DEPOSITO BUENOS AIRES', activo: true }]);
        });
}, [usuario]);
```

If `/api/admin/depositos` remains admin-only, create a public authenticated endpoint `GET /api/depositos` instead of using admin endpoint. Recommended: add `GET /api/depositos` requiring normal JWT and returning active depositos only.

- [ ] **Step 3: Include deposito in payload**

In `enviarPedido` payload:

```jsx
deposito_id: Number(depositoPedidoId || 1),
```

- [ ] **Step 4: Add selector to cart UI**

In `CarritoSidebar` props, pass:

```jsx
depositosPedido={depositosPedido}
depositoPedidoId={depositoPedidoId}
setDepositoPedidoId={setDepositoPedidoId}
```

Inside the cart form before delivery fields:

```jsx
<label style={labelStyle}>DEPOSITO DEL PEDIDO</label>
<select
    value={depositoPedidoId}
    onChange={(e) => setDepositoPedidoId(e.target.value)}
    disabled={enviandoPedido}
    style={inputStyle}
>
    {(depositosPedido.length ? depositosPedido : [{ id: 1, codigo: 'BUENOS_AIRES', nombre: 'DEPOSITO BUENOS AIRES' }]).map(dep => (
        <option key={dep.id} value={String(dep.id)}>
            {(dep.codigo || `DEP ${dep.id}`).toUpperCase()} - {dep.nombre}
        </option>
    ))}
</select>
```

- [ ] **Step 5: Preserve deposito on edit**

When loading edit data:

```jsx
setDepositoPedidoId(String(data.deposito_id || 1));
```

- [ ] **Step 6: Reset on success/logout**

After successful send and logout reset:

```jsx
setDepositoPedidoId('1');
```

Do not reset if the user stays in cart after an error.

## Task 8: Frontend Admin Pedidos Deposito Display/Filter

**Files:**
- Modify: `catalogo/src/App.jsx`

- [ ] **Step 1: Locate `AdminPedidosPanel`**

Search:

```powershell
Select-String -Path catalogo/src/App.jsx -Pattern "function AdminPedidosPanel" -Context 0,80
```

- [ ] **Step 2: Add deposito filter state**

Inside `AdminPedidosPanel`:

```jsx
const [depositos, setDepositos] = useState([]);
const [depositoFiltro, setDepositoFiltro] = useState('0');
```

- [ ] **Step 3: Load depositos**

Use:

```jsx
apiCall('/api/admin/depositos?solo_activos=false')
    .then(data => setDepositos(Array.isArray(data.items) ? data.items : []))
    .catch(() => setDepositos([]));
```

- [ ] **Step 4: Add query param**

When building `/api/pedidos` URL:

```jsx
if (depositoFiltro !== '0') qs.set('deposito_id', depositoFiltro);
```

For export:

```jsx
if (depositoFiltro !== '0') qs.set('deposito_id', depositoFiltro);
```

- [ ] **Step 5: Add filter select**

Next to estado/solicitante filters:

```jsx
<select
    value={depositoFiltro}
    onChange={(e) => setDepositoFiltro(e.target.value)}
    style={inputStyle}
>
    <option value="0">TODOS LOS DEPOSITOS</option>
    {depositos.map(dep => (
        <option key={dep.id} value={String(dep.id)}>
            {(dep.codigo || `DEP ${dep.id}`).toUpperCase()}
        </option>
    ))}
</select>
```

- [ ] **Step 6: Display deposito in rows**

In `PedidoAdminRow`, add:

```jsx
const depositoLabel = pedido.deposito_codigo || pedido.deposito_nombre || `DEP ${pedido.deposito_id || 1}`;
```

Render under date or client:

```jsx
<div style={{ fontFamily: '"JetBrains Mono", monospace', fontSize: 9, color: '#2E2E7F', marginTop: 3 }}>
    {depositoLabel}
</div>
```

- [ ] **Step 7: Display deposito in detail modal**

Add:

```jsx
<PedidoInfo
    label="DEPOSITO"
    value={pedido.deposito_nombre || pedido.deposito_codigo || `Deposito ${pedido.deposito_id || 1}`}
/>
<PedidoInfo label="RESERVA" value={pedido.reserva_estado || 'sin_reserva'} />
```

## Task 9: Public Catalog Stock By Deposito

**Files:**
- Modify: `backend.py`
- Modify: `catalogo/src/App.jsx`
- Test: `tests/test_stock_db.py` or new focused endpoint test

- [ ] **Step 1: Add authenticated active depositos endpoint**

In `backend.py`:

```python
@app.get("/api/depositos")
def listar_depositos_pedido(authorization: str = Header(default="")):
    requerir_usuario_jwt(authorization)
    rows = stock_db.listar_depositos(cliente_id=2, solo_activos=True)
    return {"count": len(rows), "items": rows}
```

- [ ] **Step 2: Add catalog stock endpoint**

Recommended for 6J-C:

```python
@app.get("/api/catalogo/stock")
def listar_catalogo_stock(
    authorization: str = Header(default=""),
    deposito_id: int = 1,
):
    requerir_usuario_jwt(authorization)
    deposito = _validar_deposito_pedido(deposito_id)
    rows = stock_db.listar_stock(
        cliente_id=2,
        deposito_id=int(deposito["id"]),
        consolidado=False,
        limit=10000,
        offset=0,
        solo_disponible=True,
    )
    items = [{
        "id": idx + 1,
        "c": row.get("codigo_externo", ""),
        "d": row.get("descripcion", ""),
        "m": row.get("marca", ""),
        "t": row.get("tipo", ""),
        "e": row.get("foto_ext", "jpg") or "jpg",
        "s": int(row.get("stock_total") or 0),
        "r": int(row.get("stock_reservado") or 0),
        "a": int(row.get("stock_disponible") or 0),
        "canal": row.get("canal", ""),
    } for idx, row in enumerate(rows)]
    return {"deposito": deposito, "items": items}
```

Then the frontend can replace `/data/stock.json` with `/api/catalogo/stock?deposito_id=...` after login. Keep `/data/stock.json` fallback for local/offline compatibility.

- [ ] **Step 3: Frontend uses selected deposito**

After login and deposito load:

```jsx
apiCall(`/api/catalogo/stock?deposito_id=${encodeURIComponent(depositoPedidoId || '1')}`)
    .then(data => {
        CATALOGO = Array.isArray(data.items) ? data.items : [];
        setCatalogo(CATALOGO);
    })
```

If replacing global `CATALOGO` is too invasive, keep static catalog for 6J-C UI but rely on backend validation. Recommended implementation is API stock-by-deposito because it prevents users from selecting quantities unavailable in the chosen deposito.

## Task 10: Validation Commands

**Files:**
- No edits; validation only.

- [ ] **Step 1: Python focused tests**

Run:

```powershell
$env:PYTHONPATH='C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\.codex_pydeps'; C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest tests.test_crear_pedido_endpoint tests.test_stock_reservas tests.test_stock_movimientos tests.test_stock_admin_endpoints tests.test_stock_db
```

Expected: PASS.

- [ ] **Step 2: Full Python suite**

Run:

```powershell
$env:PYTHONPATH='C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\.codex_pydeps'; C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest discover -s tests
```

Expected: PASS, total count >= current 76 tests plus new tests.

- [ ] **Step 3: Compile core Python files**

Run:

```powershell
$env:PYTHONPATH='C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\.codex_pydeps'; C:\Users\Javo\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m py_compile backend.py auth.py pedidos_db.py stock_db.py stock_movimientos.py stock_reservas.py stock_transferencias.py
```

Expected: no output.

- [ ] **Step 4: Frontend build**

Run:

```powershell
npm.cmd run build
```

Workdir:

```text
C:\Users\Javo\Projects\Codex-Sistema_Gestion_POP\catalogo
```

Expected: Vite build succeeds.

- [ ] **Step 5: Whitespace check**

Run:

```powershell
git diff --check
```

Expected: no output.

## Risks

- If reservation and pedido insert are not in one DB transaction, stock can diverge from pedidos.
- Current SMTP failure behavior returns 502 after saving. With 6J-C, that means stock may be reserved even though the frontend sees an error. Adjust user-facing error copy or send mail before final response but after commit with a clear "pedido registrado, fallo mail".
- Existing `/data/stock.json` is static and may not reflect per-deposito reservations. The recommended fix is `/api/catalogo/stock`.
- `stock_movimientos.registrar_movimiento_stock` may need a `manage_transaction` flag to avoid nested transaction commits inside `stock_reservas`.
- Edicion has to release the original only once. Use `reserva_estado` as the idempotency guard.
- Pedidos historicos must not be retro-reserved.

## Out Of Scope

- Combos.
- Pedido multi-deposito.
- Despacho, cierre logistico o `SALIDA` por pedido aprobado.
- Expiracion automatica de reservas pendientes.
- Cancelacion admin general fuera de rechazo/edicion.
- Deploy, push o ejecucion contra produccion.

## Approval Gate

Stop after this plan until the owner approves implementation. The recommended next step after approval is Task 1 through Task 4 in one branch, then pause for local validation before frontend Tasks 7 through 9.
