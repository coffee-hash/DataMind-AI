"""Only validated UUIDs form directory names. Client filenames stay in metadata."""

import shutil
from pathlib import Path
from uuid import UUID, uuid4

from app.core.http import Problem


def location(root: Path, *ids: UUID) -> Path:
    path = root
    for part in ("projects", *(str(UUID(str(value))) for value in ids)):
        path = path / part
        if path.is_symlink():
            raise Problem(409, "storage", "Unexpected storage link.")
    return path


def delete_tree(db, record, root, *ids):
    path = location(root, *ids)
    trash = root / "tmp" / str(uuid4())
    if path.exists():
        path.rename(trash)
    try:
        db.delete(record)
        db.commit()
    except Exception:
        if trash.exists():
            trash.rename(path)
        raise
    if trash.exists():
        shutil.rmtree(trash)
