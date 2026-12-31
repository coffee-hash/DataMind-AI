"""Only supervisor-generated names in private job directories are valid."""

import hashlib
import re
from pathlib import Path


def files(name):
    if name == "best.pt":
        return ["best.pt", "preprocessing.joblib"]
    if name and re.fullmatch(r"model-[0-9]+\.joblib", name):
        return [name]
    raise ValueError("Unknown artifact")


def path_for(folder: Path, name):
    file = folder / name
    if (
        folder.is_symlink()
        or file.is_symlink()
        or not file.is_file()
        or file.stat().st_size > 256 * 1024**2
    ):
        raise ValueError("Invalid artifact path")
    return file


def checksums(folder, name):
    result = {}
    for key in files(name):
        with path_for(folder, key).open("rb") as stream:
            result[key] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def verified(folder, name, digests):
    if not digests or set(digests) != set(files(name)):
        raise ValueError("Retrain this model to register its artifacts.")
    for key in files(name):
        data = path_for(folder, key).read_bytes()
        if hashlib.sha256(data).hexdigest() != digests[key]:
            raise ValueError("Model integrity check failed.")
        yield key, data
