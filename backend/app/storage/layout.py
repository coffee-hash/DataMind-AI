from pathlib import Path


def prepare_storage(root: Path) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for folder in ("incoming", "tmp", "projects", "outbox"):
        path = root / folder
        if path.is_symlink():
            raise ValueError("Storage subdirectories cannot be symlinks")
        path.mkdir(mode=0o700, exist_ok=True)
