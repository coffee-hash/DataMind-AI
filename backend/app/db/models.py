from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.engine import Base


class Record(Base):
    __abstract__ = True
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class User(Record):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str]
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginSession(Record):
    __tablename__ = "sessions"
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    device: Mapped[str] = mapped_column(String(180))


class PasswordReset(Record):
    __tablename__ = "password_reset_tokens"
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Project(Record):
    __tablename__ = "projects"
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(1000))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


Index("uq_owner_project_name", Project.owner_id, func.lower(Project.name), unique=True)
Index("ix_owner_projects", Project.owner_id, Project.created_at, Project.id)


class Dataset(Record):
    __tablename__ = "datasets"
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    latest: Mapped[int]


class DatasetVersion(Record):
    __tablename__ = "dataset_versions"
    __table_args__ = (UniqueConstraint("dataset_id", "number"),)
    dataset_id: Mapped[UUID] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE")
    )
    number: Mapped[int]
    source: Mapped[str] = mapped_column(String(20))
    filename: Mapped[str | None] = mapped_column(String(255))
    options: Mapped[dict] = mapped_column(JSON)
    row_count: Mapped[int]
    column_count: Mapped[int]
    original_bytes: Mapped[int | None]
    parquet_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))


class DatasetColumn(Record):
    __tablename__ = "dataset_columns"
    __table_args__ = (UniqueConstraint("version_id", "position"),)
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(255))
    dtype: Mapped[str] = mapped_column(String(100))
    null_count: Mapped[int]


class DatasetProfile(Record):
    __tablename__ = "dataset_profiles"
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), unique=True
    )
    digest: Mapped[str] = mapped_column(String(64))
    report: Mapped[dict] = mapped_column(JSON)


class Recipe(Record):
    __tablename__ = "recipes"
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    config: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))


class Visualization(Record):
    __tablename__ = "visualizations"
    __table_args__ = (Index("ix_visualizations_order", "version_id", "position"),)
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE")
    )
    position: Mapped[int]
    config: Mapped[dict] = mapped_column(JSON)


class Experiment(Record):
    __tablename__ = "experiments"
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True
    )
    digest: Mapped[str]
    config: Mapped[dict] = mapped_column(JSON)


class TrainingJob(Record):
    epochs: Mapped[list | None] = mapped_column(JSON)
    selected_model: Mapped[UUID | None]
    trials: Mapped[list | None] = mapped_column(JSON)
    __tablename__ = "training_jobs"
    experiment_id: Mapped[UUID] = mapped_column(
        ForeignKey("experiments.id", ondelete="CASCADE"), unique=True
    )
    state: Mapped[str]
    progress: Mapped[int]
    stage: Mapped[str]
    duration: Mapped[float]


class TrainedModel(Record):
    checksums: Mapped[dict | None] = mapped_column(JSON)
    report: Mapped[dict | None] = mapped_column(JSON)
    __tablename__ = "trained_models"
    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("training_jobs.id", ondelete="CASCADE"), index=True
    )
    algorithm: Mapped[str]
    artifact: Mapped[str | None]
    error: Mapped[str | None]
    duration: Mapped[float]


class ModelMetric(Record):
    __tablename__ = "model_metrics"
    model_id: Mapped[UUID] = mapped_column(
        ForeignKey("trained_models.id", ondelete="CASCADE"), index=True
    )
    phase: Mapped[str]
    name: Mapped[str]
    value: Mapped[float]


class Prediction(Record):
    __tablename__ = "predictions"
    model_id: Mapped[UUID] = mapped_column(
        ForeignKey("trained_models.id", ondelete="CASCADE"), index=True
    )
    mode: Mapped[str]
    count: Mapped[int]
    result: Mapped[dict] = mapped_column(JSON)


class QueryRun(Record):
    __tablename__ = "query_runs"
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True
    )
    question: Mapped[str | None]
    sql: Mapped[str]
    source: Mapped[str]
    result: Mapped[dict] = mapped_column(JSON)


class SavedQuery(Record):
    __tablename__ = "saved_queries"
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str]
    sql: Mapped[str]


class Conversation(Record):
    __tablename__ = "conversations"
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(100))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Message(Record):
    __tablename__ = "messages"
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str]
    evidence: Mapped[dict] = mapped_column(JSON)
    sequence: Mapped[int]
    __table_args__ = (UniqueConstraint("conversation_id", "sequence"),)


class AIToolRun(Record):
    __tablename__ = "ai_tool_runs"
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), unique=True
    )
    name: Mapped[str]
    arguments: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str]
    job_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("training_jobs.id", ondelete="SET NULL")
    )


class Report(Record):
    __tablename__ = "reports"
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    template: Mapped[str]
    saved: Mapped[bool] = mapped_column(default=False)
    snapshot: Mapped[dict] = mapped_column(JSON)


class ReportSource(Base):
    __tablename__ = "report_sources"
    report_id: Mapped[UUID] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True
    )
    version_id: Mapped[UUID] = mapped_column(
        ForeignKey("dataset_versions.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
