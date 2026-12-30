import io
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evidence_core import records as rec
from evidence_core.coverage import Evidence, Policy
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
NAME, TEST = "TauCeti.foo", "TauCeti.foo_zero"
FIXED = "1dbd9e54c88e8861559825b680016cd55bae7792"


class Library:
    """GitHub, as `gh` answers for the library's history and the releases of the datasets, each `{name: meaning hash}`."""

    def __init__(self, datasets: dict[str, dict[str, str]]):
        self.datasets = {MAIN[k]: decls for k, decls in datasets.items()}
        self.down, self.downloads, self.asked = False, [], []
        self.history, self.dates = list(MAIN.values()), {}  # main, oldest first; and dates that are not in its order

    def full(self, commit: str) -> str | None:
        return MAIN["2"] if commit == "main" else next((c for c in [*MAIN.values(), BRANCH] if c.startswith(commit)), None)

    def gh_json(self, *args: str):
        self.asked.append(args)
        if self.down:
            raise RuntimeError("gh: could not connect")
        order = self.history
        if args[:2] == ("release", "list"):
            return [{"tagName": f"dataset-{c[:12]}"} for c in self.datasets] + [{"tagName": "other-1"}]
        if args[:2] == ("api", "graphql"):
            asked = [a.split('"')[0] for a in args[-1].split('object(expression: "')[1:]]
            found = [self.full(c) for c in asked]
            count = lambda c: 5 if c == BRANCH else order.index(c) + 1  # noqa: E731
            return {"data": {"repository": {f"c{k}": c and {"committedDate": self.dates.get(c, f"2026-12-{count(c):02d}T00:00:00Z"),
                                                            "history": {"totalCount": count(c)}}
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

    def run_intake(self, library: Library, commit: str, *comments: tuple[str, str], kind: str = "problem", announce: bool = True,
                   fresh: bool = True, said_before: tuple[str, ...] = (), extra: str = "", state: str = "open", number: int = 7,
                   at: str = "2026-12-27T20:00:00Z", who: str = "reporter"):
        if hasattr(unpublished_commit, "_published"):
            unpublished_commit._published.cache_clear()  # each run is a process of its own
        if fresh:  # intake adds to the store's files
            shutil.rmtree(self.dir / "records")
            (self.dir / "records").mkdir()
        store = Store.load(self.dir)
        said = {"problem": "### What is wrong\n\nsomething else\n\n### Why\n\nIt is wrong.",
                "question": "### Question\n\nWhy so?", "review": "### Why\n\nIt is right.",
                "test": f"### Tested by\n\n{TEST}\n\n### What it checks\n\nValue at zero"}[kind]
        issue = {"number": number, "state": state, "labels": [{"name": f"evidence:{kind}"}], "created_at": at,
                 "user": {"login": who, "type": "User"}, "author_association": "CONTRIBUTOR",
                 "body": f"### Declaration\n\n{NAME}\n\n### Commit\n\n{commit}\n\n{said}\n{extra}"}
        told = [{"id": k, "html_url": f"https://github.com/o/r/issues/{number}#issuecomment-{k}", "body": text, "user": {"login": login},
                 "author_association": "MEMBER", "created_at": f"2026-12-28T0{k}:00:00Z"}
                for k, (login, text) in enumerate([*comments, *(("github-actions[bot]", x) for x in said_before)])]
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

    def test_a_report_recorded_late_cancels_no_yes_given_since(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        for given, cancelled in (("2026-12-28T00:00:00Z", False), ("2026-12-26T00:00:00Z", True)):
            with self.subTest(given=given):
                shutil.rmtree(self.dir / "records")
                (self.dir / "records").mkdir()
                now = library.dataset(MAIN["e"])
                yes = rec.with_id({"schema": rec.SCHEMA, "kind": "review", "verdict": "accept", "text": "It is right.", "at": given,
                                   "subject": rec.subject_from_decl(now.by_name[NAME], now), "origin": {"kind": "issue", "ref": "o/r#9"},
                                   "by": intake.author_of({"login": "reporter", "type": "User"}, None)})
                Store.load(self.dir).add([yes])
                out = self.run_intake(library, MAIN["c"], ("reporter", f"/fixed {FIXED}"), announce=False, fresh=False)
                problem, status = out.records
                self.assertEqual(problem.get("links"), {"supersedes": yes["id"]} if cancelled else None)
                self.assertEqual((problem["id"], status["target"]), (rec.record_id(problem), problem["id"]))
                evidence = Evidence.resolve(Store.load(self.dir).records, now)
                self.assertEqual(yes["id"] in evidence.superseded_by, cancelled)
                again = self.run_intake(library, MAIN["c"], ("reporter", f"/fixed {FIXED}"), announce=False, fresh=False)
                self.assertEqual((again.records, again.replies, again.close), ([], [], []))

    def test_a_yes_read_after_a_later_answer_of_its_reviewer_does_not_count(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        fixed = ("reporter", f"/fixed {FIXED}")
        for name, kind, comments, state, counting in (("a problem", "problem", (), "problem", []),
                                                      ("a problem, fixed", "problem", (fixed,), "unreviewed", []),
                                                      ("a yes", "review", (), "covered", ["o/r#9"])):
            for late in (False, True):
                with self.subTest(name, late=late):
                    shutil.rmtree(self.dir / "records")
                    (self.dir / "records").mkdir()

                    def yes(**kw):  # of the 27th, of a commit passed over
                        return self.run_intake(library, MAIN["c"], kind="review", announce=False, fresh=False, **kw)
                    if not late:
                        self.assertEqual(len(yes().records), 1)
                    self.run_intake(library, MAIN["e"], *comments, kind=kind, fresh=False, number=9, at="2026-12-27T23:00:00Z")
                    if late:
                        out = yes()
                    evidence = Evidence.resolve(Store.load(self.dir).records, library.dataset(MAIN["e"]))
                    self.assertEqual(evidence.decl_state(NAME, Policy()), state)
                    self.assertEqual([r["origin"]["ref"] for r in evidence.counting_accepts(NAME, Policy())], counting)
                    if late:
                        self.assertEqual((out.records, out.close, len(out.replies)), ([], [(7, "not planned")], 1))
                        self.assertIn("a later answer of yours", out.replies[0][1])
                        again = yes(said_before=(out.replies[0][1],))
                        self.assertEqual((again.records, again.replies, again.close), ([], [], []))
                        self.assertEqual(len(yes(number=8, who="someone").records), 1)  # another reviewer's counts

    def test_a_refusal_outlives_the_dataset_it_was_made_by(self):
        for name, between, kind in (("changed", {NAME: "m2", TEST: "t1"}, "review"), ("not there", {}, "review"),
                                    ("its test changed", {NAME: "m1", TEST: "t2"}, "test")):
            for commit in (MAIN["c"], "c" * 7):
                with self.subTest(name, commit=commit):
                    same = {NAME: "m1", TEST: "t1"}
                    library = Library({"a": same, "b": between, "e": same})
                    out = self.run_intake(library, commit, kind=kind, announce=False)
                    self.assertEqual((out.records, len(out.replies)), ([], 1))
                    said = (out.replies[0][1],)
                    del library.datasets[MAIN["b"]]  # pruned: those on either side now have the same meaning
                    out = self.run_intake(library, commit, kind=kind, announce=False, said_before=said)
                    self.assertEqual((out.records, out.replies, out.labels, out.close), ([], [], [], []))
                    out = self.run_intake(library, commit, kind=kind, said_before=said)  # a comment made on it
                    self.assertEqual((out.records, out.labels), ([], [(7, ["evidence:needs-fix"], [])]))
                    said += (out.replies[0][1],)
                    self.assertEqual(self.run_intake(library, commit, kind=kind, announce=False, said_before=said[1:]).records, [])
                    # Its author's looking again, or the commit's own dataset, settles it.
                    out = self.run_intake(library, "", kind=kind, announce=False, said_before=said)
                    self.assertEqual(out.records[0]["subject"]["commit"], MAIN["e"])
                    library.datasets = {MAIN["a"]: same, MAIN["c"]: same, MAIN["e"]: same}
                    out = self.run_intake(library, commit, kind=kind, announce=False, said_before=said)
                    self.assertEqual(out.records[0]["subject"]["commit"], MAIN["c"])

    def test_a_refusal_to_be_kept_is_told_after_one_that_was_not(self):
        library = Library({"a": {NAME: "m1"}, "b": {NAME: "m2"}, "e": {NAME: "m1"}})
        with mock.patch.object(unpublished_commit.Published, "contains", return_value=False):  # not on main yet
            said = (self.run_intake(library, MAIN["c"], kind="review").replies[0][1],)
        self.assertIn("is not on the main branch", said[0])
        out = self.run_intake(library, MAIN["c"], kind="review", announce=False, said_before=said)
        self.assertIn("the meaning of `TauCeti.foo` changed", out.replies[0][1])
        said += (out.replies[0][1],)
        self.assertEqual(self.run_intake(library, MAIN["c"], kind="review", announce=False, said_before=said).replies, [])
        del library.datasets[MAIN["b"]]
        self.assertEqual(self.run_intake(library, MAIN["c"], kind="review", announce=False, said_before=said).records, [])

    def test_a_form_with_no_commit_that_waited_is_told_once_why_it_is_refused(self):
        library = Library({"e": {}})
        library.down = True
        out = self.run_intake(library, "")
        self.assertEqual((out.records, out.labels, len(out.replies)), ([], [], 1))
        waits = out.replies[0][1]
        self.assertNotIn("not-recorded", waits)
        self.assertEqual(self.run_intake(library, "", announce=False, said_before=(waits,)).replies, [])
        library.down = False
        out = self.run_intake(library, "", announce=False, said_before=(waits,))
        self.assertEqual((out.labels, len(out.replies)), ([(7, ["evidence:needs-fix"], [])], 1))
        self.assertIn(f"`{NAME}` is not a declaration of the library at `{'e' * 12}`", out.replies[0][1])
        again = self.run_intake(library, "", announce=False, said_before=(waits, out.replies[0][1]))
        self.assertEqual((again.replies, again.labels), ([], []))

    def test_a_form_that_waited_and_is_refused_is_told_once(self):
        library = Library({"b": {NAME: "m1"}})
        waits = self.run_intake(library, MAIN["c"], kind="review").replies[0][1]
        library.datasets[MAIN["e"]] = {NAME: "m2"}
        for before in ((waits,), (), ("There is no dataset of the library at `cccccccccccc` yet (one is built after each commit). …",)):
            out = self.run_intake(library, MAIN["c"], kind="review", announce=False, said_before=before)
            self.assertEqual((out.records, out.labels, len(out.replies)), ([], [(7, ["evidence:needs-fix"], [])], 1), before)
            self.assertIn("the meaning of `TauCeti.foo` changed", out.replies[0][1])
            told = (*before, out.replies[0][1])
            again = self.run_intake(library, MAIN["c"], kind="review", announce=False, said_before=told)
            self.assertEqual((again.records, again.replies, again.labels), ([], [], []))
        # The form edited since, and not read then: told of what it says now, once. A closed issue is left alone.
        out = self.run_intake(library, MAIN["c"], kind="review", announce=False, said_before=told, extra="More.")
        self.assertEqual(len(out.replies), 1)
        self.assertEqual(self.run_intake(library, MAIN["c"], kind="review", announce=False, state="closed").replies, [])

    def test_a_form_refused_before_these_replies_is_not_told_again(self):
        library = Library({"b": {NAME: "m1"}, "e": {}})
        old = "Not recorded yet:\n\n- `TauCeti.foo` is not a declaration of the library at `eeeeeeeeeeee`."
        self.assertEqual(self.run_intake(library, MAIN["e"], announce=False, said_before=(old,)).replies, [])
        # One that waited for its own commit's dataset, which came without the declaration, is told.
        out = self.run_intake(library, MAIN["e"], announce=False, said_before=("The site has no dataset of the library at `e`",))
        self.assertIn("is not a declaration of the library", out.replies[0][1])
        self.assertEqual(out.labels, [(7, ["evidence:needs-fix"], [])])

    def test_a_test_is_carried_only_when_both_declarations_have_the_same_meaning(self):
        same = Library({"b": {NAME: "m1", TEST: "t1"}, "e": {NAME: "m1", TEST: "t1"}})
        out = self.run_intake(same, MAIN["c"], kind="test")
        self.assertEqual((out.records[0]["test"]["hashes"]["meaning"], out.records[0]["subject"]["commit"]), ("t1", MAIN["e"]))
        for before, after in (({NAME: "m1", TEST: "t1"}, {NAME: "m1", TEST: "t2"}), ({NAME: "m1"}, {NAME: "m1", TEST: "t2"}),
                              ({NAME: "m1", TEST: "t1"}, {NAME: "m1"}), ({NAME: "m1"}, {NAME: "m1"}),
                              ({NAME: "m1", TEST: "t1"}, {NAME: "m2", TEST: "t1"})):
            with self.subTest(before=before, after=after):
                out = self.run_intake(Library({"b": before, "e": after}), MAIN["c"], kind="test")
                self.assertEqual((out.records, out.close, out.labels), ([], [], [(7, ["evidence:needs-fix"], [])]))
                self.assertIn(f"`{NAME if after.get(NAME) == 'm2' else TEST}`", out.replies[0][1])

    def test_the_whole_hash_given_is_the_commits(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m1"}})
        for commit, why in (("e" * 12 + "xyz", "is not a commit: give its hash"), ("e" * 12 + "0" * 28, "is not a commit of"),
                            ("e" * 41, "is not a commit: give its hash")):
            with self.subTest(commit=commit):
                out = self.run_intake(library, commit)
                self.assertEqual((out.records, out.labels), ([], [(7, ["evidence:needs-fix"], [])]))
                self.assertIn(why, out.replies[0][1])
        for commit in ("E" * 40, "E" * 12, "e" * 20):
            with self.subTest(commit=commit):
                self.assertEqual(self.run_intake(library, commit).records[0]["subject"]["commit"], MAIN["e"])

    def test_the_nearest_datasets_are_by_ancestry_whatever_the_dates(self):
        library = Library({"b": {NAME: "m1"}, "e": {NAME: "m2"}, "f": {NAME: "m1"}})
        for name, dates in (("e before c", {MAIN["e"]: "2026-12-01T12:00:00Z"}), ("b after f", {MAIN["b"]: "2026-12-30T00:00:00Z"}),
                            ("e after f", {MAIN["e"]: "2026-12-30T00:00:00Z"})):
            with self.subTest(name):
                library.dates = dates
                out = self.run_intake(library, MAIN["c"], kind="review")
                self.assertEqual(out.records, [])
                self.assertIn("(meaning hash `m1`) and `eeeeeeeeeeee` (`m2`)", out.replies[0][1])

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
