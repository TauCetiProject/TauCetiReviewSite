import io
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evidence_core.dataset import Dataset
from evidence_core.store import Store
from evidence_store import github, intake
from evidence_store.intake import Context

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import pr_links  # noqa: E402
import standard_intake  # noqa: E402
import unpublished_commit  # noqa: E402

LIBRARY = "TauCetiProject/TauCeti"
#: The library's main, oldest first; the datasets are of `b`, `e` and `2`. And a commit of a branch, on no main.
MAIN = {k: k * 40 for k in "abcdef12"}
BRANCH = "9" * 40
NAME = "TauCeti.foo"
FIXED = "1dbd9e54c88e8861559825b680016cd55bae7792"


class Library:
    """GitHub, as `gh` answers for the library's history and the releases of the datasets, each `{name: meaning hash}`."""

    def __init__(self, datasets: dict[str, dict[str, str]]):
        self.datasets = {MAIN[k]: decls for k, decls in datasets.items()}
        self.down, self.downloads, self.asked = False, [], []

    def full(self, commit: str) -> str | None:
        return MAIN["2"] if commit == "main" else next((c for c in [*MAIN.values(), BRANCH] if c.startswith(commit)), None)

    def gh_json(self, *args: str):
        self.asked.append(args)
        if self.down:
            raise RuntimeError("gh: could not connect")
        order = list(MAIN.values())
        if args[:2] == ("release", "list"):
            return [{"tagName": f"dataset-{c[:12]}"} for c in self.datasets] + [{"tagName": "other-1"}]
        if args[:2] == ("api", "graphql"):
            asked = [a.split('"')[0] for a in args[-1].split('object(expression: "')[1:]]
            found = [self.full(c) for c in asked]
            return {"data": {"repository": {f"c{k}": c and {"committedDate": "2026-12-05T00:00:00Z" if c == BRANCH else
                                                            f"2026-12-{order.index(c) + 1:02d}T00:00:00Z"}
                                            for k, c in enumerate(found)}}}
        base, head = map(self.full, args[-1].split("/compare/")[1].split("?")[0].split("..."))
        if BRANCH in (base, head):
            return {"status": "identical" if base == head else "diverged"}
        d = order.index(head) - order.index(base)
        return {"status": "ahead" if d > 0 else "behind" if d else "identical"}

    def gh(self, *args: str, **kw) -> str:
        if self.down:
            raise RuntimeError("gh: could not connect")
        tag, where = args[2], Path(args[args.index("-D") + 1])
        self.downloads.append(tag)
        commit = self.full(tag.removeprefix("dataset-"))
        rows = [{"id": k, "name": n, "module": "TauCeti.M", "package": "TauCeti", "scope": "project", "kind": "theorem",
                 "hashes": {"meaning": m, "local": m}} for k, (n, m) in enumerate(self.datasets[commit].items())]
        files = {"./meta.json": json.dumps({"spec": "ltb-dataset/2", "library": {"commit": commit}, "toolchain": "lean",
                                            "hasher": {"meaning": "ltb-meaning/2", "local": "ltb-local/1"}}),
                 "./decls.jsonl": "".join(json.dumps(r) + "\n" for r in rows), "./modules.jsonl": "not read"}
        with tarfile.open(where / "dataset.tar.gz", "w:gz") as t:
            for name, text in files.items():
                m = tarfile.TarInfo(name)
                m.size = len(text.encode())
                t.addfile(m, io.BytesIO(text.encode()))
        return ""

    def dataset(self, commit: str) -> Dataset:
        """evidence-store's `Datasets`: the dataset of the commit, or of the latest."""
        tag = f"dataset-{(commit or list(self.datasets)[-1])[:12]}"
        if self.down or self.full(tag[8:]) not in self.datasets or len(tag) < 20:
            raise RuntimeError("release not found")
        with tempfile.TemporaryDirectory() as tmp:
            self.gh("release", "download", tag, "-D", tmp)
            self.downloads.pop()
            with tarfile.open(Path(tmp) / "dataset.tar.gz") as t:
                t.extractall(tmp, filter="data")
            return Dataset.load(tmp)


class UnpublishedCommitTests(unittest.TestCase):
    """The intake as it runs (standard_intake.install), over one issue about a commit of the library."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / "records").mkdir()
        shutil.copy(HERE.parent / "evidence" / "store.json", self.dir / "store.json")
        for at, name, new in ((intake, "process_issue", standard_intake.process_issue),
                              (intake, "issue_number", standard_intake.issue_number),
                              (intake, "process_comment", pr_links.process_comment),
                              (intake, "MAINTAINER_ASSOCIATIONS", ("OWNER", "COLLABORATOR"))):
            patch = mock.patch.object(at, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def run_intake(self, library: Library, commit: str, *comments: tuple[str, str], kind: str = "problem", announce: bool = True):
        if hasattr(unpublished_commit, "_published"):
            unpublished_commit._published.cache_clear()  # each run is a process of its own
        shutil.rmtree(self.dir / "records")  # intake adds to the files: each run here starts from an empty store
        (self.dir / "records").mkdir()
        store = Store.load(self.dir)
        said = {"problem": "### What is wrong\n\nsomething else\n\n### Why\n\nIt is wrong.",
                "question": "### Question\n\nWhy so?", "review": "### Why\n\nIt is right."}[kind]
        issue = {"number": 7, "labels": [{"name": f"evidence:{kind}"}], "created_at": "2026-12-27T20:00:00Z",
                 "user": {"login": "reporter", "type": "User"}, "author_association": "CONTRIBUTOR",
                 "body": f"### Declaration\n\n{NAME}\n\n### Commit\n\n{commit}\n\n{said}\n"}
        told = [{"id": k, "html_url": f"https://github.com/o/r/issues/7#issuecomment-{k}", "body": text, "user": {"login": who},
                 "author_association": "MEMBER", "created_at": f"2026-12-28T0{k}:00:00Z"} for k, (who, text) in enumerate(comments)]
        ctx = Context(repo="o/r", store=store, dataset=library.dataset, maintainers=frozenset(["CBirkbeck"]))
        with mock.patch.object(github, "gh_json", library.gh_json), mock.patch.object(github, "gh", library.gh):
            return standard_intake.process(issue, told, ctx, announce)

    def test_a_commit_passed_over_is_recorded_at_the_next_dataset(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}, "2": {NAME: "m2"}})
        out = self.run_intake(library, MAIN["c"], announce=False)  # the sweep's reading, too, records and says so
        self.assertEqual([(r["verdict"], r["subject"]["commit"], r["subject"]["hashes"]["meaning"]) for r in out.records],
                         [("problem", MAIN["e"], "m1")])
        said = out.replies[0][1]
        self.assertIn(f"Recorded problem (other) `{out.records[0]['id']}` of `{NAME}` at `{'e' * 12}`", said)
        self.assertIn(f"There is no dataset of the library at `{'c' * 12}`", said)
        self.assertIn("has the same meaning hash in the datasets before and after", said)
        self.assertEqual(out.labels, [(7, ["evidence:open"], ["evidence:needs-fix"])])

    def test_fixed_and_withdraw_written_while_it_waited_count_then(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        for who, command, state, reason in (("reporter", f"/fixed {FIXED}\n\nBy #1.", "fixed", "completed"),
                                            ("CBirkbeck", f"/fixed {FIXED}", "fixed", "completed"),
                                            ("reporter", "/withdraw", "withdrawn", "not planned")):
            with self.subTest(who=who, command=command):
                out = self.run_intake(library, MAIN["c"], (who, command))
                self.assertEqual([r["kind"] for r in out.records], ["review", "status"])
                self.assertEqual((out.records[1]["state"], out.records[1]["target"]), (state, out.records[0]["id"]))
                self.assertEqual(out.close, [(7, reason)])

    def test_who_may_settle_it_is_as_before(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        for who, command in (("someone", f"/fixed {FIXED}"), ("someone", "/withdraw"), ("CBirkbeck", "/withdraw")):
            with self.subTest(who=who, command=command):
                out = self.run_intake(library, MAIN["c"], (who, command))
                self.assertEqual([r["kind"] for r in out.records], ["review", "comment"])
                self.assertEqual(out.close, [])

    def test_a_meaning_that_changed_is_recorded_and_said(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m2"}})
        out = self.run_intake(library, MAIN["c"])
        self.assertEqual(out.records[0]["subject"]["commit"], MAIN["e"])
        self.assertIn(f"the meaning of `{NAME}` changed between", out.replies[0][1])
        self.assertIn("(meaning hash `m1`) and `eeeeeeeeeeee` (`m2`)", out.replies[0][1])

    def test_a_declaration_gone_since_is_recorded_at_the_dataset_before(self):
        out = self.run_intake(Library({"b": {NAME: "m1"}, "e": {}}), MAIN["c"], ("reporter", f"/fixed {FIXED}"))
        self.assertEqual(out.records[0]["subject"]["commit"], MAIN["b"])
        self.assertIn("is no longer in the next one, at `eeeeeeeeeeee`", out.replies[0][1])
        self.assertEqual(out.close, [(7, "completed")])

    def test_a_declaration_with_nothing_to_compare_with_is_recorded_and_said(self):
        for name, datasets in (("newer than the dataset before", {"b": {}, "e": {NAME: "m1"}}), ("no dataset before", {"e": {NAME: "m1"}})):
            with self.subTest(name):
                out = self.run_intake(Library(datasets), MAIN["c"])
                self.assertEqual(out.records[0]["subject"]["commit"], MAIN["e"])
                self.assertIn("whether it has changed since cannot be told", out.replies[0][1])

    def test_a_declaration_in_neither_is_refused(self):
        out = self.run_intake(Library({"b": {}, "e": {}}), MAIN["c"])
        self.assertEqual((out.records, out.labels), ([], [(7, ["evidence:needs-fix"], [])]))
        self.assertIn(f"`{NAME}` is not a declaration in the nearest ones: `{'b' * 12}` before it, `{'e' * 12}` after it",
                      out.replies[0][1])

    def test_a_yes_is_carried_only_to_the_same_meaning(self):
        out = self.run_intake(Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}}), MAIN["c"], kind="review")
        self.assertEqual((out.records[0]["verdict"], out.records[0]["subject"]["commit"]), ("accept", MAIN["e"]))
        for datasets in ({"b": {NAME: "m1"}, "e": {NAME: "m2"}}, {"b": {}, "e": {NAME: "m1"}}, {"b": {NAME: "m1"}, "e": {}}):
            with self.subTest(datasets=datasets):
                out = self.run_intake(Library(datasets), MAIN["c"], kind="review")
                self.assertEqual((out.records, out.close), ([], []))
                self.assertIn("Not recorded yet", out.replies[0][1])

    def test_a_suggestion_is_recorded_too(self):
        out = self.run_intake(Library({"b": {NAME: "m1"}, "e": {NAME: "m2"}}), MAIN["c"], kind="question")
        self.assertEqual(out.records[0]["verdict"], "question")

    def test_a_commit_newer_than_every_dataset_waits_and_is_told_so(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        out = self.run_intake(library, MAIN["f"], ("reporter", f"/fixed {FIXED}"))
        self.assertEqual((out.records, out.close, out.labels, library.downloads), ([], [], [], []))
        self.assertEqual(out.replies, [(7, unpublished_commit.WAITS.format(commit="f" * 12))])
        self.assertEqual(self.run_intake(library, MAIN["f"], announce=False).replies, [])
        library.datasets[MAIN["2"]] = {NAME: "m1"}  # the next one, of a later commit
        out = self.run_intake(library, MAIN["f"], ("reporter", f"/fixed {FIXED}"), announce=False)
        self.assertEqual([r["kind"] for r in out.records], ["review", "status"])

    def test_github_not_answering_waits(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        library.down = True
        out = self.run_intake(library, MAIN["c"])
        self.assertEqual((out.records, out.labels), ([], []))
        self.assertIn("The site has no dataset of the library", out.replies[0][1])

    def test_a_dataset_published_but_not_fetched_is_waited_for(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}, "2": {NAME: "m1"}})
        with mock.patch.object(library, "dataset", side_effect=RuntimeError("the download broke off")):
            self.assertEqual(self.run_intake(library, MAIN["e"]).records, [])

    def test_a_commit_that_no_dataset_will_contain_is_refused(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        for commit, why in ((BRANCH, "is not on the main branch"), ("0" * 40, "is not a commit of"),
                            ("main", "is not a commit: give its hash"), ('c") { oid }', "is not a commit: give its hash")):
            with self.subTest(commit=commit):
                out = self.run_intake(library, commit)
                self.assertEqual((out.records, out.labels), ([], [(7, ["evidence:needs-fix"], [])]))
                self.assertIn(why, out.replies[0][1])

    def test_a_short_hash_of_a_commit_with_a_dataset_is_that_dataset(self):
        out = self.run_intake(Library({"b": {NAME: "m1"}, "e": {NAME: "m2"}, "2": {NAME: "m3"}}), "e" * 7)
        self.assertEqual(out.records[0]["subject"]["commit"], MAIN["e"])
        self.assertNotIn("There is no dataset", out.replies[0][1])

    def test_a_commit_with_a_dataset_asks_nothing_more(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        for commit in (MAIN["b"], "_No response_"):
            out = self.run_intake(library, commit)
            self.assertEqual(out.records[0]["subject"]["commit"], MAIN["b"] if commit == MAIN["b"] else MAIN["e"])
        self.assertEqual((library.asked, library.downloads), ([], []))

    def test_a_name_written_with_escapes_is_found(self):
        name = "TauCeti.Δ_foo"
        library = Library({"e": {name: "m1", NAME: "m2"}})
        with mock.patch.object(github, "gh_json", library.gh_json), mock.patch.object(github, "gh", library.gh):
            got = unpublished_commit.Published(json.loads((self.dir / "store.json").read_text())).keys("dataset-" + "e" * 12, {name})
        self.assertEqual([d.meaning for d in got.decls], ["m1"])


if __name__ == "__main__":
    unittest.main()
