from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Layer(BaseModel, extra="forbid", allow_inf_nan=False):
    units: int = Field(ge=1, le=512)
    activation: Literal["ReLU", "LeakyReLU", "Sigmoid", "Tanh", "GELU"] = "ReLU"
    dropout: float = Field(default=0, ge=0, le=0.9)
    batch_norm: bool = False


class Network(BaseModel, extra="forbid", allow_inf_nan=False):
    architecture: Literal["ANN", "MLP", "LSTM"]
    layers: list[Layer] = Field(min_length=1, max_length=8)
    output: Literal["auto", "sigmoid", "softmax", "linear"] = "auto"
    loss: Literal["auto", "mse", "mae", "huber"] = "auto"
    optimizer: Literal["Adam", "AdamW", "SGD", "RMSprop"] = "Adam"
    lr: float = Field(default=0.001, ge=0.000001, le=1)
    epochs: int = Field(default=30, ge=1, le=200)
    batch: int = Field(default=32, ge=2, le=512)
    decay: float = Field(default=0, ge=0, le=1)
    patience: int = Field(default=6, ge=1, le=200)
    scheduler: Literal["constant", "plateau", "cosine", "step"] = "plateau"
    validation: int = Field(default=20, ge=10, le=40)
    window: int = Field(default=8, ge=2, le=128)
    device: Literal["cpu", "auto"] = "cpu"

    @model_validator(mode="after")
    def limits(self):
        if self.architecture == "LSTM" and (
            sum(l.units for l in self.layers) > 768
            or self.batch * self.window * sum(l.units for l in self.layers) > 4_000_000
        ):
            raise ValueError("Reduce recurrent width, batch or window size.")
        return self

    def head(self, task):
        if task == "clustering" or (task == "forecast") != (
            self.architecture == "LSTM"
        ):
            raise ValueError(
                "LSTM requires forecasting. Dense networks require supervised targets."
            )
        if task in ("binary", "multiclass"):
            head = (
                self.output
                if self.output != "auto"
                else ("sigmoid" if task == "binary" else "softmax")
            )
            if (
                head == "linear"
                or (task == "multiclass" and head != "softmax")
                or self.loss != "auto"
            ):
                raise ValueError("Choose a compatible classification output.")
            return head
        if self.output not in ("auto", "linear"):
            raise ValueError("Regression and forecasting need a linear output.")
        return "linear"
