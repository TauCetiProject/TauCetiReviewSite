"""The roadmaps' tagged Checks, and the library's examples that carry their tags.

A roadmap of TauCetiProject/TauCetiRoadmap states, under a target, the Checks that test it: sanity checks of a key
definition or theorem. Once the target is formalised a Check is an `example` of the library, and nothing ties the
two but a tag: a name in italics that heads the Check in the roadmap's README (`- *test_noetherian*: …`) and the
example's docstring in the library (`/-- *test_noetherian*: … -/`). Few have one: at TauCetiRoadmap 29845f93da88 and
Tau Ceti d5573ad059a8 (2026-12-09), of the roadmaps' Checks (about 146,000 bullets and sentences under a "Checks"
heading, in 1,060 READMEs) about 2,300 are tagged, and 166 of the library's 9,991 examples are.

This module reads the tagged Checks out of a checkout of the roadmaps (`tagged_checks`), and ties an example to a
Check when its docstring's tag is a Check's tag, letter for letter, and that tag names one target alone
(`Checks.of`). It does not guess: an example with no tag, or a Check with none, is tied to nothing, and neither is a
tag that two targets use. Nothing here writes to the roadmaps or reads them but as text.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

REPO = "TauCetiProject/TauCetiRoadmap"
#: Where the roadmaps are in their repository: each a folder with a README.md.
FOLDERS = ("TauCetiRoadmap", "Completed")
HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
#: The line that opens a target's Checks: `**Checks.**`, `*Check:*`, `#### Checks`, `Checks:`, `**Endpoint checks.**`.
#: What follows it on the line is a Check too.
OPENS = re.compile(r"^\s*(?:#{2,6}\s+.*\b[Cc]hecks?\b.*|\*{1,2}[^*\n]{0,40}\b[Cc]hecks?\b[^*\n]{0,20}\*{1,2}[.:]?|[Cc]hecks?[.:])(.*)$")
BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
#: A name: Lean's kind, with an underscore or a dot in it, so that a word in italics is not one.
NAME = r"[A-Za-z_][\w']*(?:\.[A-Za-z_][\w']*)*"
#: A tag where a Check is given it: a name in italics, then (after a remark in brackets, if any) what separates a tag
#: from its Check or from the next tag. A name in italics in the middle of a sentence is a mention, not a tag.
TAG = re.compile(r"(?<![\w*])\*(" + NAME + r")\*(?![\w*])(?=(?:\s*\([^)\n]*\))?\s*(?::|,|;|—|–|\band\b|$))")
#: The tags that head an example's docstring: in italics, bold or backquotes, several if separated by commas.
LEADS = re.compile(r"^\s*(?:(?:\*\*?|`)(" + NAME + r")(?:\*\*?|`)\s*(?:,|\band\b)?\s*)+(?::|—|–|\.|\(|$)")
LEAD = re.compile(r"(?:\*\*?|`)(" + NAME + r")(?:\*\*?|`)")


def is_tag(name: str) -> bool:
    return "_" in name or "." in name


@dataclass(frozen=True)
class Check:
    """A tagged Check of a roadmap: its tag, its roadmap (the folder of its README under `TauCetiRoadmap/`, or
    with `Completed/` before it), the heading it is under and that heading's line, the README and line it is on,
    and the tag as the README writes it, which is another when this is the full form of a tag written short
    (`*Foo.test_a*, *test_b*` gives `test_b` and, of the same Check, `Foo.test_b`)."""
    tag: str
    roadmap: str
    target: str
    target_line: int
    file: str
    line: int
    written: str = ""

    @property
    def key(self) -> str:
        """Its target, as the site's data names it: the README and the heading's line."""
        return f"{self.file}#L{self.target_line}"


def items(text: str):
    """The Checks of a README, tagged or not: each as (the heading it is under, that heading's line, its own line,
    its text on one line). A Check is a bullet under a line that opens Checks (`OPENS`), or the paragraph there."""
    lines = text.split("\n")
    heading, heading_line, i, fenced = "", 0, 0, False
    while i < len(lines):
        ln = lines[i]
        if ln.lstrip().startswith("```"):
            fenced = not fenced
        h = None if fenced else HEADING.match(ln)
        if h and not re.search(r"\b[Cc]hecks?\b", h.group(2)):
            heading, heading_line = h.group(2), i + 1
        m = None if fenced else OPENS.match(ln)
        i += 1
        if not m:
            continue
        cur = [i, m.group(1).strip()] if m.group(1).strip() else None
        while i < len(lines):
            ln = lines[i]
            if HEADING.match(ln) or OPENS.match(ln):
                break
            if not ln.strip():
                if cur:
                    yield heading, heading_line, cur[0], cur[1]
                    cur = None
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                nxt = BULLET.match(lines[j]) if j < len(lines) else None
                if nxt and not nxt.group(1):  # the bullets go on after a blank line
                    i = j
                    continue
                break
            b = BULLET.match(ln)
            if b and not b.group(1):
                if cur:
                    yield heading, heading_line, cur[0], cur[1]
                cur = [i + 1, b.group(2)]
            elif cur:
                cur[1] += " " + ln.strip()
            else:
                cur = [i + 1, ln.strip()]
            i += 1
        if cur:
            yield heading, heading_line, cur[0], cur[1]


def tags_in(text: str) -> list[tuple[str, str]]:
    """The tags a Check is given, each as (the tag, the tag as written): as written; and for a tag written short
    after a longer one of the same Check, `*Foo.test_a*, *test_b*`, its full form too (`Foo.test_b`)."""
    out, prefix = [], ""
    for m in TAG.finditer(text):
        name = m.group(1)
        if not is_tag(name):
            continue
        out.append((name, name))
        if "." in name:
            prefix = name.rsplit(".", 1)[0]
        elif prefix:
            out.append((f"{prefix}.{name}", name))
    return out


def readmes(root: Path):
    """The roadmaps' READMEs in a checkout, each as (its path in the repository, its roadmap's name)."""
    for folder in FOLDERS:
        for f in sorted((Path(root) / folder).rglob("README.md")) if (Path(root) / folder).is_dir() else ():
            rel = f.relative_to(root).as_posix()
            name = rel[:-len("/README.md")]
            yield rel, name[len("TauCetiRoadmap/"):] if name.startswith("TauCetiRoadmap/") else name


def tagged_checks(root: Path) -> tuple[list[Check], dict]:
    """Every tagged Check of the roadmaps in a checkout, and what was read: `readmes` with Checks, the `checks` there
    are (tagged or not) and how many are `tagged`."""
    out, counted = [], {"readmes": 0, "checks": 0, "tagged": 0}
    for rel, roadmap in readmes(root):
        text = (Path(root) / rel).read_text(encoding="utf-8", errors="replace")
        n = 0
        for heading, heading_line, line, item in items(text):
            n += 1
            tags = tags_in(item)
            counted["tagged"] += bool(tags)
            out += [Check(t, roadmap, heading, heading_line, rel, line, written) for t, written in tags]
        counted["checks"] += n
        counted["readmes"] += bool(n)
    return out, counted


def commit_of(root: Path) -> str:
    """The commit a checkout of the roadmaps is at; empty when it is no checkout."""
    if not (Path(root) / ".git").exists():
        return ""
    r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def leading_tags(doc: str) -> list[str]:
    """The tags that head an example's docstring or comment: `*test_a*: …`, `*test_a*, *test_b* — …`."""
    m = LEADS.match(doc or "")
    return [t for t in LEAD.findall(m.group()) if is_tag(t)] if m else []


class Checks:
    """The roadmaps' tagged Checks of one checkout, by tag."""

    def __init__(self, checks: list[Check], counted: dict | None = None, commit: str = ""):
        self.all, self.counted, self.commit = checks, dict(counted or {}), commit
        self.by_tag: dict[str, list[Check]] = {}
        for c in checks:
            self.by_tag.setdefault(c.tag, []).append(c)

    @classmethod
    def read(cls, root: Path | None) -> "Checks":
        """Those of a checkout; none without one."""
        if root is None or not Path(root).is_dir():
            return cls([])
        return cls(*tagged_checks(Path(root)), commit=commit_of(Path(root)))

    def of(self, tag: str) -> Check | None:
        """The Check a tag names: the first that has it, when every Check that has it is of one target. A tag that
        two targets use names none."""
        found = self.by_tag.get(tag) or []
        return found[0] if found and len({c.key for c in found}) == 1 else None

    def url(self, file: str, line: int) -> str:
        return f"https://github.com/{REPO}/blob/{self.commit or 'main'}/{file}#L{line}"

    def targets(self) -> dict[str, list[Check]]:
        """Target → its tagged Checks, in the README's order, each as it is written."""
        out: dict[str, list[Check]] = {}
        for c in self.all:
            if c.tag == c.written:
                out.setdefault(c.key, []).append(c)
        return out
