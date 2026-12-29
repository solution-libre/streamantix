"""Convert a compressed Subs2Vec CSV file to binary Word2Vec format."""

import argparse
import bz2
import csv
import pathlib
import tempfile

import numpy as np


def convert(source: pathlib.Path, destination: pathlib.Path) -> tuple[int, int]:
    """Convert a Subs2Vec CSV, excluding keys containing whitespace.

    Args:
        source: Compressed CSV with a word column followed by vector columns.
        destination: Binary Word2Vec output file.

    Returns:
        The numbers of vectors written and whitespace-containing keys skipped.

    Raises:
        ValueError: If the input contains malformed rows, duplicate keys,
            non-finite vectors, or no usable vectors.
    """
    count = skipped = 0
    seen: set[str] = set()
    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must be different files")
    with bz2.open(source, "rt", encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows, [])
        if len(header) < 2 or header[0] != "word":
            raise ValueError("Expected a word column followed by vector columns")
        dimension = len(header) - 1
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
            temporary_path = pathlib.Path(output.name)
        try:
            with temporary_path.open("wb") as output:
                output.write(f"{0:20d} {dimension}\n".encode("ascii"))
                for line_number, row in enumerate(rows, start=2):
                    if len(row) != dimension + 1 or not row[0]:
                        raise ValueError(f"Malformed row {line_number}")
                    word = row[0]
                    if any(character.isspace() for character in word):
                        skipped += 1
                        continue
                    if word in seen:
                        raise ValueError(f"Duplicate word on row {line_number}: {word!r}")
                    vector = np.asarray(row[1:], dtype="<f4")
                    if not np.isfinite(vector).all():
                        raise ValueError(f"Non-finite vector on row {line_number}")
                    seen.add(word)
                    output.write(word.encode("utf-8") + b" " + vector.tobytes() + b"\n")
                    count += 1
                if not count:
                    raise ValueError("No usable vectors in input")
                output.seek(0)
                output.write(f"{count:20d} {dimension}\n".encode("ascii"))
            temporary_path.replace(destination)
        finally:
            temporary_path.unlink(missing_ok=True)
    return count, skipped


def main() -> None:
    """Convert the CSV file specified on the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=pathlib.Path)
    parser.add_argument("destination", type=pathlib.Path)
    args = parser.parse_args()
    count, skipped = convert(args.source, args.destination)
    print(f"Converted {count} vectors; skipped {skipped} whitespace-containing keys.")


if __name__ == "__main__":
    main()
