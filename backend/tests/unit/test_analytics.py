import hashlib
import json
import subprocess

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.core.http import Problem
from app.engines.analytics.policy import Invalid, compile_sql
from app.engines.analytics.worker import query
from app.modules.analytics import routes
from app.modules.analytics.generation import ollama


@pytest.mark.parametrize(
    "sql",
    [
        "delete from dataset",
        "copy dataset to 'out.csv'",
        "select x from dataset; select x from dataset",
        "select x from dataset join dataset using(x)",
        "select x from dataset union select x from dataset",
        "select * from main.dataset",
        "select * from information_schema.tables",
        "select * from read_csv('file')",
        "select * from 'file.parquet'",
        "select current_setting('threads') from dataset",
        "select * from duckdb_tables()",
        "select (select x from dataset) from dataset",
        "select x from dataset limit 1001",
        "select unnest([1,2]) from dataset",
        "select y from dataset",
        "load httpfs",
        "install httpfs",
        "attach 'file'",
        "select x from dataset where exists(select 1)",
        "select * from dataset offset 1",
        "select * from dataset order by random()",
        "select x from dataset, dataset",
        "with t as (select * from dataset) select * from t",
    ],
)
def test_non_analytical_sql_rejected(sql):
    with pytest.raises(Invalid):
        compile_sql(sql, ["x"])


def test_quoted_fields_and_result_limit(tmp_path):
    path = tmp_path / "data.parquet"
    key = 'odd "name";'
    pq.write_table(pa.table({key: list(range(1100))}), path)
    req = {
        "path": str(path),
        "columns": [key],
        "digest": hashlib.sha256(path.read_bytes()).hexdigest(),
        "sql": 'SELECT "odd ""name"";" FROM dataset ORDER BY 1',
        "validate": False,
    }
    result = query(req)
    assert result["limited"] and len(result["rows"]) == 1000
    with pytest.raises(Invalid, match="integrity"):
        query({**req, "digest": "changed"})
    with pytest.raises(Invalid, match="1 MB"):
        query({**req, "sql": "select '" + ("x" * 1100) + "' from dataset"})


def test_timeout(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("worker", 2)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(Problem) as err:
        routes.execute(
            (type("Settings", (), {"sql_timeout_seconds": 2}), None, None, {}),
            "SELECT * FROM dataset",
        )
    assert err.value.status == 408


def test_ollama_contract(monkeypatch):
    import http.client
    from types import SimpleNamespace

    settings = SimpleNamespace(
        ollama_origin="http://localhost:11434", ollama_model="local"
    )

    class Provider:
        status = 200

        def __init__(self, host, port, timeout):
            assert (host, port) == ("localhost", 11434)

        def request(self, verb, path, body, headers):
            assert path == "/api/generate" and verb == "POST"
            data = json.loads(body)
            assert data["model"] == "local" and json.loads(data["prompt"])[
                "schema"
            ] == [{"name": "x"}]

        def getresponse(self):
            return self

        def read(self, n):
            return json.dumps(
                {"response": json.dumps({"sql": "SELECT x FROM dataset"})}
            ).encode()

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", Provider)
    assert ollama(settings, "show x", [{"name": "x"}]) == "SELECT x FROM dataset"
