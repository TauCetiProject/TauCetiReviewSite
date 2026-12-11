import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from answerer.docfix import apply_edits, doc_spans, guard_tokens, is_verso, without_role_strings  # noqa: E402

LEAN = '''/-!
# A module

Its documentation, with `code` and a /- nested -/ comment.
-/

namespace Foo

-- a line comment with /- in it
/-- **The thing** is `n + n`.

It is never `0` for `n > 0`. -/
def thing (n : Nat) : Nat := n + n

theorem thing_pos (n : Nat) (h : 0 < n) : 0 < thing n := by
  simp [thing]; omega

end Foo
'''

#: A file whose docstrings are Verso, as Tau Ceti's docs/verso-docstrings.md has them.
VERSO = '''module

public import Mathlib.Order.Basic
import scripts.DocRoles

set_option doc.verso true

/-!
# A module with $`x^2`

It defines {forward}`Foo.thing`, after {cite "Jantzen2003"}[J. C. Jantzen, _Representations_].
-/

namespace Foo

/-- *The thing* is {lean}`n + n`, never zero for $`n > 0`; see {name}`Nat.succ`. -/
def thing (n : Nat) : Nat := n + n

/-- A lemma with no quote: the meta theory of macro expansion is not its subject. -/
theorem thing_zero : thing 0 = 0 := rfl

end Foo
'''


class DocSpansTests(unittest.TestCase):
    def test_the_doc_comments_and_only_them(self):
        bodies = [LEAN[s:e] for s, e in doc_spans(LEAN)]
        self.assertEqual(len(bodies), 2)
        self.assertTrue(bodies[0].startswith("\n# A module") and bodies[0].endswith("comment.\n"))
        self.assertEqual(bodies[1], " **The thing** is `n + n`.\n\nIt is never `0` for `n > 0`. ")


class ApplyEditsTests(unittest.TestCase):
    def test_an_edit_inside_a_docstring(self):
        new, err = apply_edits(LEAN, [{"old": "It is never `0` for `n > 0`.", "new": "It is `0` exactly at `n = 0`."}])
        self.assertIsNone(err)
        self.assertIn("/-- **The thing** is `n + n`.\n\nIt is `0` exactly at `n = 0`. -/\ndef thing", new)

    def refused(self, edits, why):
        new, err = apply_edits(LEAN, edits)
        self.assertIsNone(new)
        self.assertIn(why, err)

    def test_code_is_out_of_reach(self):
        self.refused([{"old": "def thing (n : Nat) : Nat := n + n", "new": "def thing (n : Nat) : Nat := 0"}],
                     "inside a doc comment")
        self.refused([{"old": "for `n > 0`. -/\ndef thing", "new": "for `n > 0`. thing"}],
                     "inside a doc comment")
        self.refused([{"old": "for `n > 0`. -/\ndef thing (n", "new": "for `n > 0`. (n"}],
                     "inside a doc comment")
        self.refused([{"old": "`0` for `n > 0`. -/\ndef thing (n : Nat)", "new": "`0`"}],
                     "inside a doc comment")
        self.refused([{"old": "simp [thing]", "new": "simp"}], "inside a doc comment")

    def test_the_new_text_cannot_end_the_comment(self):
        self.refused([{"old": "is `n + n`.", "new": "is. -/ #eval 1 /-"}], "comment delimiters")
        self.refused([{"old": "is `n + n`.", "new": "is `n + n`, as in \"twice\"."}], "double quote")
        self.refused([{"old": "for `n > 0`.", "new": "for `n > 0`. -/"}], "comment delimiters")

    def test_the_comment_own_delimiters_quoted_at_both_ends_stay(self):
        # A model quotes the closing `-/` (or the opening `/--`) in both texts, as on 2026-10-26: the
        # delimiter stays where it was, so the edit changes only what lies between.
        new, err = apply_edits(LEAN, [{"old": "It is never `0` for `n > 0`. -/",
                                       "new": "It is `0` exactly at `n = 0`. -/"}])
        self.assertIsNone(err)
        self.assertIn("/-- **The thing** is `n + n`.\n\nIt is `0` exactly at `n = 0`. -/\ndef thing", new)
        new, err = apply_edits(LEAN, [{"old": "/-- **The thing** is", "new": "/-- **The doubling** is"}])
        self.assertIsNone(err)
        self.assertIn("/-- **The doubling** is `n + n`.", new)
        self.refused([{"old": "for `n > 0`. -/", "new": "for `n > 0`. -/ #eval 1 /- -/"}], "comment delimiters")
        self.refused([{"old": "-/", "new": "-/"}], "empty")

    def test_lines_stay_short(self):
        self.refused([{"old": "is `n + n`.", "new": "is " + "very " * 25 + "long."}], "100 characters")

    def test_the_old_text_once(self):
        self.refused([{"old": "nothing like this", "new": "x"}], "not found")
        self.refused([{"old": "`n", "new": "x"}], "more than once")
        self.refused([{"old": "", "new": "x"}], "empty")
        self.refused([{"old": "is `n + n`.", "new": "x"}] * 4, "at most 3")


class VersoTests(unittest.TestCase):
    """A file whose docstrings are Verso takes Verso: its roles, and a double quote only where a role's arguments
    need one, in a comment Tau Ceti's source guard, which then reads it as code, has nothing to refuse in."""

    def refused(self, text, edits, why, lakefile=""):
        new, err = apply_edits(text, edits, lakefile)
        self.assertIsNone(new)
        self.assertIn(why, err)

    def test_which_files_are_verso(self):
        self.assertTrue(is_verso(VERSO))
        self.assertFalse(is_verso(LEAN))
        # the whole line at column 0, as the source guard allows it: not scoped to a command, not indented, not prose
        self.assertFalse(is_verso("set_option doc.verso true in\ndef x := 1\n"))
        self.assertFalse(is_verso("  set_option doc.verso true\n"))
        self.assertFalse(is_verso("/-- Write `set_option doc.verso true` first. -/\n"))
        self.assertFalse(is_verso("set_option doc.verso false\n"))
        # or the library's lakefile sets it for every file (how it will be written is not known: both forms are read)
        self.assertTrue(is_verso(LEAN, 'leanOptions = { weak.doc.verso = true, warningAsError = true }'))
        self.assertTrue(is_verso(LEAN, '[leanOptions]\ndoc.verso = true\n'))
        self.assertFalse(is_verso(LEAN, 'leanOptions = { weak.linter.style.header = true }'))
        self.assertFalse(is_verso(LEAN, 'leanOptions = { doc.verso = false }'))

    def test_roles_maths_and_emphasis(self):
        new, err = apply_edits(VERSO, [{"old": "never zero for $`n > 0`; see {name}`Nat.succ`.",
                                        "new": "zero exactly at {lean}`n = 0`\n(so $`n + n > 0` for $`n > 0`); "
                                               "see {name}`Nat.succ` and _doubling_."}])
        self.assertIsNone(err)
        self.assertIn("/-- *The thing* is {lean}`n + n`, zero exactly at {lean}`n = 0`\n(so $`n + n > 0` for", new)
        new, err = apply_edits(VERSO, [{"old": "It defines {forward}`Foo.thing`,",
                                        "new": "It defines {forward}`Foo.thing` and\n{forward}`Foo.thing_zero`,"}])
        self.assertIsNone(err)
        self.assertIn("{forward}`Foo.thing_zero`, after {cite \"Jantzen2003\"}[J. C.", new)

    def test_a_double_quote_only_in_a_role_arguments(self):
        cite = "see\n{cite \"Jantzen2003\"}[J. C. Jantzen, _Representations_], II.1."
        new, err = apply_edits(VERSO, [{"old": "see {name}`Nat.succ`.", "new": cite}])
        self.assertIsNone(err)
        self.assertIn(cite + " -/\ndef thing", new)
        scoped = "see\n{name (scope := \"TauCeti.Other.Module\")}`TauCeti.Other.decl`."
        self.assertIsNone(apply_edits(VERSO, [{"old": "see {name}`Nat.succ`.", "new": scoped}])[1])
        for bad in ["see \"the thing\".",                               # prose
                    "see {lit}`\"a string\"`.",                          # a role's code is not its arguments
                    "see {cite \"a\\\"b\"}[x].",                          # an escape
                    "see {cite \"key}[x] and \"more\".",                 # not closed inside the braces
                    "see {cite \"a\nb\"}[x].",                           # across lines
                    "see { \"key\"}.", "see {\"key\"}.",                 # no role
                    "see {cite \"key\"}[x] \" -/ #eval 1 /- {cite \"k\"}"]:
            new, err = apply_edits(VERSO, [{"old": "see {name}`Nat.succ`.", "new": bad}])
            self.assertIsNone(new, bad)
            self.assertTrue("double quote" in err or "comment delimiters" in err, (bad, err))
        self.assertEqual(without_role_strings('{cite "k"}[a] {name (scope := "A.B")}`c` "d" {lit}`"e"`'),
                         '{cite }[a] {name (scope := )}`c` "d" {lit}`"e"`')

    def test_a_markdown_file_takes_no_double_quote(self):
        # the same role, in a file whose docstrings are Markdown: refused as before, for it has no use there
        self.refused(LEAN, [{"old": "is `n + n`.", "new": "is `n + n` {cite \"Jantzen2003\"}[J]."}], "double quote")
        # unless the library's lakefile has made every file Verso
        new, err = apply_edits(LEAN, [{"old": "is `n + n`.", "new": "is {lean}`n + n` {cite \"Jantzen2003\"}[J]."}],
                               "leanOptions = { weak.doc.verso = true }")
        self.assertIsNone(err)

    def test_the_source_guard_reads_a_comment_with_a_double_quote(self):
        # Tau Ceti's guard does not skip a comment that has a double quote: with one, its tokens are refused there.
        cite = "\nSee {cite \"Jantzen2003\"}[J]."
        self.refused(VERSO, [{"old": "is not its subject.", "new": "is not its subject." + cite}],
                     "a double quote and macro, meta")
        # the same edit where the comment has none of them
        self.assertIsNone(apply_edits(VERSO, [{"old": "see {name}`Nat.succ`.", "new": "see {name}`Nat.succ`." + cite}])[1])
        # and an edit that brings a token into a comment that already has a double quote
        self.refused(VERSO, [{"old": "It defines {forward}`Foo.thing`,", "new": "With set_option in mind, it defines,"}],
                     "a double quote and set_option")
        # without a double quote the guard skips the comment, and so does this
        self.assertIsNone(apply_edits(VERSO, [{"old": "is not its subject.", "new": "is not its subject: unsafe, too."}])[1])

    def test_the_guard_tokens(self):
        q = 'a "quote" and '
        for text, found in [("set_option x", ["set_option"]), ("the meta level", ["meta"]), ("an unsafe cast", ["unsafe"]),
                            ("a local macro", ["macro"]), ("macro_rules", ["macro_rules"]), ("elab", ["elab"]),
                            ("#eval 1", ["#eval"]), ("run_cmd x", ["run_cmd"]), ("initialize", ["initialize"]),
                            ("count_heartbeats! in", ["count_heartbeats"]), ("#count_heartbeats", ["#count_heartbeats"]),
                            ("@[simp, tactic foo]", ["@[simp, tactic"]), ("attribute [local macro x]", ["attribute [local macro"]),
                            # not tokens: inside longer names, or what the guard refuses only as an attribute
                            ("metadata, elaborate, macroscopic, unsafely", []), ("a_meta", []), ("@[simp] lemmas", []),
                            # a qualified name or a numeral before it does not hide a token from the guard
                            ("Foo.meta", ["meta"]), ("1meta", ["meta"]), ("?unsafe", ["unsafe"]),
                            ("the tactic `omega`, {tactic}`simp`", []), ("an initial segment", [])]:
            self.assertEqual(guard_tokens(q + text), found, text)
            self.assertEqual(guard_tokens(text), [], text)  # no double quote: the guard skips the comment


if __name__ == "__main__":
    unittest.main()
