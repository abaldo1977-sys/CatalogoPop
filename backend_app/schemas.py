from pydantic import BaseModel, ConfigDict, Field


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemPedido(StrictBaseModel):
    c: str = Field(..., description="codigo")
    d: str = Field(..., description="descripcion")
    m: str = Field("", description="marca")
    t: str = Field("", description="tipo")
    e: str = Field("jpg", description="extension de la foto (jpg/png/jpeg)")
    qty: int = Field(..., gt=0)


class Pedido(StrictBaseModel):
    cliente: str  # PDV / DESTINATARIO
    notas: str = ""  # OBSERVACIONES (opcional)
    # Datos de entrega — todos obligatorios en el UI, pero aceptamos default ""
    # para no romper pedidos viejos cargados en modo edit.
    direccion: str = ""
    contacto_nombre: str = ""
    contacto_tel: str = ""
    dias_entrega: str = ""
    franja_desde: str = ""
    franja_hasta: str = ""
    deposito_id: int = Field(1, gt=0)
    # Solicitante: viene de la sesion del frontend, validado contra whitelist.
    solicitante_mail: str = ""
    solicitante_nombre: str = ""
    solicitante_tel: str = ""
    # Si el pedido fue creado desde el boton EDITAR de otro pedido, aca viene
    # el numero_pedido del original (formato "YYYYMMDD-NNN") para trazabilidad.
    editado_de: str = ""
    items: list[ItemPedido]


class RegisterIn(StrictBaseModel):
    mail: str
    nombre: str
    telefono: str
    password: str


class VerifyOtpIn(StrictBaseModel):
    mail: str
    codigo: str


class LoginIn(StrictBaseModel):
    mail: str
    password: str


class ForgotPasswordIn(StrictBaseModel):
    mail: str


class ResetPasswordIn(StrictBaseModel):
    token: str
    new_password: str


class StockMovimientoIn(StrictBaseModel):
    tipo_movimiento: str
    cantidad: int = Field(..., gt=0)
    motivo: str


class DepositoCreateIn(StrictBaseModel):
    nombre: str
    codigo: str


class DepositoUpdateIn(StrictBaseModel):
    nombre: str
    codigo: str
    activo: bool = True


class StockTransferenciaIn(StrictBaseModel):
    codigo_externo: str
    deposito_origen_id: int = Field(..., gt=0)
    deposito_destino_id: int = Field(..., gt=0)
    cantidad: int = Field(..., gt=0)
    motivo: str


class ProductoPopCreateIn(StrictBaseModel):
    codigo_externo: str
    sku_interno: str = ""
    sulg_articulo_id: int | None = None
    descripcion: str
    marca: str = ""
    tipo: str = ""
    categoria: str = ""
    rubro: str = ""
    subrubro: str = ""
    medidas: str = ""
    canal: str = ""
    unidad: str = "Unidades"
    activo: bool = True
    estado_producto: str = "BORRADOR"
    origen_codigo: str = "INTERNO_DREAMCO"
    foto_url: str = ""
    foto_ext: str = ""
    stock_inicial: int = Field(0, ge=0)
    motivo: str


class ProductoPopUpdateIn(StrictBaseModel):
    descripcion: str
    sku_interno: str = ""
    sulg_articulo_id: int | None = None
    marca: str = ""
    tipo: str = ""
    categoria: str = ""
    rubro: str = ""
    subrubro: str = ""
    medidas: str = ""
    canal: str = ""
    unidad: str = "Unidades"
    activo: bool = True
    estado_producto: str = "BORRADOR"
    origen_codigo: str = "INTERNO_DREAMCO"
    foto_url: str = ""
    foto_ext: str = ""
    motivo: str


class WhitelistEntradaIn(StrictBaseModel):
    mail: str
    nombre_sugerido: str = ""
    telefono_sugerido: str = ""
    admin: bool = False
    canales: list[str] = []
    tipos: list[str] = []
    depositos_operador: list[int] = []
    notas: str = ""
    enviar_invitacion: bool = True  # Solo aplica en POST (crear); ignorado en PUT


class WhitelistBulkIn(StrictBaseModel):
    campo: str        # "canales" o "tipos"
    valor: str        # El valor a agregar o quitar
    operacion: str    # "agregar" o "quitar"


class ConfigAlertaIn(StrictBaseModel):
    stock_minimo:  int = Field(0, ge=0)
    stock_critico: int = Field(0, ge=0)
    notas: str = ""
