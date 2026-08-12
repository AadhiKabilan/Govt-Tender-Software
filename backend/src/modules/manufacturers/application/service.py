"""
Manufacturer service - business logic for manufacturer and product management.
"""
from __future__ import annotations

import math
from typing import Any, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ....common.models import Manufacturer, Product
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


class ManufacturerService:
    """Service layer for manufacturer operations."""

    def __init__(self, db: Session):
        self.db = db

    # -------------------------------------------------------------------------
    # Manufacturer CRUD
    # -------------------------------------------------------------------------
    def list_manufacturers(
        self,
        page: int = 1,
        page_size: int = 50,
        keyword: Optional[str] = None,
    ) -> PaginatedManufacturers:
        """List manufacturers with pagination and optional search."""
        query = self.db.query(Manufacturer)

        if keyword:
            like = f"%{keyword}%"
            query = query.filter(
                or_(
                    Manufacturer.name.ilike(like),
                    Manufacturer.contact_person.ilike(like),
                    Manufacturer.email.ilike(like),
                    Manufacturer.phone.ilike(like),
                )
            )

        query = query.order_by(Manufacturer.created_at.desc())

        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()

        # Add product counts
        manufacturer_ids = [m.id for m in items]
        product_counts = {}
        if manufacturer_ids:
            counts = (
                self.db.query(Product.manufacturer_id, func.count(Product.id))
                .filter(Product.manufacturer_id.in_(manufacturer_ids))
                .group_by(Product.manufacturer_id)
                .all()
            )
            product_counts = {m_id: count for m_id, count in counts}

        response_items = []
        for m in items:
            resp = ManufacturerResponse.model_validate(m)
            resp.product_count = product_counts.get(m.id, 0)
            response_items.append(resp)

        return PaginatedManufacturers(
            items=response_items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=max(1, math.ceil(total / page_size)),
        )

    def get_manufacturer(self, manufacturer_id: int) -> Optional[Manufacturer]:
        """Get manufacturer by ID."""
        return self.db.query(Manufacturer).filter(Manufacturer.id == manufacturer_id).first()

    def get_manufacturer_with_products(self, manufacturer_id: int) -> Optional[ManufacturerWithProducts]:
        """Get manufacturer with all products."""
        manufacturer = self.get_manufacturer(manufacturer_id)
        if not manufacturer:
            return None

        products = (
            self.db.query(Product)
            .filter(Product.manufacturer_id == manufacturer_id)
            .order_by(Product.name)
            .all()
        )

        resp = ManufacturerWithProducts.model_validate(manufacturer)
        resp.products = [ProductResponse.model_validate(p) for p in products]
        resp.product_count = len(products)
        return resp

    def create_manufacturer(self, data: ManufacturerCreate) -> Manufacturer:
        """Create new manufacturer."""
        manufacturer = Manufacturer(**data.model_dump())
        self.db.add(manufacturer)
        self.db.commit()
        self.db.refresh(manufacturer)
        return manufacturer

    def update_manufacturer(self, manufacturer_id: int, data: ManufacturerUpdate) -> Optional[Manufacturer]:
        """Update manufacturer."""
        manufacturer = self.get_manufacturer(manufacturer_id)
        if not manufacturer:
            return None

        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(manufacturer, field, value)

        self.db.commit()
        self.db.refresh(manufacturer)
        return manufacturer

    def delete_manufacturer(self, manufacturer_id: int) -> bool:
        """Delete manufacturer (cascades to products)."""
        manufacturer = self.get_manufacturer(manufacturer_id)
        if not manufacturer:
            return False

        self.db.delete(manufacturer)
        self.db.commit()
        return True

    # -------------------------------------------------------------------------
    # Product CRUD
    # -------------------------------------------------------------------------
    def list_products(
        self,
        page: int = 1,
        page_size: int = 50,
        manufacturer_id: Optional[int] = None,
        keyword: Optional[str] = None,
    ) -> PaginatedProducts:
        """List products with pagination and optional filters."""
        query = self.db.query(Product)

        if manufacturer_id:
            query = query.filter(Product.manufacturer_id == manufacturer_id)

        if keyword:
            like = f"%{keyword}%"
            query = query.filter(
                or_(
                    Product.name.ilike(like),
                    Product.description.ilike(like),
                    Product.category.ilike(like),
                    Product.sku_code.ilike(like),
                )
            )

        query = query.order_by(Product.created_at.desc())

        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()

        # Add manufacturer names
        product_ids = [p.id for p in items]
        manufacturer_names = {}
        if product_ids:
            manufacturer_ids = [p.manufacturer_id for p in items]
            manufacturers = (
                self.db.query(Manufacturer.id, Manufacturer.name)
                .filter(Manufacturer.id.in_(manufacturer_ids))
                .all()
            )
            manufacturer_names = {m_id: name for m_id, name in manufacturers}

        response_items = []
        for p in items:
            resp = ProductResponse.model_validate(p)
            resp.manufacturer_name = manufacturer_names.get(p.manufacturer_id)
            response_items.append(resp)

        return PaginatedProducts(
            items=response_items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=max(1, math.ceil(total / page_size)),
        )

    def get_product(self, product_id: int) -> Optional[Product]:
        """Get product by ID."""
        return self.db.query(Product).filter(Product.id == product_id).first()

    def create_product(self, data: ProductCreate) -> Product:
        """Create new product."""
        product = Product(**data.model_dump())
        self.db.add(product)
        self.db.commit()
        self.db.refresh(product)
        return product

    def update_product(self, product_id: int, data: ProductUpdate) -> Optional[Product]:
        """Update product."""
        product = self.get_product(product_id)
        if not product:
            return None

        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(product, field, value)

        self.db.commit()
        self.db.refresh(product)
        return product

    def delete_product(self, product_id: int) -> bool:
        """Delete product."""
        product = self.get_product(product_id)
        if not product:
            return False

        self.db.delete(product)
        self.db.commit()
        return True

    # -------------------------------------------------------------------------
    # Bulk Operations
    # -------------------------------------------------------------------------
    def bulk_import_from_pdf_data(self, companies_data: list[dict[str, Any]]) -> dict[str, int]:
        """
        Import manufacturers and products from parsed PDF data.
        Expected format: [{company: {...}, products: [...]}]
        """
        created = 0
        updated = 0
        skipped = 0

        for company_data in companies_data:
            company_info = company_data.get("company", {})
            products = company_data.get("products", [])

            # Find or create manufacturer
            name = company_info.get("name")
            if not name:
                skipped += 1
                continue

            manufacturer = (
                self.db.query(Manufacturer)
                .filter(Manufacturer.name.ilike(name))
                .first()
            )

            if manufacturer:
                # Update existing
                for key, value in company_info.items():
                    if key != "name" and hasattr(manufacturer, key) and value:
                        setattr(manufacturer, key, value)
                updated += 1
            else:
                manufacturer = Manufacturer(**company_info)
                self.db.add(manufacturer)
                self.db.flush()
                created += 1

            # Add products
            for product_data in products:
                product_name = product_data.get("name") or product_data.get("Product(s)") or ""
                if not product_name:
                    continue

                # Check if product already exists for this manufacturer
                existing = (
                    self.db.query(Product)
                    .filter(
                        Product.manufacturer_id == manufacturer.id,
                        Product.name.ilike(product_name),
                    )
                    .first()
                )

                if not existing:
                    product = Product(
                        manufacturer_id=manufacturer.id,
                        name=product_name[:256],
                        description=product_data.get("description", "")[:1000] if product_data.get("description") else None,
                        category=product_data.get("category"),
                        sku_code=product_data.get("sku_code"),
                        unit=product_data.get("unit"),
                        hsn_code=product_data.get("hsn_code"),
                        brand=product_data.get("brand"),
                    )
                    self.db.add(product)

        self.db.commit()
        return {"created": created, "updated": updated, "skipped": skipped}