"""SQLAlchemy ORM entities. Every business table carries ``organization_id``
and every query in the service layer filters on it (tenant isolation)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    currency: Mapped[str] = mapped_column(String(8), default="GBP")
    purchasing_budget: Mapped[float | None] = mapped_column(Float, nullable=True)
    storage_capacity: Mapped[float | None] = mapped_column(Float, nullable=True)
    active_dataset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    users: Mapped[list[User]] = relationship(back_populates="organization")


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="owner")  # owner | analyst | viewer | demo
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # incremented by "sign out everywhere": every token minted before is rejected
    session_epoch: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    organization: Mapped[Organization] = relationship(back_populates="users")


class Dataset(TimestampMixin, Base):
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    source: Mapped[str] = mapped_column(String(40))  # public_uci | synthetic | upload
    source_detail: Mapped[str] = mapped_column(Text, default="")
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ready")
    quality_report: Mapped[dict] = mapped_column(JSON, default=dict)
    column_mapping: Mapped[dict] = mapped_column(JSON, default=dict)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    n_products: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[str] = mapped_column(String(64), default="")  # content hash
    currency: Mapped[str] = mapped_column(String(8), default="GBP", server_default="GBP")


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    lead_time_days: Mapped[float] = mapped_column(Float, default=7)
    lead_time_std_days: Mapped[float] = mapped_column(Float, default=0)
    is_assumed: Mapped[bool] = mapped_column(Boolean, default=True)


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("dataset_id", "sku"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    sku: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(300), default="")
    unit_cost: Mapped[float] = mapped_column(Float, default=1.0)
    ordering_cost: Mapped[float] = mapped_column(Float, default=50.0)
    holding_rate_annual: Mapped[float] = mapped_column(Float, default=0.25)  # fraction of unit cost
    shortage_cost: Mapped[float] = mapped_column(Float, default=1.0)
    lead_time_days: Mapped[float] = mapped_column(Float, default=7)
    lead_time_std_days: Mapped[float] = mapped_column(Float, default=0)
    moq: Mapped[float] = mapped_column(Float, default=0)
    pack_size: Mapped[int] = mapped_column(Integer, default=1)
    unit_volume: Mapped[float] = mapped_column(Float, default=0.001)  # m³ per unit
    service_level: Mapped[float] = mapped_column(Float, default=0.95)
    demand_class: Mapped[str] = mapped_column(String(20), default="")
    total_units: Mapped[float] = mapped_column(Float, default=0)
    mean_daily: Mapped[float] = mapped_column(Float, default=0)
    std_daily: Mapped[float] = mapped_column(Float, default=0)
    zero_share: Mapped[float] = mapped_column(Float, default=0)
    params_assumed: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def holding_cost_annual(self) -> float:
        return self.holding_rate_annual * self.unit_cost


class InventoryRecord(TimestampMixin, Base):
    __tablename__ = "inventory_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    as_of: Mapped[date] = mapped_column(Date)
    on_hand: Mapped[float] = mapped_column(Float, default=0)
    backorders: Mapped[float] = mapped_column(Float, default=0)
    is_assumed: Mapped[bool] = mapped_column(Boolean, default=True)


class SalesTransaction(Base):
    """Daily aggregated sales per product (complete calendar incl. zero days)."""
    __tablename__ = "sales_transactions"
    __table_args__ = (Index("ix_sales_product_date", "product_id", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[float] = mapped_column(Float)
    revenue: Mapped[float] = mapped_column(Float, default=0)


class PurchaseOrder(TimestampMixin, Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    quantity: Mapped[float] = mapped_column(Float)
    order_date: Mapped[date] = mapped_column(Date)
    expected_arrival: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | received | cancelled


class _RunMixin(TimestampMixin):
    id: Mapped[int] = mapped_column(primary_key=True)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class ForecastRun(_RunMixin, Base):
    __tablename__ = "forecast_runs"
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    model: Mapped[str] = mapped_column(String(40))
    horizon: Mapped[int] = mapped_column(Integer)


class OptimizationRun(_RunMixin, Base):
    __tablename__ = "optimization_runs"
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)


class SimulationRun(_RunMixin, Base):
    __tablename__ = "simulation_runs"
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=True)


class Experiment(_RunMixin, Base):
    __tablename__ = "experiments"
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    experiment_key: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(String(200))
    dataset_version: Mapped[str] = mapped_column(String(64), default="")
    seed: Mapped[int] = mapped_column(Integer, default=42)


class RevokedToken(Base):
    """Session tokens ended by logout before their natural expiry."""
    __tablename__ = "revoked_tokens"
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class SecurityEvent(Base):
    """Append-only log used for database-backed rate limits and lockouts.
    ``key`` is a hashed identifier (never a raw IP address or e-mail)."""
    __tablename__ = "security_events"
    __table_args__ = (Index("ix_security_events_kind_key_at", "kind", "key", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
