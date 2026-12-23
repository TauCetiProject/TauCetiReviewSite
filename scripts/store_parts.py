"""The store's record files kept well below the size GitHub refuses.

evidence-core's `Store.add` appends every record of a month to one file, `records/2026-12.jsonl`, and GitHub refuses a
push with a file over 100 MB: on 2026-12-23 December's reached it, and no intake could push. So once a month's file
would pass `LIMIT`, its next records go to `2026-12.part002.jsonl`, then `2026-12.part003.jsonl`, and so on. No line
already written moves. Every reader takes each `*.jsonl` file of the store in the order of the names, in which a
month's first file comes before its parts and its parts are in order.

Whatever adds records to the store calls `install` first: intake, and through `scripts/evidence_intake.py` any other
command of evidence-store (evidence-carries.yml runs `carries` so), and `scripts/voyager.py`.
"""
from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path

from evidence_core.store import Store

#: The size in bytes a record file stays within, a single longer record aside; GitHub warns of a file above 50 MiB.
LIMIT = 50_000_000
#: evidence-core's own.
_add = Store.add


def current(records: Path, month: str) -> tuple[Path, int]:
    """The file of `month` that is being added to, the last of its parts, and that part's number."""
    parts = sorted(records.glob(f"{month}.part[0-9][0-9][0-9].jsonl"))
    return (parts[-1], int(parts[-1].stem[-3:])) if parts else (records / f"{month}.jsonl", 1)


def append(records: Path, month: str, line: bytes) -> None:
    """Appends a line to the month's current file, or to its next part when that file has no room for it."""
    path, part = current(records, month)
    size = path.stat().st_size if path.exists() else 0
    if size and size + len(line) > LIMIT:
        path = records / f"{month}.part{part + 1:03d}.jsonl"
    with path.open("ab") as f:
        f.write(line)


def add(self: Store, records: list[dict]) -> list[dict]:
    """`Store.add`, by parts: evidence-core's own checks the records and writes them in an empty directory, a file a
    month, and each line it wrote goes to its month's current part, those before a record it refuses too."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            return _add(replace(self, root=Path(tmp)), records)  # with this store's own list of records, which it extends
        finally:
            to = self.root / "records"
            to.mkdir(parents=True, exist_ok=True)
            for written in sorted((Path(tmp) / "records").glob("*.jsonl")):
                with written.open("rb") as f:
                    for line in f:
                        append(to, written.stem, line)


def install() -> None:
    """Puts `add` in the place of evidence-core's, for every store of this run."""
    Store.add = add
