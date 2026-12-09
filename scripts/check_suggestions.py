"""Suggestions of which roadmap Check an example is, for the Checks that no tag ties: made by a model, shown as
suggestions for a reviewer to confirm, never as fact.

Of the roadmaps' Checks 98.6% have no tag (scripts/roadmap_checks.py), and nothing but their words ties an example
of the library to them. This module lays out the question (`Roadmaps.candidates`, `shortlist`): for an example with
no tie by tag, the Checks of the roadmap targets of the declarations its statement tests, which are the sections of
those declarations' roadmaps (the dataset's facet `roadmap`) that name them, or the whole README when no section
names them or the sections have no Checks; never another roadmap's; and of those the eight nearest in words. A
model is then asked which of the eight, if any, states what the example proves (`question`, `SCHEMA`); a second
model, of another maker, is asked to confirm or reject each answer that is confident enough. Neither is asked by
the site's build or by any workflow: `refresh` is run by hand, from a machine with the two command-line tools, and
writes its answers to data/check-suggestions.jsonl, which the build reads (`load`, `Site.suggestions`).

An answer is kept with what it was an answer about: the example's file and the hash of its statement, and the
Check's README and the hash of its text. The build shows it only while both are still there, so a suggestion
drops out when the example or the Check is rewritten, and comes back only when someone runs `refresh` again.

Nothing here writes a tie by tag, and no suggestion is ever counted as one: a Check with a suggestion stays
"missing".

  python3 scripts/check_suggestions.py refresh --dataset DIR --source CHECKOUT --roadmaps CHECKOUT
                                       [--limit N] [--jobs 6] [--budget USD] [--no-second]
  python3 scripts/check_suggestions.py stats
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roadmap_checks  # noqa: E402
from common import ROOT  # noqa: E402

SPEC = "tauceti-check-suggestions/1"
FILE = ROOT / "data" / "check-suggestions.jsonl"
#: The model asked, and the one asked to confirm; how many Checks an example is shown, and how many examples a
#: question holds.
MODEL, SECOND = "claude-haiku-5-5", "gpt-6-astra"
SHORTLIST, BATCH, SECOND_BATCH = 8, 5, 20
#: The least confidence (of 100) at which a suggestion is shown; see `data/check-suggestions.md` for how it was set.
THRESHOLD = 70
TEXT_CAP = 600
NAME = re.compile(r"`([A-Za-z_][\w'.]*)`")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9_']+|[^\x00-\x7f]")


def digest(text: str) -> str:
    """The hash an example's statement or a Check's text is known by: of its words, however they are spaced."""
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:16]


def untagged(text: str) -> str:
    """A Check's or a docstring's text without the tags in it, which no one is to match by here."""
    return re.sub(r"\*\*?[A-Za-z_][\w.']*\*\*?", " ", text)


def words(text: str) -> Counter:
    return Counter(w for w in WORD.findall(text.lower()) if len(w) > 1 or ord(w[0]) > 127)


class Readme:
    """One roadmap's README: its Checks, tagged or not, each as (line, heading, the heading's line, text), and for
    each heading the names its section writes in backquotes."""

    def __init__(self, rel: str, text: str):
        self.rel = rel
        self.items = [(line, heading, hline, item) for heading, hline, line, item in roadmap_checks.items(text)]
        self.named: dict[int, set[str]] = {}
        hline = 0
        for i, ln in enumerate(text.split("\n"), 1):
            h = roadmap_checks.HEADING.match(ln)
            if h and not re.search(r"\b[Cc]hecks?\b", h.group(2)):
                hline = i
            for name in NAME.findall(ln):
                self.named.setdefault(hline, set()).add(name)

    def sections_naming(self, decl: str) -> set[int]:
        """The headings whose sections name a declaration: in full, or by its last components (two at least, or
        its whole name less the library's root)."""
        parts = decl.split(".")
        forms = {".".join(parts[k:]) for k in range(len(parts) - 1)} if len(parts) > 1 else {decl}
        return {h for h, names in self.named.items() if names & forms}


class Roadmaps:
    """The roadmaps of a checkout, by the name the dataset's facet `roadmap` gives a declaration's."""

    def __init__(self, root: Path):
        self.root, self._readmes = Path(root), {}
        self.commit = roadmap_checks.commit_of(self.root)

    def readme(self, roadmap: str) -> Readme | None:
        if roadmap not in self._readmes:
            rel = next((r for r in (f"TauCetiRoadmap/{roadmap}/README.md", f"Completed/{roadmap}/README.md")
                        if (self.root / r).exists()), None)
            self._readmes[roadmap] = Readme(rel, (self.root / rel).read_text(encoding="utf-8", errors="replace")) \
                if rel else None
        return self._readmes[roadmap]

    def candidates(self, tested: dict[str, str]) -> list[dict]:
        """The Checks an example may be, given the declarations its statement tests with each one's roadmap: those
        under the headings that name one of them; where a roadmap's README names none under a heading that has
        Checks, all of that README's. Each as its `readme`, `line`, `target` (the heading), `target_line`, `text`."""
        out, seen = [], set()
        by_roadmap: dict[str, list[str]] = {}
        for decl, roadmap in tested.items():
            by_roadmap.setdefault(roadmap, []).append(decl)
        for roadmap, decls in sorted(by_roadmap.items()):
            readme = self.readme(roadmap)
            if readme is None:
                continue
            sections = set().union(*(readme.sections_naming(d) for d in decls))
            items = [it for it in readme.items if it[2] in sections] or readme.items
            for line, heading, hline, text in items:
                if (readme.rel, line) not in seen:
                    seen.add((readme.rel, line))
                    out.append({"readme": readme.rel, "roadmap": roadmap, "line": line, "target": heading,
                                "target_line": hline, "text": text})
        return out


def shortlist(statement: str, doc: str, candidates: list[dict], k: int = SHORTLIST) -> list[dict]:
    """The ``k`` candidates nearest the example in words: each word they share counts by how rare it is among the
    candidates, and a long Check is not favoured for its length."""
    if len(candidates) <= k:
        return list(candidates)
    docs = [words(untagged(c["text"])) for c in candidates]
    df = Counter(w for d in docs for w in d)
    q, n = words(untagged(doc) + " " + statement), len(candidates)

    def score(d: Counter) -> float:
        return sum(min(q[w], d[w]) * math.log(1 + n / df[w]) ** 2 for w in q if w in d) / math.sqrt(1 + sum(d.values()))
    order = sorted(range(n), key=lambda i: (-score(docs[i]), i))
    return [candidates[i] for i in order[:k]]


SYSTEM = """You match Lean 4 examples from a mathematics library to the prose "Checks" of a mathematical roadmap.
A Check is a sanity check stated in words: a computed value, a degenerate case, an agreement with another notion,
or a non-example. An example IS a Check when it proves the same mathematical fact the Check states: the same
objects, the same values, the same hypotheses, possibly more general or with the objects spelled out in Lean.
It is NOT that Check when it only concerns the same definitions, proves a different value or case, proves a
weaker or unrelated statement, or when you cannot tell. Most examples are no Check at all: answer -1 then.
For each item answer with: choice, the number of the one candidate the example is, or -1 for none; confidence,
from 0 to 100, how sure you are that the choice (or -1) is right; reason, one short sentence."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answers"], "properties": {"answers": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["item", "choice", "confidence", "reason"],
                               "properties": {"item": {"type": "integer"}, "choice": {"type": "integer"},
                                              "confidence": {"type": "integer"}, "reason": {"type": "string"}}}}}}


def question(batch: list[dict]) -> str:
    """The question for a batch of examples, each with its shortlist: its statement, its docstring without tags,
    and the candidates, numbered from 0."""
    out = []
    for k, it in enumerate(batch):
        out.append(f"### Item {k}\nEXAMPLE (Lean):\n{it['statement'][:1500]}\nDOCSTRING: {untagged(it['doc']).strip() or '(none)'}\nCANDIDATE CHECKS:")
        for j, c in enumerate(it["shortlist"]):
            out.append(f"  [{j}] (section: {c['target'][:70]}) {untagged(c['text'])[:TEXT_CAP]}")
        out.append("")
    return "\n".join(out) + f"\nAnswer for every item, 0 to {len(batch) - 1}."


def ask_claude(batch: list[dict], model: str = MODEL, budget: float = 0.5, timeout: int = 600) -> tuple[list[dict], float]:
    """Ask the first model about a batch: headless, with no tools, its answer held to `SCHEMA`. Returns the answers
    in the batch's order and what the call cost in US dollars."""
    cmd = ["claude", "-p", "--model", model, "--permission-mode", "dontAsk", "--safe-mode", "--restricted",
           "--no-session-persistence",
           "--system-prompt", SYSTEM, "--json-schema", json.dumps(SCHEMA), "--max-budget-usd", str(budget),
           "--output-format", "json", "--tools", ""]
    p = subprocess.run(cmd, input=question(batch), capture_output=True, text=True, timeout=timeout,
                       cwd=os.environ.get("TMPDIR", "/tmp"))
    raw = json.loads(p.stdout)
    raw = raw[-1] if isinstance(raw, list) else raw
    answer = raw.get("structured_output")
    if p.returncode or raw.get("is_error") or not isinstance(answer, dict):
        raise RuntimeError(f"{raw.get('subtype')}: {str(raw.get('result'))[:300]}")
    by_item = {a["item"]: a for a in answer["answers"]}
    if set(by_item) != set(range(len(batch))):
        raise RuntimeError(f"answers for items {sorted(by_item)} of {len(batch)}")
    return [by_item[k] for k in range(len(batch))], float(raw.get("total_cost_usd") or 0)


def ask_codex(prompt: str, home: str | None = None, model: str = SECOND, effort: str = "medium", timeout: int = 1800) -> str:
    """Ask the second model, as the red team does: `codex exec`, read-only, the question on stdin."""
    env = dict(os.environ, CODEX_HOME=home) if home else None
    out = Path(os.environ.get("TMPDIR", "/tmp")) / f"codex-answer-{os.getpid()}-{time.time_ns()}.txt"
    r = subprocess.run(["codex", "exec", "-m", model, "-c", f'model_reasoning_effort="{effort}"', "--ephemeral",
                        "--skip-git-repo-check", "-s", "read-only", "-o", str(out), "-"],
                       input=prompt, capture_output=True, text=True, timeout=timeout, env=env)
    answer = out.read_text(encoding="utf-8") if out.exists() else ""
    out.unlink(missing_ok=True)
    if r.returncode or not answer.strip():
        raise RuntimeError(f"codex: exit {r.returncode} {r.stderr[-300:]}")
    return answer


def second_question(rows: list[dict]) -> str:
    """The question put to the second model about suggestions the first was confident of: is the example this
    Check? One line of JSON back."""
    out = ["Below are pairs of a Lean 4 `example` from a mathematics library and a prose \"Check\" from a mathematical "
           "roadmap (a sanity check: a computed value, a degenerate case, an agreement with another notion, a "
           "non-example). For each pair decide whether the example proves the same mathematical fact the Check "
           "states (same objects, values and hypotheses; the example may be more general, or spell the objects out "
           "in Lean). Answer \"accept\" only if it does; \"reject\" if it proves something else, only concerns the "
           "same definitions, or you cannot tell. Do not use tools. Reply with one line of JSON and nothing else: "
           "{\"verdicts\": [\"accept\" or \"reject\", ...]} with one verdict per pair, in order.\n"]
    for k, r in enumerate(rows):
        out.append(f"### Pair {k}\nEXAMPLE (Lean):\n{r['statement'][:1500]}\nDOCSTRING: {untagged(r['doc']).strip() or '(none)'}\n"
                   f"CHECK (section: {r['target'][:70]}): {untagged(r['text'])[:TEXT_CAP]}\n")
    return "\n".join(out)


def verdicts(answer: str, n: int) -> list[str]:
    m = re.search(r"\{.*\}", answer, re.S)
    got = json.loads(m.group())["verdicts"] if m else []
    if len(got) != n or any(v not in ("accept", "reject") for v in got):
        raise RuntimeError(f"{len(got)} verdicts for {n} pairs")
    return got


def brief(text: str, cap: int = 160) -> str:
    """A Check's text short enough for a line of the page: without its tags, on one line."""
    text = " ".join(untagged(text).split()).lstrip(":—– ,;.")
    return text if len(text) <= cap else text[:cap - 1].rstrip() + "…"


class Current:
    """The Checks of the roadmaps as they are now, by README and the hash of their text: what an answer on file is
    checked against, so that one about a Check since rewritten is not shown."""

    def __init__(self, roadmaps: "Roadmaps"):
        self.roadmaps, self._by_hash = roadmaps, {}

    def find(self, readme: str, text_hash: str) -> dict | None:
        """The Check of a README whose text has this hash: its `line`, `target`, `target_line`, `text`."""
        if readme not in self._by_hash:
            file = self.roadmaps.root / readme
            parsed = Readme(readme, file.read_text(encoding="utf-8", errors="replace")) if file.exists() else None
            self._by_hash[readme] = {digest(text): {"line": line, "target": heading, "target_line": hline, "text": text}
                                     for line, heading, hline, text in (parsed.items if parsed else [])}
        return self._by_hash[readme].get(text_hash)


def load(path: Path = FILE) -> dict[tuple[str, str], dict]:
    """The answers on file, by (example's file, hash of its statement): the last of each."""
    out: dict[tuple[str, str], dict] = {}
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8").split("\n"):
            if line.strip():
                r = json.loads(line)
                if r.get("spec"):
                    continue
                out[(r["file"], r["statement"])] = r
    return out


def shown(row: dict, threshold: int = THRESHOLD) -> bool:
    """Whether an answer on file is a suggestion to show: a Check chosen, with confidence enough, that the second
    model accepted."""
    return bool(row.get("check")) and row.get("confidence", 0) >= threshold and row.get("second") == "accept"


def items_of(dataset: Path, source: Path, roadmaps_root: Path) -> list[dict]:
    """Every example of the library with what a question about it needs: where it is, its statement and its hash,
    its docstring, whether a tag ties it to a Check already (`tied`), the declarations it tests that have a
    roadmap, and its shortlist (empty when none of them has, or their roadmaps have no Checks)."""
    import examples as E
    import site_data
    from common import load_settings
    inp = site_data.load(dataset, ROOT / "evidence", None, source, load_settings(), roadmaps_root)
    site = site_data.Site(inp)
    ds = site.ds
    line = lambda name: ((ds.facet_row("source", name) or {}).get("start") or [None])[0]
    result = lambda name: E.result_head(ds.facet_row("signature", name))
    names = E.Names(((d.name, d.module or "") for d in ds.decls), {m["name"]: m.get("imports") or [] for m in ds.modules},
                    line, result)
    found, _ = E.collect(source, [(m["name"], m.get("path") or "") for m in ds.modules if m.get("path")], names,
                         site.exact_names)
    roadmaps = Roadmaps(roadmaps_root)
    out = []
    for x in found:
        tied = any(site.checks.of(t) for t in roadmap_checks.leading_tags(x.doc))
        tested = {n: site.roadmaps[n] for n in x.names if n in site.roadmaps}
        cands = [] if tied else roadmaps.candidates(tested)
        short = shortlist(x.statement, x.doc, cands)
        out.append({"file": x.path, "line": x.line, "end": x.end, "statement": x.statement, "doc": x.doc,
                    "hash": digest(x.statement), "tied": tied, "tested": tested, "candidates": len(cands),
                    "shortlist": [{**c, "hash": digest(c["text"])} for c in short]})
    return out


def write(rows: dict[tuple[str, str], dict], head: dict, path: Path = FILE) -> None:
    """Write the answers, one a line under a first line that says what the file is, in the order of the library's
    files: the same answers give the same file."""
    keep = ("file", "statement", "line", "check", "confidence", "reason", "second")
    lines = [json.dumps({"spec": SPEC, **head}, ensure_ascii=False)]
    for _, r in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[1].get("line", 0), kv[0][1])):
        lines.append(json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def refresh(a) -> int:
    """Ask about the examples the file has no answer for (a new example, or one whose statement changed), have the
    second model vote on the confident answers that have no vote, drop the answers about examples that are gone,
    and write the file. What it costs is printed; `--budget` stops the first model's questions at a sum."""
    import threading
    roadmaps = Roadmaps(a.roadmaps)
    items = {(i["file"], i["hash"]): i for i in items_of(a.dataset, a.source, a.roadmaps) if i["shortlist"]}
    rows = {k: r for k, r in load(a.out).items() if k in items}
    todo = [i for k, i in items.items() if k not in rows][:a.limit or None]
    lock, spent = threading.Lock(), [0.0]

    def first(batch):
        if spent[0] >= a.budget:
            return
        try:
            answers, cost = ask_claude(batch)
        except Exception as e:  # noqa: BLE001: a question that failed is asked again at the next refresh
            print(f"a question failed: {str(e)[:160]}", file=sys.stderr)
            return
        with lock:
            spent[0] += cost
            for it, ans in zip(batch, answers):
                c = it["shortlist"][ans["choice"]] if 0 <= ans["choice"] < len(it["shortlist"]) else None
                rows[(it["file"], it["hash"])] = {
                    "file": it["file"], "statement": it["hash"], "line": it["line"], "confidence": ans["confidence"],
                    "check": c and {"readme": c["readme"], "hash": c["hash"], "line": c["line"]},
                    "reason": ans["reason"][:300], "second": None}
    with cf.ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(first, [todo[k:k + BATCH] for k in range(0, len(todo), BATCH)]))
    current = Current(roadmaps)
    vote = [] if a.no_second else [(k, r) for k, r in rows.items() if r.get("check") and r["confidence"] >= THRESHOLD
                                   and r.get("second") is None]

    def second(batch):
        asked = []
        for k, r in batch:
            now = current.find(r["check"]["readme"], r["check"]["hash"])
            if now:
                asked.append((k, {"statement": items[k]["statement"], "doc": items[k]["doc"], **now}))
        try:
            got = verdicts(ask_codex(second_question([q for _, q in asked]), a.codex_home), len(asked)) if asked else []
        except Exception as e:  # noqa: BLE001
            print(f"the second model did not answer: {str(e)[:160]}", file=sys.stderr)
            return
        with lock:
            for (k, _), v in zip(asked, got):
                rows[k]["second"] = v
    with cf.ThreadPoolExecutor(3) as pool:
        list(pool.map(second, [vote[k:k + SECOND_BATCH] for k in range(0, len(vote), SECOND_BATCH)]))
    write(rows, {"model": MODEL, "second": SECOND, "threshold": THRESHOLD, "roadmaps": roadmaps.commit,
                 "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, a.out)
    print(json.dumps({"examples": len(items), "asked": len(todo), "usd": round(spent[0], 2), "votes": len(vote),
                      **stats(rows)}))
    return 0


def stats(rows: dict) -> dict:
    chosen = [r for r in rows.values() if r.get("check")]
    confident = [r for r in chosen if r["confidence"] >= THRESHOLD]
    return {"answers": len(rows), "a Check chosen": len(chosen), f"confidence >= {THRESHOLD}": len(confident),
            "accepted by the second model": sum(r.get("second") == "accept" for r in confident),
            "rejected": sum(r.get("second") == "reject" for r in confident),
            "not yet voted on": sum(r.get("second") is None for r in confident)}


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="check_suggestions.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("refresh")
    r.add_argument("--dataset", required=True, type=Path)
    r.add_argument("--source", required=True, type=Path)
    r.add_argument("--roadmaps", required=True, type=Path)
    r.add_argument("--out", type=Path, default=FILE)
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--jobs", type=int, default=6)
    r.add_argument("--budget", type=float, default=20.0, help="US dollars the first model's questions may cost")
    r.add_argument("--no-second", action="store_true", help="leave the second model's votes to a later run")
    r.add_argument("--codex-home", help="the Codex login to ask (CODEX_HOME)")
    s = sub.add_parser("stats")
    s.add_argument("--out", type=Path, default=FILE)
    a = p.parse_args(argv)
    if a.command == "stats":
        print(json.dumps(stats(load(a.out))))
        return 0
    return refresh(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
