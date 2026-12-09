"""The library's anonymous `example`s, each with the declarations of the library its statement names.

An `example` has no name, so the dataset (S2), which is of named declarations, has none of them, and no record of the
store can be about one. Yet an `example` is how the library tests a declaration: at 9f054df51455 (2026-12-07) it had
9,822 of them in 2,368 files, where the store listed tests of 1,430 declarations. The site's build reads them from the
library's sources at the dataset's commit (`collect`) and lists each on the page of every declaration it tests
(`by_declaration`; scripts/site_data.py lays them out as data/examples/, web/app.js shows them under Tests). They are
read anew at every build and nothing is recorded, so nothing goes stale.

What an example tests is what its *statement* names: from `example` up to the `:=`, `where` or first alternative
(`|`) that starts its proof, binders included; never its proof. (An `example := foo`, which states no type, is its
value.) The build has the sources and no compiled library, so a name is resolved from the text, by Lean's rules for
the place it stands (`Scope.candidates`): a declaration of a namespace around it first, else the one at the root or
in a namespace opened (`open`, `open … in`); only what the file imports, its own private declarations, and of its own
declarations those above the example. A field is followed by types (`Scope.fields`): `x.foo` for a variable
`x : T …` is `T.foo`, so is `(e : T …).foo`, and `c.foo` and `(f a).foo` are fields of the type the signature of
`c` or `f` ends in (the dataset's signature facet); the field of any other term is found only when one declaration
alone ends in that name.

What the text cannot give is what only elaboration knows: the type of most other terms, a name reached through
notation, a constructor or a structure's field named without its type. Measured on the whole library at 9f054df51455
against the references Lean itself wrote when it compiled it (the `.ilean` files of Tau Ceti's build cache, which
give each name of a statement the constant it elaborated to; 62,584 modules): of the 17,488 pairs (example,
declaration of the library its statement refers to) the text finds 16,174, and names 13 that Lean does not, which
is 92.5% of them found and 99.9% of those found right. No example was left uncut. The build has no
`.ilean` files: they come with a compiled library, which only the Dataset job has. That job now reads them into the
dataset (scripts/example_references.py), and the build asks that file first (`collect`, ``exact``); what is here
answers for an example it has no line for, and for a dataset from before it.

Nothing here is a Lean parser. `mask` knows comments, strings and character literals, which is what makes a keyword in
the text a keyword; the rest reads the layout Mathlib's style gives a file (a command starts its line no deeper than
its own later lines), and `binders` what a statement binds.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

#: The longest statement and the longest comment kept of an example, in characters; a longer one ends in "…".
STATEMENT_CAP = 1200
DOC_CAP = 300
#: How many examples a declaration's page is given (`ranked`); how many there are is said beside them.
SHOWN = 12

OPENERS, CLOSERS = "([{⟨⦃", ")]}⟩⦄"
#: An identifier: its components, each a word (Lean's letters, digits, `_`, `'`, `!`, `?`, subscripts) or a name in
#: guillemets, joined by dots. Python's `\w` takes more letters than Lean does (`λ`, `Π`, `Σ`), which only ever makes
#: a token that names nothing.
PART = r"(?:[^\W\d][\w'!?]*|«[^»\n]*»)"
IDENT = re.compile(rf"{PART}(?:\.{PART})*")
TOKEN = re.compile(rf"{PART}(?:\.{PART})*|:=|=>|[()\[\]{{}}⟨⟩⦃⦄|]")
WORD_BEFORE = re.compile(r"[\w'!?.»]")
#: What may stand between a command's first line and `example`: its modifiers. An attribute is skipped by its brackets.
MODIFIERS = frozenset({"private", "protected", "public", "noncomputable", "unsafe", "partial", "nonrec"})
#: A line that starts with one of these goes on with the command above it, however shallow.
CONTINUES = re.compile(r"\s*(?:[)\]}⟩⦄|]|:=|where\b|termination_by\b|decreasing_by\b|deriving\b)")
#: A line of nothing but attributes and modifiers, which heads the command under it.
HEADS = re.compile(r"\s*(?:@\[[^\]]*\]\s*|(?:private|protected|public|noncomputable|unsafe|partial|nonrec)\b\s*)+")
#: A binder group that names what it binds, `(x y : T …)`: the names, and the head of the type.
GROUP = re.compile(r"[(\[{⦃]\s*((?:" + PART + r"\s+)*" + PART + r")\s*:(?![=:])\s*(" + IDENT.pattern + r")?")
#: The type that follows the names of a binder with no brackets, `∀ x y : T …,`: its head.
TYPED = re.compile(r":(?![=:])\s*(" + IDENT.pattern + r")")
#: The words after which names are bound, up to what ends the binder; and the name before the bar of `{x | …}`.
BINDERS = re.compile(r"(?:∀|∃!?|∑|∏|⨆|⨅|⋃|⋂|∫|∮|λ|\bfun\b|\blet\b|\bΣ\b|\bΠ\b|\{(?=\s*" + PART + r"\s*\|))"
                     r"([^,↦:∈∉⊆⊂<≤>≥≠=|]*?)(?=[,↦:∈∉⊆⊂<≤>≥≠=|]|\bin\b)")


def mask(text: str) -> tuple[str, list[tuple[int, int, bool]]]:
    """The text with every comment, string and character literal blanked (spaces; a line break stays one), so that
    what is left is code and a position in it is the same position in the text; and the comments, each as (start,
    stop, whether it is a docstring `/-- … -/`). Block comments nest. A `'` after a name is part of the name
    (`x'`), not a literal."""
    out, comments, i, n = list(text), [], 0, len(text)

    def blank(a: int, b: int) -> None:
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = text[i]
        if c == "-" and text.startswith("--", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            comments.append((i, j, False))
            i = j
        elif c == "/" and text.startswith("/-", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if text.startswith("/-", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("-/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            blank(i, j)
            comments.append((i, j, text.startswith("/--", i) and not text.startswith("/--/", i)))
            i = j
        elif c == '"':
            hashes = 0  # a raw string, r"…" or r#"…"#, has no escapes
            k = i - 1
            while k >= 0 and text[k] == "#":
                hashes, k = hashes + 1, k - 1
            raw = k >= 0 and text[k] == "r" and (k == 0 or not WORD_BEFORE.match(text[k - 1]))
            if raw:
                j = text.find('"' + "#" * hashes, i + 1)
                j = n if j < 0 else j + 1 + hashes
            else:
                j = i + 1
                while j < n and text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
                j = min(j + 1, n)
            blank(i, j)
            i = j
        elif c == "'" and not (i and WORD_BEFORE.match(text[i - 1])):
            m = re.compile(r"'(?:\\(?:u\{[0-9a-fA-F]+\}|x[0-9a-fA-F]{2}|.)|[^'\\\n])'").match(text, i)
            if m:
                blank(i, m.end())
                i = m.end()
            else:
                i += 1
        elif c == "«":
            j = text.find("»", i)
            i = n if j < 0 else j + 1
        else:
            i += 1
    return "".join(out), comments


@dataclass
class Example:
    """One `example` of a file: where it is (lines from 1, its docstring and modifiers included, to the last line of
    its proof), its statement as written (`example` up to what starts its proof), the comment that heads it, and
    what its statement names (`names`, set by `Scope.resolve` through `collect`)."""
    path: str
    line: int
    end: int
    statement: str
    doc: str = ""
    names: list[str] = field(default_factory=list)
    #: where its statement starts and stops in the file, in characters
    span: tuple[int, int] = (0, 0)
    #: the roadmap Checks whose tags head its docstring (scripts/roadmap_checks.py)
    checks: list = field(default_factory=list)
    #: the roadmap Check a model suggested it is, when no tag ties it (scripts/check_suggestions.py)
    suggested: dict | None = None
    #: the first and last line of its statement, from 1
    lines: tuple[int, int] = (0, 0)
    #: whether `names` is what Lean recorded (scripts/example_references.py), and not what the text gives
    exact: bool = False


@dataclass
class Skipped:
    """An `example` whose statement could not be cut: where, and why."""
    path: str
    line: int
    why: str


class Names:
    """The declarations a name may stand for: every name of the dataset with its module, the library's and those
    outside it that the library rests on; which modules a file sees (its imports, and theirs); the namespaces there
    are, and where; and the private declarations of each module, by the name their file calls them."""

    def __init__(self, declarations: Iterable[tuple[str, str]], imports: dict[str, list[str]], line=None,
                 result=None):
        """``declarations``: each (name, module). ``imports``: the library's modules, each with what it imports.
        ``line``: the line a declaration of the library starts at in its file, as a function of its name (None when
        it is not known), by which a file's later declarations are kept from its earlier examples. ``result``: the
        declaration at the head of the type a declaration ends in, as a function of its name (`result_head` of its
        signature), by which the fields of `c.foo` and `(f x).foo` are found; without it they are not."""
        self.module: dict[str, str] = {}
        self.imports, self.line, self.result = imports, line, result
        #: a namespace → the library's modules that declare something in it; None when one outside the library does
        self.namespaces: dict[str, set[str] | None] = {}
        self.private: dict[tuple[str, str], str] = {}
        self.last: dict[str, str | None] = {}  # a last component → the one name that ends in it, None when several
        self._sees: dict[str, frozenset[str]] = {}
        for name, module in declarations:
            self.module[name] = module
            m = PRIVATE.match(name)
            short = name
            if m:
                short = m.group(2)
                self.private[(m.group(1), short)] = name
            at = short.rfind(".")
            self.last[short[at + 1:]] = None if short[at + 1:] in self.last else name
            while at > 0:
                short = short[:at]
                if module not in imports:
                    self.namespaces[short] = None
                elif self.namespaces.setdefault(short, set()) is not None:
                    self.namespaces[short].add(module)
                at = short.rfind(".")

    def is_project(self, name: str) -> bool:
        return self.module.get(name) in self.imports

    def sees(self, module: str) -> frozenset[str]:
        """The library's modules whose declarations a module sees: itself, what it imports, and so on."""
        if module not in self._sees:
            if len(self._sees) > 64:
                self._sees.clear()
            seen, todo = {module}, [module]
            while todo:
                for m in self.imports.get(todo.pop(), ()):
                    if m not in seen and m in self.imports:
                        seen.add(m)
                        todo.append(m)
            self._sees[module] = frozenset(seen)
        return self._sees[module]

    def has_namespace(self, name: str, module: str) -> bool:
        """Whether ``name`` is a namespace in the file of ``module``: something it sees is declared in it."""
        homes = self.namespaces.get(name, ())
        return homes is None or (bool(homes) and not homes.isdisjoint(self.sees(module)))

    def find(self, name: str, module: str, before: int = 0) -> str | None:
        """The declaration called ``name`` at line ``before`` of the file of ``module``, if it sees one there: one of
        its own, private or not, that starts above that line; or one of a module it imports (one outside the library
        counts as seen: the dataset has not what imports it)."""
        mine = self.private.get((module, name))
        home = module if mine else self.module.get(name)
        if home is None:
            return None
        if home == module:
            at = self.line(mine or name) if self.line and before else None
            return None if at is not None and at >= before else mine or name
        return None if home in self.imports and home not in self.sees(module) else name


#: `(x := e)`: what follows the name of an argument.
NAMED_ARGUMENT = re.compile(r"\s*:=")
#: A private declaration's name as Lean holds it: `_private.<its module>.0.<the name it was given>`.
PRIVATE = re.compile(r"_private\.(.+?)\.0\.(.+)")


class Scope:
    """Where a statement stands: its file's module, the namespaces it is in (innermost last), what is opened (each
    with the namespaces it was opened in), and the variables in scope, each with the head of its type."""

    def __init__(self, module: str = "", namespaces: Iterable[str] = (), opened: Iterable[tuple[str, tuple]] = (),
                 variables: dict | None = None, line: int = 0):
        self.module, self.namespaces, self.line = module, list(namespaces), line
        self.opened, self.variables = list(opened), dict(variables or {})

    @staticmethod
    def around(namespaces: Iterable[str]) -> list[str]:
        """The namespaces a place is in, innermost first: of `A.B` then `C`, `A.B.C`, `A.B`, `A`."""
        parts: list[str] = []
        for ns in namespaces:
            parts += [p for p in ns.split(".") if p != "_root_"] if not ns.startswith("_root_") else ns.split(".")[1:]
        return [".".join(parts[:k]) for k in range(len(parts), 0, -1)]

    def opens(self, names: Names) -> list[str]:
        """The namespaces opened, as Lean resolves each `open A` (`Lean.ResolveName.resolveNamespace`): `A` under the
        innermost namespace around the `open` that has it, the root last, and under each namespace opened before
        it that has it."""
        out: dict[str, None] = {}
        for raw, around in self.opened:
            if raw.startswith("_root_."):
                scoped, under = [raw[7:]], []
            else:
                scoped, under = [f"{p}.{raw}" for p in self.around(around)] + [raw], [f"{o}.{raw}" for o in out]
            there = lambda tried: [n for n in tried if names.has_namespace(n, self.module)]
            for ns in there(scoped)[:1] + there(under):
                out.setdefault(ns)
        return list(out)

    def candidates(self, parts: list[str], names: Names) -> tuple[list[str], int]:
        """What a dotted name may stand for, as Lean resolves a name (`Lean.ResolveName.resolveGlobalName`), and how
        many of its components that takes: the longest head of it that is a declaration, the rest being fields. A
        declaration of a namespace around it, the innermost that has one, hides the others; else it is the one at
        the root or in a namespace opened, and several of those are an overloaded name, which only elaboration
        settles."""
        if parts and parts[0] == "_root_":
            for k in range(len(parts), 1, -1):
                hit = names.find(".".join(parts[1:k]), self.module, self.line)
                if hit:
                    return [hit], k
            return [], 0
        around, opens = self.around(self.namespaces), None
        found = lambda tried: [h for h in (names.find(n, self.module, self.line) for n in tried) if h]
        for k in range(len(parts), 0, -1):
            tail = ".".join(parts[:k])
            hits = found(f"{ns}.{tail}" for ns in around)[:1]
            if not hits:
                opens = self.opens(names) if opens is None else opens
                hits = found([tail] + [f"{o}.{tail}" for o in opens])
            if hits:
                return list(dict.fromkeys(hits)), k
        return [], 0

    def type_of(self, written: str, names: Names) -> str | None:
        """The declaration a type's head stands for, as it is written (`T` of `x : T …`), if it is just one."""
        parts = split_name(written)
        hits, used = self.candidates(parts, names)
        return hits[0] if len(hits) == 1 and used == len(parts) else None

    def applied(self, code: str, dot: int, local: dict, names: Names) -> str | None:
        """The head of the type of a term in brackets, for the `.` at ``dot`` that follows it, `(f a b).foo`: the
        type `f` ends in (`Names.result`), when the term starts with one declaration's name."""
        inner = bracketed(code, dot)
        m = IDENT.match(inner.lstrip("@↑ ")) if inner else None
        if not m or names.result is None:
            return None
        parts = [p.strip("«»") for p in split_name(m.group())]
        if parts[0] in local:
            return None
        hits, used = self.candidates(parts, names)
        return names.result(hits[0]) if len(hits) == 1 and used == len(parts) else None

    def fields(self, head: str | None, written: str, parts: list[str], names: Names, out: dict) -> None:
        """Follow the fields `.f.g…` of a term into ``out``: from a term of type ``head`` (a declaration), `f` is
        `head.f`, and `g` a field of the type that ends in; from a type the dataset has not, ``written`` as it
        is in the text, `f` is still looked for (the library may say something of it, `Nat.foo`); and a field
        not found so is the one declaration that ends in its name, if there is just one (`only`)."""
        for k, f in enumerate(parts):
            hit = None
            if head:
                hit = names.find(f"{head}.{f}", self.module, self.line)
            elif written and k == 0:
                tried = split_name(written) + [f]
                hits, used = self.candidates(tried, names)
                hit = hits[0] if len(hits) == 1 and used == len(tried) else None
            if hit is None:
                hit = self.only(f, names)
            if hit and names.is_project(hit):
                out.setdefault(hit)
            head = names.result(hit) if hit and names.result else None

    def only(self, field: str, names: Names) -> str | None:
        """The field of a term whose type is not in sight, `(f x).foo`: the library's declaration `….foo` when the
        dataset has that one declaration ending in `.foo` and no other, and the file sees it."""
        name = names.last.get(field)
        if not name or "." not in name or not names.is_project(name):
            return None
        m = PRIVATE.match(name)
        return name if names.find(m.group(2) if m else name, self.module, self.line) == name else None

    def resolve(self, statement: str, names: Names) -> list[str]:
        """The declarations of the library that a statement names, each once, in the order they come. A name whose
        head is a variable is that variable's field (`x.foo` for `x : T …` is `T.foo`), and so is the field of a
        term whose type is written, `(e : T …).foo`, or is the type a declaration ends in, `c.foo` and `(f a).foo`
        (`fields`). An overloaded name is the library's declaration when just one of what it may be is the
        library's, and is left out otherwise."""
        local = {**self.variables, **binders(statement)}
        out: dict[str, None] = {}
        for m in IDENT.finditer(statement):
            parts = [p.strip("«»") for p in split_name(m.group())]
            if NAMED_ARGUMENT.match(statement, m.end()) and statement[:m.start()].rstrip().endswith("("):
                continue  # `(x := e)`: the name of an argument
            if m.start() and statement[m.start() - 1] == ".":  # the field of a term
                written = ascribed(statement, m.start() - 1)
                head = self.type_of(written, names) if written else self.applied(statement, m.start() - 1, local, names)
                self.fields(head, written, parts, names, out)
            elif parts[0] in local:
                written = local[parts[0]]
                self.fields(self.type_of(written, names) if written else None, written, parts[1:], names, out)
            else:
                hits, used = self.candidates(parts, names)
                if len(hits) == 1 or sum(map(names.is_project, hits)) == 1:
                    hit = next((h for h in hits if names.is_project(h)), None)
                    if hit:
                        out.setdefault(hit)
                if hits and used < len(parts):  # `c.foo`: a field of what `c` is
                    head = names.result(hits[0]) if len(hits) == 1 and names.result else None
                    self.fields(head, "", parts[used:], names, out)
        return list(out)


def bracketed(code: str, dot: int) -> str:
    """What is in the brackets that close just before the `.` at ``dot``, `(…).foo`; "" when none do."""
    if dot == 0 or code[dot - 1] != ")":
        return ""
    depth, i = 0, dot - 1
    while i >= 0:
        depth += 1 if code[i] in CLOSERS else -1 if code[i] in OPENERS else 0
        if depth == 0:
            return code[i + 1:dot - 1]
        i -= 1
    return ""


def result_head(signature: dict | None) -> str | None:
    """The declaration at the head of the type a declaration ends in, from its signature (a row of the dataset's
    signature facet: its text, `name binders : type`, and the constants in it as [start, stop, name]): `Measure` of
    `circularLaw : Measure ℂ`, and of `f (a : A) : B → Measure ℂ`. None when the type does not start with a name."""
    if not signature or not signature.get("text"):
        return None
    text, depth, colon, arrow = signature["text"], 0, None, None
    for i, c in enumerate(text):
        if c in OPENERS:
            depth += 1
        elif c in CLOSERS:
            depth -= 1
        elif depth == 0 and colon is None and c == ":" and text[i - 1:i].isspace() and text[i + 1:i + 2] != "=":
            colon = i
        elif depth == 0 and colon is not None and c == "→":
            arrow = i
    if colon is None:
        return None
    at = (arrow if arrow is not None else colon) + 1
    while at < len(text) and text[at].isspace():
        at += 1
    return next((const for start, _, const in signature.get("refs") or [] if start == at), None)


def ascribed(code: str, dot: int) -> str:
    """The head of the type a term is given, for the `.` at ``dot`` that follows it: `T` of `(e : T …).foo`; ""
    when what stands before the dot is no such term."""
    depth, inner = 0, bracketed(code, dot)
    for k, c in enumerate(inner):
        depth += 1 if c in OPENERS else -1 if c in CLOSERS else 0
        if depth == 0 and c == ":" and inner[k + 1:k + 2] != "=" and inner[k - 1:k] != ":":
            m = IDENT.match(inner[k + 1:].lstrip())
            return m.group() if m else ""
    return ""


def split_name(name: str) -> list[str]:
    return re.findall(PART, name)


def binders(code: str) -> dict[str, str]:
    """The variables a piece of code binds, each with the head of its type ("" when it has none in sight): those of
    a binder group, `(x y : T …)`, at any depth, and those after `∀`, `∃`, `fun`, `let` and the like (`∀ x : T, …`
    gives its type too), or before the bar of `{x | …}`."""
    out: dict[str, str] = {}
    for m in GROUP.finditer(code):
        for name in m.group(1).split():
            out[name.strip("«»")] = m.group(2) or ""
    for m in BINDERS.finditer(code):
        head = TYPED.match(code, m.end())
        for name in re.findall(PART, re.sub(r"[(){}\[\]⦃⦄⟨⟩]", " ", m.group(1))):
            out.setdefault(name.strip("«»"), head.group(1) if head and "(" not in m.group(1) else "")
    return out


def opened(code: str) -> list[str]:
    """The namespaces an `open` command opens, given what follows the word: `A B`, `scoped A`, `A hiding x`,
    `A renaming x → y`, `A (x y)`."""
    code = re.sub(r"\([^)]*\)", " ", code)
    code = re.split(r"\b(?:hiding|renaming)\b", code)[0]
    return [m.group() for m in IDENT.finditer(code) if m.group() not in ("scoped", "in")]


def statement_end(code: str, start: int, stop: int) -> int | None:
    """Where the statement that starts at ``start`` (after `example`) ends, before ``stop``: at the `:=`, `where` or
    alternative `|` that starts its proof, outside every bracket. A `:=` after a `let` or `have` of the statement
    is that binding's; a `|` is an alternative when a `=>` follows it before any `:=` (else it is `|x|`)."""
    depth, pending = 0, 0
    tokens = list(TOKEN.finditer(code, start, stop))
    for k, m in enumerate(tokens):
        t = m.group()
        if t in OPENERS:
            depth += 1
        elif t in CLOSERS:
            depth = max(depth - 1, 0)
        elif depth:
            continue
        elif t in ("let", "have"):
            pending += 1
        elif t == ":=":
            if pending:
                pending -= 1
            else:
                return m.start()
        elif t == "where":
            return m.start()
        elif t == "|":
            d = 0
            for later in tokens[k + 1:]:
                u = later.group()
                d += 1 if u in OPENERS else -1 if u in CLOSERS else 0
                if d == 0 and u == "=>":
                    return m.start()
                if d == 0 and u == ":=":
                    break
    return None


def clip(text: str, cap: int) -> str:
    return text if len(text) <= cap else text[:cap - 1].rstrip() + "…"


def dedent(text: str, column: int) -> str:
    """A statement as its page shows it: its later lines moved left by the column its first line starts at."""
    lines = text.split("\n")
    return "\n".join([lines[0]] + [ln[min(column, len(ln) - len(ln.lstrip())):] for ln in lines[1:]])


def read(path: str, text: str, module: str = "") -> tuple[list[tuple[Example, Scope, str]], list[Skipped]]:
    """The examples of one file, each with the scope its statement is read in and its statement as code (comments
    blanked), and those that could not be cut. ``module`` is the file's module, which its scopes carry."""
    code, comments = mask(text)
    if not re.search(r"\bexample\b", code):
        return [], []
    starts = [0]
    for m in re.finditer("\n", text):
        starts.append(m.end())
    line_of = lambda pos: bisect_right(starts, pos)  # from 1
    lines = code.split("\n")
    indent = [len(ln) - len(ln.lstrip()) if ln.strip() else None for ln in lines]
    comment_at = {line_of(a): (a, b, doc) for a, b, doc in comments}  # by the line it starts on
    comment_end = {line_of(max(b - 1, a)): (a, b, doc) for a, b, doc in comments}

    # The scope at each position: the commands that change it, at the start of a line.
    stack: list[tuple[str, str, int, dict]] = []  # (kind, name, opens before, variables before)
    opens: list[tuple[str, tuple]] = []  # (what is opened, the namespaces it was opened in)
    variables: dict[str, str] = {}
    events: list[tuple[int, Scope]] = [(0, Scope(module))]
    inside = lambda: tuple(name for k, name, _, _ in stack if k == "namespace" and name)
    once: dict[int, list[str]] = {}  # `open … in`: the line it is on → what it opens, for the command it heads
    for m in re.finditer(r"^(?:@\[[^\]\n]*\]\s*)?(?:(?:public|private|noncomputable|meta)\s+)*"
                         r"(namespace|section|end|open|variable|mutual)\b([^\n]*)", code, re.M):
        kind, rest = m.group(1), m.group(2)
        if kind == "open":
            # an `open` runs to the next command; `in` at its end hands it to that command alone
            stop = m.end()
            while stop < len(code) and code.startswith("\n ", stop):
                nxt = code.find("\n", stop + 1)
                nxt = len(code) if nxt < 0 else nxt
                rest, stop = rest + code[stop:nxt], nxt
            if re.search(r"\bin\s*$", rest) or re.search(r"\bin\s+(?:example|theorem|lemma|def|instance|abbrev)\b", rest):
                once[line_of(m.start())] = opened(re.split(r"\bin\b", rest)[0])
                continue
            opens = opens + [(name, inside()) for name in opened(rest)]
        elif kind == "variable":
            stop = m.end()
            while stop < len(code) and code.startswith("\n ", stop):
                nxt = code.find("\n", stop + 1)
                nxt = len(code) if nxt < 0 else nxt
                rest, stop = rest + code[stop:nxt], nxt
            if re.search(r"\bin\s*$", rest):
                continue
            variables = {**variables, **binders(rest)}
        elif kind in ("namespace", "section"):
            name = (IDENT.match(rest.strip()) or re.match("", "")).group()
            stack.append((kind, name, len(opens), variables))
        elif kind == "end":
            if stack:
                _, _, n_open, variables = stack.pop()
                opens = opens[:n_open]
        else:
            continue
        events.append((m.end(), Scope(module, inside(), opens, variables)))
    event_at = [e[0] for e in events]

    found, skipped = [], []
    for m in re.finditer(r"\bexample\b", code):
        at = m.start()
        if at and WORD_BEFORE.match(code[at - 1]):
            continue  # `Foo.example`, `my_example`
        row = line_of(at)
        before = code[starts[row - 1]:at]
        # What stands before it on its line is its modifiers, or it is no command (`(example …)` in a macro).
        rest = re.sub(r"@\[[^\]]*\]", " ", before)
        head_open = None
        if re.search(r"\bin\s*$", rest):  # `open Foo in example …` on one line
            mo = re.match(r"\s*open\b(.*)\bin\s*$", rest)
            if not mo:
                continue
            head_open, rest = opened(mo.group(1)), ""
        if any(w not in MODIFIERS for w in rest.split()):
            continue
        column = len(before) - len(before.lstrip()) if before.strip() else len(before)
        level = indent[row - 1] or 0
        # Its last line: the one before the next line that starts no deeper, and goes on with nothing.
        last = row
        for k in range(row, len(lines)):
            if indent[k] is None:
                continue
            if indent[k] <= level and not CONTINUES.match(lines[k]):
                break
            last = k + 1
        stop = starts[last] if last < len(starts) else len(code)
        # The lines that head it: attributes and modifiers, `open … in`, its docstring; or the line comments just above.
        first, extra, doc = row, list(head_open or []), ""
        k = row - 1
        while k >= 1:
            if indent[k - 1] is not None:  # code
                if k in once and (indent[k - 1] or 0) <= level:
                    extra += once[k]
                elif not HEADS.fullmatch(lines[k - 1]):
                    break
                first, k = k, k - 1
                continue
            c = comment_end.get(k)
            if not c or doc or code[starts[line_of(c[0]) - 1]:c[0]].strip():
                break  # a blank line; or a comment after code on its line, which belongs to that line
            top = line_of(c[0])
            if c[2]:
                doc, first, k = text[c[0] + 3:c[1] - 2], top, top - 1
                continue
            if not text.startswith("--", c[0]):
                break  # a block comment that is no docstring heads a part of the file, not an example
            while top - 1 in comment_end and text.startswith("--", comment_end[top - 1][0]) \
                    and not code[starts[top - 2]:comment_end[top - 1][0]].strip():
                top -= 1
            doc = "\n".join(text[comment_at[j][0] + 2:comment_at[j][1]].strip() for j in range(top, k + 1))
            break
        end = statement_end(code, m.end(), stop)
        if end is None:
            skipped.append(Skipped(path, row, "no `:=`, `where` or alternative ends its statement"))
            continue
        if not code[m.end():end].strip():
            # `example := foo`: it states no type, and what it checks is its value, which stands for its statement
            end = len(code[:stop].rstrip())
        base = events[bisect_right(event_at, at) - 1][1]
        scope = Scope(module, base.namespaces, base.opened + [(name, tuple(base.namespaces)) for name in extra],
                      base.variables, row)
        statement = dedent(text[at:end].rstrip(), column)
        ex = Example(path, first, last, clip(statement, STATEMENT_CAP), clip(" ".join(doc.split()), DOC_CAP),
                     span=(at, end), lines=(row, line_of(max(at, len(text[:end].rstrip()) - 1))))
        found.append((ex, scope, code[at:end]))
    return found, skipped


def collect(source: Path, modules: Iterable[tuple[str, str]], names: Names,
            exact=None) -> tuple[list[Example], list[Skipped]]:
    """Every example of the library's files, given as (module, path relative to the checkout ``source``), each with
    the declarations of the library its statement names; and those whose statement could not be cut. ``exact``, when
    given, is asked first what an example names (a function of the example: a list, or None when it does not know):
    the build gives what Lean itself recorded (scripts/example_references.py), and the text is read only for an
    example that has no such answer, which is then marked (`Example.exact`). A file that is
    not there gives none; neither does one this module fails on, which is said among the skipped (its line 0), so
    that a file it cannot read costs the site that file's examples and not its build."""
    examples, skipped = [], []
    for module, path in modules:
        try:
            raw = (Path(source) / path).read_bytes()
        except OSError:
            continue
        if b"example" not in raw:
            continue
        try:
            found, missed = read(path, raw.decode("utf-8", errors="replace"), module)
            for ex, scope, code in found:
                known = exact(ex) if exact else None
                ex.exact = known is not None
                ex.names = known if ex.exact else scope.resolve(code, names)
        except Exception as e:  # noqa: BLE001
            skipped.append(Skipped(path, 0, f"its examples could not be read: {type(e).__name__}: {e}"))
            continue
        skipped += missed
        examples += [ex for ex, _, _ in found]
    return examples, skipped


def ranked(examples: list[Example], path: str) -> list[Example]:
    """A declaration's examples in the order its page lists them: those of its own file first, then those of its
    folder, then the others; in each, by file and line."""
    folder = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
    return sorted(examples, key=lambda e: (e.path != path, not (folder and e.path.startswith(folder)), e.path, e.line))


def by_declaration(examples: Iterable[Example]) -> dict[str, list[Example]]:
    """Declaration → the examples whose statement names it."""
    out: dict[str, list[Example]] = {}
    for ex in examples:
        for name in ex.names:
            out.setdefault(name, []).append(ex)
    return out
