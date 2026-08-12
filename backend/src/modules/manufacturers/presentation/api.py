"""
Manufacturer API routes - CRUD for manufacturers and products.
"""
from __future__ import annotations

import io
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ....common.models import Manufacturer, Product
from ....core.config import settings
from ....core.database import get_db
from ....core.logging_config import get_logger
from ..domain.schemas import (
    ManufacturerCreate,
    ManufacturerResponse,
    ManufacturerUpdate,
    ManufacturerWithProducts,
    PaginatedManufacturers,
    PaginatedProducts,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from ..application.service import ManufacturerService

router = APIRouter(prefix="/manufacturers", tags=["manufacturers"])
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Stats & Export (must come before /{manufacturer_id} route)
# ---------------------------------------------------------------------------
@router.get("/stats")
def manufacturer_stats(db: Session = Depends(get_db)):
    """Get manufacturer statistics."""
    total_manufacturers = db.query(Manufacturer).count()
    total_products = db.query(Product).count()
    manufacturers_with_products = (
        db.query(Manufacturer.id)
        .join(Product)
        .distinct()
        .count()
    )

    return {
        "total_manufacturers": total_manufacturers,
        "total_products": total_products,
        "manufacturers_with_products": manufacturers_with_products,
        "manufacturers_without_products": total_manufacturers - manufacturers_with_products,
    }


@router.get("/export/csv")
def export_manufacturers_csv(db: Session = Depends(get_db)):
    """Export all manufacturers and products to CSV."""
    manufacturers = db.query(Manufacturer).order_by(Manufacturer.name).all()

    output = io.StringIO()
    output.write("Manufacturer Name,Address,Contact Person,Phone,Mobile,Email,Website,Product Name,Product Description,Category,SKU,Unit,HSN Code,Brand\n")

    for m in manufacturers:
        if m.products:
            for p in m.products:
                output.write(
                    f'"{m.name}","{m.address or ""}","{m.contact_person or ""}","{m.phone or ""}","{m.mobile or ""}","{m.email or ""}","{m.website or ""}",'
                    f'"{p.name}","{p.description or ""}","{p.category or ""}","{p.sku_code or ""}","{p.unit or ""}","{p.hsn_code or ""}","{p.brand or ""}"\n'
                )
        else:
            output.write(
                f'"{m.name}","{m.address or ""}","{m.contact_person or ""}","{m.phone or ""}","{m.mobile or ""}","{m.email or ""}","{m.website or ""}",,,,,,\n'
            )

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=manufacturers_export.csv"},
    )


# ---------------------------------------------------------------------------
# Global Product Routes (must come before /{manufacturer_id} route)
# ---------------------------------------------------------------------------
@router.get("/products", response_model=PaginatedProducts)
def list_all_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    manufacturer_id: Optional[int] = None,
    keyword: Optional[str] = None,
    db: Session = Depends(get_db),
) -> PaginatedProducts:
    """List all products with optional manufacturer filter."""
    service = ManufacturerService(db)
    return service.list_products(
        page=page,
        page_size=page_size,
        manufacturer_id=manufacturer_id,
        keyword=keyword,
    )


@router.get("/products/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
) -> ProductResponse:
    """Get product by ID."""
    service = ManufacturerService(db)
    product = service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    resp = ProductResponse.model_validate(product)
    # Add manufacturer name
    if product.manufacturer:
        resp.manufacturer_name = product.manufacturer.name
    return resp


@router.put("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
) -> ProductResponse:
    """Update product."""
    service = ManufacturerService(db)
    product = service.update_product(product_id, payload)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    resp = ProductResponse.model_validate(product)
    if product.manufacturer:
        resp.manufacturer_name = product.manufacturer.name
    return resp


@router.delete("/products/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    """Delete product."""
    service = ManufacturerService(db)
    deleted = service.delete_product(product_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Product not found")
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Manufacturer CRUD Routes
# ---------------------------------------------------------------------------
@router.get("", response_model=PaginatedManufacturers)
def list_manufacturers(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    keyword: Optional[str] = None,
    db: Session = Depends(get_db),
) -> PaginatedManufacturers:
    """List manufacturers with pagination and search."""
    service = ManufacturerService(db)
    return service.list_manufacturers(page=page, page_size=page_size, keyword=keyword)


@router.post("", response_model=ManufacturerResponse, status_code=201)
def create_manufacturer(
    payload: ManufacturerCreate,
    db: Session = Depends(get_db),
) -> ManufacturerResponse:
    """Create a new manufacturer."""
    service = ManufacturerService(db)

    # Check for duplicate name
    existing = (
        db.query(Manufacturer)
        .filter(Manufacturer.name.ilike(payload.name))
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Manufacturer with this name already exists")

    manufacturer = service.create_manufacturer(payload)
    return ManufacturerResponse.model_validate(manufacturer)


@router.get("/{manufacturer_id}", response_model=ManufacturerWithProducts)
def get_manufacturer(
    manufacturer_id: int,
    db: Session = Depends(get_db),
) -> ManufacturerWithProducts:
    """Get manufacturer by ID with all products."""
    service = ManufacturerService(db)
    manufacturer = service.get_manufacturer_with_products(manufacturer_id)
    if not manufacturer:
        raise HTTPException(status_code=404, detail="Manufacturer not found")
    return manufacturer


@router.put("/{manufacturer_id}", response_model=ManufacturerResponse)
def update_manufacturer(
    manufacturer_id: int,
    payload: ManufacturerUpdate,
    db: Session = Depends(get_db),
) -> ManufacturerResponse:
    """Update manufacturer."""
    service = ManufacturerService(db)
    manufacturer = service.update_manufacturer(manufacturer_id, payload)
    if not manufacturer:
        raise HTTPException(status_code=404, detail="Manufacturer not found")
    return ManufacturerResponse.model_validate(manufacturer)


@router.delete("/{manufacturer_id}")
def delete_manufacturer(
    manufacturer_id: int,
    db: Session = Depends(get_db),
):
    """Delete manufacturer (cascades to products)."""
    service = ManufacturerService(db)
    deleted = service.delete_manufacturer(manufacturer_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Manufacturer not found")
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Product Routes (nested under manufacturer)
# ---------------------------------------------------------------------------
@router.get("/{manufacturer_id}/products", response_model=PaginatedProducts)
def list_manufacturer_products(
    manufacturer_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    keyword: Optional[str] = None,
    db: Session = Depends(get_db),
) -> PaginatedProducts:
    """List products for a specific manufacturer."""
    service = ManufacturerService(db)

    # Verify manufacturer exists
    if not service.get_manufacturer(manufacturer_id):
        raise HTTPException(status_code=404, detail="Manufacturer not found")

    return service.list_products(
        page=page,
        page_size=page_size,
        manufacturer_id=manufacturer_id,
        keyword=keyword,
    )


@router.post("/{manufacturer_id}/products", response_model=ProductResponse, status_code=201)
def create_product_for_manufacturer(
    manufacturer_id: int,
    payload: ProductCreate,
    db: Session = Depends(get_db),
) -> ProductResponse:
    """Add a product to a manufacturer."""
    service = ManufacturerService(db)

    if not service.get_manufacturer(manufacturer_id):
        raise HTTPException(status_code=404, detail="Manufacturer not found")

    # Ensure manufacturer_id matches
    payload.manufacturer_id = manufacturer_id

    product = service.create_product(payload)
    return ProductResponse.model_validate(product)


# ---------------------------------------------------------------------------
# Bulk Import
# ---------------------------------------------------------------------------
@router.post("/upload")
def upload_manufacturers(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Upload manufacturers from Excel/CSV file.
    Expected columns: Company Name, Address, Contact Person, Phone, Mobile, Email, Website, Product Name, Description, Category, SKU, Unit, HSN, Brand
    """
    file_ext = os.path.splitext(file.filename or "")[1].lower()
    if file_ext not in [".xlsx", ".xls", ".csv"]:
        raise HTTPException(status_code=400, detail="Only Excel (.xlsx, .xls) and CSV files are supported")

    os.makedirs(settings.upload_dir, exist_ok=True)
    path = os.path.join(settings.upload_dir, file.filename or "upload")

    try:
        with open(path, "wb") as f:
            f.write(file.file.read())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")

    try:
        if file_ext in [".xlsx", ".xls"]:
            parsed = parse_excel(path)
        elif file_ext == ".csv":
            parsed = parse_csv(path)
        else:
            raise HTTPException(status_code=400, detail="Unsupported file type")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse file: {e}")

    # Group by manufacturer and import
    companies_data = group_by_manufacturer(parsed)

    service = ManufacturerService(db)
    result = service.bulk_import_from_pdf_data(companies_data)

    logger.info("manufacturers_uploaded", **result, source_file=file.filename)
    return {"status": "ok", **result}


@router.post("/delete-all")
def delete_all_manufacturers(db: Session = Depends(get_db)):
    """Delete all manufacturers and products (use with caution)."""
    db.query(Product).delete(synchronize_session=False)
    db.query(Manufacturer).delete(synchronize_session=False)
    db.commit()
    return {"status": "ok", "deleted": True}


# ---------------------------------------------------------------------------
# Helpers for file parsing
# ---------------------------------------------------------------------------
def parse_excel(path: str) -> list[dict]:
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    sheet = wb.active
    headers = [str(cell.value or "").strip() for cell in next(sheet.iter_rows(min_row=1, max_row=1))]

    rows = []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        row_dict = dict(zip(headers, row))
        if not any(row_dict.values()):
            continue
        rows.append(row_dict)
    return rows


def parse_csv(path: str) -> list[dict]:
    import csv

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return [row for row in reader]


def group_by_manufacturer(parsed_rows: list[dict]) -> list[dict]:
    """
    Group parsed rows by manufacturer name.
    Expected columns in upload: Company Name, Address, Contact Person, Phone, Mobile, Email, Website, Product Name, Description, Category, SKU, Unit, HSN Code, Brand
    """
    companies = {}

    for row in parsed_rows:
        company_name = (
            row.get("Company Name")
            or row.get("company_name")
            or row.get("Manufacturer")
            or row.get("manufacturer")
            or row.get("Name")
            or row.get("name")
        )

        if not company_name:
            continue

        company_name = str(company_name).strip()

        if company_name not in companies:
            companies[company_name] = {
                "company": {
                    "name": company_name,
                    "address": row.get("Address") or row.get("address"),
                    "contact_person": row.get("Contact Person") or row.get("contact_person"),
                    "phone": row.get("Phone") or row.get("phone"),
                    "mobile": row.get("Mobile") or row.get("mobile"),
                    "email": row.get("Email") or row.get("email"),
                    "website": row.get("Website") or row.get("website"),
                },
                "products": [],
            }

        product_name = (
            row.get("Product Name")
            or row.get("product_name")
            or row.get("Product")
            or row.get("product")
        )

        if product_name:
            companies[company_name]["products"].append(
                {
                    "name": str(product_name)[:256],
                    "description": row.get("Description") or row.get("description"),
                    "category": row.get("Category") or row.get("category"),
                    "sku_code": row.get("SKU") or row.get("sku_code") or row.get("Sku"),
                    "unit": row.get("Unit") or row.get("unit"),
                    "hsn_code": row.get("HSN") or row.get("hsn_code") or row.get("Hsn"),
                    "brand": row.get("Brand") or row.get("brand"),
                }
            )

    return list(companies.values())