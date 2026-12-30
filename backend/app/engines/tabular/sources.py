"""Input readers used only in the bounded ingestion subprocess."""

import csv
import io
import json
import sqlite3
from contextlib import closing
from zipfile import ZipFile

MAX_ROWS = 250_000
MAX_COLUMNS = 256
MAX_CELLS = 5_000_000
MAX_BYTES = 256 * 1024**2


class Invalid(ValueError):
    """Safe to show to the uploader."""


def shape(rows, cols):
    if (
        not 1 <= rows <= MAX_ROWS
        or not 1 <= cols <= MAX_COLUMNS
        or rows * cols > MAX_CELLS
    ):
        raise Invalid(
            "Use a nonempty table with up to 250,000 rows, 256 columns and 5 million cells."
        )


def headers(values):
    names = [str(x) if x is not None else "" for x in values]
    if any(not n.strip() or len(n) > 255 or not n.isprintable() for n in names) or len(
        {n.casefold() for n in names}
    ) != len(names):
        raise Invalid("Use unique, nonempty column names up to 255 characters.")
    return names


def text_file(path):
    from charset_normalizer import from_bytes

    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        try:
            return raw.decode("utf-8-sig"), "utf-8"
        except UnicodeDecodeError:
            guess = from_bytes(raw[:131072]).best()
            encoding = guess.encoding if guess and len(raw) > 256 else "cp1252"
    return raw.decode(encoding), encoding


def delimited(path, options):
    import pyarrow.csv as reader

    text, encoding = text_file(path)
    if (
        "\x00" in text
        or not text.strip()
        or text.lstrip().startswith(("{", "[{", "<!DOCTYPE", "<html"))
    ):
        raise Invalid("Expected a text CSV file with a header.")
    try:
        delimiter = csv.Sniffer().sniff(text[:65536], delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","
    head = next(csv.reader(io.StringIO(text), delimiter=delimiter, strict=True))
    if len(head) > MAX_COLUMNS:
        raise Invalid("Too many CSV columns.")
    headers(head)
    if len(head) == 1 and any(sep in text.splitlines()[0] for sep in ",;\t|"):
        raise Invalid("Cannot detect a consistent CSV delimiter.")
    options.update(encoding=encoding, delimiter=delimiter)
    return reader.read_csv(
        io.BytesIO(text.encode()),
        read_options=reader.ReadOptions(use_threads=False),
        parse_options=reader.ParseOptions(delimiter=delimiter, newlines_in_values=True),
        convert_options=reader.ConvertOptions(
            strings_can_be_null=True, null_values=[""]
        ),
    )


def records(path, options):
    import pyarrow as pa

    text, options["encoding"] = text_file(path)

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise Invalid("Duplicate JSON field names.")
        return obj

    data = json.loads(text, object_pairs_hook=unique)
    if isinstance(data, list) and all(isinstance(r, dict) for r in data):
        names = list(dict.fromkeys(k for r in data for k in r))
        shape(len(data), len(names))
        data = {k: [row.get(k) for row in data] for k in names}
    if not isinstance(data, dict) or not all(
        isinstance(v, list) for v in data.values()
    ):
        raise Invalid(
            "Provide a JSON array of flat records or an object of column arrays."
        )
    return pa.table(data)


def rows_to_table(names, rows):
    import pyarrow as pa

    names = headers(names)
    columns = [[] for _ in names]
    for n, row in enumerate(rows, 1):
        shape(n, len(names))
        if len(row) > len(names):
            raise Invalid("A row has more values than the header.")
        for i, col in enumerate(columns):
            col.append(row[i] if i < len(row) else None)
    return pa.Table.from_arrays([pa.array(col) for col in columns], names=names)


def choices(names, selected):
    if (
        not names
        or len(names) > 200
        or any(len(n) > 255 or not n.isprintable() for n in names)
    ):
        raise Invalid("Expected 1 to 200 readable sheets or ordinary tables.")
    if selected is None:
        return {"choices": names}
    if selected not in names:
        raise Invalid("Select a listed sheet or table.")
    return None


def workbook(path, selected):
    from openpyxl import load_workbook

    with ZipFile(path) as archive:
        parts = archive.infolist()
        if (
            len(parts) > 2000
            or sum(p.file_size for p in parts) > MAX_BYTES
            or any(p.filename.lower().endswith("vbaproject.bin") for p in parts)
        ):
            raise Invalid("Workbook exceeds expansion limits or contains macros.")
    with (
        path.open("rb") as source,
        closing(
            load_workbook(source, read_only=True, data_only=True, keep_links=False)
        ) as book,
    ):
        listing = choices([s.title for s in book.worksheets], selected)
        if listing:
            return listing
        sheet = book[selected]
        sheet.reset_dimensions()
        rows = sheet.iter_rows(values_only=True)
        return rows_to_table(next(rows), rows)


def sqlite_table(path, selected):
    with path.open("rb") as source:
        if source.read(16) != b"SQLite format 3\x00":
            raise Invalid("Invalid SQLite file.")
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * 1024**2)
        names = [
            r[1]
            for r in db.execute("PRAGMA main.table_list")
            if r[0] == "main"
            and r[2] == "table"
            and not r[1].lower().startswith("sqlite_")
        ]
        listing = choices(sorted(names), selected)
        if listing:
            return listing

        def authorize(action, table, _column, schema, _trigger):
            if action == sqlite3.SQLITE_SELECT or (
                action == sqlite3.SQLITE_READ and schema == "main" and table == selected
            ):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        db.set_authorizer(authorize)
        identifier = selected.replace('"', '""')
        result = db.execute(f'SELECT * FROM main."{identifier}" LIMIT {MAX_ROWS + 1}')
        return rows_to_table([d[0] for d in result.description], result)


def parquet(path):
    import pyarrow.parquet as pq

    with pq.ParquetFile(
        path, thrift_string_size_limit=8_000_000, thrift_container_size_limit=100_000
    ) as source:
        meta = source.metadata
        shape(meta.num_rows, meta.num_columns)
        if (
            sum(meta.row_group(i).total_byte_size for i in range(meta.num_row_groups))
            > MAX_BYTES
        ):
            raise Invalid("Parquet expands beyond 256 MiB.")
        return source.read(use_threads=False)


def read_upload(path, kind, options):
    if kind == "csv":
        return delimited(path, options)
    if kind == "json":
        return records(path, options)
    if kind == "xlsx":
        return workbook(path, options.get("selection"))
    if kind == "sqlite":
        return sqlite_table(path, options.get("selection"))
    if kind == "parquet":
        return parquet(path)
    raise Invalid("Unsupported format.")
