from app.engines.tabular.sources import Invalid, shape

SAMPLES = {
    "iris": "Iris",
    "wine": "Wine",
    "diabetes": "Diabetes",
    "breast_cancer": "Breast Cancer Wisconsin",
    "digits": "Digits",
}


def sample(key):
    import pyarrow as pa
    from sklearn import datasets

    if key not in SAMPLES:
        raise Invalid("Unknown sample.")
    bundle = getattr(datasets, "load_" + key)(as_frame=True)
    return pa.Table.from_pandas(bundle.frame, preserve_index=False)


def synthetic(config):
    import numpy as np
    import pyarrow as pa
    from sklearn.datasets import make_classification, make_regression

    n = config["rows"]
    p = config["features"]
    seed = config["seed"]
    rng = np.random.default_rng(seed)
    copies = round(n * config["duplicates"] / 100)
    base = n - copies
    shape(n, p + 1)
    if config["task"] == "classification":
        k = config["classes"]
        if k > 2**p or base < k * 2:
            raise Invalid(
                "Increase the feature count or nonduplicate rows for this many classes."
            )
        # Reserve at least one row per class before applying random label noise.
        skew = min(config["imbalance"] / 100, 1 - k / base)
        weights = [skew + (1 - skew) / k] + [(1 - skew) / k] * (k - 1)
        x, y = make_classification(
            n_samples=base,
            n_features=p,
            n_informative=p,
            n_redundant=0,
            n_clusters_per_class=1,
            n_classes=k,
            weights=weights,
            flip_y=config["noise"] / 100,
            random_state=seed,
        )
        if len(np.unique(y)) != k:
            raise Invalid(
                "Too few examples for all classes. Increase rows or reduce imbalance and noise."
            )
    else:
        x, y = make_regression(
            n_samples=base,
            n_features=p,
            n_informative=p,
            noise=config["noise"],
            random_state=seed,
        )
    spikes = rng.choice(base, round(base * config["outliers"] / 100), replace=False)
    x[spikes] += rng.choice([-1, 1], (len(spikes), p)) * 10
    x.flat[
        rng.choice(x.size, round(x.size * config["missing"] / 100), replace=False)
    ] = np.nan
    indices = rng.permutation(
        np.concatenate([np.arange(base), rng.choice(base, copies)])
    )
    data = {
        f"feature_{i + 1}": pa.array(x[indices, i], from_pandas=True) for i in range(p)
    }
    data["target"] = y[indices]
    return pa.table(data)
