#!/usr/bin/env python3
"""What each `example` of the library refers to in its statement, as Lean itself resolved it: read from the `.ilean`
files of a built library, and written beside the dataset as `example-references.jsonl`.

  python3 scripts/example_references.py --source CHECKOUT --root TauCeti --out DATASET/example-references.jsonl
                                        [--ilean CHECKOUT/.lake/build/lib/lean] [--commit SHA]

An `example` has no name, so the dataset (S2) has none of them; the site's build reads them from the sources
(scripts/examples.py) and must say which declarations each one's statement names. From the text alone it finds
92.5% of them (measured at 9f054df51455). Lean knows them all: when it compiles a module it writes, in the module's
`.ilean` file, every name of the source with the constant it elaborated to and where it stands. Those files exist
only where the library is built, which is the Dataset job; this runs there, after the extraction and apart from it,
and the build prefers what it wrote (scripts/site_data.py, `Site.examples`), keeping the text for an example it
has no line for.

The file is JSON lines, and no part of the extractor's dataset (the spec `ltb-dataset/2` knows nothing of it; the
build asks for it by name and does without it). Its first line says what it is:

  {"spec": "tauceti-example-references/1", "commit": …, "root": "TauCeti", "files": …, "examples": …,
   "without": …, "stale": …}

`files` the files with examples that were read, `without` those with no `.ilean` file, `stale` those whose `.ilean`
is not of this source (`fresh`) or not in the form known here. Then one line for each example of a file that was read:

  {"path": "TauCeti/Foo.lean", "line": 12, "end": 14, "refs": ["TauCeti.Foo.bar", …]}

`line` and `end` are the first and last line of its statement, from 1 (the word `example` up to what starts its
proof: `examples.Example.lines`), and `refs` the constants of the library's own modules that Lean recorded inside
that range, each once, in the order they come: declarations, and also constructors, fields and private names, as
Lean names them. An example whose statement names none has an empty list, which is not the same as no line.

It reads one file at a time and holds nothing between them. It never fails the job it runs in: without `.ilean`
files, or on any error, it writes no file, says why in a warning, and exits 0.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import examples  # noqa: E402

SPEC = "tauceti-example-references/1"
NAME = "example-references.jsonl"


def offsets(text: str):
    """A function from a position as Lean gives it (line from 0, column in UTF-16 code units) to an index in
    ``text``."""
    lines = text.split("\n")
    starts = [0]
    for ln in lines:
        starts.append(starts[-1] + len(ln) + 1)

    def at(line: int, column: int) -> int:
        if line >= len(lines):
            return len(text)
        ln, units, i = lines[line], 0, 0
        while i < len(ln) and units < column:
            units += 2 if ord(ln[i]) > 0xFFFF else 1
            i += 1
        return starts[line] + i
    return at


def fresh(ilean: dict, text: str, at) -> bool:
    """Whether an `.ilean` file is of this source: the name of (nearly) every declaration it lists stands where it
    says. A module the cache had from an earlier revision, and that did not build since, would not pass."""
    seen = good = 0
    for name, r in (ilean.get("decls") or {}).items():
        last = name.rsplit(".", 1)[-1].strip("«»")
        if len(r) < 8 or not last or last[0].isdigit() or last.startswith(("_", "inst", "term")):
            continue  # a name Lean made up: an instance's, a notation's
        seen += 1
        # the name as its declaration writes it: `bar`, `Foo.bar`, `_root_.Foo.bar`
        written = text[at(r[4], r[5]):at(r[6], r[7])].removeprefix("_root_.")
        good += bool(written) and (name == written or name.endswith("." + written) or written.strip("«»") == last)
        if seen >= 200:
            break
    return seen == 0 or good >= 0.9 * seen


def usages(ilean: dict, root: str, at) -> list[tuple[int, int, str]]:
    """The places of a module's source where a constant of the library's own modules is named, as (start, stop,
    constant), in order."""
    out, refs = [], ilean.get("references") or []
    for k in range(0, len(refs) - 1, 2):
        key, value = refs[k], refs[k + 1]
        if not (isinstance(key, list) and len(key) == 3 and key[0] == 0 and isinstance(value, dict)):
            continue  # a local variable, or a form of this file that is not known here
        module = key[1] or ""
        if not (module == root or module.startswith(root + ".")):
            continue
        for u in value.get("usages") or []:
            out.append((at(u[0], u[1]), at(u[2], u[3]), key[2]))
    return sorted(out)


def of_file(path: str, text: str, ilean: dict, root: str) -> list[dict] | None:
    """The lines of one file: each of its examples with what its statement refers to. None when the `.ilean` is
    not of this file as it is (`fresh`), or not in the form known here: its references a list that alternates a
    key, `[0, module, constant]` for a constant, with its usages. Another form (Lean has had others) would read as
    no reference at all, and an example with none is not what such a file says."""
    at = offsets(text)
    listed = ilean.get("references") if isinstance(ilean, dict) else None
    module = path[:-len(".lean")].replace("/", ".")
    if not isinstance(listed, list) or ilean.get("module") != module or not isinstance(ilean.get("decls"), dict) \
            or not all(isinstance(k, list) and len(k) == 3 and isinstance(k[0], int) for k in listed[::2]) \
            or not all(isinstance(v, dict) for v in listed[1::2]) or not fresh(ilean, text, at):
        return None
    found, _ = examples.read(path, text)
    used = usages(ilean, root, at)
    rows = []
    for ex, _, _ in found:
        a, b = ex.span
        refs = dict.fromkeys(const for start, stop, const in used if a <= start and stop <= b)
        rows.append({"path": path, "line": ex.lines[0], "end": ex.lines[1], "refs": list(refs)})
    return rows


def write(source: Path, root: str, ilean_dir: Path, out: Path, commit: str = "") -> dict:
    """Write the file, and say what was read. Raises when there is nothing to read it from."""
    files = sorted(p for p in (source / root).rglob("*.lean")) + ([source / f"{root}.lean"] if (source / f"{root}.lean").exists() else [])
    counted = {"files": 0, "examples": 0, "without": 0, "stale": 0}
    part = out.with_name(out.name + ".part")
    with part.open("w", encoding="utf-8") as f:
        f.write(" " * 400 + "\n")  # the first line, written last
        for p in files:
            raw = p.read_bytes()
            if b"example" not in raw:
                continue
            rel = p.relative_to(source).as_posix()
            text = raw.decode("utf-8", errors="replace")
            if not examples.read(rel, text)[0]:
                continue
            file = ilean_dir / Path(rel).with_suffix(".ilean")
            if not file.exists():
                counted["without"] += 1
                continue
            try:
                rows = of_file(rel, text, json.loads(file.read_bytes()), root)
            except ValueError:  # not JSON: a file cut short
                rows = None
            if rows is None:
                counted["stale"] += 1
                continue
            counted["files"] += 1
            counted["examples"] += len(rows)
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    if not counted["files"]:
        part.unlink()
        raise FileNotFoundError(f"no .ilean file of a file with examples under {ilean_dir} "
                                f"({counted['without']} without one, {counted['stale']} not of this source)")
    head = json.dumps({"spec": SPEC, "commit": commit, "root": root, **counted}, separators=(",", ":"))
    with part.open("r+", encoding="utf-8") as f:
        f.write(head.ljust(400)[:400])
    os.replace(part, out)
    return counted


def load(dataset: Path, commit: str = "") -> tuple[dict[tuple[str, int], tuple[int, list[str]]], dict] | None:
    """The file of a dataset, as (path, first line of the statement) → (its last line, what it refers to), with its
    first line; None when the dataset has none, or it is of another commit or another form."""
    file = Path(dataset) / NAME
    if not file.exists():
        return None
    out: dict[tuple[str, int], tuple[int, list[str]]] = {}
    with file.open(encoding="utf-8") as f:
        try:
            head = json.loads(f.readline())
        except ValueError:
            return None
        # of this commit: the same, or one a shortened form of the other
        theirs = head.get("commit") or ""
        if head.get("spec") != SPEC or (commit and theirs and not (commit.startswith(theirs) or theirs.startswith(commit))):
            return None
        for line in f:
            if line.strip():
                r = json.loads(line)
                out[(r["path"], r["line"])] = (r["end"], r["refs"])
    return out, head


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="example_references.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--root", required=True)
    p.add_argument("--ilean", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--commit", default="")
    a = p.parse_args(argv)
    started = time.time()
    try:
        counted = write(a.source, a.root, a.ilean or a.source / ".lake" / "build" / "lib" / "lean", a.out, a.commit)
    except Exception as e:  # noqa: BLE001: this must not stop the dataset
        for left in (a.out, a.out.with_name(a.out.name + ".part")):
            left.unlink(missing_ok=True)
        print(f"::warning::the examples' references were not written ({type(e).__name__}: {e}): the site resolves "
              f"them from the text", file=sys.stderr)
        return 0
    try:
        import resource
        peak = f", {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB at its peak"
    except ImportError:
        peak = ""
    print(json.dumps({**counted, "seconds": round(time.time() - started, 1)}) + peak)
    if counted["without"] or counted["stale"]:
        print(f"::warning::{counted['without']} files with examples have no .ilean file and {counted['stale']} have one "
              f"that is not of this source: the site resolves their examples from the text", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
