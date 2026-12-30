"""A form about a commit of the library that has no dataset: which dataset its record is made from instead.

The site does not extract a dataset of every commit: each run of follow.yml takes hours, and goes on to the newest docs.
evidence-store's intake took a missing dataset for one still being built, and waited for that commit's own, so a report
of a commit passed over waited for good, and so did every `/fixed` and `/withdraw` under it, which need its record.

Here a form whose commit has no dataset is read at the first published dataset of a later commit that contains it
(`Reader`), and its reply says so. What the declaration meant at the commit itself is in no dataset, so the datasets on
either side of it are compared, by the meaning hash:

- the same in both (of a test, the declaration that tests it too): the record is made at the later one, whatever the form;
- not the same, or not to be compared: a no, a suggestion or a proposed test, which stay open until someone settles them,
  is recorded all the same, and the reply says that the declaration may have changed since. It is made at the later
  dataset, or at the earlier when the later no longer has the declaration. Anything else (a yes, a test, a name) says
  something of a statement its author may not have seen, and is refused: the author is asked to look again.

It waits, as before, while no dataset of a later commit is published, or when GitHub does not answer. A commit that is not
on the library's main will never be in a dataset, and is refused. A form that came to be refused while it waited is told so
by the sweep that finds it, once (`told`); evidence-store's sweeps say no refusal, which its author would never learn of.
What the datasets on either side refused stays refused until the form is edited or the commit has a dataset of its own
(`compared`): with one of them pruned, those left can agree, and say less of the commit than the two that did not.

Once the record is made, evidence-store reads the issue's comments in the same run, under its own rules for who may set
which status: so a `/fixed` or `/withdraw` written meanwhile counts then. A record made late supersedes only what its
reviewer said before it (`as_written`), not a yes they gave while it waited; and a yes read after a later yes or no of its
reviewer, which would have superseded it, is not recorded (`answered_since`).

Of those datasets only the rows wanted are read (`Published.keys`): a whole one is some 9 GB unpacked, and a run can want
several.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tarfile
import tempfile
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from evidence_core import records as rec
from evidence_core.dataset import Dataset, Decl
from evidence_store import forms, github, intake
from evidence_store.intake import Context

COMMIT = re.compile(r"[0-9a-f]{7,40}")
#: The branch of the library that datasets are made of.
MAIN = "main"
#: The forms whose record stays open until someone settles it.
OPEN = ("problem", "question", "challenge")
WAITS = ("The site has no dataset of the library at `{commit}`, and none of a later commit yet. Not every commit gets one: "
         "this will be recorded at the first dataset published of that commit or a later one. Comments made here meanwhile, "
         "`/fixed` and `/withdraw` too, are read then.")


#: How a reply that refuses a form starts, evidence-store's and ours; and one that says it waits, ours and evidence-store's.
REFUSES = "Not recorded yet:"
WAITED = ("The site has no dataset of the library at", "There is no dataset of the library at")
#: The hidden line that ends a refusal: which text of the issue it answers, and whether the datasets on either side of the
#: commit made it.
MARK = re.compile(r"<!-- not-recorded: ([0-9a-f]{12})(; compared)? -->")
PASSED = ("Not recorded: a later answer of yours on `{name}`, `{id}`, stands in place of this one. If this is still your view, "
          "give it in a new form.")


class Refused(LookupError):
    """Why the form cannot be recorded, however long it waits."""


class Published:
    """The published datasets, and where a commit of the library stands among them. A request GitHub does not answer
    raises RuntimeError (`github.gh`)."""

    def __init__(self, config: dict):
        self.library, self.where = config["library"]["repo"], config["datasets"]
        self.root = Path(tempfile.mkdtemp(prefix="evidence-keys-"))
        self.tags = lru_cache(None)(self._tags)
        self.around = lru_cache(None)(self._around)
        self.unpacked = lru_cache(None)(self._unpacked)
        self.datasets_depths = lru_cache(None)(lambda: self.depths(list(self.tags())))

    def _tags(self) -> dict[str, str]:
        """The release of each dataset, by the commit in its tag."""
        prefix = self.where["tag"].split("{")[0]
        releases = github.gh_json("release", "list", "-R", self.where["repo"], "--limit", "1000", "--json", "tagName") or []
        return {t[len(prefix):]: t for t in (r["tagName"] for r in releases)
                if t.startswith(prefix) and COMMIT.fullmatch(t[len(prefix):])}

    def depths(self, commits: list[str]) -> dict[str, int]:
        """How many commits each commit's history has, of those commits the library has: always more than the history of any
        commit it contains, which the dates of two commits do not promise. GitHub counts about ten a second, and
        gives a request ten seconds: so a few at a time."""
        out: dict[str, int] = {}
        for k in range(0, len(commits), 25):
            out.update(self._depths(commits[k:k + 25]))
        return out

    def _depths(self, commits: list[str]) -> dict[str, int]:
        owner, name = self.library.split("/")
        asked = " ".join(f'c{k}: object(expression: "{c}") {{ ... on Commit {{ history {{ totalCount }} }} }}' for k, c in enumerate(commits))
        got = github.gh_json("api", "graphql", "-f", f'query={{ repository(owner: "{owner}", name: "{name}") {{ {asked} }} }}')
        found = got["data"]["repository"]
        return {c: found[f"c{k}"]["history"]["totalCount"] for k, c in enumerate(commits) if found.get(f"c{k}")}

    def contains(self, later: str, commit: str) -> bool:
        """Whether `commit` is `later`, or in its history."""
        return github.gh_json("api", f"repos/{self.library}/compare/{commit}...{later}?per_page=1")["status"] in ("ahead", "identical")

    def _around(self, commit: str) -> tuple[str | None, str | None]:
        """The releases of the nearest datasets on either side of `commit`: of a commit it contains, and of one that
        contains it (it itself, when `commit` is short for one that has a dataset)."""
        tags, mine = self.tags(), self.depths([commit])
        if commit not in mine:
            raise Refused(f"`{commit[:12]}` is not a commit of {self.library}")
        if not self.contains(MAIN, commit):
            raise Refused(f"`{commit[:12]}` is not on the main branch of {self.library}, which the datasets are made of")
        # By depth, a dataset between this commit and another comes before that other: the first that contains it is nearest.
        at, depth = mine[commit], self.datasets_depths()
        order = sorted(depth, key=lambda c: depth[c])
        after = next((c for c in order if depth[c] >= at and self.contains(c, commit)), None)
        before = next((c for c in reversed(order) if depth[c] < at and self.contains(commit, c)), None)
        return tags.get(before), tags.get(after)

    def _unpacked(self, tag: str) -> Path:
        """A directory with the dataset's meta.json and decls.jsonl, and nothing else of it."""
        d = self.root / tag
        d.mkdir(parents=True, exist_ok=True)
        github.gh("release", "download", tag, "-R", self.where["repo"], "-p", self.where["asset"], "-D", str(d), "--clobber")
        archive, wanted = d / self.where["asset"], {"meta.json", "decls.jsonl"}
        with tarfile.open(archive) as t:
            for m in t:
                name = m.name.removeprefix("./")
                if name in wanted and m.isfile():
                    with t.extractfile(m) as src, (d / name).open("wb") as out:
                        shutil.copyfileobj(src, out)
                    wanted.discard(name)
                if not wanted:
                    break
        archive.unlink()
        if wanted:
            raise RuntimeError(f"{tag} lacks {', '.join(sorted(wanted))}")
        return d

    def keys(self, tag: str, names: set[str]) -> Dataset:
        """The dataset `tag` with the declarations of `names` alone: enough to make a record's subject."""
        d, decls = self.unpacked(tag), []
        plain = all(re.fullmatch(r"[!#-\[\]-~]+", n) for n in names)  # a name with other characters can be written escaped
        with (d / "decls.jsonl").open(encoding="utf-8") as f:
            for line in f:
                if not plain or any(n in line for n in names):  # a row is parsed only when it can be one of them
                    row = json.loads(line)
                    if row["name"] in names:
                        decls.append(Decl.from_json(row))
        return Dataset(root=d, meta=json.loads((d / "meta.json").read_text(encoding="utf-8")), decls=decls,
                       by_name={x.name: x for x in decls}, by_meaning={})


@lru_cache(None)
def _published(config: str) -> Published:
    return Published(json.loads(config))


def published(ctx: Context) -> Published:
    """The one `Published` of a run, for the store's library and its datasets."""
    return _published(json.dumps({k: ctx.store.config[k] for k in ("library", "datasets")}))


@dataclass
class Reader:
    """`ctx.dataset` for one form's issue: the dataset of the commit it names or, when that has none, the one its record is
    made from instead. Afterwards: `note`, what the reply adds then; `refused`, why it cannot be recorded; `waits`, the
    commit whose dataset, or a later one, it waits for (`""`, the latest; None when it does not wait). `compared`: the
    datasets on either side of the commit refused the form as it is written now, on this run or an earlier one."""
    ctx: Context
    kind: str
    answers: dict
    note: str = ""
    refused: str = ""
    waits: str | None = None
    compared: bool = False

    def __call__(self, commit: str) -> Dataset:
        if not commit:
            self.waits = ""
            ds = self.ctx.dataset(commit)
            self.waits = None
            return ds
        commit = commit.lower()
        if not COMMIT.fullmatch(commit):
            self.refused = f"`{commit[:60]}` is not a commit: give its hash, or leave the field empty for the latest dataset"
            raise Refused(self.refused)
        missing: Exception | None = None
        try:
            ds = self.ctx.dataset(commit)
            if ds.commit.startswith(commit):  # it is found by the first 12 digits alone
                return ds
        except Exception as e:  # as `intake.lookup` takes it: no dataset, or none yet
            missing = e
        self.waits = commit
        try:
            ds = self.instead(commit, fetched=missing is None)
        except Refused as e:
            self.waits, self.refused = None, str(e)
            raise
        except Exception as e:  # GitHub did not answer: the next run asks again
            raise missing from e
        if ds is None:
            raise missing or intake.DatasetMissing(commit)
        self.waits = None
        return ds

    def instead(self, commit: str, fetched: bool) -> Dataset | None:
        """The dataset to read the form at, or None while there is none. `fetched`: there is one with the first 12 digits
        of `commit`, and it is of another commit."""
        here = published(self.ctx)
        if not fetched and commit[:12] in here.tags():
            return None  # it is published, and could not be fetched just now
        before, after = here.around(commit)
        if after is None:
            return None
        name, test = intake.clean(self.answers.get("decl")), intake.clean(self.answers.get("test")) if self.kind == "test" else ""
        later = here.keys(after, {name, test} - {""})
        if later.commit.startswith(commit):
            return later  # the commit itself, given by fewer digits than its release has
        if self.compared:
            raise Refused(f"there is no dataset of the library at `{commit[:12]}`, and an earlier reply here says why this was not "
                          "recorded without one. Look at it again, and give a commit that has one, or none for the latest")
        earlier = here.keys(before, {name, test} - {""}) if before else None

        def both(n: str) -> tuple[Decl | None, Decl | None]:
            return later.by_name.get(n), earlier.by_name.get(n) if earlier else None

        def unchanged(n: str) -> bool:
            new, old = both(n)
            return bool(new and old and new.meaning and new.meaning == old.meaning
                        and later.hasher.get("meaning") == earlier.hasher.get("meaning"))
        if test and unchanged(name):
            name = test  # a test is of the two of them: what is said below is of the one that is not the same, if any
        new, old = both(name)
        if new is None and old is None:
            self.compared = True
            raise Refused(f"there is no dataset of the library at `{commit[:12]}`, and `{name}` is not a declaration in the "
                          f"nearest ones: {self.at(earlier, 'before it')}{self.at(later, 'after it')}".rstrip(", "))
        lead = f"There is no dataset of the library at `{commit[:12]}`, the commit named here, so this "
        if unchanged(name):
            self.note = (f"{lead}is recorded at the next commit that has one. `{name}` has the same meaning hash in the datasets "
                         "before and after the commit named.")
            return later
        if new is None:
            why = f"`{name}` is no longer in the next one, at `{later.commit[:12]}`"
        elif old is None:
            why = f"`{name}` is not in one before it, so whether it has changed since cannot be told"
        else:
            why = (f"the meaning of `{name}` changed between the ones on either side, `{earlier.commit[:12]}` (meaning hash "
                   f"`{old.meaning}`) and `{later.commit[:12]}` (`{new.meaning}`)")
        if self.kind not in OPEN:
            self.compared = True
            raise Refused(f"there is no dataset of the library at `{commit[:12]}`, and {why}. Look at it again, and give a "
                          "commit that has one, or none for the latest")
        self.note = (f"{lead}is recorded at the {'next' if new else 'last earlier'} commit that has one: "
                     f"{why}. If what this is about has changed already, settle it with a command, as above.")
        return later if new else earlier

    @staticmethod
    def at(ds: Dataset | None, where: str) -> str:
        return f"`{ds.commit[:12]}` {where}, " if ds else ""


def reader(issue: dict, ctx: Context) -> Reader | None:
    """The `Reader` for an issue opened with a form that makes a record of a declaration; None for any other."""
    kind = forms.kind_of(issue.get("labels", []))
    if kind is None or kind == "status" or issue.get("pull_request"):
        return None
    return Reader(ctx, kind, forms.parse(kind, issue.get("body") or "", ctx.store.rubric),
                  compared=any(m[2] for m in marks(issue, issue.get("bot_said", []))))


def as_written(issue: dict, ctx: Context) -> Context:
    """The context to make the record of an issue in: without the yeses given since it was opened, of which evidence-store
    would take the latest for the one that this record supersedes. An issue recorded already is found so."""
    opened = intake.iso(issue.get("created_at", ""))
    if not opened or ctx.store.from_origin(f"{ctx.repo}#{issue['number']}"):
        return ctx
    return replace(ctx, store=replace(ctx.store, records=[
        r for r in ctx.store.records
        if not (r.get("kind") == "review" and r.get("verdict") == "accept" and r.get("at", "") >= opened)]))


def answered_since(r: dict, ctx: Context) -> dict | None:
    """The latest yes or no that the reviewer of `r`, a yes, gave on its declaration since; None for any other record. Read in
    the order they were given, that one would have superseded `r`, and a record kept already names none made later."""
    if (r.get("kind"), r.get("verdict")) != ("review", "accept"):
        return None
    return max((x for x in ctx.store.records if x.get("kind") == "review" and x.get("verdict") in ("accept", "problem")
                and x.get("at", "") >= r["at"] and (x.get("subject") or {}).get("name") == r["subject"]["name"]
                and rec.same_reviewer(x.get("by", {}), r["by"])), key=lambda x: x.get("at", ""), default=None)


def version(issue: dict) -> str:
    """The issue's text as it is written now, by its hash."""
    return hashlib.sha256((issue.get("body") or "").encode()).hexdigest()[:12]


def mark(issue: dict, compared: bool) -> str:
    """The hidden line (`MARK`) of a refusal of the issue as it is written now."""
    return f"<!-- not-recorded: {version(issue)}{'; compared' if compared else ''} -->"


def marks(issue: dict, said: list[str]) -> list[re.Match]:
    """Those lines, in the bot's replies `said`, that are of the issue as it is written now."""
    return [m for text in said for m in MARK.finditer(text) if m[1] == version(issue)]


def told(issue: dict, said: list[str], compared: bool) -> bool:
    """Whether the bot's replies on the issue, `said`, oldest first, have refused it as it is written now: one with its mark, or
    one from before the marks that no reply saying it waits came after. A refusal that is to stand (`compared`) is told only by
    a reply that says so."""
    ours = marks(issue, said)
    if ours or compared:
        return any(m[2] or not compared for m in ours)
    last = next((text for text in reversed(said) if text.startswith((REFUSES, *WAITED))), "")
    return last.startswith(REFUSES) and not MARK.search(last)
