import json
import subprocess
import sys
import threading
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ModelMetric, TrainedModel, TrainingJob
from app.storage.artifacts import checksums

ACTIVE = ("queued", "running", "cancelling")
slot = threading.BoundedSemaphore(1)


def update(engine, jid, start, event, metric, terminal=None):
    with Session(engine) as db:
        job = db.get(TrainingJob, jid, with_for_update=True)
        if not job or job.state not in ACTIVE:
            return False
        if job.state == "cancelling":
            terminal = "cancelled"
            event = {"stage": "Cancelled"}
        job.duration = time.monotonic() - start
        job.stage = event.get("stage", job.stage)
        job.progress = event.get("progress", job.progress)
        job.state = terminal or "running"
        if "epoch" in event:
            row = event["epoch"]
            existing = job.epochs or []
            job.epochs = (
                [*existing, row]
                if existing and existing[-1]["phase"] == row["phase"]
                else [row]
            )
        if "trial" in event:
            job.trials = [*(job.trials or []), event["trial"]]
        if "recommended" in event:
            job.state = "completed"
        if "algorithm" in event:
            model = TrainedModel(
                job_id=jid,
                report=event.get("report"),
                algorithm=event["algorithm"],
                artifact=event.get("artifact"),
                checksums=event.get("checksums"),
                error=event.get("error"),
                duration=event["duration"],
            )
            db.add(model)
            db.flush()
            if not model.error:
                db.add(
                    ModelMetric(
                        model_id=model.id,
                        name=metric,
                        phase="validation",
                        value=event["validation"],
                    )
                )
        if "winner" in event:
            mid = db.scalar(
                select(TrainedModel.id).where(
                    TrainedModel.job_id == jid,
                    TrainedModel.algorithm == event["winner"],
                )
            )
            db.add(
                ModelMetric(
                    model_id=mid, name=metric, phase="test", value=event["test"]
                )
            )
            job.stage = f"Final test · {event['winner']} · {event['rows']} rows"
            job.progress = 100
            job.state = "completed"
        db.commit()
        return terminal is None


def supervise(engine, jid, path, folder, plan, recipe, digest):
    start = time.monotonic()
    process = None
    metric = plan["metric"]
    try:
        if not update(engine, jid, start, {"stage": "Preparing partitions"}, metric):
            return
        log = folder / "events.jsonl"
        with log.open("xb") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "app.engines.ml.worker"],
                stdin=subprocess.PIPE,
                stdout=output,
                stderr=subprocess.DEVNULL,
                env={
                    "OPENBLAS_NUM_THREADS": "1",
                    "MKL_NUM_THREADS": "1",
                    "OMP_NUM_THREADS": "1",
                    "PYTHONUTF8": "1",
                },
            )
            process.stdin.write(
                json.dumps(
                    {
                        "path": str(path),
                        "folder": str(folder),
                        "plan": plan,
                        "recipe": recipe,
                        "digest": digest,
                    }
                ).encode()
            )
            process.stdin.close()
        with log.open() as events:
            while True:
                if time.monotonic() - start > plan["seconds"]:
                    update(
                        engine,
                        jid,
                        start,
                        {"stage": "Training time limit reached"},
                        metric,
                        "timed_out",
                    )
                    return
                pos = events.tell()
                line = events.readline()
                if line.endswith("\n"):
                    event = json.loads(line)
                    if event.get("artifact"):
                        event["checksums"] = checksums(folder, event["artifact"])
                    if "failed" in event:
                        update(
                            engine,
                            jid,
                            start,
                            {"stage": event["failed"]},
                            metric,
                            "failed",
                        )
                        return
                    if (
                        not update(engine, jid, start, event, metric)
                        or "winner" in event
                        or "recommended" in event
                    ):
                        return
                else:
                    events.seek(pos)
                    if process.poll() is not None:
                        if log.stat().st_size > pos and not line:
                            continue
                        raise RuntimeError
                    with Session(engine) as db:
                        state = db.scalar(
                            select(TrainingJob.state).where(TrainingJob.id == jid)
                        )
                    if state != "running":
                        update(engine, jid, start, {}, metric, "cancelled")
                        return
                    time.sleep(0.25)
    except Exception:  # noqa: BLE001 - isolate estimator and worker failures
        update(
            engine,
            jid,
            start,
            {"stage": "Worker stopped or exceeded a resource limit"},
            metric,
            "failed",
        )
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
        slot.release()
