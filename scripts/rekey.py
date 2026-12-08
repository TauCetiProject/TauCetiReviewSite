#!/usr/bin/env python3
"""Re-key the store's records under a new hasher: the move of 2026-12 from `ltb-meaning/1` and `ltb-local/3` to
`ltb-meaning/2`, `ltb-local/4` and `ltb-defaults/1` (S1 version 3, which trust-extract writes from 0.15.0). Run by
hand from a checkout, never by a workflow; its result is a pull request that a maintainer merges.

  python3 scripts/rekey.py --pair OLD NEW [--pair OLD NEW ...] [--store evidence] [--dry-run] [--report FILE]
                           [--ids-out FILE] [--settings data/settings.json]
  python3 scripts/rekey.py translate --ids FILE [--reverse] [--dry-run] PATH...

Why. A key names the hasher it was taken with, and keys of two hashers are incomparable (S1): against a dataset of
the new rule, every record of the store would read `incomparable`, and apply to nothing. The new rule erases the
tactics that fill arguments by default (`autoParam T tac` is `T`), so that a Lean update which rewrites `String`
no longer makes stale every declaration resting on a structure with a default proof (LeanTrustBuilders/design,
meaning-hash.md §11). The maintainer moved LeanTrustBuilders' own stores by re-keying each record at its own commit
(LeanMachineLearning/LML-evidence#2); this does the same, from datasets of the commits it is given.

How. A pair is two datasets of one commit: OLD under the store's hasher (the extractor of 0.13), NEW under the new
one. A record keyed by OLD's hasher is re-keyed by the first pair against whose OLD dataset it is current or renamed
(evidence-core's own `classify`): the pairs of the record's own commit first, then the others in the order given.
Current or renamed there means that the declaration meant at that commit exactly what it meant when the record was
made (its whole meaning closure is the same), so the hashes NEW gives the same node are those the new rule gives it at
the record's own commit: nothing is guessed. The record keeps its name, module, package, commit, toolchain and aspect;
its `hasher` and `hashes` become NEW's (meaning, local and defaults), and `migration` says so: `from` (kept when the
record has one, else the old meaning hasher, as LML-evidence#2 wrote it), `hashes_from` (the pair's commit, when it is
not the record's own; evidence-core's `key_commit` reads it), and `rekeyed`, the key it had (hasher, hashes and any
earlier `hashes_from`), kept for whoever checks the move or undoes it.

A record that no pair re-keys keeps its key: at every pair's commit it was stale, stale underneath, orphaned or
unavailable under the old rule, so its key under the new rule cannot be read off a dataset of that commit. It reads
`incomparable` against a dataset of the new rule, and applies to nothing, as it applied to nothing before. A dataset
of the new rule at its own commit, given as another pair, re-keys it on a later run.

Ids. Records are never rewritten but when a store moves to a new version (S3, "Compatibility"): this is such a move,
and evidence-core's `store-check`, which the Evidence check workflow runs, fails on the change by design. A re-keyed
record gets the id of its new content; every record that names it (`target`, `links.supersedes`,
`links.replies_to`) is changed to name the new id, and gets a new id in turn. `--ids-out` writes the map, old id to
new, which `translate` applies to files outside the store that name records (the answerer's state, the fixer's);
`--reverse` applies it backwards, for a move undone.

Lines of records that do not change are kept byte for byte; a changed record is written where it was, as the store
writes records (keys sorted). A run that writes also sets `hasher` in the settings to NEW's: the hasher the site's
build expects of its dataset (scripts/site_data.py). Run again, it changes nothing: a record keyed by the new hasher is
left alone, and one that no pair re-keyed is not re-keyed by the same pairs. With `--dry-run` nothing is written; the
report says what would be.

Exit 0, or 1 when a pair is refused (two commits, or the same hasher on both sides, or NEW's hasher not the same in
every pair) or a record would be invalid or collide with another.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, SETTINGS, load_settings, save_settings  # noqa: E402

from evidence_core import records as rec  # noqa: E402
from evidence_core.dataset import Dataset  # noqa: E402
from evidence_core.status import APPLIES, classify  # noqa: E402

#: The hashes a key holds, and so the hashers it names.
KEYS = ("meaning", "local", "defaults")
#: The fields by which a record names another (S3).
LINKS = ("supersedes", "replies_to")
ID = re.compile(r"\b[0-9a-f]{16}\b")


class Refused(Exception):
    pass


def hasher_of(ds: Dataset) -> tuple[str, str]:
    return ds.hasher.get("meaning", ""), ds.hasher.get("local", "")


def key_hasher(subject: dict) -> tuple[str, str]:
    h = subject.get("hasher") or {}
    return h.get("meaning", ""), h.get("local", "")


def load_pairs(paths: list[tuple[str, str]], load=Dataset.load) -> list[tuple[Dataset, Dataset]]:
    """The pairs, checked: OLD and NEW of one commit, under two hashers, the same in every pair."""
    pairs = [(load(o), load(n)) for o, n in paths]
    if not pairs:
        raise Refused("no pair given")
    olds, news = {hasher_of(o) for o, _ in pairs}, {hasher_of(n) for _, n in pairs}
    for old, new in pairs:
        if old.commit != new.commit:
            raise Refused(f"{old.root} is of {old.commit[:12]} and {new.root} of {new.commit[:12]}: a pair is one commit")
        if hasher_of(old) == hasher_of(new):
            raise Refused(f"{old.root} and {new.root} are both under {hasher_of(old)[0]}: nothing to re-key")
    if len(olds) > 1 or len(news) > 1:
        raise Refused(f"the pairs mix hashers: old {sorted(olds)}, new {sorted(news)}")
    if olds & news:
        raise Refused("a hasher is old in one pair and new in another")
    return pairs


def read_store(store: Path) -> list[tuple[Path, list[str], list[dict | None]]]:
    """Each records file of the store, `*.jsonl` under it (S3): its lines, and each line's record (None for a blank
    line)."""
    out = []
    for path in sorted(store.rglob("*.jsonl")):
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        out.append((path, lines, [json.loads(line) if line.strip() else None for line in lines]))
    return out


def new_key(record: dict, pairs: list[tuple[Dataset, Dataset]]) -> tuple[dict, str, str] | None:
    """The record's subject under the new hasher, the commit of the pair it came from and the old status there; None
    when no pair re-keys it."""
    subject = record["subject"]
    own = rec.key_commit(record)
    for old, new in sorted(pairs, key=lambda p: p[0].commit != own):
        s = classify(subject, old)
        if s.state not in APPLIES or s.decl is None or s.decl.name not in new.by_name:
            continue
        d = new.by_name[s.decl.name]
        out = dict(subject)
        out["hasher"] = {k: new.hasher[k] for k in KEYS if new.hasher.get(k)}
        out["hashes"] = {k: v for k, v in (("meaning", d.meaning), ("local", d.local), ("defaults", d.defaults)) if v}
        return out, old.commit, s.state
    return None


def migrated(record: dict, subject: dict, commit: str) -> dict:
    """The record with its new key, and `migration` saying where it came from."""
    was = record.get("migration") or {}
    old = record["subject"]
    rekeyed = {"hasher": old.get("hasher") or {}, "hashes": old.get("hashes") or {}}
    if was.get("hashes_from"):
        rekeyed["hashes_from"] = was["hashes_from"]
    m = {k: v for k, v in was.items() if k != "hashes_from"}
    m.setdefault("from", (old.get("hasher") or {}).get("meaning", ""))
    if commit != subject.get("commit"):
        m["hashes_from"] = commit
    m["rekeyed"] = rekeyed
    out = dict(record)
    out["subject"], out["migration"] = subject, m
    return out


def refs(record: dict) -> list[str]:
    links = record.get("links") or {}
    return [x for x in [record.get("target"), *(links.get(k) for k in LINKS)] if isinstance(x, str)]


def relinked(record: dict, ids: dict[str, str]) -> dict:
    out = dict(record)
    if isinstance(out.get("target"), str) and out["target"] in ids:
        out["target"] = ids[out["target"]]
    if out.get("links"):
        out["links"] = {k: ids.get(v, v) if isinstance(v, str) else v for k, v in out["links"].items()}
    return out


def plan(records: list[dict], pairs: list[tuple[Dataset, Dataset]]) -> tuple[dict[str, dict], dict[str, str], Counter]:
    """What changes: each changed record's new content (by its old id), the id map, and the counts of the report."""
    old_h, new_h = hasher_of(pairs[0][0]), hasher_of(pairs[0][1])
    by_id: dict[str, dict] = {}
    for r in records:
        by_id.setdefault(r["id"], r)
    counts: Counter = Counter()
    rekeyed: dict[str, dict] = {}
    for rid, r in by_id.items():
        subject = r.get("subject")
        if not subject:
            counts[(r["kind"], "no subject")] += 1
            continue
        h = key_hasher(subject)
        if h == new_h:
            counts[(r["kind"], "keyed already")] += 1
            continue
        if h != old_h:
            counts[(r["kind"], f"another hasher ({h[0] or 'none'})")] += 1
            continue
        found = new_key(r, pairs)
        if found is None:
            last = classify(subject, pairs[-1][0]).state
            counts[(r["kind"], f"kept: {last} at {pairs[-1][0].commit[:12]}")] += 1
            continue
        subject2, commit, state = found
        rekeyed[rid] = migrated(r, subject2, commit)
        counts[(r["kind"], f"re-keyed: {state} at {commit[:12]}")] += 1
    # New ids, targets first: a record's id is that of its content, which names its targets' new ids.
    ids: dict[str, str] = {}
    changed: dict[str, dict] = {}
    done: set[str] = set()

    def visit(rid: str, path: tuple[str, ...] = ()) -> None:
        if rid in done or rid not in by_id:
            return
        if rid in path:
            raise Refused(f"records name each other in a cycle: {' -> '.join(path + (rid,))}")
        for t in refs(by_id[rid]):
            visit(t, path + (rid,))
        r = rekeyed.get(rid, by_id[rid])
        r = relinked(r, ids)
        if r != by_id[rid]:
            r = rec.with_id(r)
            ids[rid] = r["id"]
            changed[rid] = r
        done.add(rid)

    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
    for rid in by_id:
        visit(rid)
    counts[("all", "ids changed")] = len(ids)
    counts[("all", "ids changed only for a link")] = len(set(ids) - set(rekeyed))
    return changed, ids, counts


def check(records: list[dict], changed: dict[str, dict]) -> list[str]:
    """What would be wrong with the store after the change: a changed record invalid where it was valid, or two
    different records under one id."""
    errs = []
    by_id = {r["id"]: r for r in records}
    for rid, r in changed.items():
        before = set(rec.validate(by_id[rid]))
        for e in rec.validate(r):
            if e not in before:
                errs.append(f"record {rid} -> {r['id']}: {e}")
    final: dict[str, str] = {}
    for r in records:
        new = changed.get(r["id"], r)
        text = rec.canonical(new)
        if final.setdefault(new["id"], text) != text:
            errs.append(f"two records would have the id {new['id']}")
    return errs


def write_store(files, changed: dict[str, dict]) -> int:
    """Rewrites the changed records in their files, where they were; returns how many lines changed."""
    n = 0
    for path, lines, parsed in files:
        out, touched = [], False
        for line, r in zip(lines, parsed):
            if r is not None and r["id"] in changed:
                end = "\n" if line.endswith("\n") else ""
                out.append(json.dumps(changed[r["id"]], ensure_ascii=False, sort_keys=True) + end)
                touched, n = True, n + 1
            else:
                out.append(line)
        if touched:
            atomic_write(path, "".join(out))
    return n


def atomic_write(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def after(records: list[dict], changed: dict[str, dict], ds: Dataset) -> Counter:
    """The status of every record with a subject, after the change, against ``ds`` (the NEW of the last pair)."""
    out: Counter = Counter()
    seen = set()
    for r in records:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        r = changed.get(r["id"], r)
        if r.get("subject"):
            out[(r["kind"], classify(r["subject"], ds).state)] += 1
    return out


def report(counts: Counter, status: Counter, pairs, written: int | None) -> str:
    lines = ["Re-keying under " + "/".join(hasher_of(pairs[0][1])) + ", from " + "/".join(hasher_of(pairs[0][0])),
             "Pairs: " + ", ".join(p[0].commit[:12] for p in pairs), ""]
    lines.append("What each record with a subject gets, by kind:")
    for (kind, what), n in sorted(counts.items()):
        if kind != "all":
            lines.append(f"  {kind:10} {what}: {n}")
    lines += ["", f"Ids changed: {counts[('all', 'ids changed')]} "
                  f"({counts[('all', 'ids changed only for a link')]} only because a record they name changed)", ""]
    lines.append(f"Afterwards, against {pairs[-1][1].commit[:12]} under the new rule:")
    for (kind, state), n in sorted(status.items()):
        lines.append(f"  {kind:10} {state}: {n}")
    lines += ["", "Dry run: nothing written." if written is None else f"Written: {written} lines changed."]
    return "\n".join(lines) + "\n"


def run(store: Path, pair_paths: list[tuple[str, str]], dry_run: bool, report_path: Path | None,
        ids_out: Path | None, settings_path: Path | None, load=Dataset.load) -> int:
    try:
        pairs = load_pairs(pair_paths, load)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    files = read_store(store)
    records = [r for _, _, parsed in files for r in parsed if r is not None]
    try:
        changed, ids, counts = plan(records, pairs)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    errs = check(records, changed)
    if errs:
        print("refused: the store would not be valid:\n  " + "\n  ".join(errs[:50]), file=sys.stderr)
        return 1
    written = None
    if not dry_run:
        written = write_store(files, changed)
        if ids_out:
            ids_out.parent.mkdir(parents=True, exist_ok=True)
            ids_out.write_text(json.dumps(dict(sorted(ids.items())), indent=1) + "\n", encoding="utf-8")
        if settings_path and changed:
            s = load_settings(settings_path)
            s["hasher"] = {"meaning": hasher_of(pairs[0][1])[0], "local": hasher_of(pairs[0][1])[1]}
            save_settings(s, settings_path)
    text = report(counts, after(records, changed, pairs[-1][1]), pairs, written)
    if report_path:
        report_path.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def translate(ids_path: Path, paths: list[Path], dry_run: bool, reverse: bool = False) -> int:
    """Rewrites, in each file, every record id the map names (a 16-hex-digit word) to its new id (to its old one,
    `reverse`)."""
    ids = json.loads(ids_path.read_text(encoding="utf-8"))
    if reverse:
        ids = {v: k for k, v in ids.items()}
    for p in paths:
        text = p.read_text(encoding="utf-8")
        n = Counter()

        def sub(m):
            if m.group(0) in ids:
                n["replaced"] += 1
                return ids[m.group(0)]
            return m.group(0)
        out = ID.sub(sub, text)
        print(f"{p}: {n['replaced']} ids {'would be ' if dry_run else ''}replaced")
        if out != text and not dry_run:
            atomic_write(p, out)
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["translate"]:
        ap = argparse.ArgumentParser(prog="rekey.py translate")
        ap.add_argument("--ids", required=True, type=Path)
        ap.add_argument("--reverse", action="store_true")
        ap.add_argument("--dry-run", action="store_true")
        ap.add_argument("paths", nargs="+", type=Path)
        a = ap.parse_args(argv[1:])
        return translate(a.ids, a.paths, a.dry_run, a.reverse)
    ap = argparse.ArgumentParser(prog="rekey.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pair", nargs=2, action="append", required=True, metavar=("OLD", "NEW"))
    ap.add_argument("--store", type=Path, default=ROOT / "evidence")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=Path)
    ap.add_argument("--ids-out", type=Path)
    ap.add_argument("--settings", type=Path, default=SETTINGS)
    a = ap.parse_args(argv)
    return run(a.store, [tuple(p) for p in a.pair], a.dry_run, a.report, a.ids_out, a.settings)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
