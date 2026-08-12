from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...common.models import NotificationLog
from ...core.database import get_db
from .service import send_notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/test")
def test_notification(title: str = "GTIS Test", message: str = "Notification system is working."):
    results = send_notification(title, message)
    return {"results": results}


@router.get("/log")
def get_notification_log(limit: int = 50, db: Session = Depends(get_db)):
    logs = db.query(NotificationLog).order_by(NotificationLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "channel": l.channel,
            "title": l.title,
            "status": l.status,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]
