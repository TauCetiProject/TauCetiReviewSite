"""A docstring fix to the library, proposed as a pull request.

When a no is right about the prose and not the Lean (a docstring that says more, or other, than the
declaration does), the model may propose edits to that declaration's file. An edit replaces text
found exactly once, and both the text it replaces and the text it puts there lie inside one doc
comment (`/-- … -/` or `/-! … -/`): the new text has no comment delimiters, so it cannot reach the
code. Lines stay within 100 characters. `apply_edits` checks all this on the file as it is on the
library's `main`; the file is then built (only comments changed, but a build is cheap) before the
branch is pushed.

Double quotes. Tau Ceti's source guard (TauCetiTools' `check_source_options.py`) does not skip a
comment that has a double quote, as it skips other comments: it reads it as code, and refuses the
file if it finds one of its tokens there (`set_option`, `meta`, `macro`, `#eval`, …). So the new
text has no double quote, with one exception. A file whose docstrings are Verso
(`set_option doc.verso true`, see docs/verso-docstrings.md in Tau Ceti) needs them in the arguments
of a role: `{cite "key"}`, `{name (scope := "TauCeti.Other.Module")}`. There, and only there, a
double quote is let through, around a plain string; and since the guard then reads the whole comment,
the comment may hold none of the guard's tokens (`guard_tokens`), which is what the guard would
refuse. The same holds for an edit to a comment that already had a double quote.

A model may quote the doc comment's own closing `-/` (or opening `/--`, `/-!`) at the same end of
both texts. That delimiter stays where it was, so it is left out of the edit before the checks.
"""
from __future__ import annotations

import re

MAX_EDITS, MAX_LEN, MAX_LINE = 3, 3000, 100
OPENERS, CLOSER = ("/--", "/-!"), "-/"

#: The command that makes a file's docstrings Verso: this whole line, at column 0 (the one `set_option` Tau Ceti's
#: source guard allows).
VERSO_OPTION = "set_option doc.verso true"
#: The same for the whole library, in its lakefile's `leanOptions`. On 2026-12-11 the lakefile does not set it: Tau
#: Ceti says the option moves there once every module is converted, and how it will be written is not known. This
#: reads `doc.verso = true`, also under `weak.`; if it is written otherwise, a file without the line counts as
#: Markdown and a double quote is refused, as before.
LAKEFILE_VERSO = re.compile(r"(?<![\w.-])(?:weak\.)?doc\.verso\s*=\s*true\b")
#: A Verso role with arguments, `{cite "key"}`, `{name (scope := "TauCeti.Foo")}`: braces on one line, the role's
#: name, a space, its arguments.
ROLE_WITH_ARGUMENTS = re.compile(r"\{[A-Za-z_][A-Za-z0-9_.]*[ \t][^{}\n]*\}")
#: A string a role's argument may be: a key or a name, with no escape and nothing that could end it early.
PLAIN_STRING = re.compile(r'"[A-Za-z0-9_.:+/\- ]*"')
#: What the guard refuses in a comment it reads as code (in TauCetiTools' check_source_options.py at 2026-12-11:
#: FORBIDDEN_TOKENS, the macro keywords, local or not, the symbol commands, and the attributes that register an
#: elaborator or a macro, between an attribute's brackets). Read more strictly than the guard reads them (a token is
#: part of a longer name here only after a letter or an underscore, where the guard follows Lean's identifiers; like
#: the guard, a qualified `Foo.meta` is refused), so that this never lets through what the guard refuses: on 60,000
#: random comments of such words, 2026-12-11, none.
GUARD_TOKEN = re.compile(
    r"(?<![A-Za-z_])(?:set_option|guard_min_heartbeats|count_heartbeats|meta|unsafe|elab|elab_rules|"
    r"initialize|builtin_initialize|run_cmd|run_elab|run_tac|run_meta|by_elab|macro|macro_rules)(?![A-Za-z0-9_'?])|"
    r"#eval|#count_heartbeats|"
    r"(?:@\s*\[|(?<![A-Za-z_])attribute\s*\[)[^\]]*?(?<![A-Za-z_])(?:builtin_)?(?:command_elab|term_elab|"
    r"doElem_elab|tactic|grind_tactic|try_tactic|macro|app_unexpander|delab|inductive_elab|init)(?![A-Za-z0-9_'?])")


def is_verso(text: str, lakefile: str = "") -> bool:
    """Whether the file's docstrings are Verso: it has the option's line, or the library's lakefile sets it."""
    return any(line.rstrip(" \t\r") == VERSO_OPTION for line in text.split("\n")) or \
        LAKEFILE_VERSO.search(lakefile or "") is not None


def without_role_strings(text: str) -> str:
    """`text` without the plain strings in the arguments of its Verso roles: what is left has a double quote only
    where one is not let through."""
    return ROLE_WITH_ARGUMENTS.sub(lambda m: PLAIN_STRING.sub("", m.group(0)), text)


def guard_tokens(comment: str) -> list[str]:
    """What Tau Ceti's source guard would refuse in this comment, if it has a double quote (the guard then reads it
    as code); nothing if it has none."""
    return sorted({m.group(0) for m in GUARD_TOKEN.finditer(comment)}) if '"' in comment else []


def doc_spans(text: str) -> list[tuple[int, int]]:
    """The doc comments' bodies, as (start, end) offsets: what lies between `/--` or `/-!` and the
    matching `-/` (block comments nest), outside strings and line comments."""
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text[i] == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
        elif text.startswith("/-", i):
            doc = text.startswith(("/--", "/-!"), i) and not text.startswith("/--/", i)
            start = i + (3 if doc else 2)
            depth, j = 1, i + 2
            while j < n and depth:
                if text.startswith("/-", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("-/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            if doc and depth == 0:
                out.append((start, j - 2))
            i = j
        else:
            i += 1
    return out


def inside(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    return any(s <= start and end <= e for s, e in spans)


def unquote(old: str, new: str) -> tuple[str, str]:
    """`old` and `new` without a doc comment delimiter that both quote at the same end."""
    if old.endswith(CLOSER) and new.endswith(CLOSER):
        old, new = old[:-len(CLOSER)], new[:-len(CLOSER)]
    for d in OPENERS:
        if old.startswith(d) and new.startswith(d):
            old, new = old[len(d):], new[len(d):]
    return old, new


def apply_edits(text: str, edits: list[dict], lakefile: str = "") -> tuple[str | None, str | None]:
    """The file with `edits` made, or None and why not. `lakefile` is the library's, which may make every file's
    docstrings Verso."""
    verso = is_verso(text, lakefile)
    if not edits:
        return None, "no edits"
    if len(edits) > MAX_EDITS:
        return None, f"at most {MAX_EDITS} edits"
    for e in edits:
        old, new = unquote(e.get("old") or "", e.get("new") or "")
        if not old:
            return None, "an edit's old text is empty"
        if len(old) > MAX_LEN or len(new) > MAX_LEN:
            return None, f"an edit is longer than {MAX_LEN} characters"
        if "/-" in new or "-/" in new:
            return None, "the new text has comment delimiters"
        if '"' in (without_role_strings(new) if verso else new):
            return None, "the new text has a double quote" + (
                " outside a Verso role's arguments (as in {cite \"key\"})" if verso else
                ", which a file whose docstrings are Markdown does not need") + \
                ": the library's source guard reads a comment that has one as code"
        if "\t" in new:
            return None, "the new text has a tab"
        k = text.count(old)
        if k != 1:
            return None, ("the old text was not found" if k == 0 else "the old text is found more than once") + \
                f": {old[:80]!r}"
        at = text.index(old)
        if not inside(doc_spans(text), at, at + len(old)):
            return None, f"the old text is not inside a doc comment: {old[:80]!r}"
        text = text[:at] + new + text[at + len(old):]
        spans = doc_spans(text)
        if not inside(spans, at, at + len(new)):
            return None, "the new text is not inside a doc comment"
        comment = next(text[s:e] for s, e in spans if s <= at and at + len(new) <= e)
        if found := guard_tokens(comment):
            return None, f"the comment would have a double quote and {', '.join(found)}: the library's source guard " \
                "reads a comment with a double quote as code, and refuses that"
        first, last = text.rfind("\n", 0, at) + 1, text.find("\n", at + len(new))
        for line in text[first:last if last >= 0 else len(text)].split("\n"):
            if len(line) > MAX_LINE:
                return None, f"a line would be longer than {MAX_LINE} characters"
    return text, None
