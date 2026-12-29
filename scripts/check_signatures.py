#!/usr/bin/env python3
"""Whether the signatures the site shows say what the API docs say: the safeguard set up on
2026-10-25, after the extractor printed existentials without their binders' types (the site showed
`AlgebraicGeometry.Scheme.exists_isClosedImmersion_proj` as `∃ V, … ∃ f, …`, hiding
`f : X ⟶ Proj (TauCeti.SymmetricAlgebra.homogeneousSubmodule k ↥V)`, which the docs show).

Two checks on a dataset:
- every signature, without the network: no binder printed without its type (`∃ x,`, `fun x =>`);
- against the docs: each declaration Voyager named, each one with a record in the store, and two
  samples of the rest (one from all of them, one from those that bind variables), each compared with
  the header the docs show for it, namespaces, universes and spacing set aside. What is compared is what
  the site shows: the docs' own header where the facet docs-signature has it (scripts/docs_signatures.py),
  which must read exactly as its page, and otherwise the extractor's signature. A module that changed
  between the dataset's commit and the commit the docs were built at is left out, and counted.

  python3 scripts/check_signatures.py --dataset DIR [--source TAUCETI_CHECKOUT] [--offline]
         [--sample N] [--report FILE]

Exit 0 when both pass, 1 when either finds a difference, 2 when the docs cannot be read.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import http.client
import json
import multiprocessing
import random
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from itertools import repeat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, header, load_settings  # noqa: E402

IDENT = r"[^\W\d][\w'!?]*"
#: A binder printed without its type: `∃ x,`, `∃! x y,`, `∀ x,`, `fun x =>`, `∑ i,`, `⋃ i,`, `∫ x in s,`,
#: `{x | p x}`, `{x // p x}`. (`∃ x ∈ s,`, whose type the set gives, is not one. Nor is `{fun₀ | i => a}`:
#: the set whose one member is `Finsupp.single i a` in Mathlib's notation, which binds nothing.)
UNTYPED = re.compile(rf"(?:∃!?|∀|fun|λ|∑|∏|⋃|⋂|⨆|⨅|∫⁻?) {IDENT}(?: {IDENT})*\s*(?:,|=>|↦)"
                     rf"|\{{(?!fun₀ \|){IDENT}(?: {IDENT})* (?:\||//)")
#: A signature that binds variables, where a lost type would hide something.
BINDS = re.compile(r"∃|∀|fun |λ|∑|∏|⋃|⋂|⨆|⨅|∫")
UNIVERSES = re.compile(r"\.\{[^{}]*\}")
#: The namespaces before a name (`AlgebraicGeometry.Scheme.` of `AlgebraicGeometry.Scheme.Hom.IsOver`):
#: the docs print names relative to the declaration's namespace, the extractor in full.
PREFIX = re.compile(rf"(?<![\w'!?.])(?:{IDENT}\.)+(?={IDENT})")
KEYWORDS = {"theorem", "lemma", "def", "abbrev", "instance", "structure", "class", "inductive", "axiom",
            "opaque", "example", "irreducible_def"}
#: What the docs may write before the keyword (`noncomputable def`).
MODIFIERS = {"noncomputable", "private", "protected", "partial", "unsafe", "nonrec"}
BLOB = re.compile(r"/blob/([0-9a-f]{40})/")


def untyped(text: str) -> str | None:
    """The first binder printed without its type, if there is one: not one in an argument's default
    tactic (`(le : α → α → Bool := by exact fun a b => a ≤ b)`), which is printed as written, at any
    depth of brackets inside it (`(h0 : a = b := by exact congrArg (fun τ ↦ τ.obj 0) h)`)."""
    for m in UNTYPED.finditer(text):
        depth, tactic = 0, False
        for i in range(m.start() - 1, -1, -1):  # each bracket that encloses it, innermost first
            if text[i] in ")]}⟩⦄":
                depth += 1
            elif text[i] in "([{⟨⦃":
                if depth == 0:
                    if ":= by" in text[i:m.start()]:
                        tactic = True
                        break
                else:
                    depth -= 1
        if not tactic:
            return m.group(0)
    return None


#: Notation a docs page may write out: a docs page is built from its module's imports alone, the dataset
#: with the whole library loaded, which has Mathlib's notation for these everywhere: `fun₀ | i => a` for
#: `Finsupp.single i a`, `X ⟹ Y` for `(CategoryTheory.ihom X).obj Y` (reviewed 2026-10-25). Where a
#: signature has one, it is compared token by token with these notations' own words set aside; the
#: names, variables and symbols left must be the docs', in order.
NOTATION_SIGNS = ("fun₀", "⟹")
NOTATION_WORDS = {"fun₀", "|", "=>", "single", "⟹", "ihom", "obj", "(", ")", "."}
TOKEN = re.compile(rf"=>|:=|{IDENT}|\d+|\S")


def headless(text: str) -> str:
    """A header without its modifiers and keyword (`noncomputable def`)."""
    words = text.split(None, 3)
    k = 0
    while k < len(words) - 1 and words[k] in MODIFIERS:
        k += 1
    if k < len(words) and words[k] in KEYWORDS:
        return text.split(None, k + 1)[k + 1] if len(words) > k + 1 else ""
    return text


def notation_free(text: str) -> list[str]:
    """A header's tokens, namespaces and universes aside, without the two notations' own words."""
    text = PREFIX.sub("", UNIVERSES.sub("", headless(text)))
    return [x for x in TOKEN.findall(text) if x not in NOTATION_WORDS]


def normal(text: str) -> str:
    """A header as compared: no keyword, universes, namespaces or spacing."""
    return re.sub(r"\s+", "", PREFIX.sub("", UNIVERSES.sub("", headless(text))))


class Headers(HTMLParser):
    """The text of each declaration's header on one of the docs' module pages, by name, and the commit
    its source links name."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.headers: dict[str, str] = {}
        self.commit: str | None = None
        self.decl: str | None = None
        self.depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        if tag == "a" and self.commit is None:
            m = BLOB.search(a.get("href") or "")
            if m:
                self.commit = m.group(1)
        if tag != "div":
            return
        if self.depth:
            self.depth += 1
            return
        cls = (a.get("class") or "").split()
        if "decl" in cls and a.get("id"):
            self.decl = a["id"]
        elif "decl_header" in cls and self.decl:
            self.depth, self.parts = 1, []

    def handle_endtag(self, tag: str) -> None:
        if tag == "div" and self.depth:
            self.depth -= 1
            if not self.depth:
                self.headers[self.decl] = "".join(self.parts)
                self.decl = None

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.parts.append(data)


#: Each thread's connections to the docs' hosts, kept open from one page to the next.
KEPT = threading.local()


def get(url: str) -> bytes:
    """A page over the connection kept to its host: opening one for each page takes four times as long as the page, and
    there are 100,000 of them. Whatever does not go well there, and any answer but the page itself, is asked again as
    `urlopen` does, whose answer or error stands."""
    at = urllib.parse.urlsplit(url)
    if at.scheme == "https" and not urllib.request.getproxies():
        hosts = KEPT.__dict__.setdefault("hosts", {})
        c = hosts.setdefault(at.netloc, http.client.HTTPSConnection(at.netloc, timeout=90))
        try:
            c.request("GET", at.path + (f"?{at.query}" if at.query else ""), headers={"User-Agent": "tauceti-review"})
            r = c.getresponse()
            body = r.read()
            if r.status == 200:
                return body
        except (OSError, http.client.HTTPException):
            c.close()
            del hosts[at.netloc]
    with urllib.request.urlopen(url, timeout=90) as r:
        return r.read()


def page(url: str, tries: int = 4) -> str:
    for i in range(tries):
        try:
            return get(url).decode("utf-8")
        except Exception:  # noqa: BLE001 -- a page that will not come is a failure below
            if i == tries - 1:
                raise
            time.sleep(2 ** i)
    raise AssertionError("unreachable")


def headers_of(docs: str, module: str) -> Headers:
    """The headers on a module's page: none for a module the docs do not have (newer than they are)."""
    h = Headers()
    try:
        h.feed(page(f"{docs}/{module.replace('.', '/')}.html"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise OSError(f"{e} ({e.url})") from None  # an HTTPError does not cross from one process to another
    return h


def page_pool(jobs: int, in_processes: bool) -> cf.Executor:
    """What reads the docs' pages, ``jobs`` at once: in processes, as parsing them is hours of one core and Python parses
    on one core however many threads it has. Each is started afresh, not forked from one that holds the dataset. In
    threads for a reader of this process's own (a test's)."""
    if in_processes:
        return cf.ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn"))
    return cf.ThreadPoolExecutor(jobs)


def changed(source: Path | None, repo: str, old: str, new: str) -> set[str] | None:
    """The paths that differ between two commits of the library (None when that cannot be told)."""
    if old == new:
        return set()
    if source is None:
        return None
    git = lambda *a: subprocess.run(["git", "-C", str(source), *a], capture_output=True, text=True)  # noqa: E731
    for c in (old, new):
        if git("cat-file", "-e", f"{c}^{{commit}}").returncode:
            git("fetch", "-q", "--depth", "1", f"https://github.com/{repo}", c)
    out = git("diff", "--name-only", old, new)
    return set(out.stdout.split()) if out.returncode == 0 else None


def rows(path: Path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def recorded(store: Path) -> set[str]:
    """The declarations the store has a record about."""
    names = set()
    for f in sorted((store / "records").glob("*.jsonl")):
        for r in rows(f):
            name = (r.get("subject") or {}).get("name")
            if name:
                names.add(name)
    return names


def excused(path: Path) -> dict[str, tuple[str, str]]:
    """The differences reviewed and accepted (data/signature-exceptions.json): by declaration, the site's
    text and the docs', as compared. Either text changing voids the exception."""
    if not path.exists():
        return {}
    return {e["decl"]: (normal(e["site"]), normal(e["docs"])) for e in json.loads(path.read_text(encoding="utf-8"))}


def check(dataset: Path, settings: dict, store: Path, voyager: Path, source: Path | None = None,
          offline: bool = False, sample: int = 400, fetch=headers_of, jobs: int = 12,
          exceptions: Path | None = None) -> dict:
    sigs = {r["decl"]: header(r)[0] for r in rows(dataset / "facets" / "signature.jsonl")}
    # What the site shows of a declaration the docs have: their own header (scripts/docs_signatures.py).
    facet = dataset / "facets" / "docs-signature.jsonl"
    shown = {r["decl"]: r["text"] for r in rows(facet)} if facet.exists() else {}
    out: dict = {"signatures": len(sigs), "untyped": [], "compared": 0, "differ": [], "missing": [],
                 "skipped": 0, "excused": [], "notation": [], "docs": None, "from_docs": 0}
    allowed = excused(exceptions) if exceptions else {}
    for name, text in sigs.items():
        bad = untyped(text)
        if bad:
            out["untyped"].append([name, bad])
    if offline:
        return out
    decls = {d["name"]: d for d in rows(dataset / "decls.jsonl") if d.get("scope") == "project"}
    paths = {r["decl"]: r["path"] for r in rows(dataset / "facets" / "source.jsonl") if r.get("path")}
    meta = json.loads((dataset / "meta.json").read_text(encoding="utf-8"))
    commit, repo = meta["library"]["commit"], settings["library"]["repo"]
    named = {r["decl"] for r in rows(voyager)} if voyager.exists() else set()
    asked = (named | recorded(store)) & decls.keys() & sigs.keys()
    first = sorted(asked)
    pool = sorted((decls.keys() & sigs.keys()) - asked)
    rnd = random.Random(commit)
    picked = set(rnd.sample(pool, min(sample, len(pool))))
    binding = sorted(n for n in pool if n not in picked and BINDS.search(sigs[n]))
    picked |= set(rnd.sample(binding, min(sample, len(binding))))
    chosen = first + sorted(picked)
    modules = sorted({decls[n]["module"] for n in chosen})
    with page_pool(jobs, fetch is headers_of) as pool_:
        pages = dict(zip(modules, pool_.map(fetch, repeat(settings["library"]["docs"].rstrip("/")), modules)))
    docs_commits = {h.commit for h in pages.values() if h.commit}
    out["docs"] = sorted(docs_commits)
    moved = {c: changed(source, repo, c, commit) for c in docs_commits}
    for name in chosen:
        h = pages[decls[name]["module"]]
        diff = moved.get(h.commit, set()) if h.commit else set()
        if diff is None or paths.get(name) in diff:
            out["skipped"] += 1
            continue
        theirs = h.headers.get(name)
        if theirs is None:
            out["missing"].append(name)
            continue
        out["compared"] += 1
        site = shown.get(name, sigs[name])
        ours, docs = normal(site), normal(theirs)
        if name in shown:
            # Read from this very page: a difference is a misreading, which no notation or review excuses.
            out["from_docs"] += 1
            if ours != docs:
                out["differ"].append({"decl": name, "site": site, "docs": " ".join(theirs.split())})
            continue
        if ours == docs:
            continue
        if any(s in site for s in NOTATION_SIGNS) and notation_free(site) == notation_free(theirs):
            out["notation"].append(name)
            continue
        if allowed.get(name) == (ours, docs):
            out["excused"].append(name)
            continue
        out["differ"].append({"decl": name, "site": site, "docs": " ".join(theirs.split())})
    return out


def report(r: dict, limit: int = 40) -> str:
    lines = [f"Signatures checked: {r['signatures']} for binders without their types, "
             f"{len(r['untyped'])} found."]
    if r["docs"] is not None:
        lines.append(f"Against the docs (built at {', '.join(c[:12] for c in r['docs']) or 'an unknown commit'}): "
                     f"{r['compared']} compared ({r['from_docs']} shown as the docs show them), {len(r['differ'])} differ; "
                     f"{len(r['notation'])} in notation only (fun₀, ⟹), "
                     f"{len(r['excused'])} as reviewed "
                     f"(data/signature-exceptions.json), {r['skipped']} left out (their file changed since the docs "
                     f"were built), {len(r['missing'])} not in the docs.")
    for name, bad in r["untyped"][:limit]:
        lines.append(f"- `{name}`: `{bad}`")
    for d in r["differ"][:limit]:
        lines += [f"- `{d['decl']}`", f"  - site: `{' '.join(d['site'].split())}`", f"  - docs: `{d['docs']}`"]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="check_signatures.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, type=Path)
    ap.add_argument("--source", type=Path)
    ap.add_argument("--store", type=Path, default=ROOT / "evidence")
    ap.add_argument("--voyager", type=Path, default=ROOT / "data" / "voyager.jsonl")
    ap.add_argument("--exceptions", type=Path, default=ROOT / "data" / "signature-exceptions.json")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--sample", type=int, default=400)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args(argv)
    try:
        r = check(a.dataset, load_settings(), a.store, a.voyager, a.source, a.offline, a.sample,
                  exceptions=a.exceptions)
    except OSError as e:
        print(f"the docs could not be read: {e}", file=sys.stderr)
        return 2
    text = report(r)
    if a.report:
        a.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if r["untyped"] or r["differ"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
