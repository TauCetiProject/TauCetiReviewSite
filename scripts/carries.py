#!/usr/bin/env python3
"""The carries the bridges datasets justify for the store's records (evidence-store's `carries`), less those the
site does not take: with `carries.up_to` at `skip` (data/settings.json; scripts/site_data.py, `UP_TO`), a carry
through a structure's bridge (relation `up-to`) is neither written nor counted. evidence-carries.yml runs this in
place of `evidence-store carries`, with the same arguments; the Evidence check verifies what it writes as it does any
carry.

  python3 scripts/carries.py --store evidence --dataset DIR --bridges-dataset DIR [--bridges-dataset DIR …] [--write]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from evidence_core import Dataset
from evidence_core import bridges as br
from evidence_core.store import Store
from evidence_store.cli import local_bridges

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_data import up_to_mode  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def planned(store: Store, now: Dataset, bridges: dict, at: str) -> list[dict]:
    """evidence-store's plan: the carries each bridges dataset justifies, as the store's carrier's."""
    by = {"kind": "bot", "identity": {"kind": "github", "id": store.carrier}}
    return [c for (repo, _), ds in bridges.items() for c in br.plan(store.records, now, ds, repo, by, at)]


def taken(carries: list[dict], mode: str) -> list[dict]:
    """The carries the site takes: all of them, but those through a structure's bridge when ``mode`` is `skip`."""
    return [c for c in carries if mode != "skip" or c.get("relation") != "up-to"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--store", default="evidence")
    p.add_argument("--dataset", required=True, help="the library's dataset, the one the site shows")
    p.add_argument("--bridges-dataset", action="append", required=True, metavar="DIR")
    p.add_argument("--settings", default=str(ROOT / "data" / "settings.json"))
    p.add_argument("--write", action="store_true")
    a = p.parse_args(argv)
    mode = up_to_mode(json.loads(Path(a.settings).read_text(encoding="utf-8")))
    store = Store.load(a.store)
    if store.carrier is None:
        print("error: the store takes no carries: store.json has no `carrier`", file=sys.stderr)
        return 1
    try:
        bridges = local_bridges(store, a.bridges_dataset)
    except (LookupError, RuntimeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    every = planned(store, Dataset.load(a.dataset), bridges, at)
    carries = taken(every, mode)
    for c in carries:
        via = c["via"].get("theorem") or ", ".join(c["via"]["bridges"])
        print(f"{c['target']}  {c['subject']['name']}  {c['relation']}, via {c['via']['repo']}: {via}")
    left = len(every) - len(carries)
    if left:
        print(f"{left} carries through a structure's bridge (up-to) not taken: carries.up_to is {mode}")
    if a.write and carries:
        store.add(carries)
    print(f"{len(carries)} carries" + (" added" if a.write else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
