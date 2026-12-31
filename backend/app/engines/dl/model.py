"""Model construction and inference. Checkpoints contain tensors and plain data."""

import numpy as np
import torch
from torch import nn

from .schema import Network

ACTIVATIONS = {
    "ReLU": nn.ReLU,
    "LeakyReLU": nn.LeakyReLU,
    "Sigmoid": nn.Sigmoid,
    "Tanh": nn.Tanh,
    "GELU": nn.GELU,
}


class Block(nn.Module):
    def __init__(self, width, layer, recurrent):
        super().__init__()
        self.recurrent = recurrent
        self.transform = (
            nn.LSTM(width, layer.units, batch_first=True)
            if recurrent
            else nn.Linear(width, layer.units)
        )
        self.norm = nn.BatchNorm1d(layer.units) if layer.batch_norm else nn.Identity()
        self.activation = ACTIVATIONS[layer.activation]()
        self.dropout = nn.Dropout(layer.dropout)

    def forward(self, x):
        if self.recurrent:
            x, _ = self.transform(x)
            x = self.norm(x.transpose(1, 2)).transpose(1, 2)
        else:
            x = self.norm(self.transform(x))
        return self.dropout(self.activation(x))


class Net(nn.Module):
    def __init__(self, cfg, inputs, outputs):
        super().__init__()
        self.recurrent = cfg.architecture == "LSTM"
        layers = []
        width = inputs
        for layer in cfg.layers:
            layers.append(Block(width, layer, self.recurrent))
            width = layer.units
        self.blocks = nn.Sequential(*layers)
        self.output = nn.Linear(width, outputs)

    def forward(self, x):
        x = self.blocks(x)
        return self.output(x[:, -1] if self.recurrent else x)


@torch.inference_mode()
def rollout(model, history, horizon):
    # Only earlier predictions extend the window, including during validation.
    window = history.reshape(1, -1, 1)
    values = []
    for _ in range(horizon):
        y = model(window)
        values.append(y)
        window = torch.cat([window[:, 1:], y.unsqueeze(1)], dim=1)
    return torch.cat(values)


class Predictor:
    def __init__(self, model, meta):
        self.model = model.eval()
        self.meta = meta

    @torch.inference_mode()
    def scores(self, x):
        t = torch.tensor(np.asarray(x, dtype=np.float32))
        device = next(self.model.parameters()).device
        return torch.cat(
            [
                self.model(batch.to(device)).cpu()
                for batch in t.split(self.meta["network"]["batch"])
            ]
        )

    def predict_proba(self, x):
        logits = self.scores(x)
        if self.meta["head"] == "sigmoid":
            pos = logits.sigmoid()
            return torch.cat([1 - pos, pos], dim=1).numpy()
        return logits.softmax(1).numpy()

    def predict(self, x):
        if self.meta["head"] == "linear":
            return (
                self.scores(x).numpy().ravel() * self.meta["scale"] + self.meta["mean"]
            )
        return self.predict_proba(x).argmax(axis=1)

    def forecast(self, horizon):
        seed = torch.tensor(
            self.meta["history"], device=next(self.model.parameters()).device
        )
        return (
            rollout(self.model, seed, horizon).cpu().numpy().ravel()
            * self.meta["scale"]
            + self.meta["mean"]
        )


def restore(path):
    saved = torch.load(path, map_location="cpu", weights_only=True)
    meta = saved["meta"]
    model = Net(
        Network.model_validate(meta["network"]), meta["inputs"], meta["outputs"]
    )
    model.load_state_dict(saved["weights"])
    return Predictor(model, meta)
