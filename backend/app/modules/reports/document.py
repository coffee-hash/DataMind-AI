"""One export-neutral document built exclusively from authorized version evidence."""

import json
import math
from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from app.db.models import Prediction, QueryRun, Recipe
from app.modules.training.routes import snapshot

SECTIONS = dict(
    zip(
        [
            "cover",
            "contents",
            "summary",
            "objectives",
            "overview",
            "schema",
            "quality",
            "missing",
            "duplicates",
            "outliers",
            "preprocessing",
            "features",
            "statistics",
            "eda",
            "charts",
            "experiments",
            "comparison",
            "optimization",
            "selection",
            "neural",
            "explanations",
            "predictions",
            "insights",
            "recommendations",
            "limitations",
            "conclusion",
        ],
        [
            "Cover page",
            "Table of contents",
            "Executive summary",
            "Project objectives",
            "Dataset overview",
            "Dataset schema",
            "Data quality analysis",
            "Missing value analysis",
            "Duplicate analysis",
            "Outlier analysis",
            "Preprocessing operations",
            "Feature engineering",
            "Statistical summaries",
            "Exploratory data analysis",
            "Visualizations",
            "Machine learning experiments",
            "Model comparison",
            "Hyperparameter optimization",
            "Best model selection",
            "Deep learning results",
            "Explainable AI",
            "Predictions",
            "Business insights",
            "Recommendations",
            "Limitations",
            "Conclusion",
        ],
        strict=True,
    )
)
TEMPLATES = {
    "Academic project report": list(SECTIONS),
    "Business analytics report": [
        "cover",
        "contents",
        "summary",
        "objectives",
        "overview",
        "quality",
        "missing",
        "eda",
        "charts",
        "comparison",
        "selection",
        "predictions",
        "insights",
        "recommendations",
        "limitations",
        "conclusion",
    ],
    "Technical machine learning report": [
        k for k in SECTIONS if k not in {"objectives", "insights"}
    ],
    "Executive summary": [
        "cover",
        "summary",
        "overview",
        "charts",
        "selection",
        "insights",
        "recommendations",
        "limitations",
        "conclusion",
    ],
}
ENGINEERING = {
    "polynomial",
    "datetime",
    "bin",
    "log",
    "sqrt",
    "square",
    "absolute",
    "correlation",
    "variance",
    "kbest",
    "rfe",
    "pca",
    "one_hot",
    "ordinal",
    "frequency",
    "target_encode",
}


class Spec(BaseModel, extra="forbid", str_strip_whitespace=True):
    title: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    template: str
    sections: list[str] = Field(min_length=1, max_length=26)
    versions: list[UUID] = Field(min_length=1, max_length=5)
    models: list[UUID] = Field(default_factory=list, max_length=20)
    summary: str = Field(
        default="", max_length=4000, pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f]*$"
    )
    ai_summary: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def selections(self):
        if self.template not in TEMPLATES or not set(self.sections) <= SECTIONS.keys():
            raise ValueError("Choose a report template and available sections.")
        if any(
            len(set(ids)) != len(ids)
            for ids in [self.versions, self.models, self.sections]
        ):
            raise ValueError("Duplicate selection.")
        return self


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(", ", ": "), default=str)


class Document:
    def __init__(self, spec, project):
        self.spec = spec
        self.blocks = defaultdict(list)
        self.sources = []
        self.meta = {
            "title": spec.title,
            "project": project.name,
            "template": spec.template,
            "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        self.add("cover", project.name, spec.template)
        if project.description:
            self.add("objectives", "Project description", project.description)
        if spec.summary:
            self.add(
                "summary",
                "AI-generated interpretation · supplied by author"
                if spec.ai_summary
                else "Author’s summary",
                spec.summary,
            )

    def add(self, key, label, text="", columns=None, rows=None, chart=None):
        if key not in self.spec.sections or (columns and not rows):
            return
        self.blocks[key].append(
            {
                "label": label,
                "text": text,
                "columns": columns or [],
                "rows": rows or [],
                "chart": chart,
            }
        )

    def dataset(self, db, name, v, p, board):
        tag = f"{name} · v{v.number}"
        self.sources.append({"id": str(v.id), "label": tag, "sha256": v.sha256})
        cols = p["columns"]
        facts = f"{p['rows']:,} rows and {p['width']} fields. {p['missing_percent']:.2f}% of cells are missing. Quality score {p['score']}/100."
        if not self.spec.summary:
            self.add("summary", tag, facts)
        self.add(
            "overview",
            tag,
            facts,
            ["Source", "Rows", "Fields", "Memory (bytes)", "Seed"],
            [
                [
                    v.source,
                    v.row_count,
                    v.column_count,
                    p["memory"],
                    v.options.get("seed"),
                ]
            ],
        )
        self.add(
            "schema",
            tag,
            "Inferred semantics require domain review.",
            ["Field", "Type", "Semantic type", "Distinct"],
            [[c["name"], c["dtype"], c["semantic"], c["distinct"]] for c in cols],
        )
        checks = [c for c in p["checks"] if c["total"]]
        self.add(
            "quality",
            tag,
            f"Weighted quality score {p['score']}/100. A flag is a prompt for review.",
            ["Check", "Hits", "Unit", "Weight", "Scope"],
            [
                [
                    c["title"],
                    c["hits"],
                    c["unit"],
                    c["weight"],
                    "Sample" if c["sampled"] else "Full",
                ]
                for c in checks
            ],
        )
        missing = sorted(
            [
                [c["name"], c["missing"], round(100 * c["missing"] / v.row_count, 3)]
                for c in cols
            ],
            key=lambda r: -r[1],
        )
        self.add(
            "missing",
            tag,
            f"{p['missing']:,} missing cells in total.",
            ["Field", "Missing", "Percent"],
            missing,
        )
        self.add(
            "duplicates",
            tag,
            "Exact duplicate records across all fields.",
            ["Duplicates", "Percent"],
            [[p["duplicates"], round(p["duplicate_percent"], 3)]],
        )
        numeric = [c for c in cols if c["numbers"]]
        self.add(
            "outliers",
            tag,
            "Potential outliers outside the 1.5 IQR fences.",
            ["Field", "Lower fence", "Upper fence", "Flagged"],
            [
                [
                    c["name"],
                    c["numbers"]["lower"],
                    c["numbers"]["upper"],
                    c["numbers"]["outliers"],
                ]
                for c in numeric
                if c["numbers"]["outliers"] is not None
            ],
        )
        self.add(
            "statistics",
            tag,
            "Calculated over observed numeric values.",
            ["Field", "Mean", "Median", "Std. dev.", "Q1", "Q3"],
            [
                [
                    c["name"],
                    *[c["numbers"][k] for k in ("mean", "median", "std", "q1", "q3")],
                ]
                for c in numeric
            ],
        )
        if p["missing"]:
            self.add(
                "charts",
                tag + " · Missing cells",
                "Up to ten fields with the most missing cells.",
                ["Field", "Count"],
                [row[:2] for row in missing[:10] if row[1]],
                "bar",
            )
        if board:
            for insight in board["insights"]:
                self.add("eda", tag, insight)
            self.charts(tag, board)
        pairs = [
            [cols[r["a"]]["name"], cols[r["b"]]["name"], r["r"]]
            for r in p["correlations"][:10]
        ]
        self.add(
            "eda",
            tag + " · Pearson associations",
            f"Up to {p['sample_size']} observations per pair. Correlation does not imply causation.",
            ["Field A", "Field B", "Pearson r"],
            pairs,
        )
        self.recipes(db, tag, v)
        if "insights" in self.spec.sections:
            queries = db.scalars(
                select(QueryRun)
                .where(QueryRun.version_id == v.id)
                .order_by(QueryRun.created_at.desc())
                .limit(3)
            )
            for q in queries:
                origin = "AI-generated SQL" if q.source == "ollama" else q.source
                self.add(
                    "insights",
                    f"{tag} · {origin} · {q.created_at.date()}",
                    q.result["summary"] + "\n" + q.sql,
                )
        for check in checks:
            if check["hits"]:
                self.add(
                    "recommendations", tag + " · " + check["title"], check["action"]
                )
        self.add(
            "limitations",
            tag,
            f"Profiling sample for expensive checks: {p['sample_size']:,} of {v.row_count:,} rows, seed {p['seed']}. Quality checks cannot establish accuracy or causation. Conclusions apply only to this dataset version.",
        )
        self.add(
            "conclusion",
            tag,
            f"{sum(bool(c['hits']) for c in checks)} of {len(checks)} applicable quality checks flagged observations for review.",
        )

    def charts(self, tag, board):
        count = 0
        for card in board["saved"] + board["automatic"]:
            cfg = card["config"]
            kind = cfg["kind"]
            if kind not in {"bar", "line", "area", "pie", "histogram"}:
                continue
            for series in card["series"]:
                rows = [
                    [str(x), y]
                    for x, y in zip(series["x"], series["y"], strict=True)
                    if type(y) in (float, int) and math.isfinite(y)
                ]
                if not rows:
                    continue
                label = cfg.get("title") or cfg["x"]
                measure = (
                    "Count"
                    if kind == "histogram"
                    else f"{cfg['aggregation']} {cfg.get('y') or ''}".strip()
                )
                origin = "Saved" if "id" in card else "Automatic"
                note = f"{origin} {kind} · {series.get('name') or measure} · {card['rows']} rows. First {min(12, len(rows))} of {len(rows)} chart points. "
                self.add(
                    "charts",
                    tag + " · " + label,
                    note + " ".join(card["notes"]),
                    [cfg["x"], measure],
                    rows[:12],
                    "line" if kind in ("area", "line") else "bar",
                )
                count += 1
                if count == 3:
                    return

    def recipes(self, db, tag, v):
        if not {"features", "preprocessing"}.intersection(self.spec.sections):
            return
        items = list(
            db.scalars(
                select(Recipe)
                .where(Recipe.version_id == v.id, Recipe.digest == v.sha256)
                .order_by(Recipe.created_at.desc())
                .limit(10)
            )
        )
        applied = v.options.get("recipe") if v.source == "clean" else None
        if applied:
            from app.db.models import DatasetVersion

            parent = db.scalar(
                select(Recipe)
                .join(DatasetVersion)
                .where(
                    Recipe.id == UUID(applied),
                    DatasetVersion.dataset_id == v.dataset_id,
                    Recipe.version_id == UUID(v.options["parent"]),
                    Recipe.digest == DatasetVersion.sha256,
                )
            )
            if parent:
                items.insert(0, parent)
        for item in items:
            cfg = item.config
            state = (
                "Applied to produce this version"
                if str(item.id) == applied
                else "Saved recipe"
            )
            for key in ("features", "preprocessing"):
                rows = []
                for i, s in enumerate(cfg["steps"], 1):
                    if s.get("enabled", True) and (s["op"] in ENGINEERING) == (
                        key == "features"
                    ):
                        rows.append(
                            [
                                i,
                                s["op"],
                                ", ".join(s["columns"]) or "Pipeline",
                                compact(
                                    {
                                        k: v
                                        for k, v in s.items()
                                        if k not in ("enabled", "op", "columns")
                                    }
                                ),
                            ]
                        )
                self.add(
                    key,
                    tag + " · " + item.name,
                    f"{state} · {cfg['mode']} · seed {cfg.get('seed', 'unspecified')}",
                    ["Step", "Operation", "Fields", "Settings"],
                    rows,
                )

    def experiment(self, db, tag, vid, jid, ids):
        run = snapshot(db, vid, jid, details=True)
        cfg = run["config"]
        metric = cfg["metric"]
        lower = metric in ("MAE", "RMSE")
        models = [m for m in run["results"] if m["id"] in ids and "validation" in m]
        if not models:
            return
        models.sort(key=lambda m: m["validation"], reverse=not lower)
        label = f"{tag} · run {str(jid)[:8]}"
        method = "Chronological" if cfg["task"] == "forecast" else "Cross-validation"
        note = f"{cfg['task']} · {method}, {cfg['folds']} folds · {cfg['test_percent']}% test split · seed {cfg['seed']}. {metric}: {'lower' if lower else 'higher'} is better."
        self.add(
            "comparison",
            label,
            note,
            ["Candidate", "Validation", "Test", "Seconds"],
            [
                [m["algorithm"], m["validation"], m.get("test"), m["duration"]]
                for m in models
            ],
            "bar",
        )
        leaders = [
            m["algorithm"] for m in models if m["validation"] == models[0]["validation"]
        ]
        chosen = next(
            (m["algorithm"] for m in models if m["id"] == run["selected"]), None
        )
        result = f"Best validation {metric} among {len(models)} included candidates: {', '.join(leaders)} ({models[0]['validation']:.6g})."
        if chosen:
            result += f" Recorded final selection: {chosen}."
        self.add("selection", label, note + " " + result)
        self.add("conclusion", label, result)
        if not self.spec.summary:
            self.add("summary", label, result)
        for m in models:
            title = label + " · " + m["algorithm"]
            details = m.get("report", {})
            params = details.get("params", {})
            self.add(
                "experiments",
                title,
                note + f" Model {m['id']}.",
                ["Setting", "Recorded value"],
                [
                    [k, compact(v)]
                    for k, v in cfg.items()
                    if k not in ("algorithms", "review", "network")
                ]
                + [[k, compact(v)] for k, v in params.items()],
            )
            if details.get("metrics"):
                self.add(
                    "comparison",
                    title,
                    "Validation metrics only.",
                    ["Metric", "Score"],
                    list(map(list, details["metrics"].items())),
                )
            if cfg.get("network") and cfg["network"]["architecture"] == m["algorithm"]:
                self.add(
                    "neural",
                    title,
                    note + " " + compact(cfg["network"]),
                    ["Parameter", "Value"],
                    [[k, compact(v)] for k, v in params.items()],
                )
                trace = run["epochs"]
                if trace:
                    self.add(
                        "neural",
                        title,
                        "Latest recorded training trace.",
                        ["Epoch", "Statistics"],
                        [[i, compact(row)] for i, row in enumerate(trace[:100], 1)],
                    )
            self.predictions(db, title, m["id"])
        algorithms = {m["algorithm"].removesuffix(" · tuned") for m in models}
        trials = [
            [t["algorithm"], t["parameter"], t["value"], t["score"]]
            for t in run["trials"]
            if t["algorithm"] in algorithms
        ]
        self.add(
            "optimization",
            label,
            note + " " + compact(cfg.get("review", {})),
            ["Algorithm", "Parameter", "Value", "Validation"],
            trials,
        )

    def predictions(self, db, title, mid):
        if not {"predictions", "explanations"}.intersection(self.spec.sections):
            return
        q = (
            select(Prediction)
            .where(Prediction.model_id == UUID(mid))
            .order_by(Prediction.created_at.desc())
        )
        if "predictions" in self.spec.sections:
            pred = db.scalar(q.limit(1))
            if pred:
                self.add(
                    "predictions",
                    title,
                    f"Latest {pred.mode} result · {pred.created_at.date()} · up to 20 of {pred.count} records. Inputs excluded.",
                    ["Row", "Prediction", "Probabilities"],
                    [
                        [
                            i,
                            r["prediction"],
                            compact(r["probabilities"]) if r["probabilities"] else None,
                        ]
                        for i, r in enumerate(pred.result["rows"][:20], 1)
                    ],
                )
        if "explanations" in self.spec.sections:
            item = db.scalar(
                q.where(Prediction.mode.in_(["explain", "what-if"])).limit(1)
            )
            if item:
                a = item.result["analysis"]
                features = sorted(a["features"], key=lambda f: -f["importance"])[:10]
                self.add(
                    "explanations",
                    title,
                    f"{a['method']} · {a['sample']} examples. {a['summary']} These associations do not establish causation.",
                    ["Feature", "Mean absolute", "Local"],
                    [[r["name"], r["importance"], r["local"][0]] for r in features],
                    "bar",
                )

    def finish(self):
        if "contents" in self.spec.sections:
            rows = [
                [SECTIONS[k]]
                for k in SECTIONS
                if k not in ("cover", "contents") and self.blocks.get(k)
            ]
            self.add("contents", "In this report", "", ["Section"], rows)
        sections = [
            {"key": k, "title": title, "blocks": self.blocks[k]}
            for k, title in SECTIONS.items()
            if self.blocks.get(k)
        ]
        return {
            **self.meta,
            "sources": self.sources,
            "sections": sections,
            "skipped": [
                SECTIONS[k] for k in self.spec.sections if not self.blocks.get(k)
            ],
        }
