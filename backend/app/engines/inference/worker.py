import json
import resource
import sys


def main():
    request = json.load(sys.stdin)
    for key, limit in [
        (resource.RLIMIT_CPU, 60),
        (resource.RLIMIT_AS, 6 * 1024**3),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_FSIZE, 8 * 1024**2),
    ]:
        resource.setrlimit(key, (limit, limit))
    from app.engines.tabular.sources import Invalid

    from .runtime import Runtime, csv_rows, validate

    try:
        runtime = Runtime(request)
        mode = request["mode"]
        if mode == "schema":
            response = runtime.schema()
        else:
            rows = csv_rows(request["csv"]) if mode == "bulk" else request["rows"]
            frame = validate(rows, runtime.fields)
            response = {"rows": runtime.records(frame)}
            if mode in ("explain", "what-if"):
                from .explain import explain

                response["analysis"] = explain(
                    runtime, frame, request.get("feature"), request.get("label")
                )
        data = json.dumps(response, allow_nan=False)
        if len(data) > 4_000_000:
            raise Invalid("Result exceeds 4 MB. Use a smaller batch.")
        print(data)
    except Invalid as exc:
        print(json.dumps({"error": str(exc)}))
    except Exception:  # noqa: BLE001 - keep data and worker internals private
        print(
            json.dumps(
                {
                    "error": "Check CSV structure, missing values, fitted feature types and model compatibility."
                }
            )
        )


if __name__ == "__main__":
    main()
