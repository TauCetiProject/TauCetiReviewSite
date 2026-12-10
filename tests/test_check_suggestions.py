"""scripts/check_suggestions.py: which Checks an example may be, the question put to a model, and what of its answers
is shown. No model is asked here."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import check_suggestions as cs  # noqa: E402

ROADMAPS = HERE / "fixtures" / "roadmap"


class Candidates(unittest.TestCase):
    def test_the_checks_of_the_sections_that_name_what_an_example_tests(self):
        rm = cs.Roadmaps(ROADMAPS)
        readme = cs.Readme("R/README.md", "# R\n\n### 1.1 One\n\n`Lib.Foo.bar` and `baz` are here.\n\n**Checks.**\n- A first.\n\n"
                                          "### 1.2 Two\n\n`Foo.bar` again, and `Lib.qux x` with its argument.\n\n**Checks.**\n- A second.\n")
        self.assertEqual(readme.sections_naming("Lib.Foo.bar"), {3, 10})  # in full, or by its last two components
        self.assertEqual((readme.sections_naming("Lib.Foo.baz"), readme.sections_naming("Lib.qux")), (set(), set()))
        self.assertEqual([(line, heading) for line, heading, _, _ in readme.items], [(8, "1.1 One"), (15, "1.2 Two")])
        got = rm.candidates({"Fixture.double": "Doubling"})  # no section names it bare: the whole README
        self.assertEqual([c["line"] for c in got], [15, 16, 17, 18, 22])
        self.assertEqual(got[2]["text"], "The double of a number is even.")
        # a declaration no section names: the whole README of its roadmap, and never another roadmap's
        wide = rm.candidates({"Fixture.nowhere": "Doubling"})
        self.assertEqual({c["readme"] for c in wide}, {"TauCetiRoadmap/Doubling/README.md"})
        self.assertEqual(len(wide), 5)
        self.assertEqual(rm.candidates({}), [])
        self.assertEqual(rm.candidates({"Fixture.double": "A roadmap that is not there"}), [])
        both = rm.candidates({"Fixture.double": "Doubling", "Fixture.triple": "Arithmetic"})
        self.assertEqual({c["roadmap"] for c in both}, {"Doubling", "Arithmetic"})

    def test_the_nearest_in_words(self):
        cands = cs.Roadmaps(ROADMAPS).candidates({"Fixture.nowhere": "Doubling"})
        short = cs.shortlist("example : IsSmall 3 ∧ ¬ IsSmall 12", "three is small and twelve is not", cands, 2)
        self.assertEqual(short[0]["line"], 18)
        self.assertEqual(cs.shortlist("example : True", "", cands, 8), cands)  # fewer than asked for: all of them

    def test_a_hash_is_of_the_words(self):
        self.assertEqual(cs.digest("example :\n    a = b"), cs.digest("example : a  = b"))
        self.assertNotEqual(cs.digest("example : a = b"), cs.digest("example : a = c"))
        self.assertEqual(cs.brief("*test_x*: the  double\nof zero."), "the double of zero.")
        self.assertEqual((len(cs.brief("word " * 100, 50)), cs.brief("word " * 100, 50)[-1]), (50, "…"))

    def test_the_question_hides_the_tags(self):
        item = {"statement": "example : double 3 = 6", "doc": "*test_double_three*: the double of three.",
                "shortlist": [{"target": "1.1", "text": "*test_double_three*: the double of three is six."}]}
        q = cs.question([item])
        self.assertIn("[0] (section: 1.1)", q)
        self.assertNotIn("test_double_three", q)
        self.assertNotIn("test_double_three", cs.second_question([{**item, "target": "1.1", "text": item["shortlist"][0]["text"]}]))

    def test_the_second_models_verdicts(self):
        self.assertEqual(cs.verdicts('Sure.\n{"verdicts": ["accept", "reject"]}\n', 2), ["accept", "reject"])
        for bad in ('{"verdicts": ["accept"]}', '{"verdicts": ["accept", "maybe"]}', "no json"):
            with self.assertRaises(Exception):
                cs.verdicts(bad, 2)


class OnFile(unittest.TestCase):
    def test_what_is_shown(self):
        row = {"check": {"readme": "r", "hash": "h"}, "confidence": cs.THRESHOLD, "second": "accept"}
        self.assertTrue(cs.shown(row))
        for other in ({"confidence": cs.THRESHOLD - 1}, {"second": "reject"}, {"second": None}, {"check": None}):
            self.assertFalse(cs.shown({**row, **other}), other)

    def test_the_last_answer_about_a_statement_and_the_check_as_it_reads_now(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "s.jsonl"
            rows = [{"spec": cs.SPEC}, {"file": "A.lean", "statement": "h1", "confidence": 10},
                    {"file": "A.lean", "statement": "h1", "confidence": 80}, {"file": "B.lean", "statement": "h2", "confidence": 5}]
            f.write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
            got = cs.load(f)
            self.assertEqual({k: v["confidence"] for k, v in got.items()}, {("A.lean", "h1"): 80, ("B.lean", "h2"): 5})
            self.assertEqual(cs.load(Path(tmp) / "none"), {})
        now = cs.Current(cs.Roadmaps(ROADMAPS))
        hit = now.find("TauCetiRoadmap/Doubling/README.md", cs.digest("The double of a number is even."))
        self.assertEqual((hit["line"], hit["target"], hit["target_line"]), (17, "1.1 The double of a number", 8))
        self.assertIsNone(now.find("TauCetiRoadmap/Doubling/README.md", cs.digest("The double of a number is odd.")))
        self.assertIsNone(now.find("TauCetiRoadmap/Gone/README.md", "x"))


if __name__ == "__main__":
    unittest.main()
