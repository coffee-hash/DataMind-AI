"""Replay a Phase 8 experiment without accessing the test partition for scoring."""

import time

import joblib
import numpy as np
from sklearn.model_selection import train_test_split

from app.engines.tabular.sources import Invalid

from .diagnostics import describe
from .engine import evaluate, fit, partitions
from .search import direction, optimize

BASELINES = {
    "regression": "Mean baseline",
    "binary": "Majority baseline",
    "multiclass": "Majority baseline",
    "forecast": "Naive baseline",
}


def learning(name, train, valid, p, recipe, params, score):
    curve = []
    for fraction in (0.4, 0.7, 1.0):
        try:
            sample = train
            if p.task == "forecast":
                sample = train.iloc[-int(len(train) * fraction) :]
            elif fraction < 1:
                sample, _ = train_test_split(
                    train,
                    train_size=fraction,
                    random_state=p.seed,
                    stratify=None
                    if p.task in ("regression", "clustering")
                    else train[p.target],
                )
            model = fit(name, sample, p, recipe, params)
            training = (
                None if p.task == "forecast" else evaluate(name, model, sample, p)
            )
            validation = score if fraction == 1 else evaluate(name, model, valid, p)
            curve.append([len(sample), training, validation])
        except (ValueError, RuntimeError):
            continue
    return curve


def report(name, df, p, recipe, splits, params, folder, index, dev, test):
    scores = []
    timings = []
    plot = {}
    for i, (a, b) in enumerate(splits):
        train, valid = df.iloc[a], df.iloc[b]
        model = fit(name, train, p, recipe, params)
        values, latency = describe(
            name, model, valid, p, plot if i == len(splits) - 1 else None
        )
        scores.append(values)
        timings.append(latency)
    metrics = {
        k: float(np.mean([row[k] for row in scores]))
        for k in set.intersection(*(set(row) for row in scores))
    }
    curve = learning(name, train, valid, p, recipe, params, scores[-1][p.metric])
    started = time.perf_counter()
    final = fit(name, df, p, recipe, params)
    fit_seconds = time.perf_counter() - started
    file = folder / f"model-{index}.joblib"
    joblib.dump(
        {
            **final,
            "algorithm": name,
            "config": p.model_dump(mode="json"),
            "recipe": recipe,
            "development": dev,
            "test": test,
            "params": params,
        },
        file,
        compress=3,
    )
    estimator = final["model"]
    settings = estimator.get_params() if hasattr(estimator, "get_params") else {}
    settings = {
        k: v
        for k, v in settings.items()
        if v != "deprecated"
        and (isinstance(v, (int, str, bool)) or isinstance(v, float) and np.isfinite(v))
    }
    if name == "ARIMA":
        settings.update(order_p=1, d=1, q=0)
    if name == "Moving average":
        settings["window"] = 5
    details = {
        "metrics": metrics,
        "fit_seconds": fit_seconds,
        "folds": [row[p.metric] for row in scores],
        "learning": curve,
        "plot": plot,
        "rows": len(valid),
        "latency": float(np.mean(timings)),
        "size": file.stat().st_size,
        "params": {**settings, **params},
    }
    return {"report": details, "validation": metrics[p.metric], "artifact": file.name}


def review(frame, p, recipe, folder, emit, options):
    dev, test, folds = partitions(frame, p, recipe)
    positions = np.full(len(frame), -1, dtype=int)
    positions[dev] = np.arange(len(dev))
    splits = [(positions[a], positions[b]) for a, b in folds]
    df = frame.iloc[dev]
    names = [(name, False) for name in p.algorithms]
    if p.task in BASELINES:
        names.insert(0, (BASELINES[p.task], False))
    names.extend((name, True) for name in options.tune)
    results = {}
    if p.network:
        from app.engines.dl.train import train_network

        event = train_network(df, p, recipe, splits, folder, dev, test, emit)
        emit(event)
        results[event["algorithm"]] = event["validation"]
    offset = 80 if p.network else 0
    for i, (name, tune) in enumerate(names):
        label = name + " · tuned" if tune else name
        emit(
            {
                "stage": label + " · validation",
                "progress": offset + int((99 - offset) * i / len(names)),
            }
        )
        start = time.monotonic()
        try:
            params = (
                optimize(name, df, p, recipe, splits, options, emit) if tune else {}
            )
            event = report(name, df, p, recipe, splits, params, folder, i, dev, test)
            results[label] = event["validation"]
        except Exception:  # noqa: BLE001 - isolate model failures
            event = {
                "error": "No valid evaluation. Check fold sizes, feature types, class support and recipe."
            }
        emit({"algorithm": label, "duration": time.monotonic() - start, **event})
    if not results:
        raise Invalid("No model completed validation.")
    best = max(results, key=lambda name: results[name] * direction(p))
    emit({"recommended": best, "progress": 100, "stage": "Best validation · " + best})
