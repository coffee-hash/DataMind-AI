"""Compile a small SQL dialect. No untrusted SQL fragments reach DuckDB."""

import re

import sqlglot
from sqlglot import exp


class Invalid(ValueError):
    pass


def quoted(name):
    if not name or len(name) > 512 or "\x00" in name:
        raise Invalid("Invalid identifier.")
    return '"' + name.replace('"', '""') + '"'


def only(node, *keys):
    if any(k not in keys and v not in (None, False, []) for k, v in node.args.items()):
        raise Invalid(f"Unsupported {node.key} modifier.")


BINARY = {
    exp.Add: "+",
    exp.Sub: "-",
    exp.Mul: "*",
    exp.Div: "/",
    exp.EQ: "=",
    exp.NEQ: "<>",
    exp.GT: ">",
    exp.GTE: ">=",
    exp.LT: "<",
    exp.LTE: "<=",
    exp.And: "AND",
    exp.Or: "OR",
    exp.Is: "IS",
    exp.Like: "LIKE",
    exp.ILike: "ILIKE",
}
FUNCTIONS = {
    exp.Sum: "SUM",
    exp.Avg: "AVG",
    exp.Min: "MIN",
    exp.Max: "MAX",
    exp.Count: "COUNT",
    exp.Lower: "LOWER",
    exp.Upper: "UPPER",
    exp.Abs: "ABS",
    exp.Median: "MEDIAN",
}


def render(n, names):
    t = type(n)
    if t is exp.Column and type(n.this) is exp.Identifier:
        only(n, "this")
        if n.name.lower() not in names:
            raise Invalid("Unknown column. Use a name from the schema explorer.")
        return quoted(n.name)
    if t is exp.Literal:
        if n.is_string:
            return "'" + n.this.replace("'", "''") + "'"
        if re.fullmatch(r"[0-9]{1,30}(?:\.[0-9]{1,20})?", n.this):
            return n.this
    if t is exp.Null:
        return "NULL"
    if t is exp.Boolean:
        return "TRUE" if n.this else "FALSE"
    if t is exp.Star:
        only(n)
        return "*"
    if t is exp.Paren:
        only(n, "this")
        return render(n.this, names)
    if t in (exp.Not, exp.Neg):
        only(n, "this")
        return ("NOT (" if t is exp.Not else "-(") + render(n.this, names) + ")"
    if t in BINARY:
        only(n, "this", "expression", *(["typed", "safe"] if t is exp.Div else []))
        return f"({render(n.this, names)} {BINARY[t]} {render(n.expression, names)})"
    if t in FUNCTIONS:
        only(n, "this", "big_int")
        arg = n.this
        prefix = ""
        if t is exp.Count and type(arg) is exp.Distinct:
            only(arg, "expressions")
            if len(arg.expressions) != 1:
                raise Invalid("Use one distinct field.")
            prefix = "DISTINCT "
            arg = arg.expressions[0]
        return FUNCTIONS[t] + "(" + prefix + render(arg, names) + ")"
    if t in (exp.Cast, exp.TryCast):
        only(n, "this", "to", "safe")
        target = n.args["to"].sql(dialect="duckdb")
        if target in {"DATE", "TIMESTAMP", "DOUBLE", "BIGINT", "TEXT", "VARCHAR"}:
            return (
                "TRY_CAST" if t is exp.TryCast else "CAST"
            ) + f"({render(n.this, names)} AS {target})"
    if t is exp.TimestampTrunc:
        only(n, "unit", "this")
        unit = n.args["unit"].name.upper()
        if unit in {"YEAR", "QUARTER", "MONTH", "WEEK", "DAY", "HOUR"}:
            return f"DATE_TRUNC('{unit}', {render(n.this, names)})"
    raise Invalid(
        "Unsupported expression. Use columns, aggregates, comparisons, arithmetic or DATE_TRUNC."
    )


def explain_query(q):
    """Describe the operations, independently of the provider's claims."""
    steps = []
    if q.args.get("where"):
        steps.append("filters input rows")
    if q.args.get("group"):
        steps.append("groups matching rows")
    if any(type(e) is exp.TimestampTrunc for e in q.walk()):
        steps.append("rounds timestamps down to the requested time interval")
    metrics = {
        exp.Sum: "sums",
        exp.Avg: "averages",
        exp.Count: "counts",
        exp.Median: "medians",
        exp.Max: "maxima",
        exp.Min: "minima",
    }
    found = list(
        dict.fromkeys(metrics[type(e)] for e in q.walk() if type(e) in metrics)
    )
    if found:
        steps.append("calculates " + ", ".join(found))
    if q.args.get("having"):
        steps.append("filters aggregate results")
    if q.args.get("distinct"):
        steps.append("removes duplicate results")
    if q.args.get("order"):
        first = q.args["order"].expressions[0]
        direction = "descending" if first.args.get("desc") else "ascending"
        steps.append(f"sorts by the first ordering key in {direction} order")
    if q.args.get("limit"):
        steps.append(f"returns up to {q.args['limit'].expression.this} rows")
    text = (
        "This query "
        + (" and then ".join(steps) if steps else "projects the selected fields")
        + ". "
    )
    if any(type(e) is exp.Count and type(e.this) is not exp.Star for e in q.walk()):
        text += "COUNT on a field excludes nulls. "
    return text


def compile_sql(sql, columns):
    if not sql or len(sql) > 24000 or "\x00" in sql:
        raise Invalid("Provide one SELECT up to 24,000 characters.")
    try:
        trees = sqlglot.parse(sql, read="duckdb")
        if len(trees) != 1 or type(trees[0]) is not exp.Select:
            raise Invalid("Only one SELECT statement is allowed.")
        q = trees[0]
        if any(i >= 4096 or n.depth > 40 for i, n in enumerate(q.walk())):
            raise Invalid("Simplify this query.")
        only(
            q,
            "expressions",
            "from_",
            "where",
            "group",
            "having",
            "order",
            "limit",
            "distinct",
        )
        source = q.args.get("from_")
        if (
            type(source) is not exp.From
            or type(source.this) is not exp.Table
            or type(source.this.this) is not exp.Identifier
            or source.this.name.lower() != "dataset"
        ):
            raise Invalid("Select only from dataset.")
        only(source, "this")
        only(source.this, "this")
        names = {name.lower() for name in columns}
        aliases = set()
        fields = []
        for item in q.expressions:
            if type(item) is exp.Alias:
                only(item, "this", "alias")
                alias = item.alias
                aliases.add(alias.lower())
                fields.append(render(item.this, names) + " AS " + quoted(alias))
            else:
                fields.append(render(item, names))
        if not 1 <= len(fields) <= 256:
            raise Invalid("Select between 1 and 256 fields.")
        distinct = q.args.get("distinct")
        if distinct:
            only(distinct)
        parts = [
            "SELECT " + ("DISTINCT " if distinct else "") + ", ".join(fields),
            "FROM dataset",
        ]
        for key, keyword in [
            ("where", "WHERE"),
            ("group", "GROUP BY"),
            ("having", "HAVING"),
            ("order", "ORDER BY"),
        ]:
            clause = q.args.get(key)
            if clause is None:
                continue
            if key in ("where", "having"):
                only(clause, "this")
                body = render(clause.this, names if key == "where" else names | aliases)
            else:
                only(clause, "expressions")
                terms = []
                for term in clause.expressions:
                    if key == "order":
                        only(term, "this", "desc", "nulls_first")
                        value = render(term.this, names | aliases)
                        value += " DESC" if term.args.get("desc") else " ASC"
                        value += (
                            " NULLS FIRST"
                            if term.args.get("nulls_first")
                            else " NULLS LAST"
                        )
                    else:
                        value = render(term, names | aliases)
                    terms.append(value)
                body = ", ".join(terms)
            parts.append(keyword + " " + body)
        limit = q.args.get("limit")
        if limit:
            only(limit, "expression")
            if (
                type(limit.expression) is not exp.Literal
                or not limit.expression.is_int
                or not 1 <= int(limit.expression.this) <= 1000
            ):
                raise Invalid("LIMIT must be between 1 and 1,000.")
            parts.append("LIMIT " + str(int(limit.expression.this)))
        return "\n".join(parts), explain_query(q)
    except Invalid:
        raise
    except (
        sqlglot.errors.SqlglotError,
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        RecursionError,
        IndexError,
    ) as exc:
        raise Invalid("Check SQL syntax, identifiers and nesting.") from exc
