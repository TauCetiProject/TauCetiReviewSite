"""A form about a commit of the library that has no dataset: which dataset its record is made from instead.

The site does not extract a dataset of every commit: each run of follow.yml takes hours, and goes on to the newest docs.
evidence-store's intake took a missing dataset for one still being built, and waited for that commit's own, so a report
of a commit passed over waited for good, and so did every `/fixed` and `/withdraw` under it, which need its record.

Here a form whose commit has no dataset is read at the first published dataset of a later commit that contains it
(`Reader`), and its reply says so. What the declaration meant at the commit itself is in no dataset, so the datasets on
either side of it are compared, by the meaning hash:

- the same in both: the record is made at the later one, whatever the form;
- not the same, or not to be compared: a no, a suggestion or a proposed test, which stay open until someone settles them,
  is recorded all the same, and the reply says that the declaration may have changed since. It is made at the later
  dataset, or at the earlier when the later no longer has the declaration. Anything else (a yes, a test, a name) says
  something of a statement its author may not have seen, and is refused: the author is asked to look again.

It waits, as before, while no dataset of a later commit is published, or when GitHub does not answer. A commit that is not
on the library's main will never be in a dataset, and is refused.

Once the record is made, evidence-store reads the issue's comments in the same run, under its own rules for who may set
which status: so a `/fixed` or `/withdraw` written meanwhile counts then.

Of those datasets only the rows wanted are read (`Published.keys`): a whole one is some 9 GB unpacked, and a run can want
several.
"""
from __future__ import annotations

import json
import re
import shutil
import tarfile
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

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

    def _tags(self) -> dict[str, str]:
        """The release of each dataset, by the commit in its tag."""
        prefix = self.where["tag"].split("{")[0]
        releases = github.gh_json("release", "list", "-R", self.where["repo"], "--limit", "1000", "--json", "tagName") or []
        return {t[len(prefix):]: t for t in (r["tagName"] for r in releases)
                if t.startswith(prefix) and COMMIT.fullmatch(t[len(prefix):])}

    def dates(self, commits: list[str]) -> dict[str, str]:
        """When each commit was made, of those the library has: in one request."""
        owner, name = self.library.split("/")
        asked = " ".join(f'c{k}: object(expression: "{c}") {{ ... on Commit {{ committedDate }} }}' for k, c in enumerate(commits))
        got = github.gh_json("api", "graphql", "-f", f'query={{ repository(owner: "{owner}", name: "{name}") {{ {asked} }} }}')
        found = got["data"]["repository"]
        return {c: found[f"c{k}"]["committedDate"] for k, c in enumerate(commits) if found.get(f"c{k}")}

    def contains(self, later: str, commit: str) -> bool:
        """Whether `commit` is `later`, or in its history."""
        return github.gh_json("api", f"repos/{self.library}/compare/{commit}...{later}?per_page=1")["status"] in ("ahead", "identical")

    def _around(self, commit: str) -> tuple[str | None, str | None]:
        """The releases of the nearest datasets on either side of `commit`: of a commit it contains, and of one that
        contains it (it itself, when `commit` is short for one that has a dataset)."""
        tags = self.tags()
        dates = self.dates([commit, *tags])
        if commit not in dates:
            raise Refused(f"`{commit[:12]}` is not a commit of {self.library}")
        if not self.contains(MAIN, commit):
            raise Refused(f"`{commit[:12]}` is not on the main branch of {self.library}, which the datasets are made of")
        at = dates.pop(commit)
        order = sorted(dates, key=lambda c: dates[c])
        after = next((c for c in order if dates[c] >= at and self.contains(c, commit)), None)
        before = next((c for c in reversed(order) if c != after and dates[c] <= at and self.contains(commit, c)), None)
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
    commit whose dataset, or a later one, it waits for."""
    ctx: Context
    kind: str
    answers: dict
    note: str = ""
    refused: str = ""
    waits: str = ""

    def __call__(self, commit: str) -> Dataset:
        try:
            return self.ctx.dataset(commit)
        except Exception as e:  # as `intake.lookup` takes it: no dataset, or none yet
            if not commit:
                raise
            missing = e
        self.waits = commit
        try:
            ds = self.instead(commit.lower())
        except Refused as e:
            self.waits, self.refused = "", str(e)
            raise
        except Exception as e:  # GitHub did not answer: the next run asks again
            raise missing from e
        if ds is None:
            raise missing
        self.waits = ""
        return ds

    def instead(self, commit: str) -> Dataset | None:
        """The dataset to read the form at, or None while there is none."""
        if not COMMIT.fullmatch(commit):
            raise Refused(f"`{commit[:60]}` is not a commit: give its hash, or leave the field empty for the latest dataset")
        here = published(self.ctx)
        if commit[:12] in here.tags():
            return None  # it is published, and could not be fetched just now
        before, after = here.around(commit)
        if after is None:
            return None
        name = intake.clean(self.answers.get("decl"))
        names = {name, intake.clean(self.answers.get("test"))} - {""}
        later = here.keys(after, names)
        if later.commit.startswith(commit):
            return later  # the commit itself, given by fewer digits than its release has
        earlier = here.keys(before, names) if before else None
        new, old = later.by_name.get(name), earlier.by_name.get(name) if earlier else None
        if new is None and old is None:
            raise Refused(f"there is no dataset of the library at `{commit[:12]}`, and `{name}` is not a declaration in the "
                          f"nearest ones: {self.at(earlier, 'before it')}{self.at(later, 'after it')}".rstrip(", "))
        same = bool(new and old and new.meaning and new.meaning == old.meaning
                    and later.hasher.get("meaning") == earlier.hasher.get("meaning"))
        lead = f"There is no dataset of the library at `{commit[:12]}`, the commit named here, so this "
        if same:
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
    return Reader(ctx, kind, forms.parse(kind, issue.get("body") or "", ctx.store.rubric))
