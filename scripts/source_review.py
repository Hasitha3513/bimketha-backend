"""Print review locations from tracked application code, never matched text."""

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path

MARKER = re.compile(
    r"\b(?:demo|demonstration|sample|fixture|synthetic)\w*|@example\.|TEST-|sandbox_clearing",
    re.IGNORECASE,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frontend", type=Path)
    args = parser.parse_args()
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["Repository", "File", "Marker lines", "Disposition"])
    for repo, folder, root in (
        ("frontend", args.frontend, "src"),
        ("backend", Path.cwd(), "app"),
    ):
        names = subprocess.check_output(
            ["git", "ls-files", "-z", root], cwd=folder, text=True
        )
        if not names:
            raise SystemExit("Expected tracked application sources")
        for name in names.split("\0"):
            path = folder / name
            if (
                path.suffix not in (".py", ".ts", ".tsx", ".js", ".cjs")
                or path.is_symlink()
            ):
                continue
            lines = [
                str(i)
                for i, line in enumerate(
                    path.read_text(encoding="utf-8").splitlines(), 1
                )
                if MARKER.search(line)
            ]
            if lines:
                out.writerow([repo, name, " ".join(lines), "Review only"])


if __name__ == "__main__":
    main()
