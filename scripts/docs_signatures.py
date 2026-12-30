#!/usr/bin/env python3
"""Each declaration's statement as Tau Ceti's API docs show it, added to a dataset as the facet
`docs-signature` (schema `docs-signature/1`), which is what the site shows (2026-10-26). A docs page is
printed with its module's imports alone; the dataset is printed with the whole library loaded, which has
Mathlib's notation and delaborators for every module (`∃ a b` for `∃ a, ∃ b`, `∀ x ∈ s` for
`∀ x, x ∈ s →`, `fun₀`, `⟹`), so the same statement can read differently in the two. The docs are the
reference: their text is taken, not printed again.

  python3 scripts/docs_signatures.py --dataset DIR [--source TAUCETI_CHECKOUT] [--jobs N] [--max-unread N]

For each module of the library, its page `<docs>/<Module/Path>.html`, and on it each declaration's header
(`div.decl_header`): its name, arguments, parents (`extends`) and type, written `<name> <arguments> :\\n
<type>` as the facet `signature` writes them, the type's lines broken where the docs' printer broke them
(a docs page keeps the indentation of a line break and drops the break: a run of n spaces is a break and
n - 1 spaces), with `refs` [start, stop, constant] in code points for each name the header links (its own
name aside). A page built at an older commit whose module has changed since is left out, as is a module
the docs do not have: their declarations keep the extractor's signature, and are counted. Constructors,
which the docs show inside their type, keep theirs too. A structure's or a class's row has its fields
(`fields`), as the docs list them under its header (asked for on 2026-10-28, when a structure's page said
only `: Type`): its parents' first (`inherited`), then its own, each `name binders : type` with its `refs`,
and its docstring (`doc`).

With `library.upstream_docs` set (Mathlib's docs, which hold Lean's, Batteries' and Aesop's too), the
declarations outside the library get the same from those docs' pages. Those show Mathlib's latest version,
not the one the dataset pins, so a header is taken only where it says what Lean prints at the pin (the same
text, namespaces, universes and spacing aside, and the same constants linked): elsewhere Lean's printing at
the pin stands. Its fields come with it only where the file the page was built from is the same at the
revision the library pins (its lake-manifest.json, and lean-toolchain for Lean's own). A page of those docs
that does not come stops nothing.

A page that does not come is asked for again, once the others have been read, in later sweeps, a few pages at
a time, with a wait before each: a while in which the docs' host refuses or is down costs minutes, not the
dataset. What went wrong is printed before each sweep, by kind (`HTTP 503`, `TimeoutError`).

Exit 0 when the facet is written; 1 when more pages than --max-unread could not be read, and then nothing
is written; 2 on bad input.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_signatures import BLOB, changed as changed_between, get, normal, page_pool  # noqa: E402
from common import header, load_settings  # noqa: E402

FACET = {"name": "docs-signature", "file": "facets/docs-signature.jsonl", "schema": "docs-signature/1",
         "description": "each declaration's header as Tau Ceti's API docs show it (`name (x : α) … :\\n  β`, from its "
                        "module's page; scripts/docs_signatures.py), with `refs` for the names it links, as in the "
                        "signature facet, and a structure's or class's `fields` as the docs list them; what the site "
                        "shows"}
#: Tags without an end tag, which never enclose text.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SPACES = re.compile(r"\s+")
#: A link to a source file at a commit, `https://github.com/<owner>/<name>/blob/<commit>/<path>#L…`.
SOURCE = re.compile(r"https://github\.com/([^/]+/[^/]+)/blob/([0-9a-f]{40})/([^#?]+)")
#: The seconds waited before each later sweep for the pages that did not come: the library's, which can stop the
#: dataset, and those outside it, which cannot. Nine minutes in all.
WAITS, WAITS_OUTSIDE = (30, 60, 120, 240), (30, 60)
#: A later sweep asks for the pages in batches of SWEEP_BATCH, SWEEP_JOBS at once, and stops at a batch of which none
#: came: the host is not back, and the next sweep starts with the others.
SWEEP_JOBS, SWEEP_BATCH = 4, 20
#: The longest a `Retry-After` is waited for, in seconds: a host that asks for more is left to the later sweeps.
RETRY_AFTER_MAX = 30


def constant(href: str) -> str | None:
    """The constant a header's link names: in these docs `…/Module.html#Name`, in Mathlib's
    `…/find/?pattern=Name#doc`; none for the docs' page of foundational types and the like."""
    url = urllib.parse.urlsplit(href)
    for part in url.query.split("&"):
        key, _, value = part.partition("=")
        if key == "pattern" and value:
            return urllib.parse.unquote(value)
    if url.path.endswith(".html") and url.fragment and url.fragment != "doc":
        return urllib.parse.unquote(url.fragment)
    return None


class DocsPage(HTMLParser):
    """A docs page's headers, as rows of the facet by declaration name, with a structure's or a class's
    fields (`fields`); the commit its source links name, and the file at it (`blob`: repository, commit,
    path)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: dict[str, dict] = {}
        self.commit: str | None = None
        self.blob: tuple[str, str, str] | None = None
        self.decl: str | None = None
        self.what: str | None = None  # what is being read: "header", "field" or "doc" (a field's docstring)
        self.inherited = False  # whether the field being read is a parent's
        self.stack: list[tuple[str, str | None, str | None]] | None = None  # inside one of them: (tag, part, constant)
        self.chars: list[tuple[str, str, str | None, int]] = []  # (character, part, constant, depth)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        if tag == "a" and self.commit is None:
            m = BLOB.search(a.get("href") or "")
            if m:
                self.commit = m.group(1)
                s = SOURCE.search(a.get("href") or "")
                self.blob = (s.group(1), s.group(2), s.group(3)) if s else None
        cls = (a.get("class") or "").split()
        if self.stack is None:
            row = self.rows.get(self.decl) if self.decl else None
            if tag == "div" and "decl" in cls and a.get("id"):
                self.decl = a["id"]
            elif tag == "div" and "decl_header" in cls and self.decl:
                self.read("header")
            elif row is not None and tag == "ul" and ("structure_fields" in cls or "structure_ext_fields" in cls):
                row.setdefault("fields", [])  # `structure_ext_fields`: under a constructor of its own name (`ofCoeff ::`)
            elif row is not None and "fields" in row and tag == "li" and "structure_field" in cls:
                self.inherited = "inherited_field" in cls
            elif row is not None and "fields" in row and tag == "div" and "structure_field_info" in cls:
                self.read("field")
            elif row is not None and row.get("fields") and tag == "div" and "structure_field_doc" in cls:
                self.read("doc")
            return
        if tag in VOID:
            return
        part = next((p for c, p in (("decl_kind", "kind"), ("decl_name", "name"), ("decl_type", "type")) if c in cls), None)
        self.stack.append((tag, part, constant(a.get("href") or "") if tag == "a" else None))
        if self.what == "doc" and tag == "code":
            self.chars.append(("`", "doc", None, 0))

    def read(self, what: str) -> None:
        self.what, self.stack, self.chars = what, [("div", None, None)], []

    def handle_endtag(self, tag: str) -> None:
        if self.stack is None or tag in VOID:
            return
        while self.stack and self.stack[-1][0] != tag:  # an unclosed tag ends with its parent
            self.stack.pop()
        if self.stack:
            self.stack.pop()
            if self.what == "doc" and tag in ("code", "p"):
                self.chars.append(("`" if tag == "code" else "\n\n", "doc", None, 0))
        if not self.stack:
            row = self.rows.get(self.decl)
            if self.what == "header":
                self.rows[self.decl] = assemble([(ch, part, const) for ch, part, const, _ in self.chars])
            elif self.what == "field":
                f = assemble_field(self.chars)
                row["fields"].append({**f, "inherited": True} if self.inherited else f)
            elif self.what == "doc":
                doc = field_doc(self.chars)
                if doc:
                    row["fields"][-1]["doc"] = doc
            self.stack, self.what = None, None

    def handle_data(self, data: str) -> None:
        if self.stack is None:
            return
        part = next((p for _, p, _ in reversed(self.stack) if p), "args")
        const = next((c for _, _, c in reversed(self.stack) if c), None)
        self.chars.extend((ch, part, const, len(self.stack)) for ch in data)


def collapse(chars: list[tuple[str, str | None]]) -> list[tuple[str, str | None]]:
    """Each run of white space as one space, none at either end."""
    out: list[tuple[str, str | None]] = []
    for ch, const in chars:
        if ch.isspace():
            if out and out[-1][0] != " ":
                out.append((" ", const))
        else:
            out.append((ch, const))
    while out and out[-1][0] == " ":
        out.pop()
    return out


def broken(chars: list[tuple[str, str | None]]) -> list[tuple[str, str | None]]:
    """The type's text with its line breaks put back and each line indented two spaces: a run of n > 1
    spaces is a break and n - 1 spaces (a newline in the run, a break and the spaces after it)."""
    out: list[tuple[str, str | None]] = [(" ", None), (" ", None)]
    i, n = 0, len(chars)
    while i < n and chars[i][0].isspace():
        i += 1
    while i < n:
        ch, const = chars[i]
        if not ch.isspace():
            out.append((ch, const))
            i += 1
            continue
        j = i
        while j < n and chars[j][0].isspace():
            j += 1
        run = "".join(c for c, _ in chars[i:j])
        if j < n:  # white space at the end goes
            if "\n" in run or len(run) > 1:
                indent = len(run) - run.rfind("\n") - 1 if "\n" in run else len(run) - 1
                out.extend([("\n", None)] + [(" ", None)] * (indent + 2))
            else:
                out.append((" ", const))
        i = j
    return out


def assemble(chars: list[tuple[str, str, str | None]]) -> dict:
    """A header's text, as the signature facet writes it, and its refs."""
    name = "".join(ch for ch, part, _ in chars if part == "name").strip()
    args = collapse([(ch, const) for ch, part, const in chars if part == "args"])
    kind = [(ch, const) for ch, part, const in chars if part == "type"]
    out: list[tuple[str, str | None]] = [(ch, None) for ch in name]
    if args:
        out += [(" ", None)] + args
    if any(not ch.isspace() for ch, _ in kind):
        out += [("\n", None)] + broken(kind)
    return linked_text(out)


def linked_text(out: list[tuple[str, str | None]]) -> dict:
    """Characters, each with the constant its link names, as a text and its refs [start, stop, constant]."""
    refs, start = [], None
    for i, (_, const) in enumerate(out + [(None, None)]):
        if start is not None and const != out[start][1]:
            refs.append([start, i, out[start][1]])
            start = None
        if start is None and const is not None:
            start = i
    return {"text": "".join(ch for ch, _ in out), "refs": refs}


def assemble_field(chars: list[tuple[str, str, str | None, int]]) -> dict:
    """A field as the docs list it, `name binders : type`, and its refs: its name and binders on one line,
    its type's lines broken as the docs' printer broke them. The colon between them is the first one in the
    field's own text, outside every binder (` : ` in these docs, `   :  ` in Mathlib's)."""
    at = next((i for i, (ch, _, _, depth) in enumerate(chars) if ch == ":" and depth == 1), len(chars))
    head = collapse([(ch, const) for ch, _, const, _ in chars[:at]])
    kind = [(ch, const) for ch, _, const, _ in chars[at + 1:]]
    out = head + [(" ", None), (":", None), (" ", None)] + broken(kind)[2:]
    return linked_text(out)


def field_doc(chars: list[tuple[str, str, str | None, int]]) -> str:
    """A field's docstring as plain Markdown: its paragraphs, and its code in backticks."""
    text = "".join(ch for ch, *_ in chars)
    return "\n\n".join(p for p in (SPACES.sub(" ", p).strip() for p in text.split("\n\n")) if p)


def parse(html: str) -> DocsPage:
    p = DocsPage()
    p.feed(html)
    p.close()
    p.chars = []
    return p


def pause(e: OSError, i: int) -> float:
    """The seconds to wait after failure ``i`` (from 0) to fetch something: 1, 2, 4, …, or as long as the host asks
    for (`Retry-After` on a 429 or a 503: seconds, or a date), when that is longer, up to RETRY_AFTER_MAX."""
    after = (e.headers.get("Retry-After") or "").strip() if getattr(e, "code", None) in (429, 503) and e.headers else ""
    try:
        asked = float(after) if after.isdecimal() else parsedate_to_datetime(after).timestamp() - time.time()
    except (ValueError, OverflowError):  # no such header, or not one that says when
        asked = 0
    return max(2 ** i, min(asked, RETRY_AFTER_MAX))


def fetch_page(docs: str, module: str, tries: int = 4, sleep=time.sleep) -> str | None:
    """A module's docs page, or None when the docs have no such page."""
    url = f"{docs}/{module.replace('.', '/')}.html"
    for i in range(tries):
        try:
            return get(url).decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
            wait = pause(e, i)
        except OSError as e:
            if i == tries - 1:
                raise
            wait = pause(e, i)
        sleep(wait)
    raise AssertionError("unreachable")


def fetch_raw(repo: str, rev: str, path: str, tries: int = 4, sleep=time.sleep) -> str | None:
    """A file of a GitHub repository at a revision, or None when it has none there."""
    url = f"https://raw.githubusercontent.com/{repo}/{rev}/{urllib.parse.quote(path)}"
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404 or i == tries - 1:
                return None
            wait = pause(e, i)
        except OSError as e:
            if i == tries - 1:
                return None
            wait = pause(e, i)
        sleep(wait)
    return None


def pins_of(source: Path | None) -> dict[str, str]:
    """The revision of each repository the library builds on, by `owner/name`, at the library's checkout
    `source`: its Lake packages' (lake-manifest.json) and Lean's (lean-toolchain)."""
    out: dict[str, str] = {}
    if source is None:
        return out
    try:
        for p in json.loads((source / "lake-manifest.json").read_text(encoding="utf-8")).get("packages", []):
            m = re.match(r"https://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", p.get("url") or "")
            if m and p.get("rev"):
                out[m.group(1)] = p["rev"]
    except (OSError, ValueError):
        pass
    try:
        repo, _, rev = (source / "lean-toolchain").read_text(encoding="utf-8").strip().partition(":")
        if rev:
            out[repo] = rev
    except OSError:
        pass
    return out


def jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


class Unread(Exception):
    """A page that did not come, and why, in a word or two: unlike an HTTPError, it crosses from one process to another."""


def kind(e: BaseException) -> str:
    """What went wrong, as the log counts it: the HTTP status, or the exception's class."""
    if isinstance(e, Unread):
        return e.args[0]
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError) and isinstance(e.reason, BaseException):
        return type(e.reason).__name__
    return type(e).__name__


def kinds(unread: dict[str, str]) -> str:
    """How many pages did not come, by what went wrong, most first: `HTTP 503: 1300, TimeoutError: 12`."""
    return ", ".join(f"{k}: {n}" for k, n in Counter(unread.values()).most_common())


def read_page(fetch, docs: str, module: str) -> DocsPage | None:
    """A module's page, parsed: None when the docs have no such page."""
    try:
        html = fetch(docs, module)
        return None if html is None else parse(html)
    except Exception as e:  # noqa: BLE001 -- a page that did not come is counted
        raise Unread(kind(e)) from None


def read_pages(fetch, docs: str, modules, jobs: int, waits=WAITS,
               sleep=time.sleep) -> tuple[dict[str, DocsPage], list[str], dict[str, str], int]:
    """The pages of ``modules`` in the docs at ``docs``, parsed; the modules they have no page for; those whose
    page did not come, each with what went wrong; and how many were asked for again in later sweeps, one after each
    of ``waits``."""
    pages: dict[str, DocsPage] = {}
    missing: list[str] = []

    def read(asked: list[str], jobs: int) -> dict[str, str]:
        """Those of ``asked`` that did not come."""
        failed: dict[str, str] = {}
        with page_pool(jobs, fetch is fetch_page) as pool:
            futures = {pool.submit(read_page, fetch, docs, m): m for m in asked}
            for f in cf.as_completed(futures):
                m = futures.pop(f)
                try:
                    p = f.result()
                except Exception as e:  # noqa: BLE001 -- a page that did not come is counted
                    failed[m] = kind(e)
                    continue
                if p is None:
                    missing.append(m)
                else:
                    pages[m] = p
        return failed

    unread = read(sorted(modules), jobs)
    again = len(unread)
    for wait in waits:
        if not unread:
            break
        print(f"{len(unread)} pages of {docs} did not come ({kinds(unread)}): asked for again in {wait} s", file=sys.stderr,
              flush=True)
        sleep(wait)
        left, failed = list(unread), {}
        while left:
            batch, left = left[:SWEEP_BATCH], left[SWEEP_BATCH:]
            bad = read(batch, min(jobs, SWEEP_JOBS))
            failed |= bad
            if len(bad) == len(batch):
                break
        unread = {m: unread[m] for m in left} | failed
    return pages, missing, unread, again


def agrees(docs: dict, lean: dict | None) -> bool:
    """Whether a header from docs of another version says what Lean prints at the dataset's: the same text,
    namespaces, universes and spacing aside, and the same constants linked."""
    if not lean:
        return False
    text, refs = header(lean)
    return normal(docs["text"]) == normal(text) and {c for *_, c in docs["refs"]} == {c for *_, c in refs}


def same_file(page: DocsPage, pins: dict[str, str], raw) -> bool:
    """Whether the file a page of other docs was built from is, at that build, what it is at the pin: then
    what the page lists of a declaration in it, its fields, is the pin's too."""
    if page.blob is None or page.blob[0] not in pins:
        return False
    repo, commit, path = page.blob
    if pins[repo] == commit:
        return True
    there = raw(repo, commit, path)
    return there is not None and there == raw(repo, pins[repo], path)


def outside_rows(dataset: Path, names: dict[str, set[str]], docs: str, fetch, jobs: int,
                 pins: dict[str, str] | None = None, raw=fetch_raw, sleep=time.sleep) -> tuple[list[dict], dict]:
    """The rows for the declarations outside the library, from docs that show another version than the
    dataset pins (Mathlib's latest): a header only where it says what Lean prints at the pin, and with it a
    structure's or a class's fields only where its file is the same at the pin as on the page (`pins`: the
    pinned revision of each repository)."""
    wanted = set().union(*names.values()) if names else set()
    lean = {r["decl"]: r for r in jsonl(dataset / "facets" / "signature.jsonl") if r["decl"] in wanted}
    pages, missing, unread, again = read_pages(fetch, docs, names, jobs, WAITS_OUTSIDE, sleep)
    # Asked once a page, of the pages with fields to give, all at once: a thousand or so, two files each.
    fielded = sorted(m for m, p in pages.items() if any("fields" in p.rows[n] for n in names[m] & p.rows.keys()))
    with cf.ThreadPoolExecutor(jobs) as pool:
        same = dict(zip(fielded, pool.map(lambda m: same_file(pages[m], pins or {}, raw), fielded)))
    rows, disagree, unfielded = [], 0, 0
    for m, p in sorted(pages.items()):
        for n in sorted(names[m] & p.rows.keys()):
            if not agrees(p.rows[n], lean.get(n)):
                disagree += 1
                continue
            row = {"decl": n, **p.rows[n]}
            if "fields" in row and not same.get(m):
                del row["fields"]
                unfielded += 1
            rows.append(row)
    return rows, {"modules": len(names), "pages": len(pages), "rows": len(rows), "disagree": disagree,
                  "unfielded": unfielded, "missing": sorted(missing), "unread": sorted(unread), "again": again,
                  "why": kinds(unread)}


def run(dataset: Path, settings: dict, source: Path | None = None, fetch=fetch_page, changed=None,
        jobs: int = 16, max_unread: int = 20, pins: dict[str, str] | None = None, raw=fetch_raw,
        sleep=time.sleep) -> dict:
    """Write the facet into ``dataset`` from the docs' pages of its library's modules, and, with
    `library.upstream_docs` set, of the other modules too; what was read, left out and missed.
    ``changed(old, new)`` is the paths that differ between two commits of the library, None when that cannot
    be told. Only the library's pages that do not come can stop it: outside, Lean's printing stands in.
    ``pins`` is the revision of each repository the library builds on (by default, read from ``source``);
    ``raw(repo, rev, path)`` a file of one at a revision; ``sleep`` waits before each later sweep."""
    meta = json.loads((dataset / "meta.json").read_text(encoding="utf-8"))
    commit, docs = meta["library"]["commit"], settings["library"]["docs"].rstrip("/")
    if changed is None:
        changed = lambda old, new: changed_between(source, settings["library"]["repo"], old, new)  # noqa: E731
    names: dict[str, set[str]] = {}
    others: dict[str, set[str]] = {}
    for d in jsonl(dataset / "decls.jsonl"):
        (names if d.get("scope") == "project" else others).setdefault(d["module"], set()).add(d["name"])
    pages, missing, unread, again = read_pages(fetch, docs, names, jobs, sleep=sleep)
    moved: dict[str, set[str] | None] = {}
    stale, rows = [], []
    for m, p in sorted(pages.items()):
        if p.commit != commit:
            if p.commit not in moved:
                moved[p.commit] = changed(p.commit, commit) if p.commit else None
            diff = moved[p.commit]
            if diff is None or m.replace(".", "/") + ".lean" in diff:
                stale.append(m)
                continue
        rows += [{"decl": n, **p.rows[n]} for n in sorted(names[m] & p.rows.keys())]
    out = {"written": False, "modules": len(names), "pages": len(pages), "rows": len(rows),
           "stale": sorted(stale), "missing": sorted(missing), "unread": sorted(unread), "again": again,
           "why": kinds(unread)}
    if len(unread) > max_unread:
        return out
    upstream = (settings["library"].get("upstream_docs") or "").rstrip("/")
    if upstream:
        more, out["outside"] = outside_rows(dataset, others, upstream, fetch, jobs,
                                            pins_of(source) if pins is None else pins, raw, sleep)
        rows += more
    (dataset / "facets").mkdir(exist_ok=True)
    with (dataset / FACET["file"]).open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    meta["facets"] = [x for x in meta.get("facets", []) if x.get("name") != FACET["name"]] + [{**FACET, "count": len(rows)}]
    (dataset / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    out["written"] = True
    return out


def summary(r: dict) -> str:
    listed = lambda xs: (": " + ", ".join(xs)) if xs and len(xs) <= 20 else ""  # noqa: E731
    why = lambda x: (f" ({x['why']})" if x["why"] else "") + (  # noqa: E731
        f", of {x['again']} asked for again in later sweeps" if x["again"] else "")
    return (f"Statements as the docs show them: {r['rows']} declarations, from {r['pages'] - len(r['stale'])} of "
            f"{r['modules']} modules' pages; {len(r['stale'])} pages left out, their module changed since they were "
            f"built{listed(r['stale'])}; {len(r['missing'])} modules the docs do not have{listed(r['missing'])}; "
            f"{len(r['unread'])} pages that did not come{listed(r['unread'])}{why(r)}." + (
            "" if "outside" not in r else
            f" Outside the library: {r['outside']['rows']} declarations as Mathlib's docs show them, from "
            f"{r['outside']['pages']} of {r['outside']['modules']} modules' pages; {r['outside']['disagree']} headers "
            f"that say otherwise than Lean at the pin, which keep Lean's printing; {r['outside']['unfielded']} "
            f"structures and classes without their fields, their file changed since the pin; {len(r['outside']['missing'])} "
            f"modules those docs do not have; {len(r['outside']['unread'])} pages that did not come{why(r['outside'])}."))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="docs_signatures.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, type=Path)
    ap.add_argument("--source", type=Path)
    # Each a process that mostly waits for its page: 32 read 104 pages a second where 16 read 57 (2026-12-29), none refused.
    ap.add_argument("--jobs", type=int, default=32)
    ap.add_argument("--max-unread", type=int, default=20)
    a = ap.parse_args(argv)
    if not (a.dataset / "meta.json").exists():
        print(f"no dataset at {a.dataset}", file=sys.stderr)
        return 2
    r = run(a.dataset, load_settings(), a.source, jobs=a.jobs, max_unread=a.max_unread)
    print(summary(r))
    if not r["written"]:
        print(f"more than {a.max_unread} pages did not come: nothing written", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
