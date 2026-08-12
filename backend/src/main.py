"""
GTIS — Government Tender Intelligence System
FastAPI application entry point.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .core.config import settings
from .core.database import Base, SessionLocal, engine
from .core.exceptions import GTISException, generic_exception_handler, gtis_exception_handler
from .core.logging_config import configure_logging, get_logger

# Configure logging before anything else
configure_logging(debug=settings.debug)
logger = get_logger(__name__)

# Import all models so Base.metadata picks them up
from .common.models import (  # noqa: F401
    AppSetting,
    Inventory,
    InventoryEmbedding,
    Manufacturer,  # noqa: F401
    NotificationLog,
    Product,  # noqa: F401
    SchedulerJob,
    ScrapeHistory,
    ScanHistory,
    Setting,
    Tender,
    TenderAnalysis,
    TenderDocument,
    TenderSource,
    User,
)

# Import routers
from .modules.dashboard.api import router as dashboard_router
from .modules.inventory.api import router as inventory_router
from .modules.manufacturers.presentation.api import router as manufacturer_router
from .modules.notifications.api import router as notifications_router
from .modules.users.presentation.api import router as users_router
from .modules.scheduler.api import router as scheduler_router
from .modules.scrapers.api import router as scraper_router
from .modules.settings.api import router as settings_router
from .modules.tenders.api import router as tender_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown logic."""
    # Startup
    logger.info("gtis_starting", version=settings.app_version)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        for col, col_def in [
            ("bid_number", "VARCHAR(128)"),
            ("quantity", "INTEGER DEFAULT 0"),
            ("ministry", "VARCHAR(256)"),
            ("end_date", "DATETIME"),
            ("manufacturer_id", "INTEGER REFERENCES manufacturers(id)"),
            ("product_id", "INTEGER REFERENCES products(id)"),
        ]:
            try:
                conn.exec_driver_sql(f"ALTER TABLE tenders ADD COLUMN {col} {col_def}")
            except Exception:
                pass
    _seed_initial_data()
    _backfill_tender_manufacturers()

    from .modules.scheduler.service import start_scheduler
    start_scheduler()

    logger.info("gtis_ready", host="http://localhost:8000")
    yield

    # Shutdown
    from .modules.scheduler.service import stop_scheduler
    stop_scheduler()
    logger.info("gtis_shutdown")


def _seed_initial_data() -> None:
    """Seed mandatory reference data if tables are empty."""
    from .common.models import Manufacturer, Product, TenderSource

    db = SessionLocal()
    try:
        if db.query(TenderSource).count() == 0:
            sources = [
                TenderSource(name="GeM (Government e-Marketplace)", url="https://gem.gov.in", portal_key="gem", description="Central government marketplace"),
                TenderSource(name="CPP Portal", url="https://eprocure.gov.in", portal_key="cppp", description="Central Public Procurement Portal"),
                TenderSource(name="Tamil Nadu eProcurement", url="https://tntenders.gov.in", portal_key="tamilnadu", description="State tenders portal"),
                TenderSource(name="Puducherry eProcurement", url="https://pudutenders.gov.in", portal_key="puducherry", description="UT tenders portal"),
            ]
            db.add_all(sources)
            db.commit()
            logger.info("seeded_tender_sources", count=len(sources))

        if db.query(Product).count() == 0:
            # Create sample manufacturers
            mfr1 = Manufacturer(name="PowerTech Industries", address="Chennai, Tamil Nadu", contact_person="Ravi Kumar", phone="+91-44-12345678", email="sales@powertech.in", is_active=True)
            mfr2 = Manufacturer(name="SolarMax Energy", address="Coimbatore, Tamil Nadu", contact_person="Priya Sharma", phone="+91-422-98765432", email="info@solarmax.in", is_active=True)
            mfr3 = Manufacturer(name="AquaFlow Pumps", address="Pune, Maharashtra", contact_person="Amit Patel", phone="+91-20-11223344", email="sales@aquaflow.com", is_active=True)
            db.add_all([mfr1, mfr2, mfr3])
            db.flush()

            samples = [
                Product(name="Industrial UPS 10kVA", description="3-phase industrial uninterruptible power supply", category="Electrical", sku_code="UPS-10K", unit="pcs", hsn_code="8504", brand="PowerTech", manufacturer_id=mfr1.id),
                Product(name="Power Cable Copper 4Cx16mm²", description="4-core copper armoured cable 16mm²", category="Electrical", sku_code="CAB-4C16", unit="meters", hsn_code="8544", brand="PowerTech", manufacturer_id=mfr1.id),
                Product(name="Submersible Water Pump 1.5HP", description="1.5HP submersible pump for borewells", category="Plumbing", sku_code="PMP-SUB-1.5", unit="pcs", hsn_code="8413", brand="AquaFlow", manufacturer_id=mfr3.id),
                Product(name="Solar Panel 400W Mono", description="Monocrystalline solar panel 400W", category="Renewable Energy", sku_code="SP-400M", unit="pcs", hsn_code="8541", brand="SolarMax", manufacturer_id=mfr2.id),
                Product(name="LED Street Light 50W", description="IP65 outdoor LED street light 50W", category="Lighting", sku_code="LED-SL-50", unit="pcs", hsn_code="9405", brand="SolarMax", manufacturer_id=mfr2.id),
            ]
            db.add_all(samples)
            db.commit()
            logger.info("seeded_products", count=len(samples))
    except Exception as exc:
        logger.error("seed_error", error=str(exc))
    finally:
        db.close()


def _backfill_tender_manufacturers():
    """Link any existing tenders with null manufacturer_id to matching products."""
    db = SessionLocal()
    try:
        products = db.query(Product).filter(Product.manufacturer_id.isnot(None)).all()
        if not products:
            return
        tenders = db.query(Tender).filter(Tender.manufacturer_id.is_(None)).all()
        updated = 0
        for t in tenders:
            for p in products:
                nm = p.name.strip()
                if nm and (
                    nm.lower() in (t.title or "").lower()
                    or nm.lower() in (t.description or "").lower()
                    or nm.lower() in (t.category or "").lower()
                ):
                    t.manufacturer_id = p.manufacturer_id
                    t.product_id = p.id
                    updated += 1
                    break
        if updated > 0:
            db.commit()
            logger.info("backfilled_tender_manufacturers", count=updated)
    except Exception as exc:
        logger.warning("backfill_manufacturers_error", error=str(exc))
    finally:
        db.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Government Tender Intelligence System — local AI-powered tender management",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Exception handlers
app.add_exception_handler(GTISException, gtis_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

# Routers
prefix = settings.api_v1_prefix
app.include_router(dashboard_router, prefix=prefix)
app.include_router(tender_router, prefix=prefix)
app.include_router(inventory_router, prefix=prefix)
app.include_router(scraper_router, prefix=prefix)
app.include_router(scheduler_router, prefix=prefix)
app.include_router(notifications_router, prefix=prefix)
app.include_router(settings_router, prefix=prefix)
app.include_router(manufacturer_router, prefix=prefix)
app.include_router(users_router, prefix=prefix)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }
