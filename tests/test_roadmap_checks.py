"""scripts/roadmap_checks.py: the roadmaps' tagged Checks read out of their READMEs, and the tags of examples.

The forms are those of TauCetiProject/TauCetiRoadmap at 29845f93da88 (2026-12-09): `**Checks.**` (40,208 times),
`**Endpoint checks.**`, `Checks:`, `**Check.**`, `*Checks.*`, `#### Checks`, with the Checks as bullets or in the
paragraph; a tag in italics before its Check, alone or several.
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import roadmap_checks as rc  # noqa: E402

README = """# R

### 0.16 Catenary rings

Citations of *isCatenary_iff_of_isNoetherianRing* resolve elsewhere; the check *Huber.test_mentioned*, tests both.

**Checks.**
- *IsCatenary.test_field*: every field is catenary (one prime).
- *IsUniversallyCatenary.test_field*, *test_int*: fields and `ℤ` are universally catenary.
- *GeometricallyRegular.test_field*: `k` over itself; *test_zero*: the zero `k`-algebra is
  regular, and it is *not* a domain.
- *galois_one* — `b₀ ⊗ b₁` is the function `g ↦ b₀·g(b₁)`.
- *formalModelFibre_torsion* (non-example, flatness) — `A` is topologically of finite type.
- *Computation.* The sequence `1/2, 2/3` gives `(1 + z)/2`.
- The 5-cycle has connectivity `2`.

Prose after the Checks, with *a_tag_that_is_not_one*: no.

#### Checks

- *test_under_a_heading*: a Check under a heading of its own, which is no target.

### 0.17 Another

**Endpoint checks.** *test_inline*: in the paragraph.

Checks:

- *test_after_a_blank_line*: the bullets come after a blank line.
"""


class Read(unittest.TestCase):
    def test_the_checks_of_a_readme(self):
        got = list(rc.items(README))
        self.assertEqual(len(got), 10)
        self.assertEqual({(h, n) for h, n, _, _ in got}, {("0.16 Catenary rings", 3), ("0.17 Another", 23)})
        self.assertEqual(got[2][3], "*GeometricallyRegular.test_field*: `k` over itself; *test_zero*: the zero `k`-algebra is "
                                    "regular, and it is *not* a domain.")
        self.assertEqual([line for _, _, line, _ in got], [8, 9, 10, 12, 13, 14, 15, 21, 25, 29])

    def test_the_tags_a_check_is_given(self):
        tags = [[t for t, _ in rc.tags_in(text)] for _, _, _, text in rc.items(README)]
        self.assertEqual(tags, [["IsCatenary.test_field"],
                                ["IsUniversallyCatenary.test_field", "test_int", "IsUniversallyCatenary.test_int"],
                                ["GeometricallyRegular.test_field", "test_zero", "GeometricallyRegular.test_zero"],
                                ["galois_one"], ["formalModelFibre_torsion"], [], [],
                                ["test_under_a_heading"], ["test_inline"], ["test_after_a_blank_line"]])
        self.assertEqual(rc.tags_in("*Foo.test_a*, *test_b*: x")[2], ("Foo.test_b", "test_b"))

    def test_a_checkout(self):
        checks = rc.Checks.read(HERE / "fixtures" / "roadmap")
        self.assertEqual(checks.counted, {"readmes": 2, "checks": 7, "tagged": 5})
        self.assertEqual(checks.commit, "")
        c = checks.of("test_double_three")
        self.assertEqual((c.roadmap, c.target, c.target_line, c.file, c.line, c.key),
                         ("Doubling", "1.1 The double of a number", 8, "TauCetiRoadmap/Doubling/README.md", 15,
                          "TauCetiRoadmap/Doubling/README.md#L8"))
        self.assertEqual(checks.url(c.file, c.line),
                         "https://github.com/TauCetiProject/TauCetiRoadmap/blob/main/TauCetiRoadmap/Doubling/README.md#L15")
        # a short tag by its full form too; a tag of two targets, a mention, a tag no Check has: none
        self.assertEqual((checks.of("Double.test_twelve").written, checks.of("test_twelve").written), ("test_twelve",) * 2)
        self.assertEqual([checks.of(t) for t in ("test_shared", "test_double_mentioned", "test_in_a_code_block", "nothing")],
                         [None] * 4)
        self.assertEqual([[c.written for c in v] for v in checks.targets().values()],
                         [["test_shared"], ["test_double_three", "test_double_zero", "Double.test_small", "test_twelve"],
                          ["test_shared"]])
        none = rc.Checks.read(None)
        self.assertEqual((none.all, none.of("test_double_three"), rc.Checks.read(HERE / "no such folder").all), ([], None, []))

    def test_the_tags_that_head_an_examples_docstring(self):
        lead = rc.leading_tags
        self.assertEqual(lead("*test_noetherian*: over a Noetherian ring …"), ["test_noetherian"])
        self.assertEqual(lead("*Double.test_small*, *Double.test_twelve*: three is small."), ["Double.test_small", "Double.test_twelve"])
        self.assertEqual(lead("**test_bold** — so."), ["test_bold"])
        self.assertEqual(lead("`galois_one`: `b₀ ⊗ b₁` is the function."), ["galois_one"])
        self.assertEqual(lead("*Sharpness.* The bound is attained."), [])
        self.assertEqual(lead("The check *test_inside* is mentioned."), [])
        self.assertEqual(lead("**Exchanging the parts gives a non-real value.** With"), [])
        self.assertEqual((lead(""), lead("Check 3: on `A = ℤ[X]`")), ([], []))


class GuideSearchTests(unittest.TestCase):
    """AI-REVIEWS.md tells a reviewer how to find the example that carries a Check's tag. Tau Ceti is converting its
    docstrings to Verso, where emphasis is not written with asterisks; how the conversion writes a tag is not known
    (2026-12-11), so the search the guide gives must find the tag however it is delimited."""

    def test_the_search_finds_a_tag_in_markdown_or_verso(self):
        import re
        import subprocess
        import tempfile
        guide = (HERE.parent / "AI-REVIEWS.md").read_text(encoding="utf-8")
        [pattern] = re.findall(r"`git grep -nE '([^'`]*noetherian[^'`]*)' -- TauCeti`", guide)
        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / "TauCeti" / "Examples"
            lib.mkdir(parents=True)
            written = {"Markdown.lean": "/-- *test_noetherian*: over a Noetherian ring. -/",
                       "Verso.lean": "/-- _test\\_noetherian_: over a Noetherian ring. -/",
                       "VersoBold.lean": "/-- *test\\_noetherian*: over a Noetherian ring. -/",
                       "VersoPlain.lean": "/-- _test_noetherian_: over a Noetherian ring. -/",
                       "VersoRole.lean": "/-- {lit}`test_noetherian`: over a Noetherian ring. -/",
                       "Other.lean": "/-- *test_artinian*: over an Artinian ring, a test of Noetherian flavour. -/"}
            for name, text in written.items():
                (lib / name).write_text(text + "\nexample : True := trivial\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q", tmp], check=True)
            subprocess.run(["git", "-C", tmp, "add", "-A"], check=True)
            out = subprocess.run(["git", "-C", tmp, "grep", "-nE", pattern, "--", "TauCeti"],
                                 capture_output=True, text=True, check=True).stdout
        found = sorted(line.split(":")[0].rsplit("/", 1)[-1] for line in out.splitlines())
        self.assertEqual(found, sorted(set(written) - {"Other.lean"}))
        # the old advice, the tag between asterisks, finds the Markdown form alone
        self.assertNotIn("'\\*test_noetherian\\*'", guide)


if __name__ == "__main__":
    unittest.main()
