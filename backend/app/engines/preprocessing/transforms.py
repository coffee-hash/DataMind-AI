"""Ordered DataFrame transforms with frozen column selections and output names."""

from decimal import Decimal
from math import comb

import numpy as np
import pandas as pd
import pyarrow as pa
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import PCA
from sklearn.ensemble import IsolationForest
from sklearn.feature_selection import (
    RFE,
    SelectKBest,
    VarianceThreshold,
    f_classif,
    f_regression,
)
from sklearn.impute import KNNImputer, SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GroupKFold, KFold, PredefinedSplit, StratifiedKFold
from sklearn.preprocessing import (
    KBinsDiscretizer,
    MinMaxScaler,
    Normalizer,
    OneHotEncoder,
    OrdinalEncoder,
    PolynomialFeatures,
    RobustScaler,
    StandardScaler,
    TargetEncoder,
)

from app.engines.tabular.sources import Invalid, headers, shape

ENCODERS = {"one_hot", "ordinal", "frequency", "target_encode"}
ANY = {"drop_columns", "constant", "mode", "forward", "backward"}


def numeric(frame):
    return [
        c
        for c in frame
        if pd.api.types.is_numeric_dtype(frame[c])
        and not pd.api.types.is_bool_dtype(frame[c])
    ]


def dates(series):
    return pd.to_datetime(series, errors="coerce", utc=True, format="mixed")


def categories(frame):
    return frame.astype("string").astype(object).where(frame.notna(), np.nan)


def estimator(step, frame, y, classification, seed, groups):
    op = step.op
    k = step.k
    width = frame.shape[1]
    if op in {"mean", "median", "knn"} and frame.isna().all().any():
        raise Invalid(
            "A selected column is empty. Fill it with a constant or remove it."
        )
    if op in {"mean", "median"}:
        return SimpleImputer(strategy=op, keep_empty_features=True)
    if op == "knn":
        if len(frame) > 10000:
            raise Invalid(
                "KNN supports at most 10,000 rows. Choose median for larger inputs."
            )
        return KNNImputer(n_neighbors=k, keep_empty_features=True)
    if op == "one_hot":
        shape(len(frame), int(frame.nunique(dropna=False).sum()))
        return OneHotEncoder(sparse_output=False, handle_unknown="ignore")
    if op == "ordinal":
        return OrdinalEncoder(
            handle_unknown="use_encoded_value",
            unknown_value=-1,
            encoded_missing_value=-1,
        )
    if op == "target_encode":
        classes = y.nunique()
        if classification and y.value_counts().min() < 2:
            raise Invalid(
                "Cross-fitting needs at least two training examples per class."
            )
        folds = min(5, int(y.value_counts().min()) if classification else len(y))
        cv = (StratifiedKFold if classification else KFold)(
            folds, shuffle=True, random_state=seed
        )
        if groups is not None:
            folds = min(folds, len(pd.unique(groups)))
            if folds < 2:
                raise Invalid("Cross-fitting requires two independent training groups.")
            assignments = np.empty(len(y), dtype=int)
            for i, (_, test) in enumerate(GroupKFold(folds).split(frame, y, groups)):
                assignments[test] = i
            cv = PredefinedSplit(assignments)
        kind = (
            ("binary" if classes == 2 else "multiclass")
            if classification
            else "continuous"
        )
        shape(len(frame), width * (classes if kind == "multiclass" else 1))
        return TargetEncoder(target_type=kind, cv=cv)
    if op == "polynomial":
        shape(len(frame), comb(width + k, k) - 1)
        return PolynomialFeatures(degree=k, include_bias=False)
    if op == "bin":
        return KBinsDiscretizer(
            n_bins=k, encode="ordinal", strategy="uniform", subsample=None
        )
    if op in {"kbest", "rfe", "pca"} and k > width:
        raise Invalid(
            "Choose fewer components or features than the selected width, or the same number."
        )
    if op == "rfe":
        model = (
            LogisticRegression(max_iter=500, random_state=seed)
            if classification
            else Ridge()
        )
        return RFE(model, n_features_to_select=k, step=0.1)
    if op == "kbest":
        return SelectKBest(f_classif if classification else f_regression, k=k)
    if op == "variance":
        return VarianceThreshold(step.threshold)
    if op == "pca":
        return PCA(n_components=k, svd_solver="full")
    scalers = {
        "standard": StandardScaler,
        "robust": RobustScaler,
        "minmax": MinMaxScaler,
        "normalize": Normalizer,
    }
    if op in scalers:
        return scalers[op]()
    return None


class Block(TransformerMixin, BaseEstimator):
    def __init__(self, step, classification, seed, groups=None):
        self.groups = groups
        self.step = step
        self.classification = classification
        self.seed = seed

    def select(self, X):
        op = self.step.op
        columns = self.step.columns
        if columns:
            if not set(columns) <= set(X):
                raise Invalid(
                    "A selected feature is unavailable. Check earlier steps and protected columns."
                )
            return columns
        if op == "drop_columns":
            raise Invalid("Select columns to remove.")
        if op in ANY:
            return list(X)
        if op == "datetime":
            return [c for c in X if pd.api.types.is_datetime64_any_dtype(X[c])]
        if op in ENCODERS:
            return [c for c in X if c not in numeric(X)]
        return numeric(X)

    def prepare(self, X):
        frame = X[self.columns_]
        if self.step.op in ENCODERS:
            return categories(frame)
        if self.step.op in ANY | {"datetime"}:
            return frame.copy()
        if len(numeric(frame)) != frame.shape[1]:
            raise Invalid("Choose numeric columns or encode categories first.")
        return frame.astype(float)

    def fit(self, X, y=None):
        self.fit_transform(X, y)
        return self

    def fit_transform(self, X, y=None, **kwargs):
        self.columns_ = self.select(X)
        if not self.columns_:
            raise Invalid("No compatible columns at this step.")
        frame = self.prepare(X)
        op = self.step.op
        t = self.step.threshold
        model = estimator(
            self.step, frame, y, self.classification, self.seed, self.groups
        )
        self.model_ = None
        if model is not None:
            self.model_ = ColumnTransformer(
                [("features", model, self.columns_)], verbose_feature_names_out=False
            ).set_output(transform="pandas")
            # TargetEncoder.fit_transform cross-fits each training row. transform uses the frozen map.
            result = self.model_.fit_transform(frame, y)
            return self.merge(X, result)
        if op == "mode":
            self.fill_ = {
                c: frame[c].mode().iloc[0] for c in frame if frame[c].notna().any()
            }
            if len(self.fill_) != len(frame.columns):
                raise Invalid(
                    "An empty column has no mode. Use constant fill or remove it."
                )
        if op == "constant":
            self.fill_ = {}
            for c in frame:
                value = self.step.value
                if c in numeric(frame):
                    parsed = Decimal(value)
                    if not parsed.is_finite() or not np.isfinite(float(parsed)):
                        raise Invalid("Use a finite constant.")
                    dtype = frame[c].dtype
                    if isinstance(dtype, pd.ArrowDtype) and pa.types.is_decimal(
                        dtype.pyarrow_dtype
                    ):
                        value = parsed
                    elif (
                        pd.api.types.is_integer_dtype(dtype)
                        and parsed == parsed.to_integral_value()
                    ):
                        value = int(parsed)
                    else:
                        value = float(parsed)
                elif pd.api.types.is_bool_dtype(frame[c]):
                    if value.lower() not in ("true", "false"):
                        raise Invalid("Use true or false for boolean columns.")
                    value = value.lower() == "true"
                elif pd.api.types.is_datetime64_any_dtype(frame[c]):
                    value = pd.Timestamp(value, tz=frame[c].dt.tz)
                self.fill_[c] = value
        if op == "frequency":
            self.maps_ = {
                c: frame[c].value_counts(normalize=True, dropna=False) for c in frame
            }
        if op == "forward":
            self.last_ = frame.ffill().iloc[-1]
            return self.merge(X, frame.ffill())
        if op == "correlation":
            corr = frame.corr().abs()
            self.keep_ = []
            for c in frame:
                if not any(corr.loc[c, prior] >= t for prior in self.keep_):
                    self.keep_.append(c)
        if op == "isolation":
            self.forest_ = IsolationForest(
                contamination=t, random_state=self.seed, n_jobs=1
            ).fit(frame)
        if op == "winsor":
            self.bounds_ = frame.quantile(t), frame.quantile(1 - t)
        if op == "iqr":
            a, b = frame.quantile(0.25), frame.quantile(0.75)
            self.bounds_ = a - t * (b - a), b + t * (b - a)
        if op == "zscore":
            mean, sd = frame.mean(), frame.std(ddof=0)
            self.bounds_ = mean - t * sd, mean + t * sd
        return self.transform(X)

    def merge(self, X, result):
        # Insert generated features where the first selected feature occurred.
        if list(result.columns) == self.columns_:
            merged = pd.concat([X.drop(columns=self.columns_), result], axis=1)[list(X)]
        else:
            left = X.drop(columns=self.columns_)
            at = min(X.columns.get_loc(c) for c in self.columns_)
            merged = pd.concat([left.iloc[:, :at], result, left.iloc[:, at:]], axis=1)
        shape(*merged.shape)
        headers(merged.columns)
        if np.isinf(
            merged.select_dtypes(include="number").to_numpy(
                dtype=float, na_value=np.nan
            )
        ).any():
            raise Invalid(
                "This step produced infinite values. Check the numeric range."
            )
        return merged

    def transform(self, X):
        frame = self.prepare(X)
        op = self.step.op
        if self.model_ is not None:
            result = self.model_.transform(frame)
        elif op == "drop_columns":
            result = frame.iloc[:, :0]
        elif op in {"constant", "mode"}:
            # Arrow integer fillna silently truncates fractional constants.
            for c, value in self.fill_.items():
                if pd.api.types.is_integer_dtype(frame[c]) and isinstance(value, float):
                    frame[c] = frame[c].astype(float)
            result = frame.fillna(self.fill_)
        elif op == "forward":
            result = frame.ffill().fillna(self.last_)
        elif op == "backward":
            result = frame.bfill()
        elif op == "frequency":
            result = pd.DataFrame(
                {c: frame[c].map(self.maps_[c]).fillna(0) for c in frame}
            )
        elif op == "correlation":
            result = frame[self.keep_]
        elif op == "isolation":
            result = frame.copy()
            result["isolation_outlier"] = (self.forest_.predict(frame) == -1).astype(
                int
            )
            if "isolation_outlier" in frame:
                raise Invalid("The isolation flag already exists.")
        elif op == "datetime":
            parts = {}
            for c in frame:
                series = dates(frame[c])
                if (series.isna() & frame[c].notna()).any():
                    raise Invalid(
                        "Check invalid date values before extracting date features."
                    )
                for part in ("year", "month", "day", "dayofweek", "hour"):
                    parts[c + "_" + part] = getattr(series.dt, part)
            result = pd.DataFrame(parts)
        elif op == "clip":
            result = frame.clip(self.step.lower, self.step.upper)
        elif op in {"iqr", "zscore", "winsor"}:
            result = frame.clip(*self.bounds_, axis=1)
        elif op in {"log", "sqrt", "square", "absolute"}:
            if op in {"log", "sqrt"} and (frame < 0).any().any():
                raise Invalid("Log1p and square root require nonnegative inputs.")
            result = {
                "log": np.log1p,
                "sqrt": np.sqrt,
                "square": np.square,
                "absolute": np.abs,
            }[op](frame)
        else:
            raise Invalid("Unsupported feature operation.")
        return self.merge(X, result)
