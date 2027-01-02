from typing import Literal

import duckdb
from pydantic import BaseModel, Field

from app.core.http import Problem


class Filters(BaseModel, extra="forbid"):
    offset: int = Field(default=0, ge=0, le=250000)
    limit: int = Field(default=25, ge=1, le=100)
    search: str = Field(default="", max_length=200)
    sort: int | None = Field(default=None, ge=0)
    descending: bool = False
    column: int | None = Field(default=None, ge=0)
    op: Literal["contains", "equals", "gt", "lt", "missing"] = "contains"
    value: str = Field(default="", max_length=200)


def preview(path, n, params):
    # Only generated positional aliases enter SQL. Bind filenames and all values.
    cols = [f"c{i}" for i in range(n)]
    if any(i is not None and i >= n for i in (params.column, params.sort)):
        raise Problem(422, "invalid_column", "Column does not exist.")
    predicates = []
    args = [str(path)]
    if params.search:
        predicates.append(
            "("
            + " OR ".join(
                f"contains(lower(cast({c} as varchar)),lower(?))" for c in cols
            )
            + ")"
        )
        args.extend([params.search] * n)
    if params.column is not None:
        c = cols[params.column]
        if params.op == "missing":
            predicates.append(f"{c} IS NULL")
        elif params.value:
            if params.op == "contains":
                predicates.append(f"contains(lower(cast({c} as varchar)),lower(?))")
            else:
                operator = {"equals": "=", "gt": ">", "lt": "<"}[params.op]
                predicates.append(f"{c} {operator} cast_to_type(?,{c})")
            args.append(params.value)
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    order = "seq"
    if params.sort is not None:
        order = (
            cols[params.sort]
            + (" DESC" if params.descending else " ASC")
            + " NULLS LAST, seq"
        )
    source = f" FROM read_parquet(?) AS t({','.join(cols)})"
    # Cap serialized preview cells. Downloads retain complete values.
    projection = ",".join(f"left(cast({c} as varchar),512)" for c in cols)
    try:
        with duckdb.connect(
            config={
                "threads": 1,
                "memory_limit": "512MB",
                "max_temp_directory_size": "0B",
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
            }
        ) as con:
            total = con.execute("SELECT count(*)" + source + where, args).fetchone()[0]
            # Single-thread DuckDB preserves Parquet insertion order for a plain scan.
            # Only compute stable tie breakers when the caller requests a sort.
            page = source + where
            if params.sort is not None:
                page = f" FROM (SELECT *,row_number() OVER () AS seq{source}){where} ORDER BY {order}"
            query = f"SELECT {projection}{page} LIMIT ? OFFSET ?"
            rows = con.execute(query, [*args, params.limit, params.offset]).fetchall()
            return {"total": total, "rows": rows}
    except duckdb.Error as exc:
        raise Problem(
            422, "preview", "Check filter types or narrow your query."
        ) from exc
