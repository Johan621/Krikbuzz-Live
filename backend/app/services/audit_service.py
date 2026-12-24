from sqlalchemy.orm import Session

from app.models.entities import AuditLog


def log_audit(
    db: Session,
    action: str,
    user_id: str | None = None,
    match_id: str | None = None,
    details: str | None = None,
) -> None:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        match_id=match_id,
        details=details,
    )
    db.add(entry)
    db.flush()
