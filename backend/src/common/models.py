from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from ..core.database import Base


# ---------------------------------------------------------------------------
# App-level settings (global key-value store, no user required)
# ---------------------------------------------------------------------------
class AppSetting(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(128), unique=True, index=True, nullable=False)
    value = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------
class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(256), index=True, nullable=False)
    description = Column(Text)
    category = Column(String(128), index=True)
    tags = Column(Text)  # comma-separated tags
    sku_code = Column(String(64), index=True)
    unit = Column(String(32))
    quantity = Column(Integer, default=0)
    unit_price = Column(Float)
    hsn_code = Column(String(32))
    brand = Column(String(128))
    manufacturer_id = Column(Integer, ForeignKey("manufacturers.id", ondelete="SET NULL"), index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    embeddings = relationship("InventoryEmbedding", back_populates="inventory", cascade="all, delete-orphan")
    manufacturer = relationship("Manufacturer", back_populates="inventory_items")


class InventoryEmbedding(Base):
    __tablename__ = "inventory_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    inventory_id = Column(Integer, ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False)
    # Store embedding as JSON-encoded list of floats
    embedding = Column(Text, nullable=False)
    model_name = Column(String(128))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    inventory = relationship("Inventory", back_populates="embeddings")


# ---------------------------------------------------------------------------
# Tender Sources
# ---------------------------------------------------------------------------
class TenderSource(Base):
    __tablename__ = "tender_sources"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(128), unique=True, nullable=False)
    url = Column(String(512), nullable=False)
    description = Column(Text)
    portal_key = Column(String(64), unique=True, index=True)  # e.g. "gem", "cppp"
    is_active = Column(Boolean, default=True)
    last_scraped_at = Column(DateTime(timezone=True))
    total_scraped = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tenders = relationship("Tender", back_populates="source")
    scrape_history = relationship("ScrapeHistory", back_populates="source", cascade="all, delete-orphan")


# ---------------------------------------------------------------------------
# Tenders
# ---------------------------------------------------------------------------
class Tender(Base):
    __tablename__ = "tenders"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("tender_sources.id"), nullable=False)
    external_id = Column(String(256), unique=True, index=True, nullable=False)
    bid_number = Column(String(128), index=True)
    title = Column(String(512), nullable=False)
    description = Column(Text)
    department = Column(String(256), index=True)
    ministry = Column(String(256), index=True)
    state = Column(String(128), index=True)
    category = Column(String(128), index=True)
    quantity = Column(Integer, default=0)
    tender_url = Column(String(1024), nullable=False)
    document_url = Column(String(1024))
    local_document_path = Column(String(512))
    tender_document_text = Column(Text)           # raw PDF text extracted via pypdf
    tender_analysis_json = Column(Text)           # JSON blob from Ollama analysis
    emd_amount = Column(Float)
    estimated_value = Column(Float)
    publication_date = Column(DateTime(timezone=True), index=True)
    closing_date = Column(DateTime(timezone=True), index=True)
    end_date = Column(DateTime(timezone=True), index=True)
    status = Column(String(32), default="open", index=True)  # open, closed, awarded, cancelled
    is_starred = Column(Boolean, default=False, index=True)
    is_new = Column(Boolean, default=True, index=True)
    manufacturer_id = Column(Integer, ForeignKey("manufacturers.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    source = relationship("TenderSource", back_populates="tenders")
    documents = relationship("TenderDocument", back_populates="tender", cascade="all, delete-orphan")
    analysis = relationship("TenderAnalysis", back_populates="tender", uselist=False, cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_tenders_status_closing", "status", "closing_date"),
        Index("ix_tenders_source_created", "source_id", "created_at"),
    )


class TenderDocument(Base):
    __tablename__ = "tender_documents"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(Integer, ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(256), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer)
    document_type = Column(String(64))  # RFP, specifications, addendum, etc.
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    tender = relationship("Tender", back_populates="documents")


# ---------------------------------------------------------------------------
# Tender AI Analysis
# ---------------------------------------------------------------------------
class TenderAnalysis(Base):
    __tablename__ = "tender_analysis"

    id = Column(Integer, primary_key=True, index=True)
    tender_id = Column(Integer, ForeignKey("tenders.id", ondelete="CASCADE"), unique=True, nullable=False)
    model_used = Column(String(128))
    summary = Column(Text)
    matching_products = Column(Text)   # JSON list
    missing_products = Column(Text)    # JSON list
    eligibility = Column(Text)
    required_certificates = Column(Text)  # JSON list
    emd_amount = Column(Float)
    suitability_score = Column(Float)
    risk_level = Column(String(32))    # low, medium, high
    risk_analysis = Column(Text)
    recommendation = Column(Text)
    raw_response = Column(Text)
    ai_success = Column(Boolean, default=False)
    manual_notes = Column(Text)
    user_score = Column(Float)
    keyword_matches = Column(Text)  # JSON list - extracted keywords from tender PDF
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    tender = relationship("Tender", back_populates="analysis")


# ---------------------------------------------------------------------------
# Scrape History
# ---------------------------------------------------------------------------
class ScrapeHistory(Base):
    __tablename__ = "scrape_history"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("tender_sources.id", ondelete="CASCADE"), nullable=False)
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True))
    status = Column(String(32), default="running")  # running, success, failed, partial
    tenders_found = Column(Integer, default=0)
    tenders_new = Column(Integer, default=0)
    tenders_updated = Column(Integer, default=0)
    error_message = Column(Text)
    trigger = Column(String(32), default="manual")  # manual, scheduled

    source = relationship("TenderSource", back_populates="scrape_history")


# ---------------------------------------------------------------------------
# Notifications log
# ---------------------------------------------------------------------------
class NotificationLog(Base):
    __tablename__ = "notification_log"

    id = Column(Integer, primary_key=True, index=True)
    channel = Column(String(32), nullable=False)  # desktop, email, telegram
    title = Column(String(256), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(32), default="sent")  # sent, failed
    error = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------------------
# Scheduler Jobs
# ---------------------------------------------------------------------------
class SchedulerJob(Base):
    __tablename__ = "scheduler_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(128), unique=True, nullable=False)
    job_name = Column(String(256), nullable=False)
    job_type = Column(String(64), nullable=False)  # scrape, analyze, export
    schedule_type = Column(String(32), nullable=False)  # interval, cron, daily
    schedule_value = Column(String(128), nullable=False)  # "8" for daily at 8am, "6" for every 6h
    is_active = Column(Boolean, default=True)
    last_run_at = Column(DateTime(timezone=True))
    next_run_at = Column(DateTime(timezone=True))
    last_status = Column(String(32))  # success, failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# ---------------------------------------------------------------------------
# Manufacturer Management
# ---------------------------------------------------------------------------
class Manufacturer(Base):
    __tablename__ = "manufacturers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(256), unique=True, index=True, nullable=False)
    address = Column(Text)
    contact_person = Column(String(128))
    phone = Column(String(64))
    mobile = Column(String(64))
    email = Column(String(256))
    website = Column(String(512))
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    products = relationship("Product", back_populates="manufacturer", cascade="all, delete-orphan")
    inventory_items = relationship("Inventory", back_populates="manufacturer")

    __table_args__ = (
        Index("ix_manufacturers_name_search", "name"),
    )


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    manufacturer_id = Column(Integer, ForeignKey("manufacturers.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(256), index=True, nullable=False)
    description = Column(Text)
    category = Column(String(128), index=True)
    sku_code = Column(String(64), index=True)
    unit = Column(String(32))
    hsn_code = Column(String(32))
    brand = Column(String(128))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    manufacturer = relationship("Manufacturer", back_populates="products")

    __table_args__ = (
        Index("ix_products_manufacturer_category", "manufacturer_id", "category"),
        Index("ix_products_name_search", "name"),
    )


# ---------------------------------------------------------------------------
# Enhanced User Model
# ---------------------------------------------------------------------------
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(128), unique=True, index=True, nullable=False)
    email = Column(String(256), unique=True, index=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)
    full_name = Column(String(256))
    phone = Column(String(64))
    role = Column(String(32), default="staff")  # admin, manager, staff
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Setting(Base):
    """Legacy per-user settings table kept for schema compatibility."""
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    key = Column(String(128), index=True, nullable=False)
    value = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


# ---------------------------------------------------------------------------
# Auto-Scan Catalog History
# ---------------------------------------------------------------------------
class ScanHistory(Base):
    __tablename__ = "scan_history"

    id = Column(Integer, primary_key=True, index=True)
    start_time = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    end_time = Column(DateTime(timezone=True))
    status = Column(String(32), default="running")  # running, completed, cancelled, failed
    pages_scanned = Column(Integer, default=0)
    total_products_scanned = Column(Integer, default=0)
    tenders_found_count = Column(Integer, default=0)
    scanned_by_manufacturer = Column(String(256), default="All")
    error_message = Column(Text)
