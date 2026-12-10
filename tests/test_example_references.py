"""scripts/example_references.py: what each example's statement refers to, from the `.ilean` files of a built library.

The `.ilean` here is in the form Lean 4.37 writes (seen in Tau Ceti's build cache at 9f054df51455): `decls`, each
name with its range and the range of its name; `references`, a list that alternates a key, `[0, module, constant]`,
with its usages, each `[line, column, end line, end column, the declaration it is in]`, lines from 0 and columns in
UTF-16 code units.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import example_references as refs  # noqa: E402

SOURCE = """namespace Lib
def foo := 1
theorem _root_.Other.bar : foo = 1 := rfl

/-- 𝔸 heads it: a character of two UTF-16 units. -/
example (𝔸 : Pair) : 𝔸.fst = foo ∧
    ⟨1, 2⟩ = 𝔸 := by
  exact helper foo

example : True := trivial
end Lib
"""


def ilean(module="Lib.M", shift=0):
    use = lambda line, a, b: [line + shift, a, line + shift, b, "x"]
    return {"module": module, "decls": {"Lib.foo": [1, 0, 1, 12, 1 + shift, 4, 1 + shift, 7],
                                        "Other.bar": [2, 0, 2, 40, 2 + shift, 8, 2 + shift, 24]},
            "references": [
                [0, "Lib.Defs", "Lib.Pair"], {"definition": None, "usages": [use(5, 14, 18)]},
                [0, "Lib.Defs", "Lib.Pair.fst"], {"definition": None, "usages": [use(5, 25, 28)]},
                [0, "Lib.M", "Lib.foo"], {"definition": None, "usages": [use(2, 26, 29), use(5, 31, 34), use(7, 15, 18)]},
                [0, "Lib.Defs", "Lib.Pair.mk"], {"definition": None, "usages": [use(6, 4, 10)]},
                [0, "Lib.Defs", "Lib.helper"], {"definition": None, "usages": [use(7, 8, 14)]},
                [0, "Init.Prelude", "And"], {"definition": None, "usages": [use(5, 35, 36)]},
                [0, "Library.Elsewhere", "Library.other"], {"definition": None, "usages": [use(5, 31, 34)]},
                [1, "Lib.M", "a local"], {"definition": None, "usages": [use(5, 9, 11)]},
            ]}


def quietly(argv: list[str]) -> int:
    """`main`, with what it prints kept from the test run's log: its warnings are written for GitHub's to show."""
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        return refs.main(argv)


class Write(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "Lib").mkdir()
        (self.root / "Lib" / "M.lean").write_text(SOURCE, encoding="utf-8")
        (self.root / "Lib" / "Plain.lean").write_text("def nothing := 0  -- no example here\n", encoding="utf-8")
        self.il = self.root / ".lake" / "build" / "lib" / "lean" / "Lib"
        self.il.mkdir(parents=True)
        self.out = self.root / "out" / refs.NAME
        self.out.parent.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, data):
        (self.il / "M.ilean").write_text(json.dumps(data), encoding="utf-8")

    def test_the_constants_of_the_library_inside_each_statement(self):
        self.put(ilean())
        counted = refs.write(self.root, "Lib", self.il.parent, self.out, "c0ffee")
        self.assertEqual(counted, {"files": 1, "examples": 2, "without": 0, "stale": 0})
        lines = self.out.read_text(encoding="utf-8").split("\n")
        self.assertEqual(json.loads(lines[0]), {"spec": refs.SPEC, "commit": "c0ffee", "root": "Lib", **counted})
        # in the order they come, each once; the proof's (`helper`, `foo` again) and another library's left out
        self.assertEqual([json.loads(x) for x in lines[1:] if x],
                         [{"path": "Lib/M.lean", "line": 6, "end": 7, "refs": ["Lib.Pair", "Lib.Pair.fst", "Lib.foo", "Lib.Pair.mk"]},
                          {"path": "Lib/M.lean", "line": 10, "end": 10, "refs": []}])
        got, head = refs.load(self.out.parent, "c0ffee")
        self.assertEqual(got, {("Lib/M.lean", 6): (7, ["Lib.Pair", "Lib.Pair.fst", "Lib.foo", "Lib.Pair.mk"]),
                               ("Lib/M.lean", 10): (10, [])})
        self.assertEqual(head["examples"], 2)
        self.assertIsNone(refs.load(self.out.parent, "another commit"))
        self.assertIsNotNone(refs.load(self.out.parent, "c0ffee1234"))  # a commit written short is the same commit
        self.assertIsNone(refs.load(self.root, "c0ffee"))  # a dataset from before has no such file

    def test_an_ilean_of_another_source_is_left_out(self):
        self.put(ilean(shift=3))  # as if three lines had since been added above
        with self.assertRaises(FileNotFoundError):
            refs.write(self.root, "Lib", self.il.parent, self.out)
        self.assertFalse(self.out.exists() or self.out.with_name(self.out.name + ".part").exists())

    def test_without_ilean_files_nothing_is_written_and_the_job_goes_on(self):
        self.assertEqual(quietly(["--source", str(self.root), "--root", "Lib", "--out", str(self.out)]), 0)
        self.assertFalse(self.out.exists() or self.out.with_name(self.out.name + ".part").exists())
        for other in ({"not": "an ilean", "references": "nor this"}, {**ilean(), "module": "Lib.Other"},
                      {**ilean(), "references": {"c:Lib.foo": {"usages": []}}},  # the form of an earlier Lean
                      {**ilean(), "references": ["c:Lib.foo", {"usages": []}]}):
            self.put(other)
            self.assertEqual(quietly(["--source", str(self.root), "--root", "Lib", "--out", str(self.out)]), 0)
            self.assertFalse(self.out.exists(), other)
        self.put({"not": "an ilean", "references": "nor this"})
        self.assertEqual(quietly(["--source", str(self.root), "--root", "Lib", "--out", str(self.out)]), 0)
        self.assertFalse(self.out.exists() or self.out.with_name(self.out.name + ".part").exists())
        (self.il / "M.ilean").write_text("{ cut short", encoding="utf-8")
        self.assertEqual(quietly(["--source", str(self.root), "--root", "Lib", "--out", str(self.out)]), 0)
        self.assertFalse(self.out.exists())
        self.put(ilean())
        self.assertEqual(quietly(["--source", str(self.root), "--root", "Lib", "--out", str(self.out)]), 0)
        self.assertTrue(self.out.exists())

    def test_a_file_of_another_form_is_not_read(self):
        self.out.write_text('{"spec": "something/9"}\n{"path": "a", "line": 1, "end": 1, "refs": []}\n', encoding="utf-8")
        self.assertIsNone(refs.load(self.out.parent))
        self.out.write_text("not json\n", encoding="utf-8")
        self.assertIsNone(refs.load(self.out.parent))


if __name__ == "__main__":
    unittest.main()
