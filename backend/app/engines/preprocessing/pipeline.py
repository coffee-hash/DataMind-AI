"""Explicit separation between exploratory outputs and train-only fitted recipes."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE, RandomOverSampler
from imblearn.pipeline import Pipeline as SamplingPipeline
from imblearn.under_sampling import RandomUnderSampler
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_class_weight

from app.engines.tabular.sources import Invalid, shape

from .schema import BALANCE, SUPERVISED, Config, Step
from .transforms import Block, dates, numeric


def features(frame, config):
    keys = [k for k in (config.target, config.time, config.group) if k is not None]
    if len(keys) != len(set(keys)) or not set(keys) <= set(frame):
        raise Invalid("Choose different, existing columns for target, time and group.")
    if config.time and config.group:
        raise Invalid("Choose either time order or grouping.")
    if config.mode == "predict" and not config.target:
        raise Invalid("Choose a prediction target.")
    if config.mode == "explore" and (config.group or config.time):
        raise Invalid("Splitting is only available in predictive mode.")
    X = frame.drop(columns=keys)
    if X.shape[1] == 0:
        raise Invalid("Keep at least one input feature.")
    return X


def groups(frame, config):
    if config.group:
        series = frame[config.group]
        if series.isna().any():
            raise Invalid("Group values cannot be missing.")
        return series
    return pd.util.hash_pandas_object(features(frame, config), index=False)


def split(frame, config):
    """Return train, validation and test frames before fitting or recommending."""
    features(frame, config)
    if config.mode == "explore":
        return [frame]
    if len(frame) < 10 or frame[config.target].isna().any():
        raise Invalid(
            "Predictive mode needs at least ten rows and complete target labels."
        )
    if config.time:
        time = frame[config.time]
        if not pd.api.types.is_numeric_dtype(time):
            time = dates(time)
        if time.isna().any() or time.nunique() < 5:
            raise Invalid(
                "Use complete numeric or date times with at least five distinct values."
            )
        ordered = time.sort_values(kind="stable")
        buckets = np.array_split(ordered.unique(), 5)
        return [
            frame.loc[ordered[ordered.isin(keys)].index]
            for keys in (np.concatenate(buckets[:3]), buckets[3], buckets[4])
        ]
    ids = groups(frame, config)
    if config.group or ids.duplicated().any():
        if ids.nunique() < 5:
            raise Invalid(
                "Need at least five independent groups or distinct feature rows."
            )
        first, rest = next(
            GroupShuffleSplit(test_size=0.4, random_state=config.seed).split(
                frame, groups=ids
            )
        )
        val, test = next(
            GroupShuffleSplit(test_size=0.5, random_state=config.seed).split(
                frame.iloc[rest], groups=ids.iloc[rest]
            )
        )
        return [frame.iloc[idx] for idx in (first, rest[val], rest[test])]

    def partition(data, size):
        strat = data[config.target] if config.task == "classification" else None
        return train_test_split(
            data, test_size=size, random_state=config.seed, stratify=strat
        )

    try:
        train, rest = partition(frame, 0.4)
        valid, test = partition(rest, 0.5)
        return [train, valid, test]
    except ValueError as exc:
        raise Invalid(
            "Insufficient rows per class to create three splits. Check the task and target."
        ) from exc


def recommend(train, config, *, impute_all=False):
    X = features(train, config)
    steps = []
    reasons = []

    def suggest(op, columns, reason, **settings):
        if columns or op in BALANCE:
            steps.append(Step(op=op, columns=columns, **settings).model_dump())
            reasons.append(reason)

    empty = [c for c in X if X[c].isna().all()]
    if len(empty) == len(X.columns):
        raise Invalid("All features are empty. Choose constant values manually.")
    suggest("drop_columns", empty, "Remove features with no observed values.")
    X = X.drop(columns=empty)
    nums = numeric(X)
    others = [c for c in X if c not in nums]

    def missing(names):
        return [c for c in names if impute_all or X[c].isna().any()]

    suggest(
        "median",
        missing(nums),
        "Fill numeric gaps with the median to limit sensitivity to extremes.",
    )
    suggest(
        "mode",
        missing(others),
        "Fill remaining gaps with the most frequent observed value.",
    )
    if config.mode == "explore":
        unusual = []
        for c in nums:
            observed = X[c].dropna().astype(float)
            if len(observed) >= 4:
                low, high = observed.quantile([0.25, 0.75])
                margin = 1.5 * (high - low)
                if ((observed < low - margin) | (observed > high + margin)).any():
                    unusual.append(c)
        suggest(
            "iqr",
            unusual,
            "Review extremes before clipping. Disabled by default.",
            enabled=False,
            threshold=1.5,
        )
    if config.mode == "predict":
        temporal = [c for c in others if pd.api.types.is_datetime64_any_dtype(X[c])]
        cats = [c for c in others if c not in temporal]
        small = [c for c in cats if X[c].nunique() <= 16]
        if sum(X[c].nunique() for c in small) + len(nums) + len(temporal) * 5 + len(
            cats
        ) > min(256, 5000000 // len(X)):
            small = []
        suggest(
            "datetime", temporal, "Extract calendar components from stored timestamps."
        )
        suggest(
            "one_hot", small, "Represent small vocabularies without imposing an order."
        )
        suggest(
            "frequency",
            [c for c in cats if c not in small],
            "Limit expansion for larger vocabularies.",
        )
        suggest("standard", nums, "Put numeric features on a common scale.")
        if config.task == "classification":
            counts = train[config.target].value_counts()
            if counts.max() >= 4 * counts.min():
                suggest(
                    "class_weight",
                    [],
                    "Balance class contributions using training counts.",
                )
    return {"steps": steps, "reasons": reasons, "rows": len(train)}


@dataclass
class Prepared:
    pipeline: Pipeline
    X: pd.DataFrame
    y: pd.Series | None
    encoder: LabelEncoder | None
    weights: dict
    config: Config
    inputs: list[str]

    def transform(self, frame):
        # Inference never requires a target or learns new statistics.
        X = frame.drop(
            columns=[
                c
                for c in (self.config.target, self.config.group, self.config.time)
                if c
            ],
            errors="ignore",
        )
        if set(X) != set(self.inputs):
            raise Invalid("Input features do not match the training schema.")
        return self.pipeline.transform(X[self.inputs])


def fit_fold(train, config):
    X = features(train, config)
    inputs = list(X)
    predictive = config.mode == "predict"
    classification = config.task == "classification"
    steps = [s for s in config.steps if s.enabled]
    if not steps:
        raise Invalid("Enable at least one preprocessing step.")
    y = train[config.target].copy() if config.target else None
    if predictive:
        if config.time:
            order = train[config.time]
            if not pd.api.types.is_numeric_dtype(order):
                order = dates(order)
            if order.isna().any() or not order.is_monotonic_increasing:
                raise Invalid("Sort training rows chronologically before fitting.")
        if y.isna().any():
            raise Invalid("Training labels cannot be missing.")
        if classification:
            if not 2 <= y.nunique() <= 100:
                raise Invalid(
                    "Choose a classification target with 2–100 training classes."
                )
        else:
            y = pd.to_numeric(y, errors="raise").astype(float)
    encoder = None
    balance = None
    blocks = []
    grouped = None
    for step in steps:
        op = step.op
        if config.target in step.columns:
            raise Invalid("The target is protected from feature transformations.")
        if not predictive and op in SUPERVISED:
            raise Invalid("Use predictive mode for supervised or balancing steps.")
        if predictive and op in {"backward", "drop_rows"}:
            raise Invalid("Backward fill and missing-row removal are exploratory only.")
        if predictive and op == "forward" and not config.time:
            raise Invalid("Choose a time column to use predictive forward fill.")
        if config.time and op == "target_encode":
            raise Invalid(
                "Random cross-fitting is unavailable in chronological pipelines."
            )
        if op in BALANCE | {"label"} and not classification:
            raise Invalid("Choose classification for labels and balancing.")
        if balance is not None:
            raise Invalid("Choose one balancing operation and place it last.")
        if op in BALANCE:
            balance = step
        elif op == "label":
            if encoder is not None:
                raise Invalid("Encode the target only once.")
            encoder = LabelEncoder()
            y = pd.Series(
                encoder.fit_transform(y.to_numpy()), index=y.index, name=y.name
            )
        elif op == "drop_rows":
            if blocks or not set(step.columns) <= set(X):
                raise Invalid(
                    "Place missing-row removal first and choose existing features."
                )
            X = X.dropna(subset=step.columns or None)
            if X.empty:
                raise Invalid("This would remove every row.")
            if y is not None:
                y = y.loc[X.index]
        else:
            if op == "target_encode":
                ids = groups(train, config)
                grouped = ids.to_numpy() if ids.duplicated().any() else None
            blocks.append(
                (
                    str(len(blocks)) + "_" + op,
                    Block(
                        step,
                        classification,
                        config.seed,
                        grouped if op == "target_encode" else None,
                    ),
                )
            )
    pipe = Pipeline(blocks or [("identity", "passthrough")])
    transformed = pipe.fit_transform(X, y)
    weights = {}
    if balance:
        op = balance.op
        labels, counts = np.unique(y, return_counts=True)
        if op == "class_weight":
            w = compute_class_weight("balanced", classes=labels, y=y)
            weights = dict(zip(labels.tolist(), w.tolist(), strict=True))
        else:
            if op != "undersample":
                shape(int(counts.max()) * len(labels), transformed.shape[1])
            if op == "smote" and (
                min(counts) <= balance.k
                or transformed.isna().any().any()
                or len(numeric(transformed)) != transformed.shape[1]
            ):
                raise Invalid(
                    "SMOTE needs complete numeric features and more minority rows than neighbors."
                )
            sampler = {
                "oversample": RandomOverSampler(random_state=config.seed),
                "undersample": RandomUnderSampler(random_state=config.seed),
                "smote": SMOTE(k_neighbors=balance.k, random_state=config.seed),
            }[op]
            if op == "smote":
                transformed = transformed.astype(float)
            resampler = SamplingPipeline([("balance", sampler)])
            transformed, y = resampler.fit_resample(transformed, y)
    return Prepared(pipe, transformed, y, encoder, weights, config, inputs)
