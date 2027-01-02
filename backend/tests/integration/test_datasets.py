import io
import sqlite3

import pyarrow as pa
import pyarrow.parquet as pq
from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Dataset, DatasetColumn, DatasetProfile, DatasetVersion


def workspace(c, email="reader@example.com", name="Test"):
    data = {"email": email, "password": "a long private password"}
    assert c.post("/api/v1/auth/register", json=data).status_code == 201
    c.headers["x-csrf-token"] = c.post("/api/v1/auth/login", json=data).json()[
        "csrf_token"
    ]
    return new_project(c, name)


def new_project(c, name):
    path = "/api/v1/projects"
    pid = c.post(path, json={"name": name}).json()["id"]
    return f"{path}/{pid}/datasets"


def upload(c, path, content, filename="table.csv", **params):
    return c.post(
        path + "/upload",
        headers={"X-File-Name": filename, "Content-Type": "application/octet-stream"},
        params=params,
        content=content,
    )


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def paths(base, result):
    url = base + "/" + result["id"]
    return url, url + "/versions/" + result["version_id"]


def test_upload_version_filter_history_and_cleanup(client, tmp_path):
    c = client
    base = workspace(c)
    original = 'city;score;odd "column"\nZürich;31;bat\nParis;4;hat\nDelhi;15;bat\nPorto;;mat\n'.encode(
        "cp1252"
    )
    item = ok(upload(c, base, original))
    url, v1 = paths(base, item)
    detail = ok(c.get(url))
    assert detail["selected"]["options"]["delimiter"] == ";"
    assert detail["columns"][1]["null_count"] == 1
    assert c.get(v1 + "/download?format=original").content == original
    table = pq.read_table(io.BytesIO(c.get(v1 + "/download").content))
    assert table.num_rows == 4
    query = ok(c.get(v1 + "/rows", params={"sort": 1, "limit": 1, "offset": 1}))
    assert query == {"total": 4, "rows": [["Delhi", "15", "bat"]]}
    assert ok(c.get(v1 + "/rows?column=1&op=missing"))["total"] == 1
    assert (
        ok(c.get(v1 + "/rows?search=BAT&column=1&op=gt&value=20"))["rows"][0][0]
        == "Zürich"
    )
    assert c.get(v1 + "/rows?sort=10").status_code == 422
    assert ok(c.patch(url, json={"name": "Changed"}))["name"] == "Changed"
    second = ok(
        upload(c, base, b'[{"code":"ABC","n":2}]', "new.json", dataset_id=item["id"])
    )
    assert second["number"] == 2
    assert ok(c.get(url))["columns"][0]["name"] == "code"
    assert len(ok(c.get(url, params={"version": item["version_id"]}))["versions"]) == 2
    assert ok(c.get(v1 + "/rows"))["total"] == 4
    assert ok(c.get(base))["items"][0]["latest"]["number"] == 2
    assert ok(c.post(v1 + "/profile", json={}))["report"]["rows"] == 4
    assert c.delete(url).status_code == 204
    assert not list(tmp_path.rglob("data.parquet"))
    assert c.get(v1 + "/download").status_code == 404
    with Session(c.app.state.engine) as db:
        for cls in (Dataset, DatasetVersion, DatasetColumn, DatasetProfile):
            assert not db.scalar(select(func.count()).select_from(cls))


def test_ownership(client, tmp_path):
    c = client
    base = workspace(c)
    item = ok(upload(c, base, b"a,b\n1,2\n"))
    url, version = paths(base, item)
    other = new_project(c, "B")
    assert c.get(other + "/" + item["id"]).status_code == 404
    assert upload(c, other, b"x\n1\n", dataset_id=item["id"]).status_code == 404
    assert c.get(other + version[len(base) :] + "/rows").status_code == 404
    assert c.get(version + "/rows").status_code == 200
    account = workspace(c, "other@example.com")
    for path in (
        base,
        url,
        version + "/rows",
        version + "/download",
        version + "/download?format=original",
    ):
        assert c.get(path).status_code == 404
    assert c.delete(url).status_code == 404
    assert c.patch(url, json={"name": "stolen"}).status_code == 404
    assert upload(c, base, b"x\n1\n").status_code == 404
    ok(upload(c, account, b"name\nx\n"))
    assert c.delete(account.removesuffix("/datasets")).status_code == 204
    assert len(list(tmp_path.rglob("original"))) == 1


def test_workbook_and_sqlite_selection(client, tmp_path):
    c = client
    base = workspace(c)
    book = Workbook()
    sheet = book.create_sheet("Numbers")
    sheet.append(["value"])
    sheet.append([59])
    buffer = io.BytesIO()
    book.save(buffer)
    path = tmp_path / "demo.db"
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE "Dates" (different INTEGER)')
        db.execute('INSERT INTO "Dates" VALUES (59)')
        db.execute("CREATE VIEW hidden AS SELECT 1")
    db.close()
    for raw, filename, key in [
        (buffer.getvalue(), "book.xlsx", "Numbers"),
        (path.read_bytes(), "test.db", "Dates"),
    ]:
        choices = ok(upload(c, base, raw, filename))["choices"]
        assert key in choices and "hidden" not in choices
        assert upload(c, base, raw, filename, selection="hidden").status_code == 422
        url, version = paths(base, ok(upload(c, base, raw, filename, selection=key)))
        assert ok(c.get(url))["selected"]["options"] == {"selection": key}
        assert ok(c.get(version + "/rows"))["rows"] == [["59"]]
        stats = ok(c.post(version + "/profile", json={}))["report"]["columns"][0]
        assert stats["numbers"]["mean"] == 59
        assert c.get(version + "/download?format=original").content == raw


def test_parquet_and_rejected_uploads(client, tmp_path):
    c = client
    base = workspace(c)
    c.app.state.settings.upload_limit_mb = 1
    for content, filename, status in [
        (b"x", "../test.csv", 422),
        (b"x", "x.exe", 415),
        (b"", "empty.csv", 422),
        (b"x" * 1048577, "big.json", 413),
        (b"broken", "fake.parquet", 422),
        (b"a,a\n1,2", "bad.csv", 422),
        (b'[{"a":[1]}]', "nested.json", 422),
        (b"broken", "fake.db", 422),
    ]:
        assert upload(c, base, content, filename).status_code == status
    assert ok(c.get(base))["items"] == []
    assert not list((tmp_path / "tmp").iterdir())
    buffer = io.BytesIO()
    pq.write_table(pa.table({"test": [1, None]}), buffer)
    result = ok(upload(c, base, buffer.getvalue(), "tab.parquet"))
    assert (
        ok(c.post(paths(base, result)[1] + "/profile", json={}))["report"]["missing"]
        == 1
    )
    assert ok(c.get(paths(base, result)[1] + "/rows"))["rows"] == [["1"], [None]]


def test_generation_and_samples(client):
    c = client
    base = workspace(c)
    samples = ok(c.get(base))["samples"]
    assert len(samples) == 5
    for key in samples:
        item = ok(c.post(base + "/sample", json={"sample": key}))
        assert (
            0
            <= ok(c.post(paths(base, item)[1] + "/profile", json={}))["report"]["score"]
            <= 100
        )
        assert ok(c.get(paths(base, item)[0]))["selected"]["row_count"] > 0
    config = {
        "name": "Generated",
        "task": "classification",
        "rows": 200,
        "features": 4,
        "classes": 3,
        "missing": 20,
        "outliers": 5,
        "duplicates": 10,
        "noise": 2,
        "imbalance": 30,
        "seed": 917,
    }

    def generate(body):
        result = ok(c.post(base + "/generate", json=body))
        detail = ok(c.get(paths(base, result)[0]))
        assert detail["selected"]["row_count"] == 200
        profile = ok(c.post(paths(base, result)[1] + "/profile", json={}))
        assert profile["report"]["missing"] > 0
        assert profile["digest"] == detail["selected"]["sha256"]
        assert sum(col["null_count"] for col in detail["columns"]) > 0
        return detail["selected"]["sha256"]

    assert generate(config) == generate(config)
    assert generate({**config, "task": "regression"}) != generate(config)
    assert c.post(base + "/generate", json={**config, "features": 1}).status_code == 422
    assert (
        c.post(base + "/generate", json={**config, "missing": 101}).status_code == 422
    )


def test_interrupted_import_preserves_previous_version(client, tmp_path, monkeypatch):
    import subprocess

    c = client
    base = workspace(c)
    original = b"first,second\n1,2\n"
    result = ok(upload(c, base, original))
    url, v1 = paths(base, result)

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="parser", timeout=25)

    monkeypatch.setattr("app.modules.datasets.ingest.subprocess.run", timeout)
    assert (
        upload(c, base, b"replacement\n4\n", dataset_id=result["id"]).status_code == 422
    )
    assert c.post(v1 + "/profile", json={}).status_code == 422
    assert ok(c.get(v1 + "/profile")) is None
    assert len(ok(c.get(url))["versions"]) == 1
    assert c.get(v1 + "/download?format=original").content == original
    assert not list((tmp_path / "tmp").iterdir())


def test_version_profile(client):
    c = client
    base = workspace(c)
    raw = b"group,n\na,1\na,1\na,\na,5\nb,200\n"
    item = ok(upload(c, base, raw))
    _url, v = paths(base, item)
    endpoint = v + "/profile"
    assert ok(c.get(endpoint)) is None
    assert c.post(endpoint, json={}, headers={"X-CSRF-Token": "bad"}).status_code == 403
    before = c.get(v + "/download").content
    profile = ok(c.post(endpoint, json={}))
    assert profile["report"]["duplicates"] == 1
    assert profile == ok(c.get(endpoint))
    assert c.post(endpoint, json={"target": 2}).status_code == 422
    assert c.post(endpoint, json={"weights": {"constant": 101}}).status_code == 422
    assert (
        c.post(
            endpoint, json={"weights": dict.fromkeys(profile["report"]["weights"], 0)}
        ).status_code
        == 422
    )
    revised = ok(c.post(endpoint, json={"target": 0, "weights": {"duplicates": 91}}))
    assert revised["report"]["checks"][-1]["hits"] == 1
    assert revised["report"]["weights"]["duplicates"] == 91
    assert revised["created_at"] == profile["created_at"]
    second = ok(upload(c, base, b'[{"z":true}]', "new.json", dataset_id=item["id"]))
    endpoint2 = paths(base, second)[1] + "/profile"
    assert ok(c.post(endpoint2, json={}))["report"]["width"] == 1
    assert ok(c.post(endpoint, json={})) == revised
    assert c.get(v + "/download").content == before
    assert c.get(v + "/download?format=original").content == raw
    other = new_project(c, "Other")
    assert c.post(other + endpoint[len(base) :], json={}).status_code == 404
    workspace(c, "another@example.com")
    assert c.get(endpoint).status_code == 404
    assert c.post(endpoint, json={}).status_code == 404
    with Session(c.app.state.engine) as db:
        assert db.scalar(select(func.count()).select_from(DatasetProfile)) == 2


def test_preprocessing_history_ownership_and_publication(client):
    c = client
    base = workspace(c)
    raw = b"key,reading,region\n1,1,East\n2,,West\n3,5,East\n"
    item = ok(upload(c, base, raw))
    url, v = paths(base, item)
    root = v + "/preprocessing"
    before = c.get(v + "/download").content
    assert (
        c.post(root + "/inspect", json={}, headers={"X-CSRF-Token": "bad"}).status_code
        == 403
    )
    suggestions = ok(c.post(root + "/inspect?action=suggest", json={}))
    assert suggestions["steps"][0]["op"] == "median"
    config = {"steps": suggestions["steps"]}
    preview = ok(c.post(root + "/inspect", json=config))
    assert preview["before"]["missing"] == 1 and preview["after"]["missing"] == 0
    assert ok(c.get(base + "/recipes/history"))["items"] == []
    saved = ok(c.post(root + "/save", json={"name": "Fill gaps", "config": config}))
    assert preview == saved["comparison"]
    rid = saved["recipe"]["id"]
    history = ok(c.get(base + "/recipes/history"))["items"]
    assert history[0]["id"] == rid
    result = ok(c.post(root + "/apply/" + rid))
    assert result["number"] == 2
    version = paths(base, result)[1]
    cleaned = pq.read_table(io.BytesIO(c.get(version + "/download").content))
    assert cleaned["reading"].to_pylist() == [1, 3, 5]
    assert ok(c.get(url))["selected"]["options"] == {
        "parent": item["version_id"],
        "recipe": rid,
    }
    assert (
        c.get(v + "/download").content == before
        and c.get(v + "/download?format=original").content == raw
    )
    assert c.post(version + "/preprocessing/apply/" + rid).status_code == 404
    assert (
        c.post(
            version + "/preprocessing/inspect",
            json={"mode": "predict", "target": "key"},
        ).status_code
        == 422
    )
    assert (
        c.post(root + "/inspect", json={"steps": [{"op": "exec"}]}).status_code == 422
    )
    assert (
        c.post(
            root + "/save",
            json={
                "name": "Bad",
                "config": {"steps": [{"op": "mean", "columns": ["invalid"]}]},
            },
        ).status_code
        == 422
    )
    sibling = new_project(c, "Neighbor")
    assert ok(c.get(sibling + "/recipes/history"))["items"] == []
    assert (
        c.post(sibling + root[len(base) :] + "/inspect", json=config).status_code == 404
    )
    workspace(c, "stranger@example.com")
    assert c.get(base + "/recipes/history").status_code == 404
    assert c.post(root + "/inspect", json=config).status_code == 404
    assert c.post(root + "/apply/" + rid).status_code == 404


def test_predictive_save_and_cascade(client):
    c = client
    base = workspace(c)
    content = "x,category,label\n" + "\n".join(
        f"{i},group{i % 4},{i % 2}" for i in range(80)
    )
    url, v = paths(base, ok(upload(c, base, content.encode())))
    root = v + "/preprocessing"
    config = {
        "mode": "predict",
        "target": "label",
        "steps": [
            {"op": "target_encode"},
            {"op": "standard"},
            {"op": "label"},
            {"op": "smote"},
        ],
    }
    result = ok(c.post(root + "/save", json={"name": "Train", "config": config}))
    stats = result["comparison"]
    assert stats["sizes"] == [48, 16, 16]
    assert stats["before"]["rows"] == 48
    assert stats["labels"] == ["0", "1"]
    assert c.post(root + "/apply/" + result["recipe"]["id"]).status_code == 422
    assert c.delete(url).status_code == 204
    assert not ok(c.get(base + "/recipes/history"))["items"]


def test_exploration_board(client):
    c = client
    base = workspace(c)
    item = ok(upload(c, base, b"a,b,group\n1,4,A\n2,8,A\n3,9,B\n4,12,B\n5,20,B\n"))
    _url, v = paths(base, item)
    path = v + "/explore"
    original = c.get(v + "/download").content
    assert ok(c.post(path, json={}))["automatic"]
    assert c.post(path, json={}, headers={"X-CSRF-Token": "bad"}).status_code == 403
    chart = {
        "kind": "bar",
        "x": "group",
        "y": "a",
        "aggregation": "mean",
        "title": "Averages",
    }
    scope = {"filters": [{"column": "group", "op": "equals", "value": "B"}]}
    result = ok(c.post(path + "/preview", json={**scope, "chart": chart}))
    assert result["series"][0]["y"] == [4]
    assert (
        ok(c.post(path + "/test", json={"method": "welch", "x": "a", "y": "group"}))[
            "n"
        ]
        == 5
    )
    ids = []
    for config in (chart, {"kind": "scatter", "x": "a", "y": "b"}):
        response = c.post(path + "/charts", json=config)
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    assert c.patch(path + "/order", json={"ids": [ids[0]] * 2}).status_code == 409
    assert ok(c.patch(path + "/order", json={"ids": ids[::-1]}))
    board = ok(c.post(path, json=scope))
    assert [c["id"] for c in board["saved"]] == ids[::-1] and board["rows"] == 3
    assert c.post(path + "/charts", json={**chart, "x": "unknown"}).status_code == 422
    assert c.post(path + "/charts", json={**chart, "script": "x"}).status_code == 422
    new = ok(upload(c, base, b"n\n2\n", dataset_id=item["id"]))
    other = paths(base, new)[1] + "/explore"
    assert not ok(c.post(other, json={}))["saved"]
    assert c.delete(other + "/charts/" + ids[0]).status_code == 404
    assert c.delete(path + "/charts/" + ids[0]).status_code == 204
    assert c.get(v + "/download").content == original
    sibling = new_project(c, "Sibling")
    assert c.post(sibling + path[len(base) :], json={}).status_code == 404
    workspace(c, "explorer@example.com")
    assert c.post(path, json={}).status_code == 404
    assert c.delete(path + "/charts/" + ids[1]).status_code == 404


def test_training(client, tmp_path):
    import time

    c = client
    base = workspace(c)
    raw = "x,y\n" + "".join(f"{i},{i % 2}\n" for i in range(80))
    _, version = paths(base, ok(upload(c, base, raw.encode())))
    path = version + "/training"
    plan = {
        "task": "binary",
        "target": "y",
        "features": ["x"],
        "algorithms": ["KNN", "SVM"],
        "metric": "accuracy",
    }
    assert c.post(path, json={**plan, "algorithms": ["ARIMA"]}).status_code == 422
    job = path + "/" + c.post(path, json=plan).json()["id"]
    assert c.post(path, json=plan).status_code == 429
    c.post(job + "/cancel").raise_for_status()
    for _ in range(40):
        if ok(c.get(job))["state"] == "cancelled":
            break
        time.sleep(0.1)
    assert ok(c.get(job))["state"] == "cancelled"
    time.sleep(0.3)
    job = path + "/" + c.post(path, json=plan).json()["id"]
    with c.websocket_connect(
        job + "/events", headers={"origin": "http://localhost:3000"}
    ) as ws:
        while True:
            data = ws.receive_json()
            if data["state"] not in ("queued", "running"):
                break
    assert data["state"] == "completed", data
    assert len(data["results"]) == 3
    assert sum("test" in r for r in data["results"]) == 1
    assert len(list(tmp_path.rglob("*.joblib"))) == 3
    assert ok(c.get(path))["jobs"][0] == data
    time.sleep(0.3)
    assert c.post(job + "/evaluate", json={"tune": ["ARIMA"]}).status_code == 422
    run = c.post(
        job + "/evaluate", json={"method": "grid", "tune": ["KNN"], "trials": 2}
    )
    assert run.status_code == 202, run.text
    review = path + "/" + run.json()["id"]
    with c.websocket_connect(
        review + "/events", headers={"origin": "http://localhost:3000"}
    ) as ws:
        while True:
            state = ws.receive_json()
            if state["state"] not in ("queued", "running"):
                break
    details = ok(c.get(review))
    assert details["state"] == "completed", details
    assert len(details["trials"]) == 2
    assert all("test" not in item for item in details["results"])
    assert "matrix" in details["results"][0]["report"]["plot"]
    assert c.post(review + "/select/" + data["results"][0]["id"]).status_code == 422
    chosen = details["results"][0]["id"]
    assert ok(c.post(review + "/select/" + chosen))["selected"] == chosen
    assert ok(c.get(review))["selected"] == chosen
    reports = base.removesuffix("/datasets") + "/reports"
    draft = make_preview(
        c, reports, version.split("/")[-1], [m["id"] for m in details["results"]]
    )
    assert "optimization" in {s["key"] for s in draft["document"]["sections"]}
    report_url = reports + "/" + draft["id"]
    ok(c.post(report_url + "/save"))
    assert c.get(report_url + "/download/pdf").content.startswith(b"%PDF")
    workspace(c, "other@example.com")
    assert c.get(review).status_code == 404
    assert c.get(report_url + "/download/pdf").status_code == 404
    assert c.post(job + "/evaluate", json={}).status_code == 404
    assert c.post(review + "/select/" + chosen).status_code == 404
    assert c.get(job).status_code == 404
    assert c.post(job + "/cancel").status_code == 404


def test_neural_worker(client, tmp_path):
    c = client
    base = workspace(c)
    raw = "x,y\n" + "".join(f"{i},{i % 2}\n" for i in range(110))
    _, version = paths(base, ok(upload(c, base, raw.encode())))
    path = version + "/training"
    plan = {
        "task": "binary",
        "features": ["x"],
        "target": "y",
        "algorithms": ["Decision tree"],
        "metric": "accuracy",
        "folds": 2,
        "network": {"architecture": "ANN", "layers": [{"units": 8}], "epochs": 3},
    }
    job = path + "/" + c.post(path, json=plan).json()["id"]
    with c.websocket_connect(
        job + "/events", headers={"origin": "http://localhost:3000"}
    ) as ws:
        while True:
            data = ws.receive_json()
            if data["state"] not in ("running", "queued"):
                break
    assert data["state"] == "completed", data["stage"]
    assert data["epochs"][-1]["phase"] == "Development"
    assert len(list(tmp_path.rglob("best.pt"))) == 1
    record = ok(c.get(job))
    assert len(record["results"]) == 3
    assert all("test" not in r for r in record["results"])
    model = next(r for r in record["results"] if r["algorithm"] == "ANN")
    draft = make_preview(
        c,
        base.removesuffix("/datasets") + "/reports",
        version.split("/")[-1],
        [model["id"]],
    )
    assert "neural" in {s["key"] for s in draft["document"]["sections"]}
    assert ok(c.post(job + "/select/" + model["id"]))["selected"] == model["id"]
    url = version + "/predictions/" + model["id"] + "/run"
    row = ok(c.post(url, json={"row": {"x": 7}}))["rows"][0]
    assert abs(sum(row["probabilities"].values()) - 1) < 1e-5
    next(tmp_path.rglob("preprocessing.joblib")).unlink()
    assert c.post(url, json={"row": {"x": 7}}).status_code == 422
    assert c.post(job + "/select/" + model["id"]).status_code == 409
    workspace(c, "someone@example.com")
    assert c.get(job).status_code == 404


def test_lstm_worker(client, tmp_path):
    c = client
    base = workspace(c)
    raw = "t,price\n" + "".join(f"{i},{i * 2 + 1}\n" for i in reversed(range(120)))
    _, version = paths(base, ok(upload(c, base, raw.encode())))
    path = version + "/training"
    plan = {
        "task": "forecast",
        "features": [],
        "time": "t",
        "target": "price",
        "algorithms": [],
        "metric": "RMSE",
        "folds": 2,
        "network": {
            "architecture": "LSTM",
            "window": 5,
            "device": "auto",
            "layers": [{"units": 8, "activation": "Tanh"}],
            "epochs": 2,
        },
    }
    job = path + "/" + c.post(path, json=plan).json()["id"]
    with c.websocket_connect(
        job + "/events", headers={"origin": "http://localhost:3000"}
    ) as ws:
        while True:
            data = ws.receive_json()
            if data["state"] not in ("running", "queued"):
                break
    assert data["state"] == "completed", data["stage"]
    record = ok(c.get(job))
    model = next(r for r in record["results"] if r["algorithm"] == "LSTM")
    report = model["report"]
    assert "RMSE" in report["metrics"]
    times = list(map(int, report["plot"]["times"]))
    assert times == sorted(times) and max(times) < 96
    assert report["params"]["device"] in {"cuda", "cpu"}
    assert "test" not in model
    url = version + "/predictions/" + model["id"] + "/run"
    row = ok(c.post(url, json={"row": {"horizon": 3}}))["rows"][0]
    assert isinstance(row["prediction"], float)


def test_prediction_playground(client, tmp_path):
    import json
    import zipfile

    c = client
    base = workspace(c)
    raw = "x,kind,y\n" + "".join(
        f"{i},{'one' if i % 3 else 'two'},{'yes' if i > 39 else 'no'}\n"
        for i in range(80)
    )
    _, version = paths(base, ok(upload(c, base, raw.encode())))
    training = version + "/training"
    plan = {
        "task": "binary",
        "features": ["kind", "x"],
        "target": "y",
        "algorithms": ["Decision tree"],
        "metric": "accuracy",
        "folds": 2,
    }
    job = training + "/" + c.post(training, json=plan).json()["id"]
    with c.websocket_connect(
        job + "/events", headers={"origin": "http://localhost:3000"}
    ) as ws:
        while True:
            data = ws.receive_json()
            if data["state"] not in ("running", "queued"):
                break
    assert data["state"] == "completed", data
    root = version + "/predictions"
    models = ok(c.get(root))["models"]
    assert len(models) == 2 and all(m["registered"] for m in models)
    path = (
        root + "/" + next(m["id"] for m in models if m["algorithm"] == "Decision tree")
    )
    schema = ok(c.get(path + "/schema"))
    assert [f["name"] for f in schema["fields"]] == ["kind", "x"]
    record = {"x": 12, "kind": "two"}
    result = ok(c.post(path + "/run", json={"row": record}))
    assert result["rows"][0]["prediction"] == "no"
    assert result["rows"][0]["probabilities"]["no"] == 1
    assert c.post(path + "/run", json={"row": {"kind": "one"}}).status_code == 422
    assert (
        c.post(path + "/run", json={"row": {**record, "x": "nan"}}).status_code == 422
    )
    bulk = ok(
        c.post(
            path + "/bulk",
            headers={"x-file-name": "ok.csv"},
            content=b"x,kind\n12,two\n65,one\n",
        )
    )
    assert (
        bulk["rows"][0] == result["rows"][0] and bulk["rows"][1]["prediction"] == "yes"
    )
    assert (
        c.post(
            path + "/bulk", headers={"x-file-name": "bad.joblib"}, content=b"junk"
        ).status_code
        == 415
    )
    history = path + "/history"
    assert len(ok(c.get(history))["items"]) == 2
    saved = history + "/" + bulk["id"]
    assert ok(c.get(saved)) == bulk
    assert "probability.yes" in c.get(saved + "/download").text
    analysis = ok(
        c.post(
            path + "/explain",
            json={"row": record, "updated": {**record, "x": 75}, "feature": "x"},
        )
    )["analysis"]
    assert analysis["changed"] == ["x"] and analysis["scores"] == [1, 0]
    assert analysis["method"].startswith("SHAP"), analysis["method"]
    assert analysis["permutation"] and analysis["partial"]
    reports = base.removesuffix("/datasets") + "/reports"
    draft = make_preview(c, reports, version.split("/")[-1], [path.split("/")[-1]])
    assert {
        "explanations",
        "predictions",
        "experiments",
        "selection",
        "comparison",
    } <= {s["key"] for s in draft["document"]["sections"]}
    with zipfile.ZipFile(io.BytesIO(c.get(path + "/download").content)) as archive:
        assert (
            json.loads(archive.read("metadata.json"))["configuration"]["features"]
            == plan["features"]
        )
        assert json.loads(archive.read("metadata.json"))["preprocessing"]["steps"]
    artifact = next(tmp_path.rglob("model-1.joblib"))
    artifact.write_bytes(b"changed")
    response = c.post(path + "/run", json={"row": record})
    assert response.status_code == 422 and "integrity" in response.text
    workspace(c, "other-user@example.com")
    for url in [root, path + "/schema", saved, saved + "/download", path + "/download"]:
        assert c.get(url).status_code == 404


def test_sql_playground(client, monkeypatch):
    from app.modules.analytics import routes

    c = client
    base = workspace(c)
    raw = b"Product,Revenue,Department,Salary,OrderDate,Sales,Customer,Purchase Value\nA,5,HR,10,2025-01-01,3,Sam,5\nB,2,IT,40,2025-02-01,8,Lee,3\nA,6,HR,20,2025-01-05,4,Lee,4\nB,1,IT,,2025-02-04,1,Sam,1"
    _, v = paths(base, ok(upload(c, base, raw)))
    path = v + "/analytics"
    assert ok(c.get(path))["history"] == []

    def ask(q):
        return ok(c.post(path + "/ask", json={"question": q}))

    ranked = ask("Show the top 10 products by revenue.")
    assert ranked["rows"] == [["A", 11], ["B", 3]] and ranked["chart"]["kind"] == "bar"
    assert ask("Calculate average salary by department.")["rows"] == [
        ["HR", 15],
        ["IT", 40],
    ]
    trend = ask("Show monthly sales trends.")
    assert trend["chart"]["kind"] == "line" and [r[1] for r in trend["rows"]] == [7, 9]
    assert ask("Find customers with the highest purchase value.")["rows"] == [
        ["Lee", 7],
        ["Sam", 6],
    ]
    missing = ask("Count missing values by column.")
    assert missing["rows"] == [[0, 0, 0, 1, 0, 0, 0, 0]]
    sql = {
        "sql": "SELECT product, sum(revenue) AS total FROM dataset WHERE salary IS NOT NULL GROUP BY product ORDER BY total DESC"
    }
    checked = ok(c.post(path + "/validate", json=sql))
    result = ok(c.post(path + "/run", json=checked))
    assert result["rows"] == [["A", 11], ["B", 2]] and "11" in result["summary"]
    item = ok(c.post(path + "/saved", json={**checked, "name": "ranked"}))
    assert ok(c.get(path))["saved"] == [item]
    saved = path + "/saved/" + item["id"]
    history = path + "/history/" + result["id"]
    assert ok(c.get(history)) == result
    assert "A,11" in c.get(history + "/download").text
    for endpoint in ["/run", "/validate"]:
        assert (
            c.post(path + endpoint, json={"sql": "select * from users"}).status_code
            == 422
        )
    assert len(ok(c.get(path))["history"]) == 6
    monkeypatch.setattr(c.app.state.settings, "sql_provider", "ollama")
    calls = []

    def generate(settings, question, columns, previous):
        calls.append(previous)
        return (
            "SELECT count(*) FROM dataset" if len(calls) == 2 else "DELETE FROM dataset"
        )

    monkeypatch.setattr(routes, "ollama", generate)
    corrected = ask("How many rows?")
    assert (
        corrected["attempts"] == 2 and corrected["rows"] == [[4]] and calls[1]["reason"]
    )
    assert c.post(path + "/ask", json={"question": "unsupported"}).status_code == 422
    assert len(calls) == 4
    sibling = new_project(c, "Other")
    _, v2 = paths(sibling, ok(upload(c, sibling, raw)))
    assert c.get(history.replace(v, v2)).status_code == 404
    assert c.delete(saved.replace(v, v2)).status_code == 404
    assert ok(c.delete(saved))["removed"]
    workspace(c, "other@example.com")
    for url in [path, history, history + "/download"]:
        assert c.get(url).status_code == 404
    assert c.post(path + "/run", json=sql).status_code == 404


def test_assistant(client):
    import json

    from app.db.models import AIToolRun, Message

    c = client
    base = workspace(c)
    raw = b"day,Revenue,Label,OrderDate\n" + b"".join(
        f"{i},{i if i else ''},{i % 2},2025-0{1 + i % 2}-01\n".encode()
        for i in range(60)
    )
    _, v = paths(base, ok(upload(c, base, raw)))
    path = v + "/assistant"
    chat = path + "/" + ok(c.post(path, json={"title": "First"}))["id"]
    assert ok(c.patch(chat, json={"title": "Findings"}))["title"] == "Findings"

    def ask(question, expected="complete"):
        response = c.post(chat + "/messages", json={"question": question})
        assert response.status_code == 200
        events = [json.loads(line) for line in response.text.splitlines()]
        assert events[-1]["event"] == expected, events[-1]
        if expected == "complete":
            assert (
                "".join(e["data"] for e in events if e["event"] == "delta")
                == events[-1]["data"]["content"]
            )
        return events[-1]["data"]

    assert (
        ask("What problems exist in my dataset?")["tool"] == "get_data_quality_report"
    )
    assert (
        ask("How should I handle missing values?")["table"]["rows"][0][0] == "Revenue"
    )
    assert ask("Statistics for Revenue")["sources"][0]["key"] == "field1"
    assert "median 30" in ask("And the median?")["content"]
    dist = ask("Plot its distribution")
    assert sum(row[1] for row in dist["table"]["rows"]) == 59
    assert ask("last SQL query result")["status"] == "abstained"
    ok(
        c.post(
            v + "/analytics/run", json={"sql": "SELECT COUNT(*) AS total FROM dataset"}
        )
    )
    assert "total = 60" in ask("last SQL query result")["content"]
    trend = ask("Show monthly revenue trends")
    assert (
        trend["table"]["chart"]["kind"] == "line"
        and trend["table"]["rows"][0][1] == 870
    )
    assert "DATE_TRUNC" in trend["sql"]
    assert ask("Show that as a chart")["table"] == trend["table"]
    assert "dataset" in ask("SELECT * FROM users", "error")
    assert ask("run python code")["status"] == "abstained"
    assert ask("Which model performed best?")["tool"] == "compare_models"
    assert ask("Summarize my complete project")["tool"] == "generate_report"
    draft = ask("Train a model targeting Label")
    assert draft["status"] == "pending" and draft["plan"]["target"] == "Label"
    assert ok(c.get(v + "/training"))["jobs"] == []
    confirm = chat + "/messages/" + draft["id"] + "/confirm"
    assert c.post(confirm, json={"confirm": False}).status_code == 422
    assert c.post(confirm, json={"confirm": 1}).status_code == 422
    jid = ok(c.post(confirm, json={"confirm": True}))["job"]
    assert c.post(confirm, json={"confirm": True}).status_code == 409
    with c.websocket_connect(
        v + "/training/" + jid + "/events", headers={"origin": "http://localhost:3000"}
    ) as ws:
        while True:
            event = ws.receive_json()
            if event["state"] not in ("running", "queued"):
                break
    assert event["state"] == "completed"
    assert len(ask("Which model performed best?")["table"]["rows"]) == 2
    assert ask("Why is my model overfitting?")["tool"] == "get_model_metrics"
    history = ok(c.get(chat))
    assert history["before"] and len(history["messages"]) == 20
    assert (
        ok(c.get(chat, params={"before": history["before"]}))["messages"][0]["role"]
        == "user"
    )
    other = new_project(c, "Elsewhere")
    _, v2 = paths(other, ok(upload(c, other, raw)))
    assert c.get(chat.replace(v, v2)).status_code == 404
    assert (
        c.post(
            chat.replace(v, v2) + "/messages", json={"question": "Summary"}
        ).status_code
        == 404
    )
    _, other_version = paths(
        base, ok(upload(c, base, b"unrelated\n1\n2\n", dataset_id=v.split("/")[-3]))
    )
    assert ok(c.get(other_version + "/assistant"))["items"] == []
    assert c.get(chat.replace(v, other_version)).status_code == 404
    empty = path + "/" + ok(c.post(path, json={"title": "Keep"}))["id"]
    ok(c.delete(chat))
    with Session(c.app.state.engine) as db:
        for model in (Message, AIToolRun):
            assert db.scalar(select(func.count()).select_from(model)) == 0
    workspace(c, "another@example.com")
    for url in [path, chat, empty]:
        assert c.get(url).status_code == 404


def make_preview(c, reports, vid, models):
    import json

    options = ok(c.get(reports))
    spec = {
        "template": "Academic project report",
        "versions": [vid],
        "models": models,
        "sections": list(options["sections"]),
        "title": "Review <script>",
        "summary": "=SUM(1)",
        "ai_summary": True,
    }
    events = [
        json.loads(line)
        for line in c.post(reports + "/preview", json=spec).text.splitlines()
    ]
    assert events[0]["event"] == "progress" and events[-1]["event"] == "complete", (
        events
    )
    return events[-1]["data"]


def test_report_exports(client):
    import nbformat
    from openpyxl import load_workbook

    c = client
    base = workspace(c)
    reports = base.removesuffix("/datasets") + "/reports"
    item = ok(upload(c, base, b"category,score\na,3\nb,\nc,12\nd,8\n"))
    draft = make_preview(c, reports, item["version_id"], [])
    url = reports + "/" + draft["id"]
    assert not ok(c.get(reports))["history"]
    assert "Model comparison" in draft["document"]["skipped"]
    other = new_project(c, "Other").removesuffix("/datasets") + "/reports"
    assert (
        c.post(
            other + "/preview",
            json={
                "title": "x",
                "template": "Executive summary",
                "versions": [item["version_id"]],
                "sections": ["overview"],
            },
        ).status_code
        == 404
    )
    assert c.post(other + "/" + draft["id"] + "/save").status_code == 404
    saved = ok(c.post(url + "/save"))
    assert saved["document"] == draft["document"] and saved["saved"]
    assert ok(c.get(reports))["history"][0]["id"] == draft["id"]
    prefix = url + "/download/"
    html = c.get(prefix + "html").text
    assert "&lt;script&gt;" in html and "AI-generated" in html and "data:image" in html
    assert c.get(prefix + "pdf").content.startswith(b"%PDF")
    assert "category" in c.get(prefix + "csv").text
    book = load_workbook(io.BytesIO(c.get(prefix + "xlsx").content))
    assert book["Visualizations"]._charts
    assert not any(
        cell.data_type == "f" for sheet in book for row in sheet for cell in row
    )
    nbformat.validate(nbformat.reads(c.get(prefix + "ipynb").text, as_version=4))
    c.delete(base + "/" + item["id"])
    assert c.get(url).status_code == 404


def test_project_journey(client):
    """One identity and version chain, from registration through the report."""
    import json
    import time

    c = client
    base = workspace(c)
    raw = "revenue,label\n" + "".join(
        f"{i if i % 20 else ''},{int(i >= 90)}\n" for i in range(120)
    )
    item = ok(upload(c, base, raw.encode()))
    _, v = paths(base, item)
    assert ok(c.post(v + "/profile", json={}))["report"]["missing"] == 6
    root = v + "/preprocessing"
    steps = [{"op": "median", "columns": ["revenue"]}]

    def save(name, **opts):
        return ok(
            c.post(
                root + "/save", json={"name": name, "config": {"steps": steps, **opts}}
            )
        )["recipe"]["id"]

    clean = ok(c.post(root + "/apply/" + save("Explore")))
    _, second = paths(base, clean)
    assert ok(c.post(second + "/profile", json={}))["report"]["missing"] == 0
    assert ok(c.post(second + "/explore", json={}))["automatic"]
    # Predictive transforms must learn from the raw training folds.
    recipe = save("Fold median", mode="predict", target="label")
    training = v + "/training"
    plan = {
        "task": "binary",
        "target": "label",
        "features": ["revenue"],
        "recipe_id": recipe,
        "metric": "accuracy",
        "algorithms": ["Decision tree", "KNN"],
        "folds": 2,
    }

    def train(endpoint, body):
        for _ in range(20):
            response = c.post(endpoint, json=body)
            if response.status_code != 429:
                break
            time.sleep(0.1)
        assert response.status_code == 202, response.text
        url = training + "/" + response.json()["id"]
        with c.websocket_connect(
            url + "/events", headers={"origin": "http://localhost:3000"}
        ) as ws:
            while (state := ws.receive_json())["state"] in ("queued", "running"):
                pass
        assert state["state"] == "completed", state
        return url, ok(c.get(url))

    path, run = train(training, plan)
    assert len(run["results"]) == 3 and all("validation" in m for m in run["results"])
    review, tuned = train(
        path + "/evaluate", {"method": "grid", "tune": ["Decision tree"], "trials": 2}
    )
    assert len(tuned["trials"]) == 2
    mid = next(
        m["id"] for m in tuned["results"] if m["algorithm"] == "Decision tree · tuned"
    )
    assert ok(c.post(review + "/select/" + mid))["selected"] == mid
    _, deep = train(
        training,
        {
            **plan,
            "algorithms": [],
            "network": {"architecture": "ANN", "layers": [{"units": 8}], "epochs": 2},
        },
    )
    neural = next(
        m["id"] for m in deep["results"] if m["algorithm"] == "ANN" and not m["error"]
    )
    from sqlalchemy import event

    reads = []

    def count_models(conn, cursor, sql, params, context, many):
        if "FROM trained_models" in sql:
            reads.append(sql)

    engine = c.app.state.engine
    event.listen(engine, "before_cursor_execute", count_models)
    try:
        jobs = ok(c.get(training))["jobs"]
    finally:
        event.remove(engine, "before_cursor_execute", count_models)
    assert len(reads) == 1
    assert len(jobs) == 3 and all(not j["trials"] for j in jobs)
    assert {m["id"] for j in jobs for m in j["results"]} == {
        m["id"] for j in [run, tuned, deep] for m in j["results"]
    }
    prediction = v + "/predictions/" + mid
    row = {"revenue": 102}
    assert ok(c.post(prediction + "/run", json={"row": row}))["rows"][0][
        "prediction"
    ] in (1, "1")
    assert ok(c.post(prediction + "/explain", json={"row": row, "feature": "revenue"}))[
        "analysis"
    ]["features"]
    result = ok(
        c.post(
            v + "/analytics/ask", json={"question": "Count missing values by column."}
        )
    )
    assert result["rows"] == [[6, 0]]
    chat = v + "/assistant"
    thread = ok(c.post(chat, json={"title": "Quality review"}))
    answer = json.loads(
        c.post(
            chat + "/" + thread["id"] + "/messages",
            json={"question": "What problems exist in my dataset?"},
        ).text.splitlines()[-1]
    )
    assert answer["event"] == "complete" and answer["data"]["sources"]
    reports = base.removesuffix("/datasets") + "/reports"
    draft = make_preview(c, reports, item["version_id"], [mid, neural])
    assert {
        "neural",
        "optimization",
        "predictions",
        "explanations",
        "insights",
        "preprocessing",
    } <= {s["key"] for s in draft["document"]["sections"]}
    url = reports + "/" + draft["id"]
    ok(c.post(url + "/save"))
    assert c.get(url + "/download/pdf").content.startswith(b"%PDF")
