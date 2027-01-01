"""Single-use, credential-free query process."""

import hashlib
import json
import math
import resource
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .policy import Invalid, compile_sql


def cell(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, int) and abs(value) > 2**53 - 1:
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        raise Invalid("Non-finite result. Check division and numeric ranges.")
    return value


def describe(columns, rows, limited, types):
    if not rows:
        return "No matching rows. Check the filters.", None
    note = f"Showing {'the first ' if limited else ''}{len(rows):,} row(s). "
    numbers = [
        i
        for i, t in enumerate(types)
        if t.startswith(
            (
                "INT",
                "BIGINT",
                "HUGEINT",
                "TINYINT",
                "SMALLINT",
                "DOUBLE",
                "FLOAT",
                "U",
                "DECIMAL",
            )
        )
        and any(type(row[i]) in (int, float) for row in rows)
    ]
    if len(rows) == 1:
        pairs = [
            f"{k} = {str(v)[:100] if v is not None else 'NULL'}"
            for k, v in zip(columns[:5], rows[0][:5], strict=True)
        ]
        chart = (
            {"kind": "metrics", "x": 0, "y": 0}
            if len(numbers) == len(columns) > 1
            else None
        )
        return note + ", ".join(pairs) + ("." if len(columns) <= 5 else " …"), chart
    if not numbers or len(columns) < 2:
        return note + f"First {columns[0]} value is {str(rows[0][0])[:100]}.", None
    y = numbers[-1]
    x = next(
        (i for i in range(len(columns)) if i not in numbers),
        next(i for i in range(len(columns)) if i != y),
    )
    kind = (
        "line"
        if types[x].startswith(("DATE", "TIMESTAMP"))
        else "scatter"
        if x in numbers
        else "bar"
    )
    values = [row for row in rows if type(row[y]) in (float, int)]
    low = min(values, key=lambda row: row[y])
    high = max(values, key=lambda row: row[y])
    return (
        note
        + f"Among displayed rows, {columns[y]} ranges from {low[y]} to {high[y]}. A maximum occurs at {columns[x]} = {str(high[x])[:100]}.",
        {"kind": kind, "x": x, "y": y},
    )


def query(request):
    sql, explanation = compile_sql(request["sql"], request["columns"])
    import duckdb
    import pyarrow.parquet as pq

    path = Path(request["path"])
    if path.is_symlink():
        raise Invalid("Dataset unavailable.")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != request["digest"]:
            raise Invalid("Dataset integrity check failed.")
        stream.seek(0)
        data = pq.ParquetFile(stream).read(use_threads=False)
    if data.column_names != request["columns"] or len(
        {c.lower() for c in data.column_names}
    ) != len(data.column_names):
        raise Invalid("Schema mismatch. Use unique column names ignoring case.")
    config = {
        "enable_external_access": "false",
        "allow_community_extensions": "false",
        "allow_unsigned_extensions": "false",
        "autoload_known_extensions": "false",
        "autoinstall_known_extensions": "false",
        "python_enable_replacements": "false",
        "threads": "1",
        "memory_limit": "256MB",
        "max_temp_directory_size": "0B",
    }
    with duckdb.connect(":memory:", config=config) as conn:
        conn.register("dataset", data)
        conn.execute("SET lock_configuration = true")
        try:
            if request["validate"]:
                conn.execute("EXPLAIN " + sql)
                return {"sql": sql}
            cursor = conn.execute("SELECT * FROM (" + sql + ") AS result LIMIT 1001")
            columns = [d[0] for d in cursor.description]
            types = [str(d[1]) for d in cursor.description]
            if len(columns) > 256:
                raise Invalid("Select at most 256 fields.")
            rows = []
            size = 0
            for _ in range(1000):
                row = cursor.fetchone()
                if row is None:
                    break
                converted = [cell(v) for v in row]
                size += len(json.dumps(converted))
                if size > 1_000_000:
                    raise Invalid("Result exceeds 1 MB. Select fewer fields or rows.")
                rows.append(converted)
            limited = cursor.fetchone() is not None
        except duckdb.Error as exc:
            raise Invalid(
                "DuckDB could not evaluate the query. Check column types, grouping and resource limits."
            ) from exc
    summary, chart = describe(columns, rows, limited, types)
    return {
        "sql": sql,
        "columns": columns,
        "rows": rows,
        "limited": limited,
        "summary": explanation + summary,
        "chart": chart,
    }


def main():
    for key, limit in [
        (resource.RLIMIT_AS, 3 * 1024**3),
        (resource.RLIMIT_CPU, 30),
        (resource.RLIMIT_FSIZE, 0),
        (resource.RLIMIT_CORE, 0),
    ]:
        resource.setrlimit(key, (limit, limit))
    try:
        result = json.dumps(query(json.load(sys.stdin)), allow_nan=False)
        if len(result) > 1_100_000:
            raise Invalid("Reduce the result size.")
        print(result)
    except Invalid as exc:
        print(json.dumps({"error": str(exc)}))
    except Exception:  # noqa: BLE001
        print(
            json.dumps(
                {"error": "Query worker failed. Check data and resource limits."}
            )
        )


if __name__ == "__main__":
    main()
