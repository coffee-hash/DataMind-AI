from uuid import uuid4

from app.core.config import Settings


def deliver_reset(settings: Settings, email: str, token: str) -> None:
    """Local-only outbox. Fragments stay out of HTTP URLs and server logs."""
    directory = settings.storage_root / "outbox"
    path = directory / f"{uuid4()}.txt"
    path.touch(mode=0o600, exist_ok=False)
    link = f"{settings.web_origin.rstrip('/')}/reset-password#token={token}"
    path.write_text(
        f"To: {email}\nSubject: Reset your DataMind AI password\n\nThis link expires in 20 minutes.\n{link}\n",
        encoding="utf8",
    )
