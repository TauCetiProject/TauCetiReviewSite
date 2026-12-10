import Fixture.Basic

namespace Fixture

/-- Uses a declaration of another module. -/
@[specifies double "relates it to `triple`", specifies triple]
theorem double_triple (n : Nat) : double n + n = triple n := by
  unfold double triple; omega

/-- A predicate characterizing `double`. -/
@[characterization property double "the defining equation"]
def IsDouble (n m : Nat) : Prop := m = n + n

@[characterization existence]
theorem isDouble_double (n : Nat) : IsDouble n (double n) := by unfold IsDouble double; omega

@[characterization uniqueness]
theorem IsDouble.unique {n a b : Nat} (ha : IsDouble n a) (hb : IsDouble n b) : a = b := by
  unfold IsDouble at *; omega

end Fixture

/-! The library's `example`s, which the site lists under Tests on the page of each declaration their statement
names. Added to the extractor's fixture for this suite, below everything the dataset describes. -/

namespace Fixture

/-- *test_double_three*: the double of three. -/
example : double 3 = 6 := by unfold double; omega

-- *test_shared*: doubling, then once more, is tripling.
private example (n : Nat) (h : IsDouble n (double n)) :
    double n + n = triple n := double_triple n

end Fixture

open Fixture in
/-- *Double.test_small*, *Double.test_twelve*: three is small, twelve is not. -/
example : IsSmall 3 ∧ ¬ IsSmall 12 := ⟨isSmall_three, not_isSmall_twelve⟩
