"""Download a reviewed OpenML dataset as a local Parquet file for the Hub."""

import argparse
from pathlib import Path


def export(data_id: int, output: Path):
    from sklearn.datasets import fetch_openml

    if data_id < 1 or output.suffix.lower() != ".parquet" or output.exists():
        raise ValueError("Use a positive dataset ID and a new .parquet filename.")
    bundle = fetch_openml(data_id=data_id, as_frame=True, cache=False)
    frame = bundle.frame
    for column in frame.select_dtypes(include="category"):
        frame[column] = frame[column].astype("string")
    with output.open("xb") as stream:
        frame.to_parquet(stream, index=False)
    print(f"Saved {len(frame)} rows. Upload {output} to the intended private project.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_id", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--license-reviewed",
        action="store_true",
        required=True,
        help="Confirm you may download and use this dataset.",
    )
    args = parser.parse_args()
    export(args.data_id, args.output)


if __name__ == "__main__":
    main()
