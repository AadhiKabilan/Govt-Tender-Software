"""
Settings API — global app settings (no user_id hardcoding).
Includes Ollama model management.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ...common.models import AppSetting
from ...core.config import settings as app_settings
from ...core.database import get_db
from ..tenders.service import OllamaProvider

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingPayload(BaseModel):
    key: str
    value: str
    description: str | None = None


@router.get("")
def list_settings(db: Session = Depends(get_db)):
    rows = db.query(AppSetting).order_by(AppSetting.key).all()
    return [{"key": r.key, "value": r.value, "description": r.description} for r in rows]


@router.get("/{key}")
def get_setting(key: str, db: Session = Depends(get_db)):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Setting '{key}' not found")
    return {"key": row.key, "value": row.value}


@router.put("/{key}")
def upsert_setting(key: str, payload: SettingPayload, db: Session = Depends(get_db)):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = payload.value
        row.description = payload.description or row.description
    else:
        row = AppSetting(key=key, value=payload.value, description=payload.description)
        db.add(row)
    db.commit()
    return {"key": row.key, "value": row.value}


@router.delete("/{key}")
def delete_setting(key: str, db: Session = Depends(get_db)):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        db.delete(row)
        db.commit()
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Ollama model management
# ---------------------------------------------------------------------------
@router.get("/ollama/status")
def ollama_status(db: Session = Depends(get_db)):
    provider = OllamaProvider()
    available = provider.is_available()
    models = provider.list_models() if available else []
    
    row = db.query(AppSetting).filter(AppSetting.key == "ollama_active_model").first()
    active_model = row.value if row else app_settings.ollama_active_model
    
    return {
        "available": available,
        "base_url": app_settings.ollama_base_url,
        "active_model": active_model,
        "models": models,
    }


@router.get("/ollama/models")
def list_ollama_models():
    provider = OllamaProvider()
    if not provider.is_available():
        return {"available": False, "models": []}
    return {"available": True, "models": provider.list_models()}
