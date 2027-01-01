"""Build version-scoped evidence from actual project artifacts."""

import json
from dataclasses import dataclass, field

from sqlalchemy import func, select

from app.db.models import (
    Dataset,
    Experiment,
    Prediction,
    Project,
    QueryRun,
    Recipe,
    TrainedModel,
    TrainingJob,
    Visualization,
)
from app.modules.training.routes import snapshot

from .retrieval import document, partition


def compact(data):
    return json.dumps(data, ensure_ascii=False, default=str, separators=(",", ":"))


@dataclass
class Evidence:
    scope: str
    version: int
    name: str
    profile: dict
    docs: dict = field(default_factory=dict)
    models: list = field(default_factory=list)
    config: dict = field(default_factory=dict)
    analysis: dict | None = None

    def add(self, key, title, text):
        self.docs[key] = document(self.scope, f"v{self.version} · {title}", text)


def gather(db, user, pid, did, v, profile):
    project = db.get(Project, pid)
    dataset = db.get(Dataset, did)
    e = Evidence(
        partition(user, pid, did, v.id, v.sha256), v.number, dataset.name, profile
    )
    count = db.scalar(
        select(func.count()).select_from(Dataset).where(Dataset.project_id == pid)
    )
    e.add(
        "project",
        "Project documentation",
        f"{project.name} · {count} dataset(s). Project description: {project.description or 'No description supplied.'}",
    )
    e.add(
        "dataset",
        "Dataset schema",
        f"{dataset.name} has {profile['rows']:,} rows and {profile['width']} columns. Column types: {compact(profile['types'])}.",
    )
    e.add(
        "missing",
        "Missing values",
        f"{profile['missing']:,} missing cells ({profile['missing_percent']:.2f}%).",
    )
    e.add(
        "quality",
        "Quality report",
        f"Quality score {profile['score']}/100. {profile['duplicates']} duplicate rows. Checks with findings: "
        + ", ".join(c["title"] for c in profile["checks"] if c["hits"]),
    )
    for col in profile["columns"]:
        info = {
            k: col[k]
            for k in ("name", "dtype", "semantic", "missing", "distinct", "numbers")
        }
        if info["numbers"]:
            info["numbers"] = {
                k: v for k, v in info["numbers"].items() if k != "histogram"
            }
        e.add(
            "field" + str(col["index"]),
            "Column statistics · " + col["name"],
            compact(info),
        )
    if profile["correlations"]:
        pair = profile["correlations"][0]
        first, second = [profile["columns"][pair[k]]["name"] for k in ("a", "b")]
        e.add(
            "correlation",
            "EDA · correlations",
            f"Strongest flagged Pearson correlation: {first} and {second}, r = {pair['r']:.4g}. Up to {profile['sample_size']} rows sampled. This cannot establish causation.",
        )
    for i, r in enumerate(
        db.scalars(
            select(Recipe)
            .where(Recipe.version_id == v.id, Recipe.digest == v.sha256)
            .order_by(Recipe.created_at.desc())
            .limit(10)
        )
    ):
        ops = [s["op"] for s in r.config.get("steps", []) if s.get("enabled", True)]
        text = f"{r.name} · " + ", ".join(ops)
        e.add(f"recipe{i}", f"Preprocessing recipe history · {r.id}", text)
    for i, c in enumerate(
        db.scalars(
            select(Visualization)
            .where(Visualization.version_id == v.id)
            .order_by(Visualization.position)
            .limit(10)
        )
    ):
        text = compact(
            {
                k: c.config.get(k)
                for k in ("title", "kind", "x", "y", "aggregation")
                if k in c.config
            }
        )
        e.add(f"chart{i}", f"EDA chart · {c.id}", text)
    for i, q in enumerate(
        db.scalars(
            select(QueryRun)
            .where(QueryRun.version_id == v.id)
            .order_by(QueryRun.created_at.desc())
            .limit(8)
        )
    ):
        e.add(
            f"query{i}",
            f"SQL query result · {q.id}",
            f"{q.question or 'SQL query'} · {q.result['summary']}",
        )
    jobs = (
        select(TrainingJob.id)
        .join(Experiment)
        .where(
            Experiment.version_id == v.id,
            Experiment.digest == v.sha256,
            TrainingJob.state == "completed",
        )
    )
    jid = db.scalar(jobs.order_by(TrainingJob.created_at.desc()).limit(1))
    if jid:
        run = snapshot(db, v.id, jid, details=True)
        e.config = run["config"]
        e.add(
            "training",
            f"Training configuration · {jid}",
            compact(
                {
                    k: e.config.get(k)
                    for k in (
                        "task",
                        "target",
                        "metric",
                        "folds",
                        "seed",
                        "test_percent",
                        "algorithms",
                        "recipe_id",
                        "network",
                        "features",
                    )
                }
            ),
        )
        e.models = [m for m in run["results"] if "validation" in m and not m["error"]]
        lower = e.config["metric"] in ("MAE", "RMSE")
        e.models.sort(key=lambda m: m["validation"], reverse=not lower)
        for i, m in enumerate(e.models):
            report = m.get("report", {})
            e.add(
                f"model{i}",
                f"Validation · {m['id']}",
                f"{m['algorithm']} · validation {e.config['metric']} {m['validation']:.6g}. "
                + compact(report.get("metrics", {})),
            )
            if report.get("params"):
                e.add(
                    f"params{i}",
                    f"Hyperparameters · {m['id']}",
                    m["algorithm"] + " hyperparameters " + compact(report["params"]),
                )
        pair = db.execute(
            select(Prediction, TrainedModel.algorithm)
            .join(TrainedModel)
            .where(
                TrainedModel.job_id.in_(jobs),
                Prediction.mode.in_(["explain", "what-if"]),
            )
            .order_by(Prediction.created_at.desc())
            .limit(1)
        ).first()
        if pair:
            prediction, algorithm = pair
            e.analysis = prediction.result["analysis"]
            e.add(
                "explanation",
                f"{algorithm} · {prediction.id}",
                e.analysis["method"] + " · " + e.analysis["summary"],
            )
    return e
