import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from uuid import uuid4

from anyio import from_thread
from sqlalchemy import select

from app.core.http import Problem
from app.db.models import Dataset, DatasetColumn, DatasetVersion, Project
from app.storage.datasets import location

slots = BoundedSemaphore(2)
FORMATS = {
    "csv": "csv",
    "xlsx": "xlsx",
    "json": "json",
    "parquet": "parquet",
    "sqlite": "sqlite",
    "sqlite3": "sqlite",
    "db": "sqlite",
}


def project(db, user, pid, lock=False):
    query = select(Project).where(Project.id == pid, Project.owner_id == user)
    item = db.scalar(query.with_for_update() if lock else query)
    if item is None:
        raise Problem(404, "missing", "Project not found.")
    return item


def scoped(db, pid, did):
    item = db.scalar(
        select(Dataset)
        .where(Dataset.project_id == pid, Dataset.id == did)
        .execution_options(populate_existing=True)
    )
    if item is None:
        raise Problem(404, "missing", "Dataset not found.")
    return item


def parse(folder, kind, options):
    # Do not pass application secrets or database connections to the parser.
    try:
        result = subprocess.run(
            [sys.executable, "-m", "app.engines.tabular.worker"],
            env={
                "OPENBLAS_NUM_THREADS": "1",
                "OMP_NUM_THREADS": "1",
                "MKL_NUM_THREADS": "1",
                "OPENPYXL_LXML": "False",
                "PYTHONUTF8": "1",
            },
            input=json.dumps(
                {"folder": str(folder.resolve()), "kind": kind, "options": options}
            ),
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        output = json.loads(result.stdout)
    except (subprocess.SubprocessError, ValueError) as exc:
        raise Problem(
            422, "parse_failed", "Unsupported content or parsing limit exceeded."
        ) from exc
    if "error" in output:
        raise Problem(422, "invalid_data", output["error"])
    return output


def receive(request, path, limit):
    length = request.headers.get("content-length")
    too_large = Problem(413, "too_large", "File exceeds the upload limit.")
    if length and int(length) > limit:
        raise too_large
    stream = request.stream()
    size = 0
    with path.open("xb") as file:
        while chunk := from_thread.run(stream.__anext__):
            size += len(chunk)
            if size > limit:
                raise too_large
            file.write(chunk)
    if not size or (length and size != int(length)):
        raise Problem(422, "empty", "Empty or incomplete upload.")
    return size


def ingest(request, db, uid, pid, kind, options, name, filename=None, did=None):
    settings = request.app.state.settings
    root = settings.storage_root
    project(db, uid, pid)
    if did:
        scoped(db, pid, did)
    db.commit()  # release the connection before receiving bytes and starting CPU work
    if not slots.acquire(blocking=False):
        raise Problem(429, "busy", "Two imports are in progress. Try again shortly.")
    try:
        with TemporaryDirectory(dir=root / "tmp") as work:
            staging = Path(work)
            size = (
                receive(
                    request, staging / "original", settings.upload_limit_mb * 1024**2
                )
                if filename
                else None
            )
            data = parse(staging, kind, options)
            if "choices" in data:
                return data
            project(db, uid, pid, lock=True)
            if did:
                dataset = scoped(db, pid, did)
                dataset.latest += 1
            else:
                dataset = Dataset(id=uuid4(), project_id=pid, name=name, latest=1)
                db.add(dataset)
            db.flush()
            normalized = staging / "data.parquet"
            with normalized.open("rb") as file:
                checksum = hashlib.file_digest(file, "sha256").hexdigest()
            version = DatasetVersion(
                id=uuid4(),
                dataset_id=dataset.id,
                number=dataset.latest,
                filename=filename,
                source=kind,
                options=data["options"],
                original_bytes=size,
                parquet_bytes=normalized.stat().st_size,
                sha256=checksum,
                row_count=data["rows"],
                column_count=len(data["columns"]),
            )
            db.add(version)
            db.flush()
            db.add_all(
                DatasetColumn(version_id=version.id, **column)
                for column in data["columns"]
            )
            db.flush()
            target = location(root, uid, pid, dataset.id, version.id)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            staging.rename(target)
            try:
                db.commit()
            except Exception:
                shutil.rmtree(target)
                raise
            return {
                "id": dataset.id,
                "version_id": version.id,
                "number": version.number,
            }
    finally:
        slots.release()
