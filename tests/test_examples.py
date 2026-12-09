"""scripts/examples.py: the library's `example`s cut out of a file, and what each one's statement names.

The cases marked with a path are from Tau Ceti at 9f054df51455 (2026-12-07), shortened; the others are forms that
commit has none of (`private example`, an attribute, an indented one, one proved by alternatives), which Lean allows.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import examples  # noqa: E402
from examples import Names, Scope  # noqa: E402


def cut(text: str, module: str = "M"):
    found, skipped = examples.read("M.lean", text, module)
    return [ex for ex, _, _ in found], skipped


def named(text: str, declarations, imports=None, module: str = "Lib.M", line=None) -> list[list[str]]:
    """What each example of ``text`` names, among ``declarations`` ((name, module) pairs; a bare name is of the
    module `Lib.Defs`, which the file imports)."""
    declarations = [(d, "Lib.Defs") if isinstance(d, str) else d for d in declarations]
    imports = imports or {"Lib.M": ["Lib.Defs"], "Lib.Defs": []}
    names = Names(declarations, imports, line)
    found, _ = examples.read("M.lean", text, module)
    return [scope.resolve(code, names) for _, scope, code in found]


class Mask(unittest.TestCase):
    def test_comments_strings_and_characters_are_blanked_in_place(self):
        text = 'a -- example\n/- x /- example -/ y -/ b "example \\" := " c \'e\' x\' := \'\\n\' r#"ex"ample"# d'
        code, comments = examples.mask(text)
        self.assertEqual(len(code), len(text))
        self.assertNotIn("example", code)
        self.assertEqual(code.split(), ["a", "b", "c", "x'", ":=", "r#", "d"])
        self.assertEqual([(text[a:b], doc) for a, b, doc in comments],
                         [("-- example", False), ("/- x /- example -/ y -/", False)])

    def test_a_docstring_is_told_from_a_comment(self):
        _, comments = examples.mask("/-- doc -/\n/-! section -/\n/- note -/")
        self.assertEqual([doc for _, _, doc in comments], [True, False, False])


class Cut(unittest.TestCase):
    def test_a_statement_ends_where_its_proof_starts(self):
        # TauCeti/Analysis/AbsoluteValue/Complex.lean:102: `|r|` is no alternative
        (ex,), skipped = cut("example : ¬ ∃ v : AbsoluteValue ℂ ℝ, ∀ r : ℝ, v r = |r| ^ (2 : ℝ) := by\n"
                             "  rintro ⟨v, hv⟩\n  norm_num at h\n\ntheorem next : True := trivial\n")
        self.assertEqual(ex.statement, "example : ¬ ∃ v : AbsoluteValue ℂ ℝ, ∀ r : ℝ, v r = |r| ^ (2 : ℝ)")
        self.assertEqual((ex.line, ex.end, skipped), (1, 3, []))

    def test_a_let_of_the_statement_keeps_its_value(self):
        # TauCeti/Algebra/Cluster/CoefficientSystem/Basic.lean:360
        (ex,), _ = cut("/-- Over `ℚ≥0`, the constant map violates it. -/\nexample :\n"
                       "    let u : ℚ≥0ˣ := Units.mk0 (2 : ℚ≥0) (by simp)\n    u * u ≠ u := by\n  intro u h\n  simp at h\n")
        self.assertEqual(ex.statement, "example :\n    let u : ℚ≥0ˣ := Units.mk0 (2 : ℚ≥0) (by simp)\n    u * u ≠ u")
        self.assertEqual((ex.line, ex.end, ex.doc), (1, 6, "Over `ℚ≥0`, the constant map violates it."))

    def test_a_string_of_the_statement_hides_what_is_in_it(self):
        # TauCeti/Combinatorics/PermutationTriple/LMFDB/PassportRecord/Examples.lean:403
        (ex,), _ = cut('example :\n    parseMapLabel 4 "4T1 := ab" =\n      some (⟨⟨0, by simp⟩, {4}⟩, "ab") := by\n  decide\n')
        self.assertEqual(ex.statement, 'example :\n    parseMapLabel 4 "4T1 := ab" =\n      some (⟨⟨0, by simp⟩, {4}⟩, "ab")')

    def test_a_binder_default_and_a_structure_instance_are_inside_brackets(self):
        (ex,), _ = cut("example (n : Nat := 2) : ({ val := n } : Foo).val = n := rfl\n")
        self.assertEqual(ex.statement, "example (n : Nat := 2) : ({ val := n } : Foo).val = n")

    def test_alternatives_and_where_start_a_proof(self):
        (a, b, c), _ = cut("example : ∀ n : Nat, 0 ≤ n\n  | 0 => Nat.le_refl 0\n  | n + 1 => Nat.zero_le _\n\n"
                           "example : Inhabited Nat where\n  default := 0\n\n"
                           "example : Nat → Nat | 0 | 1 => 0 | n => n\n")
        self.assertEqual((a.statement, a.end), ("example : ∀ n : Nat, 0 ≤ n", 3))
        self.assertEqual((b.statement, b.line, b.end), ("example : Inhabited Nat", 5, 6))
        self.assertEqual(c.statement, "example : Nat → Nat")

    def test_an_example_with_no_type_is_its_value(self):
        # TauCeti/Examples/Probability/DeFinetti.lean:60, an example a line
        a, b = cut("-- The summits.\nexample := @deFinetti\nexample := @deFinetti_equivalence\n")[0]
        self.assertEqual((a.statement, a.doc, a.line, a.end), ("example := @deFinetti", "The summits.", 2, 2))
        self.assertEqual((b.statement, b.doc, b.line), ("example := @deFinetti_equivalence", "", 3))

    def test_what_heads_it_is_its_own(self):
        # TauCeti/CategoryTheory/Preadditive/ModCat/Basic.lean:268: `open … in` above the docstring
        text = ("theorem before : True := trivial\n\nopen scoped TauCeti.ModCat in\n"
                "/-- **`Mod D` is `R`-linear** when `D` is. -/\n"
                "example (R : Type*) [Ring R] [Linear R D] : Linear R (ModCat.{w} D) := inferInstance\n\n"
                "/-! A section. -/\n@[simp, nolint foo]\nprivate noncomputable example : 1 = 1 := rfl\n"
                "open Foo in example : 2 = 2 := rfl\n")
        (a, b, c), _ = cut(text)
        self.assertEqual((a.line, a.end, a.doc), (3, 5, "**`Mod D` is `R`-linear** when `D` is."))
        self.assertEqual(a.statement, "example (R : Type*) [Ring R] [Linear R D] : Linear R (ModCat.{w} D)")
        self.assertEqual((b.line, b.end, b.statement, b.doc), (8, 9, "example : 1 = 1", ""))
        self.assertEqual((c.line, c.statement), (10, "example : 2 = 2"))
        found, _ = examples.read("M.lean", text)
        self.assertEqual([[o for o, _ in scope.opened] for _, scope, _ in found], [["TauCeti.ModCat"], [], ["Foo"]])

    def test_an_indented_example_ends_where_its_indentation_does(self):
        (a, b), _ = cut("mutual\n  example : True := by\n    trivial\n  example (a : Nat)\n      (b : Nat) : a + b = b + a :=\n"
                        "    Nat.add_comm a b\nend\n")
        self.assertEqual((a.line, a.end, a.statement), (2, 3, "example : True"))
        self.assertEqual((b.line, b.end, b.statement), (4, 6, "example (a : Nat)\n    (b : Nat) : a + b = b + a"))

    def test_a_closing_bracket_at_the_margin_goes_on(self):
        (ex,), _ = cut("example : f [\n  1, 2\n] = 3 := by\n  simp [\n    foo\n  ]\ntheorem t : True := trivial\n")
        self.assertEqual((ex.statement, ex.end), ("example : f [\n  1, 2\n] = 3", 6))

    def test_the_word_elsewhere_is_no_example(self):
        text = ("/-- For example, `example : True := trivial`. -/\ntheorem t : True := trivial\n-- example : False := sorry\n"
                'def s := "example : 1 = 1 := rfl"\ndef Foo.example := 1\ndef my_example := 2\n')
        self.assertEqual(cut(text), ([], []))

    def test_an_example_whose_statement_does_not_end_is_skipped_and_said(self):
        found, skipped = cut("example : True\n\ntheorem t : True := trivial\n")
        self.assertEqual(found, [])
        self.assertEqual([(s.path, s.line) for s in skipped], [("M.lean", 1)])

    def test_a_long_statement_and_a_long_comment_are_clipped(self):
        (ex,), _ = cut("/-- " + "d" * 500 + " -/\nexample : " + " ∧ ".join(["True"] * 400) + " := sorry\n")
        self.assertEqual((len(ex.statement), ex.statement[-1]), (examples.STATEMENT_CAP, "…"))
        self.assertEqual((len(ex.doc), ex.doc[-1]), (examples.DOC_CAP, "…"))


class Resolve(unittest.TestCase):
    def test_namespaces_around_it_then_what_is_opened(self):
        text = ("namespace Lib\nnamespace Inner\nexample : foo = bar ∧ baz = Lib.foo := rfl\nend Inner\n"
                "section\nopen Other\nexample : qux = foo := rfl\nend\nexample : qux = 1 := rfl\nend Lib\nexample : foo = 1 := rfl\n")
        self.assertEqual(named(text, ["Lib.foo", "Lib.Inner.foo", "Lib.bar", "Lib.Other.qux", "baz"]),
                         [["Lib.Inner.foo", "Lib.bar", "baz", "Lib.foo"], ["Lib.Other.qux", "Lib.foo"], [], []])

    def test_open_in_and_an_open_resolved_under_what_was_opened_before(self):
        # TauCeti/Examples/ModelTheory/RelationalConfiguration/WellOrder.lean: `open … TauCeti RelationalConfiguration`
        text = ("open FirstOrder TauCeti RelationalConfiguration\nexample : ofRel r ∉ linearOrderClass := sorry\n"
                "open Lib.Sub in\nexample : deep = 1 := rfl\nexample : deep = 1 := rfl\n")
        self.assertEqual(named(text, ["TauCeti.RelationalConfiguration.linearOrderClass", "Lib.Sub.deep"]),
                         [["TauCeti.RelationalConfiguration.linearOrderClass"], ["Lib.Sub.deep"], []])

    def test_the_longest_name_and_the_rest_its_fields(self):
        self.assertEqual(named("example : Lib.Pair.mk.fst.symm = Lib.Pair.swap.snd := rfl\n", ["Lib.Pair", "Lib.Pair.swap"]),
                         [["Lib.Pair", "Lib.Pair.swap"]])

    def test_a_variable_is_no_declaration_and_its_field_is_its_types(self):
        text = ("namespace Lib\nvariable {V : Type} (G : Graph V)\n"
                "example (S : Setup V) (h : G.IsNice) : S.ideal = G.size ∧ ∀ x : Setup V, x.ideal = size := sorry\nend Lib\n")
        self.assertEqual(named(text, ["Lib.Graph", "Lib.Graph.IsNice", "Lib.Graph.size", "Lib.Setup", "Lib.Setup.ideal",
                                      "Lib.G", "Lib.S", "Lib.size", "Lib.x", "Lib.h"]),
                         [["Lib.Setup", "Lib.Graph.IsNice", "Lib.Setup.ideal", "Lib.Graph.size", "Lib.size"]])

    def test_a_variable_of_a_type_outside_the_library(self):
        # the library says something of Mathlib's type: `Polynomial.formDiscr`
        self.assertEqual(named("example (p : Polynomial ℤ) : p.formDiscr 2 = p.degree := sorry\n",
                               ["Polynomial.formDiscr", ("Polynomial", "Mathlib.P"), ("Polynomial.degree", "Mathlib.P")]),
                         [["Polynomial.formDiscr"]])

    def test_the_field_of_a_term(self):
        # `(q : PowerSeries R).OnOpenDisc 1`: the type is written; `(dirac 5).HasSpan`: one declaration ends so
        text = "example : (q : PowerSeries R).OnOpenDisc 1 ∧ (dirac 5).HasSpan ∧ (f x).symm = (g y).size := sorry\n"
        self.assertEqual(named(text, ["PowerSeries.OnOpenDisc", "Measure.HasSpan", "Lib.A.size", "Lib.B.size",
                                      "Lib.E.symm", ("Equiv.symm", "Mathlib.E")]),
                         [["PowerSeries.OnOpenDisc", "Measure.HasSpan"]])

    def test_the_field_of_what_a_declaration_is(self):
        # TauCeti/Examples/Probability/RandomMatrix/CircularLaw.lean:69, `circularLaw.logarithmicPotential z`;
        # TauCeti/Examples/AlgebraicGeometry/Curves/StableMaps/Frobenius.lean:210, `(coordinatePowerMap k p).IsStableMap`
        ends = {"Lib.circularLaw": "Measure", "Lib.powerMap": "Lib.PrestableMap", "Lib.PrestableMap.source": "Lib.Curve"}
        text = ("namespace Lib\nexample : circularLaw.logPotential z = (powerMap k p).source.genus ∧ (powerMap k p).IsStable\n"
                "    ∧ (x + powerMap k p).IsStable ∧ (@powerMap _ k p).IsStable := sorry\nend Lib\n")
        decls = ["Lib.circularLaw", ("Measure", "Mathlib.M"), "Measure.logPotential", "Other.logPotential", "Lib.powerMap",
                 "Lib.PrestableMap", "Lib.PrestableMap.source", "Lib.PrestableMap.IsStable", "Other.IsStable",
                 "Lib.Curve.genus", "Other.genus"]
        names = Names([(d, "Lib.Defs") if isinstance(d, str) else d for d in decls], {"Lib.M": ["Lib.Defs"], "Lib.Defs": []},
                      None, ends.get)
        found, _ = examples.read("M.lean", text, "Lib.M")
        self.assertEqual([scope.resolve(code, names) for _, scope, code in found],
                         [["Lib.circularLaw", "Measure.logPotential", "Lib.powerMap", "Lib.PrestableMap.source",
                           "Lib.Curve.genus", "Lib.PrestableMap.IsStable"]])
        # and without the signatures, only what the names alone give
        self.assertEqual(named(text, decls), [["Lib.circularLaw", "Lib.powerMap", "Lib.PrestableMap.source"]])

    def test_the_type_a_signature_ends_in(self):
        head = examples.result_head
        sig = lambda text, *refs: {"text": text, "refs": [[text.index(r), text.index(r) + len(r), "Full." + r] for r in refs]}
        self.assertEqual(head(sig("Lib.circularLaw : Measure ℂ", "Measure")), "Full.Measure")
        self.assertEqual(head(sig("Lib.f.{u} {A : Type u} [inst : Ring A] (a : A := 0) :\n  Set A → Pair A", "Ring", "Set", "Pair")),
                         "Full.Pair")
        self.assertEqual(head(sig("Lib.g (n : ℕ) : n = n", )), None)
        self.assertEqual(head(sig("Lib.h (n : ℕ) : (Foo n).Bar", "Foo")), None)
        self.assertEqual((head(None), head({"text": "Lib.k"})), (None, None))

    def test_only_what_the_file_imports(self):
        # TauCeti/Examples/ModelTheory/RelationalConfiguration/WellOrder.lean:63 names Mathlib's `rank`, not
        # `TauCeti.rank` of a module it does not import
        text = "namespace TauCeti\nexample : rank t = seen + 1 := sorry\nend TauCeti\n"
        got = named(text, [("TauCeti.rank", "Lib.Far"), ("TauCeti.seen", "Lib.Near")],
                    {"Lib.M": ["Lib.Mid"], "Lib.Mid": ["Lib.Near"], "Lib.Near": [], "Lib.Far": []})
        self.assertEqual(got, [["TauCeti.seen"]])

    def test_a_namespace_is_one_only_where_something_of_it_is_seen(self):
        # TauCeti/Examples/AlgebraicGeometry/EllipticCurve/ReducedLevel.lean:42: `open Nat` in `namespace TauCeti.…` is
        # Mathlib's `Nat`, though a module the file does not import declares into `TauCeti.Nat`
        text = "namespace TauCeti.Examples\nopen Nat\nexample : reducedLevel 33 = 11 := sorry\nend TauCeti.Examples\n"
        decls = [("Nat.reducedLevel", "Lib.Near"), ("TauCeti.Nat.other", "Lib.Far"), ("Nat.succ", "Init.Nat")]
        imports = {"Lib.M": ["Lib.Near"], "Lib.Near": [], "Lib.Far": []}
        self.assertEqual(named(text, decls, imports), [["Nat.reducedLevel"]])
        self.assertEqual(named(text, decls, {**imports, "Lib.M": ["Lib.Near", "Lib.Far"]}), [[]])

    def test_of_its_own_file_only_what_is_above_it(self):
        # TauCeti/GroupTheory/SpecificGroups/CFSG/TypeB/Basic.lean:169: `Group` is Mathlib's until the file's own
        text = "namespace Lib\nexample : Group d = early := sorry\ndef Group := 1\nexample : Group = 1 := rfl\nend Lib\n"
        lines = {"Lib.Group": 3, "Lib.early": 1}
        self.assertEqual(named(text, [("Lib.Group", "Lib.M"), ("Lib.early", "Lib.M"), ("Group", "Mathlib.G")], line=lines.get),
                         [["Lib.early"], ["Lib.Group"]])

    def test_a_private_declaration_by_the_name_its_file_gives_it(self):
        mine, other = "_private.Lib.M.0.Lib.helper", "_private.Lib.Defs.0.Lib.hidden"
        text = "namespace Lib\nexample : helper = hidden := rfl\nend Lib\n"
        self.assertEqual(named(text, [(mine, "Lib.M"), (other, "Lib.Defs")]), [[mine]])

    def test_an_overloaded_name(self):
        # one of the library's among them is taken; two of the library's are left to elaboration
        text = "open Lib Other\nexample : Module R M ∧ twice = 1 := sorry\n"
        self.assertEqual(named(text, ["Lib.Module", ("Module", "Mathlib.M"), "Lib.twice", "Other.twice"]), [["Lib.Module"]])

    def test_the_name_of_an_argument_and_root(self):
        text = "namespace Lib\nexample : f (α := Nat) 1 = _root_.g ∧ «weird name» = 1 := sorry\nend Lib\n"
        self.assertEqual(named(text, ["Lib.α", "Lib.f", "Lib.g", "g", "Lib.weird name"]), [["Lib.f", "g", "Lib.weird name"]])

    def test_what_a_statement_binds(self):
        got = examples.binders("(a b : Foo.Bar x) {c : T} [inst : C] ∀ x y, ∃ z ∈ s, fun w ↦ ∑ i ∈ r, {v | p v} ∧ ∀ q : Lib.Q, t")
        self.assertEqual(got, {"a": "Foo.Bar", "b": "Foo.Bar", "c": "T", "inst": "C", "x": "", "y": "", "z": "", "w": "",
                               "i": "", "v": "", "q": "Lib.Q"})


class Collect(unittest.TestCase):
    def test_the_files_of_a_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Lib").mkdir()
            (root / "Lib" / "Defs.lean").write_text("namespace Lib\ndef foo := 1\nexample : foo = 1 := rfl\nend Lib\n", encoding="utf-8")
            (root / "Lib" / "M.lean").write_text("import Lib.Defs\nopen Lib\n/-- It is one. -/\nexample : foo = 1 := rfl\n", encoding="utf-8")
            names = Names([("Lib.foo", "Lib.Defs")], {"Lib.Defs": [], "Lib.M": ["Lib.Defs"], "Lib.Gone": []}, {"Lib.foo": 2}.get)
            found, skipped = examples.collect(root, [("Lib.Defs", "Lib/Defs.lean"), ("Lib.M", "Lib/M.lean"),
                                                     ("Lib.Gone", "Lib/Gone.lean")], names)
        self.assertEqual(skipped, [])
        self.assertEqual([(e.path, e.line, e.end, e.statement, e.doc, e.names) for e in found],
                         [("Lib/Defs.lean", 3, 3, "example : foo = 1", "", ["Lib.foo"]),
                          ("Lib/M.lean", 3, 4, "example : foo = 1", "It is one.", ["Lib.foo"])])
        by = examples.by_declaration(found)
        self.assertEqual(list(by), ["Lib.foo"])
        self.assertEqual([e.path for e in examples.ranked(by["Lib.foo"], "Lib/M.lean")], ["Lib/M.lean", "Lib/Defs.lean"])

    def test_a_file_it_fails_on_is_skipped_and_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "A.lean").write_text("example : foo = 1 := rfl\n", encoding="utf-8")
            (root / "B.lean").write_text("example : foo = 2 := rfl\n", encoding="utf-8")

            class Failing(Names):
                def find(self, name, module, before=0):
                    if module == "A":
                        raise RecursionError("too deep")
                    return super().find(name, module, before)
            names = Failing([("foo", "Defs")], {"A": ["Defs"], "B": ["Defs"], "Defs": []})
            found, skipped = examples.collect(root, [("A", "A.lean"), ("B", "B.lean")], names)
        self.assertEqual([(e.path, e.names) for e in found], [("B.lean", ["foo"])])
        self.assertEqual([(s.path, s.line, s.why) for s in skipped],
                         [("A.lean", 0, "its examples could not be read: RecursionError: too deep")])

    def test_its_own_file_first_then_its_folder_then_the_others(self):
        ex = lambda path, line: examples.Example(path, line, line, "example : True")
        rows = [ex("B/Far.lean", 1), ex("A/Sub/Deep.lean", 9), ex("A/Near.lean", 5), ex("A/Own.lean", 30), ex("A/Own.lean", 4)]
        self.assertEqual([(e.path, e.line) for e in examples.ranked(rows, "A/Own.lean")],
                         [("A/Own.lean", 4), ("A/Own.lean", 30), ("A/Near.lean", 5), ("A/Sub/Deep.lean", 9), ("B/Far.lean", 1)])


if __name__ == "__main__":
    unittest.main()
