"""One input per process. Bound CPU, address space and output before importing readers."""

import json
import resource
import sys
from pathlib import Path

from app.engines.tabular.generate import sample, synthetic
from app.engines.tabular.sources import MAX_BYTES, Invalid, headers, read_upload, shape


def convert(folder, kind, options):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    pa.set_cpu_count(1)
    if kind == "eda":
        from app.engines.eda.worker import execute as explore

        return explore(folder / "data.parquet", options)
    if kind == "profile":
        from app.engines.tabular.profiling import analyze

        table = pq.ParquetFile(folder / "data.parquet").read(use_threads=False)
        return analyze(table)
    if kind in {"suggest", "preview", "clean"}:
        from app.engines.preprocessing.worker import execute

        table = execute(options["path"], kind, options)
        if kind != "clean":
            return table
        options = options["lineage"]
    elif kind == "sample":
        table = sample(options["sample"])
    elif kind == "synthetic":
        table = synthetic(options)
    else:
        table = read_upload(folder / "original", kind, options)
    if isinstance(table, dict):
        return table
    shape(table.num_rows, table.num_columns)
    headers(table.column_names)
    if table.nbytes > MAX_BYTES:
        raise Invalid("Decoded data exceeds 256 MiB.")
    columns = []
    arrays = []
    for i, col in enumerate(table.columns):
        if pa.types.is_dictionary(col.type):
            col = pc.dictionary_decode(col)
        typ = col.type
        if len(str(typ)) > 100:
            raise Invalid("Unsupported column type.")
        if pa.types.is_floating(typ) and pc.any(pc.is_nan(col)).as_py():
            col = pc.if_else(pc.is_nan(col), pa.scalar(None, type=typ), col)
        arrays.append(col)
        if pa.types.is_string(typ) or pa.types.is_large_string(typ):
            if (pc.max(pc.binary_length(col)).as_py() or 0) > 65536:
                raise Invalid("Text cells must not exceed 64 KiB.")
        elif not any(
            test(typ)
            for test in (
                pa.types.is_integer,
                pa.types.is_floating,
                pa.types.is_boolean,
                pa.types.is_decimal,
                pa.types.is_date,
                pa.types.is_timestamp,
                pa.types.is_time,
                pa.types.is_null,
            )
        ):
            raise Invalid(
                "Only flat text, numeric, boolean and date/time values are supported."
            )
        if pa.types.is_floating(typ) and pc.any(pc.invert(pc.is_finite(col))).as_py():
            raise Invalid("Replace infinite values with nulls before importing.")
        columns.append(
            {
                "name": table.column_names[i],
                "dtype": str(typ),
                "position": i,
                "null_count": col.null_count,
            }
        )
    # Discard untrusted file metadata; preserve the inferred scalar types.
    clean = pa.Table.from_arrays(arrays, names=table.column_names)
    if clean.nbytes > MAX_BYTES:
        raise Invalid("Expanded data exceeds 256 MiB.")
    clean.validate(full=True)
    pq.write_table(
        clean, folder / "data.parquet", compression="zstd", row_group_size=32768
    )
    return {"columns": columns, "rows": table.num_rows, "options": options}


def main():
    for key, limit in [
        (resource.RLIMIT_CPU, 18),
        (resource.RLIMIT_AS, 3 * 1024**3),
        (resource.RLIMIT_FSIZE, MAX_BYTES),
        (resource.RLIMIT_CORE, 0),
    ]:
        resource.setrlimit(key, (limit, limit))
    data = json.load(sys.stdin)
    try:
        result = convert(Path(data["folder"]), data["kind"], data["options"])
    except Invalid as exc:
        result = {"error": str(exc)}
    except (MemoryError, OverflowError):
        result = {"error": "Input exceeds parser resource limits."}
    except Exception:  # noqa: BLE001 - never return parser traces or uploaded content
        result = {
            "error": "Cannot parse this source. Check the format, headers and consistent column types."
        }
    if data["kind"] == "eda" and result.get("error", "").startswith("Cannot parse"):
        result = {"error": "Check the selected data types, filters and sample sizes."}
    if data["kind"] == "profile" and "error" in result:
        result = {"error": "Could not profile the stored dataset within local limits."}
    if data["kind"] in {"suggest", "preview", "clean"} and result.get(
        "error", ""
    ).startswith("Cannot parse"):
        result = {
            "error": "Check compatible feature types, class counts, remaining nulls and step order."
        }
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
