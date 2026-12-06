"""Modelo de datos de la plataforma Cremia MES/ERP.

Sigue los objetos de ISA-95 parte 2 (material, lote de material, segmento de
proceso, orden y respuesta de producción) y la estructura de recetas de ISA-88
(receta maestra -> receta de control).
"""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def ahora() -> datetime:
    return datetime.now()


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(40), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    # admin, gerencia, jefe_produccion, calidad, operador, compras
    rol: Mapped[str] = mapped_column(String(30))
    hash_clave: Mapped[str] = mapped_column(String(100))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Material(Base):
    __tablename__ = "materiales"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    # leche, insumo, envase, producto
    categoria: Mapped[str] = mapped_column(String(20))
    unidad: Mapped[str] = mapped_column(String(10))
    costo_unitario: Mapped[float] = mapped_column(Float, default=0.0)  # COP por unidad
    vida_util_dias: Mapped[int] = mapped_column(Integer, default=180)


class Proveedor(Base):
    __tablename__ = "proveedores"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    nit: Mapped[str] = mapped_column(String(20), default="")
    tipo: Mapped[str] = mapped_column(String(30), default="insumos")  # leche, insumos, envase


class Cliente(Base):
    __tablename__ = "clientes"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    nit: Mapped[str] = mapped_column(String(20), default="")
    ciudad: Mapped[str] = mapped_column(String(60), default="")


class Referencia(Base):
    """Producto terminado: YB-200, YV-150 o YV-300."""

    __tablename__ = "referencias"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(10), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    numero_receta_plc: Mapped[int] = mapped_column(Integer)  # 1, 2 o 3: receta que selecciona el PLC
    volumen_ml: Mapped[int] = mapped_column(Integer)
    unidades_por_lote: Mapped[int] = mapped_column(Integer)  # para 550 L de leche
    velocidad_nominal: Mapped[float] = mapped_column(Float)  # unidades por minuto
    unidades_por_empaque: Mapped[int] = mapped_column(Integer)
    empaque: Mapped[str] = mapped_column(String(20))  # canasta o caja
    maquina: Mapped[str] = mapped_column(String(20))  # EMP-401 o LL-402
    precio: Mapped[float] = mapped_column(Float)  # COP por unidad
    material_id: Mapped[int] = mapped_column(ForeignKey("materiales.id"))
    material: Mapped[Material] = relationship()


class RecetaMaestra(Base):
    __tablename__ = "recetas_maestras"
    __table_args__ = (UniqueConstraint("referencia_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    referencia_id: Mapped[int] = mapped_column(ForeignKey("referencias.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    # en_elaboracion, en_revision, aprobada, liberada, obsoleta (Recetas y lotes, 6.4)
    estado: Mapped[str] = mapped_column(String(20), default="en_elaboracion")
    litros_base: Mapped[float] = mapped_column(Float, default=550.0)
    notas: Mapped[str] = mapped_column(Text, default="")
    creada_por: Mapped[str] = mapped_column(String(40), default="")
    aprobada_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fecha_aprobacion: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    referencia: Mapped[Referencia] = relationship()
    ingredientes: Mapped[list["RecetaIngrediente"]] = relationship(
        back_populates="receta", cascade="all, delete-orphan", order_by="RecetaIngrediente.id"
    )
    parametros: Mapped[list["RecetaParametro"]] = relationship(
        back_populates="receta", cascade="all, delete-orphan", order_by="RecetaParametro.orden"
    )

    @property
    def nombre(self) -> str:
        return f"RM-{self.referencia.codigo} v{self.version}"


class RecetaIngrediente(Base):
    __tablename__ = "receta_ingredientes"
    id: Mapped[int] = mapped_column(primary_key=True)
    receta_id: Mapped[int] = mapped_column(ForeignKey("recetas_maestras.id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materiales.id"))
    cantidad: Mapped[float] = mapped_column(Float)  # por litros_base de leche
    receta: Mapped[RecetaMaestra] = relationship(back_populates="ingredientes")
    material: Mapped[Material] = relationship()


class RecetaParametro(Base):
    __tablename__ = "receta_parametros"
    id: Mapped[int] = mapped_column(primary_key=True)
    receta_id: Mapped[int] = mapped_column(ForeignKey("recetas_maestras.id"))
    orden: Mapped[int] = mapped_column(Integer, default=0)
    fase: Mapped[str] = mapped_column(String(60))
    nombre: Mapped[str] = mapped_column(String(80))
    valor: Mapped[str] = mapped_column(String(40))
    unidad: Mapped[str] = mapped_column(String(20), default="")
    receta: Mapped[RecetaMaestra] = relationship(back_populates="parametros")


class LoteMaterial(Base):
    """Lote de leche, insumo, envase o producto terminado, con su vencimiento."""

    __tablename__ = "lotes_material"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materiales.id"))
    proveedor_id: Mapped[int | None] = mapped_column(ForeignKey("proveedores.id"), nullable=True)
    orden_id: Mapped[int | None] = mapped_column(ForeignKey("ordenes.id"), nullable=True)
    cantidad_inicial: Mapped[float] = mapped_column(Float)
    cantidad_disponible: Mapped[float] = mapped_column(Float)
    vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    # cuarentena, aprobado, retenido, agotado
    estado: Mapped[str] = mapped_column(String(20), default="aprobado")
    fecha_ingreso: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    material: Mapped[Material] = relationship()
    proveedor: Mapped[Proveedor | None] = relationship()


class OrdenProduccion(Base):
    """Orden de producción de un lote de yogur (una carga del tanque T-301)."""

    __tablename__ = "ordenes"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)  # REF-AAAAMMDD-N
    referencia_id: Mapped[int] = mapped_column(ForeignKey("referencias.id"))
    receta_id: Mapped[int] = mapped_column(ForeignKey("recetas_maestras.id"))
    fecha: Mapped[date] = mapped_column(Date)
    secuencia: Mapped[int] = mapped_column(Integer)  # lote 1 (día) o lote 2 (noche)
    litros_leche: Mapped[float] = mapped_column(Float)
    # programada, liberada, en_proceso, envasado, liberado, retenido, cerrado
    estado: Mapped[str] = mapped_column(String(20), default="programada")
    receta_control: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    unidades_plan: Mapped[int] = mapped_column(Integer, default=0)
    unidades_llenadas: Mapped[int] = mapped_column(Integer, default=0)
    unidades_buenas: Mapped[int] = mapped_column(Integer, default=0)
    empaques: Mapped[int] = mapped_column(Integer, default=0)
    envasado_inicio: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    envasado_fin: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    minutos_parada: Mapped[float] = mapped_column(Float, default=0.0)
    # Resultados de los puntos críticos y de calidad
    temp_pasteurizacion_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    sostenimiento_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    ph_corte: Mapped[float | None] = mapped_column(Float, nullable=True)
    acidez_th: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_envasado: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Lote 2: temperatura del tanque a las 4 h de terminar la incubación (debe ser 15 °C o menos).
    temp_enfriamiento_4h: Mapped[float | None] = mapped_column(Float, nullable=True)
    motivo_retencion: Mapped[str] = mapped_column(Text, default="")
    creada_por: Mapped[str] = mapped_column(String(40), default="")
    liberada_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fecha_creacion: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    referencia: Mapped[Referencia] = relationship()
    receta: Mapped[RecetaMaestra] = relationship()
    eventos: Mapped[list["EventoLote"]] = relationship(back_populates="orden", order_by="EventoLote.ts")
    consumos: Mapped[list["Consumo"]] = relationship(back_populates="orden")
    paradas: Mapped[list["Parada"]] = relationship(back_populates="orden", order_by="Parada.inicio",
                                                   cascade="all, delete-orphan")
    rechazos: Mapped[list["Rechazo"]] = relationship(back_populates="orden", order_by="Rechazo.ts")
    fases: Mapped[list["FaseLote"]] = relationship(back_populates="orden", order_by="FaseLote.ts")


class Parada(Base):
    """Parada de la máquina de envasado durante un lote: cuándo, cuánto y por qué."""

    __tablename__ = "paradas"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("ordenes.id"))
    maquina: Mapped[str] = mapped_column(String(20))  # EMP-401 o LL-402
    inicio: Mapped[datetime] = mapped_column(DateTime)
    fin: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # None: la máquina sigue detenida
    causa: Mapped[str] = mapped_column(String(30), default="sin_clasificar")
    comentario: Mapped[str] = mapped_column(Text, default="")
    origen: Mapped[str] = mapped_column(String(20), default="planta")  # planta o usuario
    clasificada_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    orden: Mapped[OrdenProduccion] = relationship(back_populates="paradas")

    @property
    def minutos(self) -> float | None:
        return None if self.fin is None else max((self.fin - self.inicio).total_seconds() / 60.0, 0.0)


class Instrumento(Base):
    """Instrumento de la línea; los críticos deben tener la calibración vigente para liberar un lote."""

    __tablename__ = "instrumentos"
    id: Mapped[int] = mapped_column(primary_key=True)
    tag: Mapped[str] = mapped_column(String(20), unique=True)
    descripcion: Mapped[str] = mapped_column(String(120))
    critico: Mapped[bool] = mapped_column(Boolean, default=False)
    maquina: Mapped[str | None] = mapped_column(String(20), nullable=True)  # solo aplica a lotes de esa máquina
    frecuencia_dias: Mapped[int] = mapped_column(Integer, default=30)
    ultima_calibracion: Mapped[date] = mapped_column(Date)
    vence: Mapped[date] = mapped_column(Date)


class EventoLote(Base):
    """Evento del registro electrónico de lote: fase, conteo, alarma, parada o decisión."""

    __tablename__ = "eventos_lote"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int | None] = mapped_column(ForeignKey("ordenes.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    origen: Mapped[str] = mapped_column(String(20))  # mqtt, api, usuario
    tipo: Mapped[str] = mapped_column(String(40))
    detalle: Mapped[str] = mapped_column(Text, default="")
    # Identificador único del mensaje: evita registrar dos veces un mensaje reenviado.
    mensaje_id: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True)
    orden: Mapped[OrdenProduccion | None] = relationship(back_populates="eventos")


class Consumo(Base):
    __tablename__ = "consumos"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("ordenes.id"))
    lote_material_id: Mapped[int] = mapped_column(ForeignKey("lotes_material.id"))
    cantidad: Mapped[float] = mapped_column(Float)
    ts: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    orden: Mapped[OrdenProduccion] = relationship(back_populates="consumos")
    lote: Mapped[LoteMaterial] = relationship()


class Pedido(Base):
    __tablename__ = "pedidos"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"))
    fecha: Mapped[date] = mapped_column(Date)
    fecha_entrega: Mapped[date] = mapped_column(Date)
    # abierto, despachado, exportado
    estado: Mapped[str] = mapped_column(String(20), default="abierto")
    cliente: Mapped[Cliente] = relationship()
    lineas: Mapped[list["PedidoLinea"]] = relationship(back_populates="pedido", cascade="all, delete-orphan")


class PedidoLinea(Base):
    __tablename__ = "pedido_lineas"
    id: Mapped[int] = mapped_column(primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"))
    referencia_id: Mapped[int] = mapped_column(ForeignKey("referencias.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    despachada: Mapped[int] = mapped_column(Integer, default=0)
    pedido: Mapped[Pedido] = relationship(back_populates="lineas")
    referencia: Mapped[Referencia] = relationship()
    despachos: Mapped[list["Despacho"]] = relationship(back_populates="linea")


class Despacho(Base):
    __tablename__ = "despachos"
    id: Mapped[int] = mapped_column(primary_key=True)
    linea_id: Mapped[int] = mapped_column(ForeignKey("pedido_lineas.id"))
    lote_material_id: Mapped[int] = mapped_column(ForeignKey("lotes_material.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    ts: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    linea: Mapped[PedidoLinea] = relationship(back_populates="despachos")
    lote: Mapped[LoteMaterial] = relationship()


class Auditoria(Base):
    """Rastro de auditoría: usuario, fecha, valor anterior, valor nuevo y motivo (Res. 2674 de 2013)."""

    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    usuario: Mapped[str] = mapped_column(String(40))
    entidad: Mapped[str] = mapped_column(String(40))
    entidad_id: Mapped[str] = mapped_column(String(40))
    accion: Mapped[str] = mapped_column(String(40))
    antes: Mapped[str] = mapped_column(Text, default="")
    despues: Mapped[str] = mapped_column(Text, default="")
    motivo: Mapped[str] = mapped_column(Text, default="")


class Rechazo(Base):
    """Unidades que las controladoras de peso (CK-401, CK-402) o la inspección retiran del lote, por causa."""

    __tablename__ = "rechazos"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("ordenes.id"))
    causa: Mapped[str] = mapped_column(String(30))
    cantidad: Mapped[int] = mapped_column(Integer)
    origen: Mapped[str] = mapped_column(String(20), default="usuario")  # planta o usuario
    usuario: Mapped[str] = mapped_column(String(40), default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    orden: Mapped[OrdenProduccion] = relationship(back_populates="rechazos")


class FaseLote(Base):
    """Momento en que el lote alcanza un estado de fase de ISA-88 (Recetas y lotes, 7.2)."""

    __tablename__ = "fases_lote"
    __table_args__ = (UniqueConstraint("orden_id", "fase"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("ordenes.id"))
    fase: Mapped[str] = mapped_column(String(30))
    ts: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    origen: Mapped[str] = mapped_column(String(20), default="planta")
    orden: Mapped[OrdenProduccion] = relationship(back_populates="fases")


class RecepcionLeche(Base):
    """Recepción diaria de leche de un proveedor hacia un tanque (TK-101 lote 1, TK-102 lote 2)."""

    __tablename__ = "recepciones_leche"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"))
    tanque: Mapped[str] = mapped_column(String(10))
    usuario: Mapped[str] = mapped_column(String(40), default="")
    lote_material_id: Mapped[int | None] = mapped_column(ForeignKey("lotes_material.id"), nullable=True)
    proveedor: Mapped[Proveedor] = relationship()
    lote: Mapped[LoteMaterial | None] = relationship()
    cantinas: Mapped[list["Cantina"]] = relationship(back_populates="recepcion", cascade="all, delete-orphan",
                                                     order_by="Cantina.numero")


class Cantina(Base):
    """Análisis de laboratorio de una cantina de 40 L (Decreto 616 de 2006)."""

    __tablename__ = "cantinas"
    id: Mapped[int] = mapped_column(primary_key=True)
    recepcion_id: Mapped[int] = mapped_column(ForeignKey("recepciones_leche.id"))
    numero: Mapped[int] = mapped_column(Integer)
    litros: Mapped[float] = mapped_column(Float, default=40.0)
    acidez: Mapped[float] = mapped_column(Float)  # % de ácido láctico
    densidad: Mapped[float] = mapped_column(Float)  # g/mL a 15 °C
    grasa: Mapped[float] = mapped_column(Float)  # %
    solidos_totales: Mapped[float] = mapped_column(Float)  # %
    ph: Mapped[float | None] = mapped_column(Float, nullable=True)
    alcohol_negativo: Mapped[bool] = mapped_column(Boolean, default=True)
    antibioticos_negativo: Mapped[bool] = mapped_column(Boolean, default=True)
    aceptada: Mapped[bool] = mapped_column(Boolean, default=True)
    motivo: Mapped[str] = mapped_column(Text, default="")
    recepcion: Mapped[RecepcionLeche] = relationship(back_populates="cantinas")


class OrdenCompra(Base):
    __tablename__ = "ordenes_compra"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"))
    fecha: Mapped[date] = mapped_column(Date)
    fecha_entrega: Mapped[date] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(String(20), default="abierta")  # abierta, recibida, anulada
    creada_por: Mapped[str] = mapped_column(String(40), default="")
    proveedor: Mapped[Proveedor] = relationship()
    lineas: Mapped[list["OrdenCompraLinea"]] = relationship(back_populates="orden_compra",
                                                            cascade="all, delete-orphan")


class OrdenCompraLinea(Base):
    __tablename__ = "ordenes_compra_lineas"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_compra_id: Mapped[int] = mapped_column(ForeignKey("ordenes_compra.id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materiales.id"))
    cantidad: Mapped[float] = mapped_column(Float)
    costo_unitario: Mapped[float] = mapped_column(Float)
    lote_material_id: Mapped[int | None] = mapped_column(ForeignKey("lotes_material.id"), nullable=True)
    orden_compra: Mapped[OrdenCompra] = relationship(back_populates="lineas")
    material: Mapped[Material] = relationship()
    lote: Mapped[LoteMaterial | None] = relationship()
