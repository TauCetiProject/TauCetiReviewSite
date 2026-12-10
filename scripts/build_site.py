#!/usr/bin/env python3
"""Build the site in _site/: the front end (web/) and the data its pages read (scripts/site_data.py).

  python3 scripts/build_site.py --dataset DIR --source CHECKOUT [--store evidence] [--imports DIR] [--roadmaps DIR]
                                [--out _site] [--budget-mb 950]

`--imports` is where `evidence-store fetch-imports` fetched the stores this one imports. The build
fails when the site is larger than its budget: GitHub Pages serves at most 1 GB; and when the dataset is
hashed by another hasher than the one the store's records are keyed by (`hasher` in data/settings.json):
the site then stays as it was last published.
"""
from __future__ import annotations

import argparse
import gzip
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_settings  # noqa: E402
import site_data  # noqa: E402


class SiteTooLarge(RuntimeError):
    pass


#: The files the build gzips (`write_packed`), as paths under data/ (a directory ends with `/`): meta.json lists them
#: (`packed`), and web/data.js asks for each at `<path>.gz`.
PACKED = ("m/", "u/", "nodes/", "names/", "search.json", "titles.json", "examples/")


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_packed(path: Path, data) -> Path:
    """A file the site publishes gzipped, at `<path>.gz` (web/data.js asks for it there and unpacks it): GitHub Pages
    serves at most 1 GB. Built from the dataset of 5b5d5152e4ad (2026-11-24) with the library's module files (data/m/)
    as plain JSON, the site was 1145 MB, 693 MB of it those files; gzipped they are 170 MB, and the site 622 MB. The
    files of the modules outside the library (data/u/, 42 MB plain on 2026-11-20) are a quarter of that gzipped.

    On 2026-12-07 it was at its budget again (949.7 MB at 361a4daea5a0, the last build that passed; 955 to 958 MB from
    the next pin on): data/nodes/ 418 MB, data/names/ 62 MB, titles.json 51 MB and search.json 41 MB of it were plain
    JSON. Those are packed too (`PACKED`): gzipped, measured on that build, they are 69, 17, 11 and 5 MB, 103 MB of
    572, and the site about 480 MB. It had grown about 24 MB a day the week before.

    Other readers fetch a file by its URL: mathlib-quality's scripts/review_site.py reads a declaration's names/ and
    nodes/ rows, its records, signature and lines from data/m/<n>.json, and the signatures of what it rests on outside
    the library from data/u/<n>.json. It reads the packed file because its `get` asks for `<path>.gz` when `<path>` is
    not there; a reader that asks only for `<path>` answers 404, as that helper did for three hours on 2026-11-20 when
    data/m/ was first packed, and the website's copy of the app (TauCetiProject/TauCetiWebsite, review/web/data.js)
    did on 2026-11-24. The standard reviews (standard/) stay plain JSON, as AI agents read them by their address
    (AI-REVIEWS.md, the page's copy instructions); so do meta.json and the rest. The gzip carries no time, so the same
    data gives the same file."""
    path = path.with_name(path.name + ".gz")
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    return path


def build(dataset: Path, store: Path, out: Path, settings: dict, source: Path | None = None,
          imports: Path | None = None, web: Path = ROOT / "web", budget_mb: int = 950,
          cap: int = site_data.CAP, roadmaps: Path | None = None, suggestions: Path | None = None) -> dict:
    started = time.time()
    site = site_data.Site(site_data.load(dataset, store, imports, source, settings, roadmaps, suggestions), cap=cap)
    if out.exists():
        shutil.rmtree(out)
    if web.exists():
        shutil.copytree(web, out)
    data = out / "data"
    for k, rows in site.node_shards():
        write_packed(data / "nodes" / f"{k}.json", rows)
    for k, rows in site.name_shards().items():
        write_packed(data / "names" / f"{k}.json", rows)
    for k, reviews in site.standard_shards().items():
        write(data / "standard" / f"{k}.json", reviews)
    # The library's examples, by the declaration each tests (scripts/examples.py): a family of its own, which a page
    # from before it does not ask for.
    for k, shard in site.example_shards():
        write_packed(data / "examples" / f"{k}.json", shard)
    # The roadmaps' tagged Checks, each with the examples that carry its tag: plain JSON, as readers fetch it by its
    # address; written only when the build was given a checkout of the roadmaps.
    checks = site.checks_file()
    if checks:
        write(data / "checks.json", checks)
    for mi in range(site.project_modules):
        write_packed(data / "m" / f"{mi}.json", site.module_file(mi))
    for mi in range(site.project_modules, len(site.modules)):
        write_packed(data / "u" / f"{mi}.json", site.outside_module_file(mi))
    write(data / "modules.json", site.modules)
    names, titles = site.search()
    write_packed(data / "search.json", names)
    write_packed(data / "titles.json", titles)
    write(data / "named.json", site.named_rows())
    write(data / "upstream.json", site.upstream())
    write(data / "activity.json", site.activity())
    write(data / "reviewed.json", site.reviewed_rows())
    counts = site.counts()
    write(data / "meta.json", {**site.meta(counts), "packed": list(PACKED)})
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    if size > budget_mb * 2 ** 20:
        raise SiteTooLarge(f"the site is {size / 2 ** 20:.0f} MB, over its budget of {budget_mb} MB")
    return {**counts, "examplesSkipped": site.examples()[1]["skipped"], "megabytes": round(size / 2 ** 20, 1),
            "seconds": round(time.time() - started)}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="build_site.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", required=True, type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--store", type=Path, default=ROOT / "evidence")
    p.add_argument("--imports", type=Path)
    p.add_argument("--roadmaps", type=Path, help="a checkout of TauCetiProject/TauCetiRoadmap, for its tagged Checks")
    p.add_argument("--out", type=Path, default=ROOT / "_site")
    p.add_argument("--budget-mb", type=int, default=950)
    a = p.parse_args(argv)
    try:
        result = build(a.dataset, a.store, a.out, load_settings(), a.source, a.imports, budget_mb=a.budget_mb,
                       roadmaps=a.roadmaps, suggestions=ROOT / "data" / "check-suggestions.jsonl")
    except (SiteTooLarge, site_data.HasherMismatch) as e:
        print(f"::error::{e}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
