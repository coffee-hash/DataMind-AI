from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.engines.dl.schema import Network
from app.engines.preprocessing.schema import Column

CLASSIFIERS = [
    "Logistic regression",
    "Decision tree",
    "Random forest",
    "XGBoost",
    "KNN",
    "SVM",
    "Naive Bayes",
    "Gradient boosting",
]
REGRESSORS = [
    "Linear regression",
    "Ridge",
    "Lasso",
    "Decision tree",
    "Random forest",
    "XGBoost",
    "KNN",
    "SVR",
    "Gradient boosting",
]
ALGORITHMS = {
    "binary": CLASSIFIERS,
    "multiclass": CLASSIFIERS,
    "regression": REGRESSORS,
    "clustering": ["K-Means", "DBSCAN", "Agglomerative", "Gaussian mixture"],
    "forecast": ["Moving average", "ARIMA", "Lag XGBoost"],
}
METRICS = {
    "binary": ["accuracy", "macro F1", "balanced accuracy"],
    "multiclass": ["accuracy", "macro F1", "balanced accuracy"],
    "regression": ["RMSE", "MAE", "R²"],
    "forecast": ["RMSE", "MAE"],
    "clustering": ["silhouette", "Calinski-Harabasz"],
}


class Plan(BaseModel, extra="forbid"):
    network: Network | None = None
    task: Literal["binary", "multiclass", "regression", "clustering", "forecast"]
    target: Column | None = None
    time: Column | None = None
    features: list[Column] = Field(max_length=256)
    algorithms: list[str] = Field(max_length=9)
    recipe_id: UUID | None = None
    test_percent: int = Field(default=20, ge=10, le=40)
    folds: int = Field(default=3, ge=2, le=10)
    seed: int = Field(default=42, ge=0, le=2147483647)
    seconds: int = Field(default=120, ge=5, le=1800)
    metric: str
    clusters: int = Field(default=3, ge=2, le=30)

    @model_validator(mode="after")
    def compatible(self):
        if self.network:
            self.network.head(self.task)
        forecast = self.task == "forecast"
        if (
            (not self.algorithms and not forecast and not self.network)
            or len(set(self.algorithms)) != len(self.algorithms)
            or not set(self.algorithms) <= set(ALGORITHMS[self.task])
            or self.metric not in METRICS[self.task]
        ):
            raise ValueError("Incompatible model or metric")
        if (
            bool(self.target) != (self.task != "clustering")
            or bool(self.time) != forecast
            or (forecast and (self.target == self.time or self.recipe_id))
        ):
            raise ValueError("Invalid target or time")
        if (
            bool(self.features) == forecast
            or len(set(self.features)) != len(self.features)
            or self.target in self.features
        ):
            raise ValueError("Invalid features")
        return self


class Review(BaseModel, extra="forbid"):
    method: Literal["grid", "random", "optuna"] = "grid"
    tune: list[str] = Field(default_factory=list, max_length=9)
    trials: int = Field(default=5, ge=1, le=30)
    seconds: int = Field(default=180, ge=5, le=1800)
