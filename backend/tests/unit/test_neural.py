import json

import joblib
import numpy as np
import pandas as pd
import pytest
import torch
from pydantic import ValidationError

from app.engines.dl.model import restore
from app.engines.dl.schema import Layer, Network
from app.engines.dl.train import tensors, train_one
from app.engines.ml.engine import partitions
from app.engines.ml.review import review
from app.engines.ml.spec import Plan, Review


def plan(task, **network):
    cfg = {
        "architecture": "LSTM" if task == "forecast" else "MLP",
        "layers": [
            {"units": 10, "batch_norm": True},
            {"units": 6, "activation": "GELU", "dropout": 0.1},
        ],
        "epochs": 3,
        "window": 4,
    }
    return Plan(
        task=task,
        features=[] if task == "forecast" else ["v"],
        target="y",
        time="v" if task == "forecast" else None,
        metric="MAE" if task in ("regression", "forecast") else "accuracy",
        folds=2,
        algorithms=[],
        network={**cfg, **network},
    )


@pytest.mark.parametrize(
    ("task", "optimizer", "scheduler"),
    [
        ("binary", "Adam", "constant"),
        ("multiclass", "AdamW", "cosine"),
        ("regression", "SGD", "step"),
        ("forecast", "RMSprop", "plateau"),
    ],
)
def test_training(task, optimizer, scheduler, tmp_path):
    torch.set_num_threads(1)
    p = plan(task, optimizer=optimizer, scheduler=scheduler)
    idx = np.arange(120)
    frame = pd.DataFrame(
        {
            "v": idx,
            "y": idx % 2
            if task == "binary"
            else idx % 3
            if task == "multiclass"
            else np.sin(idx / 10),
        }
    )
    events = []
    review(frame, p, {}, tmp_path, events.append, Review())
    json.dumps(events, allow_nan=False)
    neural = next(e for e in events if e.get("algorithm") == p.network.architecture)
    assert neural["report"]["metrics"][p.metric] == neural["validation"]
    assert not any("test" in event for event in events)
    assert len(neural["report"]["folds"]) == 2
    final = [
        e["epoch"]
        for e in events
        if "epoch" in e and e["epoch"]["phase"] == "Development"
    ]
    model = restore(tmp_path / "best.pt")
    assert (
        model.meta["best_epoch"] == min(final, key=lambda r: r["validation"])["epoch"]
    )
    assert model.meta["device"] == "cpu"
    prep = joblib.load(tmp_path / "preprocessing.joblib")
    assert not set(prep["development"]) & set(prep["test"])
    dev = frame.iloc[prep["development"]]
    ref, _ = train_one(dev, p, {}, "cpu", "Development", lambda r: None)
    if task == "forecast":
        np.testing.assert_allclose(ref["model"].forecast(8), model.forecast(8))
    else:
        x = prep["pipeline"].transform(dev[["v"]]).to_numpy()
        np.testing.assert_allclose(
            ref["model"].scores(x).numpy(), model.scores(x).numpy()
        )
        if task != "regression":
            assert "accuracy" in final[0]
            np.testing.assert_allclose(model.predict_proba(x).sum(axis=1), 1, atol=1e-6)


def test_forecast_boundaries():
    p = plan("forecast")
    frame = pd.DataFrame({"v": np.arange(100), "y": np.arange(100.0)})
    _dev, test, folds = partitions(frame, p, {})
    a, b = folds[0]
    original = tensors(frame.iloc[a], p, {})
    frame.loc[np.r_[test, b, a[-3:]], "y"] += 1e5
    altered = tensors(frame.iloc[a], p, {})
    for i in [0, 1, 2]:
        torch.testing.assert_close(original[i], altered[i])
    assert original[5]["mean"] == altered[5]["mean"]
    assert not torch.equal(original[3], altered[3])


def test_validation():
    for bad in [
        {"units": 0},
        {"units": 3, "dropout": 1},
        {"units": 3, "activation": "eval"},
    ]:
        with pytest.raises(ValidationError):
            Layer(**bad)
    with pytest.raises(ValidationError):
        Network(architecture="MLP", layers=[])
    for bad in [
        {"output": "linear"},
        {"architecture": "LSTM"},
        {"loss": "mse"},
        {"lr": 0},
        {"epochs": 999},
    ]:
        with pytest.raises(ValidationError):
            plan("binary", **bad)


def test_early_stop_restores_first_best():
    torch.set_num_threads(1)
    p = plan(
        "regression",
        lr=0.000001,
        optimizer="SGD",
        patience=1,
        epochs=8,
        layers=[{"units": 4, "activation": "ReLU"}],
    )
    frame = pd.DataFrame({"v": np.arange(160, dtype=float), "y": np.zeros(160)})
    from unittest.mock import patch

    class FixedValidation(torch.nn.Module):
        def forward(self, pred, y):
            return torch.tensor(1.0)

    with patch(
        "app.engines.dl.train.loss_fn",
        side_effect=[torch.nn.MSELoss(), FixedValidation()],
    ):
        model, history = train_one(frame, p, {}, "cpu", "Development", lambda row: None)
    assert len(history) == 2 and history[-1]["stopped"]
    assert model["model"].meta["best_epoch"] == 1


def test_saved_recipe_and_output_width():
    from app.engines.preprocessing.schema import Config, Step

    p = plan("binary", output="softmax")
    recipe = Config(
        mode="predict",
        target="y",
        steps=[Step(op="one_hot", columns=["v"]), Step(op="class_weight")],
    ).model_dump()
    frame = pd.DataFrame(
        {"v": np.tile(["a", "b", "c", "d"], 30), "y": np.arange(120) % 2}
    )
    frame["v"] = frame["v"] + pd.Series(np.arange(120) // 4).astype(str)
    x, _, xv, _, _, meta, weights = tensors(frame, p, recipe)
    assert x.shape[1] == xv.shape[1] == meta["inputs"] > 1
    assert meta["outputs"] == len(weights) == 2
