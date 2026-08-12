"""
Pydantic schemas for Manufacturer and Product API.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------------------------------------------------------------------------
# Manufacturer Schemas
# ---------------------------------------------------------------------------
class ManufacturerBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    address: Optional[str] = None
    contact_person: Optional[str] = Field(None, max_length=128)
    phone: Optional[str] = Field(None, max_length=64)
    mobile: Optional[str] = Field(None, max_length=64)
    email: Optional[EmailStr] = None
    website: Optional[str] = Field(None, max_length=512)


class ManufacturerCreate(ManufacturerBase):
    pass


class ManufacturerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=256)
    address: Optional[str] = None
    contact_person: Optional[str] = Field(None, max_length=128)
    phone: Optional[str] = Field(None, max_length=64)
    mobile: Optional[str] = Field(None, max_length=64)
    email: Optional[EmailStr] = None
    website: Optional[str] = Field(None, max_length=512)


class ManufacturerResponse(ManufacturerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    product_count: int = 0


class ManufacturerWithProducts(ManufacturerResponse):
    products: list["ProductResponse"] = []


class PaginatedManufacturers(BaseModel):
    items: list[ManufacturerResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# Product Schemas
# ---------------------------------------------------------------------------
class ProductBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: Optional[str] = None
    category: Optional[str] = Field(None, max_length=128)
    sku_code: Optional[str] = Field(None, max_length=64)
    unit: Optional[str] = Field(None, max_length=32)
    hsn_code: Optional[str] = Field(None, max_length=32)
    brand: Optional[str] = Field(None, max_length=128)
    manufacturer_id: int


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=256)
    description: Optional[str] = None
    category: Optional[str] = Field(None, max_length=128)
    sku_code: Optional[str] = Field(None, max_length=64)
    unit: Optional[str] = Field(None, max_length=32)
    hsn_code: Optional[str] = Field(None, max_length=32)
    brand: Optional[str] = Field(None, max_length=128)


class ProductResponse(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    manufacturer_name: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PaginatedProducts(BaseModel):
    items: list[ProductResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# Update forward reference
ManufacturerWithProducts.model_rebuild()