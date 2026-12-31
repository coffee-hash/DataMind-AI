"""Fold-internal early stopping and bounded neural training."""

import time

import joblib
import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.preprocessing import LabelEncoder
from torch import nn, optim

from app.engines.ml.diagnostics import describe
from app.engines.ml.engine import prepare
from app.engines.tabular.sources import Invalid

from .model import Net, Predictor, rollout


def split(frame, p, recipe):
    fraction = p.network.validation / 100
    rows = np.arange(len(frame))
    if p.task == "forecast":
        cut = int(len(frame) * (1 - fraction))
        if cut <= p.network.window + 1:
            raise Invalid(
                "Short training window. Reduce lookback or folds, or use more observations."
            )
        return frame.iloc[:cut], frame.iloc[cut:]
    group = recipe.get("group")
    groups = (
        frame[group]
        if group
        else pd.util.hash_pandas_object(frame[p.features], index=False)
    )
    y = frame[p.target] if p.task in ("binary", "multiclass") else None
    try:
        if group or groups.duplicated().any():
            a, b = next(
                GroupShuffleSplit(1, test_size=fraction, random_state=p.seed).split(
                    rows, groups=groups
                )
            )
        else:
            a, b = train_test_split(
                rows, test_size=fraction, stratify=y, random_state=p.seed
            )
    except ValueError as exc:
        raise Invalid("Insufficient training rows or groups for validation.") from exc
    if len(a) < 2 or (y is not None and y.iloc[a].nunique() != y.nunique()):
        raise Invalid("Insufficient examples per class in an inner training split.")
    return frame.iloc[a], frame.iloc[b]


def tensors(frame, p, recipe):
    train, valid = split(frame, p, recipe)
    cfg = p.network
    head = cfg.head(p.task)
    meta = {
        "network": cfg.model_dump(),
        "head": head,
        "mean": 0.0,
        "scale": 1.0,
        "outputs": 1,
    }
    prep = {"pipeline": None, "inputs": [], "encoder": None}
    weights = None
    if p.task == "forecast":
        y = train[p.target].to_numpy(dtype=float)
        meta.update(mean=float(y.mean()), scale=float(y.std()) or 1.0, inputs=1)
        values = (frame[p.target].to_numpy(dtype=float) - meta["mean"]) / meta["scale"]
        series = torch.tensor(values, dtype=torch.float32)
        windows = series[: len(y)].unfold(0, cfg.window + 1, 1)
        meta["history"] = series[-cfg.window :].tolist()
        return (
            windows[:, :-1, None],
            windows[:, -1:],
            series[len(y) - cfg.window : len(y)],
            series[len(y) :, None],
            prep,
            meta,
            weights,
        )
    if head != "linear":
        train = train.copy()
        encoder = LabelEncoder()
        train[p.target] = encoder.fit_transform(train[p.target].to_numpy())
        prep["encoder"] = encoder
        if head == "softmax":
            meta["outputs"] = len(encoder.classes_)
        truth = encoder.transform(valid[p.target].to_numpy())
    else:
        truth = valid[p.target].to_numpy(dtype=float)
    fitted = prepare(train, p, recipe)
    prep.update(
        pipeline=fitted.pipeline,
        inputs=fitted.inputs,
        resolved_recipe=fitted.config.model_dump(mode="json"),
    )
    x = fitted.X.to_numpy(dtype=np.float32)
    xv = fitted.pipeline.transform(valid[fitted.inputs]).to_numpy(dtype=np.float32)
    y = fitted.y.to_numpy()
    meta["inputs"] = x.shape[1]
    if fitted.weights:
        weights = torch.tensor(
            [fitted.weights[i] for i in range(len(prep["encoder"].classes_))],
            dtype=torch.float32,
        )
    if head == "linear":
        meta.update(mean=float(y.mean()), scale=float(y.std()) or 1.0)
        y = (y - meta["mean"]) / meta["scale"]
        truth = (truth - meta["mean"]) / meta["scale"]

    def labels(values):
        if head == "softmax":
            return torch.tensor(values, dtype=torch.long)
        return torch.tensor(values, dtype=torch.float32).reshape(-1, 1)

    return (
        torch.tensor(x),
        labels(y),
        torch.tensor(xv),
        labels(truth),
        prep,
        meta,
        weights,
    )


def schedule(optimizer, cfg):
    lr = optim.lr_scheduler
    if cfg.scheduler == "plateau":
        return lr.ReduceLROnPlateau(
            optimizer, patience=max(0, cfg.patience // 2 - 1), factor=0.5
        )
    if cfg.scheduler == "cosine":
        return lr.CosineAnnealingLR(optimizer, cfg.epochs)
    if cfg.scheduler == "step":
        return lr.StepLR(optimizer, max(1, cfg.epochs // 3), gamma=0.5)
    return None


def loss_fn(head, loss, weights):
    if head == "softmax":
        return nn.CrossEntropyLoss(weight=weights)
    if head == "sigmoid":
        return nn.BCEWithLogitsLoss(
            pos_weight=None if weights is None else weights[1] / weights[0]
        )
    return {
        "mse": nn.MSELoss,
        "auto": nn.MSELoss,
        "mae": nn.L1Loss,
        "huber": nn.HuberLoss,
    }[loss]()


def correct(output, y, head):
    pred = output.argmax(1) if head == "softmax" else output >= 0
    return (pred == y).sum().item()


def train_one(frame, p, recipe, device, phase, progress):
    cfg = p.network
    torch.manual_seed(p.seed)
    x, y, xv, yv, prep, meta, weights = tensors(frame, p, recipe)
    if not all(torch.isfinite(t).all() for t in (x, y, xv, yv)):
        raise Invalid("The network requires finite numeric inputs and targets.")
    model = Net(cfg, meta["inputs"], meta["outputs"]).to(device)
    head = meta["head"]
    meta.update(parameters=sum(w.numel() for w in model.parameters()), device=device)
    optimizer = getattr(optim, cfg.optimizer)(
        model.parameters(), lr=cfg.lr, weight_decay=cfg.decay
    )
    scheduler = schedule(optimizer, cfg)
    criterion = loss_fn(head, cfg.loss, weights).to(device)
    validation_loss = loss_fn(head, cfg.loss, None).to(device)
    best = float("inf")
    best_state = None
    history = []
    for epoch in range(1, cfg.epochs + 1):
        model.train()
        total = hits = 0
        rate = optimizer.param_groups[0]["lr"]
        batches = list(torch.randperm(len(x)).split(cfg.batch))
        if len(batches) > 1 and len(batches[-1]) == 1:
            last = batches.pop()
            batches[-1] = torch.cat([batches[-1], last])
        for idx in batches:
            features, target = x[idx].to(device), y[idx].to(device)
            optimizer.zero_grad(set_to_none=True)
            output = model(features)
            loss = criterion(output, target)
            if not torch.isfinite(loss):
                raise Invalid(
                    "Non-finite training loss. Reduce the learning rate or scale inputs."
                )
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimizer.step()
            total += loss.item() * len(idx)
            if head != "linear":
                hits += correct(output, target, head)
        model.eval()
        with torch.inference_mode():
            if p.task == "forecast":
                prediction = rollout(model, xv.to(device), len(yv)).cpu()
            else:
                prediction = torch.cat(
                    [model(batch.to(device)).cpu() for batch in xv.split(cfg.batch)]
                )
            score = validation_loss(prediction.to(device), yv.to(device)).item()
        if not np.isfinite(score):
            raise Invalid("Non-finite validation loss. Reduce the learning rate.")
        if score < best:
            best = score
            meta["best_epoch"] = epoch
            best_state = {
                k: v.detach().cpu().clone() for k, v in model.state_dict().items()
            }
        stopped = epoch - meta["best_epoch"] >= cfg.patience
        row = {
            "phase": phase,
            "epoch": epoch,
            "train": total / len(x),
            "validation": score,
            "rate": rate,
            "best": meta["best_epoch"],
            "stopped": stopped,
            "device": device,
            "inputs": meta["inputs"],
            "outputs": meta["outputs"],
        }
        if head != "linear":
            row.update(
                accuracy=hits / len(x),
                val_accuracy=correct(prediction, yv, head) / len(yv),
            )
        history.append(row)
        progress(row)
        if stopped:
            break
        if scheduler:
            if cfg.scheduler == "plateau":
                scheduler.step(score)
            else:
                scheduler.step()
    model.load_state_dict(best_state)
    meta.update(stopped=stopped, epochs=epoch, best_loss=best)
    return {**prep, "model": Predictor(model, meta)}, history


def train_network(df, p, recipe, splits, folder, dev, test, emit):
    cfg = p.network
    torch.set_num_threads(1)
    gpu = torch.cuda.is_available()
    device = "cuda" if cfg.device == "auto" and gpu else "cpu"
    start = time.monotonic()
    scores = []
    timings = []
    plot = {}
    records = []
    for index, (a, b) in enumerate([*splits, (np.arange(len(df)), None)]):
        final = b is None
        phase = "Development" if final else f"Fold {index + 1}"

        def progress(row, phase=phase, index=index):
            emit(
                {
                    "epoch": row,
                    "stage": f"{cfg.architecture} · {phase} · epoch {row['epoch']}/{cfg.epochs}",
                    "progress": int(
                        80 * (index + row["epoch"] / cfg.epochs) / (len(splits) + 1)
                    ),
                }
            )

        fit_start = time.monotonic()
        bundle, trace = train_one(df.iloc[a], p, recipe, device, phase, progress)
        records.append(trace[-1])
        if not final:
            values, latency = describe(
                cfg.architecture,
                bundle,
                df.iloc[b],
                p,
                plot if index == len(splits) - 1 else None,
            )
            scores.append(values)
            timings.append(latency)
    fit_seconds = time.monotonic() - fit_start
    metrics = {
        k: float(np.mean([r[k] for r in scores]))
        for k in set.intersection(*(set(r) for r in scores))
    }
    predictor = bundle.pop("model")
    meta = predictor.meta
    checkpoint = folder / "best.pt"
    torch.save(
        {"meta": meta, "weights": predictor.model.cpu().state_dict()}, checkpoint
    )
    pipeline = folder / "preprocessing.joblib"
    joblib.dump(
        {
            **bundle,
            "config": p.model_dump(mode="json"),
            "recipe": recipe,
            "development": dev,
            "test": test,
        },
        pipeline,
        compress=3,
    )
    report = {
        "metrics": metrics,
        "fit_seconds": fit_seconds,
        "folds": [r[p.metric] for r in scores],
        "learning": [],
        "plot": plot,
        "rows": len(splits[-1][1]),
        "latency": float(np.mean(timings)),
        "size": checkpoint.stat().st_size + pipeline.stat().st_size,
        "params": {**meta, "gpu_available": gpu, "fold_summary": records[:-1]},
    }
    report["params"].pop("history", None)
    return {
        "algorithm": cfg.architecture,
        "artifact": checkpoint.name,
        "duration": time.monotonic() - start,
        "validation": metrics[p.metric],
        "report": report,
    }
