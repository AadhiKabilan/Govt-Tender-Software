"""
Inventory API — Distributor's product catalog (Products from all Manufacturers).
Uses Product model linked to Manufacturer.
"""
from __future__ import annotations

import csv
import io
import os
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import load_workbook
from pydantic import BaseModel, ConfigDict
from pypdf import PdfReader
from sqlalchemy.orm import Session

from ...common.models import Manufacturer, Product
from ...core.config import settings
from ...core.database import get_db
from ...core.logging_config import get_logger

router = APIRouter(prefix="/inventory", tags=["inventory"])
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    category: str | None = None
    sku_code: str | None = None
    unit: str | None = None
    hsn_code: str | None = None
    brand: str | None = None
    manufacturer_id: int
    manufacturer_name: str


class ProductCreateRequest(BaseModel):
    name: str
    description: str | None = None
    category: str | None = None
    sku_code: str | None = None
    unit: str | None = None
    hsn_code: str | None = None
    brand: str | None = None
    manufacturer_id: int


class ProductUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    sku_code: str | None = None
    unit: str | None = None
    hsn_code: str | None = None
    brand: str | None = None
    manufacturer_id: int | None = None


class PaginatedProducts(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class InventoryStats(BaseModel):
    total_products: int
    total_manufacturers: int
    products_with_sku: int
    products_with_hsn: int
    categories_count: int
    vector_store_available: bool


# ---------------------------------------------------------------------------
# Helper: File parsers (reuse from old version, adapted for Product model)
# ---------------------------------------------------------------------------
def _parse_excel(path: str) -> list[dict[str, Any]]:
    items = []
    wb = load_workbook(path, read_only=True, data_only=True)
    sheet = wb.active
    headers = [str(cell.value or "").strip() for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    for row in sheet.iter_rows(min_row=2, values_only=True):
        data = dict(zip(headers, row))
        name = (
            data.get("Product Name") or data.get("product_name") or
            data.get("name") or data.get("Name") or data.get("Product") or data.get("PRODUCT")
        )
        if not name:
            continue
        manufacturer_name = (
            data.get("Manufacturer") or data.get("manufacturer") or
            data.get("Company") or data.get("company_name") or data.get("Company Name")
        )
        items.append({
            "name": str(name)[:256],
            "description": str(data.get("Description") or data.get("description") or "")[:1000],
            "category": str(data.get("Category") or data.get("category") or ""),
            "sku_code": str(data.get("SKU") or data.get("sku_code") or ""),
            "hsn_code": str(data.get("HSN") or data.get("hsn_code") or ""),
            "brand": str(data.get("Brand") or data.get("brand") or ""),
            "unit": str(data.get("Unit") or data.get("unit") or ""),
            "manufacturer_name": str(manufacturer_name).strip() if manufacturer_name else "",
        })
    return items


def _parse_csv(path: str) -> list[dict[str, Any]]:
    items = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = (
                row.get("Product Name") or row.get("product_name") or
                row.get("name") or row.get("Name") or row.get("Product")
            )
            if not name:
                continue
            manufacturer_name = (
                row.get("Manufacturer") or row.get("manufacturer") or
                row.get("Company") or row.get("company_name") or row.get("Company Name")
            )
            items.append({
                "name": str(name)[:256],
                "description": str(row.get("Description") or row.get("description") or "")[:1000],
                "category": str(row.get("Category") or row.get("category") or ""),
                "sku_code": str(row.get("SKU") or row.get("sku_code") or ""),
                "hsn_code": str(row.get("HSN") or row.get("hsn_code") or ""),
                "brand": str(row.get("Brand") or row.get("brand") or ""),
                "unit": str(row.get("Unit") or row.get("unit") or ""),
                "manufacturer_name": str(manufacturer_name).strip() if manufacturer_name else "",
            })
    return items


def _parse_pdf(path: str) -> list[dict[str, Any]]:
    items = []
    reader = PdfReader(path)
    for page in reader.pages:
        text = page.extract_text() or ""
        for line in text.splitlines():
            cleaned = line.strip()
            if len(cleaned) < 4:
                continue
            items.append({
                "name": cleaned[:80],
                "description": cleaned[:500],
                "category": "",
                "sku_code": "",
                "hsn_code": "",
                "brand": "",
                "unit": "",
                "manufacturer_name": "",
            })
    return items


def _get_or_create_manufacturer(db: Session, name: str) -> Manufacturer:
    """Get existing manufacturer by name or create new one."""
    if not name:
        raise HTTPException(status_code=400, detail="Manufacturer name is required for product import")
    mfr = db.query(Manufacturer).filter(Manufacturer.name.ilike(name)).first()
    if mfr:
        return mfr
    mfr = Manufacturer(name=name[:256], is_active=True)
    db.add(mfr)
    db.flush()
    return mfr


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@router.get("", response_model=PaginatedProducts)
def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    keyword: str | None = None,
    category: str | None = None,
    manufacturer_id: int | None = None,
    db: Session = Depends(get_db),
) -> PaginatedProducts:
    """List all products from all manufacturers (distributor's catalog)."""
    q = db.query(Product).join(Manufacturer)

    if keyword:
        q = q.filter(
            (Product.name.ilike(f"%{keyword}%"))
            | (Product.description.ilike(f"%{keyword}%"))
            | (Product.sku_code.ilike(f"%{keyword}%"))
            | (Manufacturer.name.ilike(f"%{keyword}%"))
        )
    if category:
        q = q.filter(Product.category.ilike(f"%{category}%"))
    if manufacturer_id:
        q = q.filter(Product.manufacturer_id == manufacturer_id)

    q = q.order_by(Product.created_at.desc())
    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()

    response_items = []
    for item in items:
        resp = ProductResponse.model_validate(item)
        resp.manufacturer_name = item.manufacturer.name if item.manufacturer else ""
        response_items.append(resp)

    return PaginatedProducts(
        items=response_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, -(-total // page_size)),
    )


@router.get("/stats", response_model=InventoryStats)
def inventory_stats(db: Session = Depends(get_db)):
    """Get distributor catalog statistics."""
    total_products = db.query(Product).count()
    total_manufacturers = db.query(Manufacturer).count()
    products_with_sku = db.query(Product).filter(Product.sku_code.isnot(None), Product.sku_code != "").count()
    products_with_hsn = db.query(Product).filter(Product.hsn_code.isnot(None), Product.hsn_code != "").count()
    categories_count = db.query(Product.category).filter(Product.category.isnot(None), Product.category != "").distinct().count()

    # Check if vector store is available (placeholder - no vector store for products yet)
    vector_store_available = False

    return InventoryStats(
        total_products=total_products,
        total_manufacturers=total_manufacturers,
        products_with_sku=products_with_sku,
        products_with_hsn=products_with_hsn,
        categories_count=categories_count,
        vector_store_available=vector_store_available,
    )


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    """List all unique product categories."""
    categories = db.query(Product.category).filter(Product.category.isnot(None), Product.category != "").distinct().all()
    return {"categories": [c[0] for c in categories if c[0]]}


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(product_id: int, db: Session = Depends(get_db)) -> ProductResponse:
    """Get product by ID with manufacturer name."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    resp = ProductResponse.model_validate(product)
    resp.manufacturer_name = product.manufacturer.name if product.manufacturer else ""
    return resp


@router.post("", response_model=ProductResponse, status_code=201)
def create_product(payload: ProductCreateRequest, db: Session = Depends(get_db)) -> ProductResponse:
    """Add a product to the distributor's catalog under a manufacturer."""
    # Verify manufacturer exists
    manufacturer = db.query(Manufacturer).filter(Manufacturer.id == payload.manufacturer_id).first()
    if not manufacturer:
        raise HTTPException(status_code=404, detail="Manufacturer not found")

    product = Product(
        name=payload.name,
        description=payload.description,
        category=payload.category,
        sku_code=payload.sku_code,
        unit=payload.unit,
        hsn_code=payload.hsn_code,
        brand=payload.brand,
        manufacturer_id=payload.manufacturer_id,
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    resp = ProductResponse.model_validate(product)
    resp.manufacturer_name = manufacturer.name
    return resp


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(product_id: int, payload: ProductUpdateRequest, db: Session = Depends(get_db)) -> ProductResponse:
    """Update a product."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "manufacturer_id" and value is not None:
            manufacturer = db.query(Manufacturer).filter(Manufacturer.id == value).first()
            if not manufacturer:
                raise HTTPException(status_code=404, detail="Manufacturer not found")
        setattr(product, field, value)

    db.commit()
    db.refresh(product)

    resp = ProductResponse.model_validate(product)
    resp.manufacturer_name = product.manufacturer.name if product.manufacturer else ""
    return resp


@router.delete("/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    """Delete a product from catalog."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(product)
    db.commit()
    return {"status": "ok"}


@router.delete("")
def delete_all_products(db: Session = Depends(get_db)):
    """Delete ALL products from catalog (use with caution)."""
    db.query(Product).delete(synchronize_session=False)
    db.commit()
    return {"status": "ok", "deleted": True}


@router.post("/upload")
def upload_products(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    """Upload products from Excel/CSV/PDF files. Creates manufacturers as needed."""
    os.makedirs(settings.upload_dir, exist_ok=True)
    saved = 0
    skipped = 0
    errors: list[str] = []

    # Get existing product names per manufacturer for deduplication
    existing = {}
    for p in db.query(Product.name, Product.manufacturer_id).all():
        key = (p.name.lower(), p.manufacturer_id)
        existing[key] = True

    all_parsed: list[dict[str, Any]] = []

    for file in files:
        filename = file.filename or "upload"
        path = os.path.join(settings.upload_dir, filename)
        try:
            with open(path, "wb") as handle:
                handle.write(file.file.read())

            if filename.lower().endswith((".xlsx", ".xls")):
                parsed = _parse_excel(path)
            elif filename.lower().endswith(".csv"):
                parsed = _parse_csv(path)
            elif filename.lower().endswith(".pdf"):
                parsed = _parse_pdf(path)
            else:
                errors.append(f"Unsupported file type: {filename}")
                continue

            for row in parsed:
                mfr_name = row.get("manufacturer_name", "").strip()
                if not mfr_name:
                    errors.append(f"Row missing manufacturer name for product: {row['name']}")
                    skipped += 1
                    continue

                try:
                    manufacturer = _get_or_create_manufacturer(db, mfr_name)
                except HTTPException as he:
                    errors.append(f"{row['name']}: {he.detail}")
                    skipped += 1
                    continue

                key = (row["name"].lower(), manufacturer.id)
                if key in existing:
                    skipped += 1
                    continue

                product = Product(
                    name=row["name"],
                    description=row.get("description") or "",
                    category=row.get("category") or "",
                    sku_code=row.get("sku_code") or "",
                    hsn_code=row.get("hsn_code") or "",
                    brand=row.get("brand") or "",
                    unit=row.get("unit") or "",
                    manufacturer_id=manufacturer.id,
                )
                db.add(product)
                existing[key] = True
                all_parsed.append(row)
                saved += 1

        except Exception as exc:
            errors.append(f"{filename}: {exc}")
            logger.error("product_upload_error", file=filename, error=str(exc))

    db.commit()
    logger.info("products_uploaded", saved=saved, skipped=skipped, errors=len(errors))
    return {"status": "ok", "saved": saved, "skipped": skipped, "errors": errors}


@router.get("/export/csv")
def export_products_csv(db: Session = Depends(get_db)):
    """Export all products to CSV with manufacturer names."""
    products = db.query(Product).join(Manufacturer).order_by(Product.created_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Product Name", "Description", "Category", "SKU", "Brand", "Unit", "HSN Code", "Manufacturer"])
    for p in products:
        writer.writerow([
            p.id, p.name, p.description or "",
            p.category or "", p.sku_code or "", p.brand or "",
            p.unit or "", p.hsn_code or "",
            p.manufacturer.name if p.manufacturer else "",
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=products_export.csv"},
    )