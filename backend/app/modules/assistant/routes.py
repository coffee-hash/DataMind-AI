import json
import logging
import threading
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.http import Problem
from app.db.models import AIToolRun, Conversation, Message
from app.engines.ml.spec import Plan
from app.modules.analytics.routes import Question, Scope
from app.modules.auth.security import DB, Active, current
from app.modules.datasets.routes import resolve
from app.modules.profiling.routes import Options, profile_version
from app.modules.training.routes import launch

from .evidence import gather
from .planner import decide, synthesize
from .retrieval import retrieve
from .tools import run_tool

router = APIRouter(
    prefix="/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/assistant",
    tags=["Assistant"],
)
slots = threading.BoundedSemaphore(2)


class Title(BaseModel, extra="forbid", str_strip_whitespace=True):
    title: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")


class Consent(BaseModel, extra="forbid", strict=True):
    confirm: bool


def locate(db, ctx, cid, lock=False):
    q = select(Conversation).where(
        Conversation.id == cid, Conversation.version_id == ctx[1]
    )
    row = db.scalar(
        q.with_for_update().execution_options(populate_existing=True) if lock else q
    )
    if not row:
        raise Problem(404, "missing", "Conversation not found.")
    return row


def info(c):
    return {"id": c.id, "title": c.title, "updated": c.updated_at}


def message(m, run):
    return {
        "id": str(m.id),
        "role": m.role,
        "content": m.content,
        **m.evidence,
        "tool": run.name if run else None,
        "status": run.status if run else None,
        "job": str(run.job_id) if run and run.job_id else None,
    }


@router.get("")
def index(ctx: Scope, db: DB):
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.version_id == ctx[1])
        .order_by(Conversation.updated_at.desc())
    )
    return {
        "provider": ctx[0].assistant_provider,
        "embedding": "local model" if ctx[0].assistant_embeddings else "bag of words",
        "items": [info(c) for c in rows],
    }


@router.post("")
def create(ctx: Scope, db: DB, body: Title):
    c = Conversation(version_id=ctx[1], title=body.title)
    db.add(c)
    db.flush()
    result = info(c)
    db.commit()
    return result


@router.patch("/{cid}")
def rename(cid: UUID, ctx: Scope, db: DB, body: Title):
    c = locate(db, ctx, cid, True)
    c.title = body.title
    c.updated_at = func.now()
    db.flush()
    result = info(c)
    db.commit()
    return result


@router.delete("/{cid}")
def delete(cid: UUID, ctx: Scope, db: DB):
    db.delete(locate(db, ctx, cid, True))
    db.commit()
    return {"removed": True}


@router.get("/{cid}")
def history(cid: UUID, ctx: Scope, db: DB, before: int | None = None):
    locate(db, ctx, cid)
    q = (
        select(Message, AIToolRun)
        .outerjoin(AIToolRun)
        .where(Message.conversation_id == cid)
    )
    if before is not None:
        q = q.where(Message.sequence < before)
    items = db.execute(q.order_by(Message.sequence.desc()).limit(20)).all()
    return {
        "messages": [message(m, r) for m, r in reversed(items)],
        "before": items[-1][0].sequence
        if items and items[-1][0].sequence > 1
        else None,
    }


def latest(db, cid):
    return (
        db.scalar(
            select(func.max(Message.sequence)).where(Message.conversation_id == cid)
        )
        or 0
    )


def emit(kind, value):
    return json.dumps({"event": kind, "data": value}, allow_nan=False) + "\n"


@router.post("/{cid}/messages")
def chat(
    project_id: UUID,
    dataset_id: UUID,
    cid: UUID,
    ctx: Scope,
    db: DB,
    active: Active,
    request: Request,
    body: Question,
):
    locate(db, ctx, cid)
    settings, vid, fields, source = ctx
    uid = active.user_id
    sequence = latest(db, cid)
    question = body.question
    previous = (
        db.scalar(
            select(AIToolRun.arguments)
            .join(Message)
            .where(Message.conversation_id == cid)
            .order_by(Message.sequence.desc())
            .limit(1)
        )
        or {}
    )
    recent = list(
        db.scalars(
            select(Message.content)
            .where(Message.conversation_id == cid, Message.role == "user")
            .order_by(Message.sequence.desc())
            .limit(4)
        )
    )
    db.commit()

    def stream():
        if not slots.acquire(False):
            yield emit("error", "Assistant is busy. Try again shortly.")
            return
        try:
            yield emit("status", "Checking dataset and analysis history…")
            profile = profile_version(
                project_id, dataset_id, vid, Options(), request, db, active
            )
            if profile["digest"] != source["digest"]:
                raise Problem(409, "version", "Dataset profile has changed.")
            _, v = resolve(db, uid, project_id, dataset_id, vid, settings.storage_root)
            e = gather(db, uid, project_id, dataset_id, v, profile["report"])
            db.commit()
            yield emit("status", "Retrieving evidence from this version…")
            hits = retrieve(e.scope, e.docs, question, settings.assistant_embeddings)
            call = decide(
                settings,
                question,
                [c["name"] for c in fields],
                recent[::-1],
                previous,
                e.docs,
                hits,
            )
            yield emit("status", "Using " + call.tool.replace("_", " ") + "…")
            answer = run_tool(call, e, ctx, question)
            synthesize(settings, question, answer, e.docs, hits)
            sources = [
                {
                    "key": k,
                    "title": e.docs[k].metadata["title"],
                    "excerpt": e.docs[k].page_content,
                }
                for k in dict.fromkeys(answer.keys)
            ]
            args = call.model_dump()
            if answer.sql:
                args["sql"] = answer.sql
            db.expire_all()
            current(request, db)
            resolve(db, uid, project_id, dataset_id, vid, settings.storage_root)
            c = locate(db, ctx, cid, True)
            if latest(db, cid) != sequence:
                raise Problem(
                    409,
                    "history",
                    "This conversation changed. Reopen it before continuing.",
                )
            c.updated_at = func.now()
            user = Message(
                conversation_id=cid,
                sequence=sequence + 1,
                role="user",
                content=question,
                evidence={},
            )
            reply = Message(
                conversation_id=cid,
                sequence=sequence + 2,
                role="assistant",
                content=answer.text,
                evidence={
                    "sources": sources,
                    "table": answer.table,
                    "plan": answer.plan,
                    "sql": answer.sql,
                    "provider": settings.assistant_provider,
                },
            )
            db.add_all([user, reply])
            db.flush()
            run = AIToolRun(
                message_id=reply.id,
                name=call.tool,
                arguments=args,
                status="pending"
                if answer.plan
                else "completed"
                if sources
                else "abstained",
            )
            db.add(run)
            db.commit()
            for i in range(0, len(answer.text), 64):
                yield emit("delta", answer.text[i : i + 64])
            yield emit("complete", message(reply, run))
        except Problem as exc:
            db.rollback()
            yield emit("error", exc.message)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logging.getLogger("datamind").warning(
                "Assistant failure: %s", type(exc).__name__
            )
            yield emit(
                "error",
                "Assistant could not finish. Check local resources and model settings.",
            )
        finally:
            slots.release()

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


@router.post("/{cid}/messages/{mid}/confirm")
def confirm(
    project_id: UUID,
    dataset_id: UUID,
    cid: UUID,
    mid: UUID,
    ctx: Scope,
    db: DB,
    active: Active,
    request: Request,
    body: Consent,
):
    if not body.confirm:
        raise Problem(
            422, "confirmation", "Explicit training confirmation is required."
        )
    locate(db, ctx, cid, True)
    row = db.execute(
        select(Message, AIToolRun)
        .join(AIToolRun)
        .where(Message.id == mid, Message.conversation_id == cid)
        .with_for_update()
    ).first()
    if not row:
        raise Problem(404, "missing", "Proposal not found.")
    m, run = row
    if (
        run.name != "request_model_training"
        or run.status != "pending"
        or m.sequence != latest(db, cid)
    ):
        raise Problem(409, "proposal", "Request a new training plan before proceeding.")
    plan = Plan.model_validate(m.evidence["plan"])
    # launch commits the claim and the new job in the same transaction.
    run.status = "started"
    job = launch(project_id, dataset_id, ctx[1], plan, request, db, active)
    run.job_id = UUID(job["id"])
    db.commit()
    return {"job": job["id"]}
