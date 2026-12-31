import hashlib
import json
import resource
import sys
from pathlib import Path


def emit(event):
    print(json.dumps(event, allow_nan=False), flush=True)


def main():
    request = json.load(sys.stdin)
    for key, limit in [
        (resource.RLIMIT_CPU, request["plan"]["seconds"] + 1),
        (resource.RLIMIT_AS, 5 * 1024**3),
        (resource.RLIMIT_FSIZE, 256 * 1024**2),
        (resource.RLIMIT_CORE, 0),
    ]:
        resource.setrlimit(key, (limit, limit))
    import pyarrow.parquet as pq

    from app.engines.tabular.sources import Invalid

    from .engine import run
    from .spec import Plan

    config = request["plan"]
    options = config.pop("review", None)
    config.pop("source_job", None)
    p = Plan.model_validate(config)
    if p.network:
        options = {"seconds": p.seconds}
    try:
        if options:
            with Path(request["path"]).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != request["digest"]:
                    raise Invalid("Dataset content changed since training.")
        cols = p.features + [
            k for k in (p.target, p.time, request["recipe"].get("group")) if k
        ]
        df = (
            pq.ParquetFile(request["path"])
            .read(columns=cols, use_threads=False)
            .to_pandas()
        )
        if options:
            from .review import review
            from .spec import Review

            review(
                df,
                p,
                request["recipe"],
                Path(request["folder"]),
                emit,
                Review.model_validate(options),
            )
            return
        run(df, p, request["recipe"], Path(request["folder"]), emit)
    except Invalid as exc:
        emit({"failed": str(exc)})
    except Exception:  # noqa: BLE001 - isolate estimator and worker failures
        emit(
            {"failed": "Check the split, target type, fold sizes and available memory."}
        )


if __name__ == "__main__":
    main()
