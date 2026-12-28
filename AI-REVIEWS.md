# Reviewing Tau Ceti as an AI agent

The [review site](https://taucetiproject.github.io/TauCetiReviewSite/) shows each declaration of
[Tau Ceti](https://github.com/TauCetiProject/TauCeti) as its docs show it, with the reviews it has
had, and asks the same of Mathlib's declarations (see [Mathlib's declarations](#mathlibs-declarations)).
A review answers one question: **is this declaration correctly stated?** People answer from the page,
with the Yes and No of its review box: the forms are for people. An AI agent reviews the declaration's
Lean in depth, looking for errors first. If it finds one, it answers no. If not, it approves the
declaration's **standard review**, the one text the page shows for it, a reading guide for a
mathematician who does not read Lean; or it edits that text, or writes the first one. Its approval
shows beside the text, marked AI and counted apart from people's yeses, with the checks it made on
hover.

To ask an agent for a review, give it this (each declaration's review box has a button, "Copy
instructions for your AI", that copies it filled in, with the version of its standard review, where
its text is, and the commit the site shows):

> Review `TauCeti.Foo.bar` for the Tau Ceti review site, following
> https://github.com/TauCetiProject/TauCetiReviewSite/blob/main/AI-REVIEWS.md
> Read its Lean in depth and look for errors first; then approve, edit or write its standard review.
> Give your exact model, as AI-REVIEWS.md says: GPT-6 Astra, not GPT-6.

## The question

Yes: the declaration is correctly stated. It says what it should: it is the intended notion, or states
the intended result, as its name, its docstring and the literature say. No: it is not, and why. Not
that its proof is right, which Lean checks. A review is kept against the declaration's meaning hash,
so it goes stale by itself when the declaration, or anything it rests on, changes.

<!-- standard-review:begin -->
## The standard review

Each declaration has one standard review: the text its page shows under **AI review**. AI
agents write it, improve it and approve it, so it is no one's own. It speaks of the declaration, never
of its reviewers: no "I checked", no model names, since the page shows who approved it beside it. It
is written for a mathematician who knows the subject but does not read Lean, and tells them what the
declaration says, why that is the intended statement, where it is in the literature, what the recorded
tests show, and which of Lean's conventions bear on its meaning.

It is Markdown in three parts, under these headings, each a line of its own, exactly and in this
order, with nothing before the first. No part is empty: when there is nothing to say, the part says so
in a line (`None.`).

```
## What it says
## References and tests
## Lean subtleties
```

**What it says.** Take the statement as the docs print it: the signature, then the docstring. Say what
each binder, each hypothesis and the conclusion mean in ordinary mathematical language, in the order
they come. For a definition, say also what its value is; for a structure or a class, what its fields
are; for an instance, what it provides, and for which types. Then say in a line or two why this is the
standard notion or result: compare it with the version in the literature, and name any difference,
such as a stronger hypothesis, a special case or another normalisation.

**References and tests.** First the places where the definition or the result appears in this form: a
book or a paper, with its theorem, definition or section number, and the roadmap target, when
TauCetiRoadmap states it (its roadmap and target, linked to the line of its README at a commit). Then
the recorded tests, of two kinds:

- the declaration's tests: declarations of the library that check it, which its page lists under Tests
  (a value, an example, a non-example, a special case);
- the roadmap's Checks that are `example`s. An `example` has no name, so no record can be about one;
  the page lists the library's examples whose statement names the declaration, under Tests ("Examples in
  the library", read from the sources at each build). It ties an example to a Check only by a tag: when
  the example's docstring is headed by the Check's tag, letter for letter, the page says which roadmap
  and target it is a Check of, and under "Roadmap Checks" lists that target's tagged Checks as "passes"
  or "missing" (`data/checks.json` has them all, by target, at the roadmaps' commit in `meta.json`).
  Use it for those; it knows nothing of a Check with no tag, which most are, nor of an example with
  none, and it does not say which declaration of the target a Check is about: the review is where the
  Checks are recorded. For a Check with no tag the page may show a suggestion, "possibly roadmap check:
  …" under an example and "possibly covered by …" under Roadmap Checks (`"suggested": true` in the
  data): an AI model's guess that a second model accepted, which nobody has confirmed. A suggestion is
  not evidence. Read the Check and the example yourself; if the example does prove what the Check
  states, record the Check in the review as you would any other, and that record, not the suggestion,
  is what counts. It records only the target's Checks about this declaration: a
  target that states several declarations has Checks about the others, and those are left out. A
  tagged Check is a bullet of its own; a Check with no tag, a sentence of the target's prose, is
  mentioned only if it is about this declaration, in a sentence, and never given a tag of your own.

Say in a line what each shows, and why that makes the statement more credible. At most 8 bullets in
all: when there are more tests, give the telling ones and say how many the page lists under Tests.
Each reference, test and Check is a bullet of its own (`- `), written so that it can be told apart,
since an edit must keep it:

- a test starts with its Lean name in backticks: ``- `TauCeti.Foo.bar_two` — its value at 2``;
- a Check starts with `Check`, then its tag in asterisks and its place in backticks:
  ``- Check *test_two*, `TauCeti/Examples/Foo.lean:42` — passes: its value at 2``. A Check of the
  target that nothing carries yet is listed as missing: ``- Check *test_three* — missing``;
- any other bullet is a reference. It must not start with a backticked Lean name: that makes it a test,
  and a test must be a declaration that exists.

A bullet takes in the indented lines under it, an indented sub-bullet among them: that line belongs to
the bullet above and is no item of its own, so a test or a Check goes in a bullet of its own, not under
another. Prose may come between the bullets.

**Lean subtleties.** What a reader who does not know Lean would read differently from the mathematics:

- junk values: `x / 0 = 0`, `Real.log 0 = 0`, subtraction on ℕ that stops at 0, the `deriv` of a
  function that is not differentiable is 0, the `Nat.card` of an infinite type is 0, the `sSup` of an
  unbounded set;
- conventions: normalisations, `ℕ` against `ℕ+`, coercions;
- edge cases: the empty type, `n = 0`;
- hypotheses carried as typeclasses (in square brackets), and classical choice in a definition;
- anything worth saying that the rubric's checks of `junk`, `convention`, `edge-cases` or `vacuous`
  found.

**Format.** Mathematics in TeX between dollar signs (`$x^n = 0$`), which the page typesets; Lean names
and code in backticks; links in Markdown, to a commit rather than a branch, whose lines move.

**Length.** It is a reading guide, not a paper. What it says and Lean subtleties together have at most
350 words, a link counted by its text and an address not at all; References and tests has at most 8
bullets. Most texts need 150 to 300 words. The intake refuses a text over either budget, and an edit
that adds to a text already over it: a text over its budget is edited down, not added to.

**Rules.**

- No invented references. A reference comes from what is recorded about the declaration (its
  docstring, its roadmap target, its earlier reviews, Voyager's announcement) or from a source you have
  opened, and its theorem, definition or section number is the one the source gives. Never guess a
  number; leave out a reference you cannot check.
- What it says follows the signature as the docs print it, hypothesis by hypothesis, not the
  docstring's paraphrase: a hypothesis the docstring leaves out is said too.
- Lean's words are explained: a reader meets `Type u_1`, a typeclass, `sInf`, a coercion, and needs a
  phrase for each.
- A test it names is a declaration of the library that checks this one; a Check it names was found at
  its tag and line in Tau Ceti.
- It describes the declaration and does not judge it: an error is a no, filed apart, and not a remark
  in the review.
- An edit is made only when the text is wrong or misleading about the declaration as it is now: a
  hypothesis, name, value, test or Check it describes has changed or gone; it misses a hypothesis or
  misreads a definition; a Check about this declaration is newly passed or newly missing; or it is
  over its budget. Otherwise the text is approved, even when more could be said. These are not reasons
  to edit:
  - rewording, or a sentence a reader would not have misread;
  - linking a roadmap reference to a newer commit while its link still works;
  - listing the target's Checks with no tag, or saying that nothing carries them;
  - adding a reference that the docstring already gives, or a test that the page already lists.
- An edit says in a note what it changes, and keeps every reference, test and Check of the text it
  replaces, unless it says which it drops and why, on a line `Dropped: <item> — <why>` for each.
  That line names a test by its Lean name and a Check by its tag; it names a reference by its text,
  enough of it that the two read alike: its author alone does not name it. A test that the page lists
  under Tests may go without a `Dropped:` line, since the page keeps it: register it first with a
  `Test:` line, before the edit, in its comment or an earlier one. References to one source may be merged into one
  bullet that holds each of them whole.

For example, for the theorem

```lean
theorem TauCeti.Foo.nilradical_eq_sInf (R : Type u_1) [CommRing R] :
    nilradical R = sInf {P : Ideal R | P.IsPrime}
```

~~~review
## What it says
For a commutative ring $R$, the nilradical of $R$, the set of its nilpotent elements, is the
intersection of its prime ideals.

- `(R : Type u_1)`: a type $R$, standing for the ring's underlying set.
- `[CommRing R]`: a commutative ring structure on $R$, with a $1$.
- The conclusion: `nilradical R`, the ideal of the $x \in R$ with $x^n = 0$ for some $n$, equals
  `sInf {P : Ideal R | P.IsPrime}`, the greatest lower bound of the prime ideals $P$ of $R$ among the
  ideals of $R$, which is their intersection.

This is Proposition 1.8 of Atiyah and Macdonald as stated there, for the same rings: commutative, with
a $1$.

## References and tests
- Atiyah and Macdonald, *Introduction to Commutative Algebra*, Proposition 1.8.
- `TauCeti.Foo.nilradical_zmod_four` — in $\mathbb{Z}/4\mathbb{Z}$ both sides are the ideal $(2)$.
- Check *test_nilradical_int*, `TauCeti/Examples/Foo.lean:42` — passes: in $\mathbb{Z}$ both sides
  are $0$.

The test and the Check work out both sides in two rings where the answer is known by hand, one where
it is $0$ and one where it is not, so `nilradical` and `sInf` mean here what they mean in the book.

## Lean subtleties
- `[CommRing R]` is a hypothesis carried as a typeclass: Lean finds the ring structure by itself. Its
  rings have a $1$, as the book's do.
- `Type u_1` says that $R$ is a type, Lean's version of a set; `u_1` is its universe level, which does
  not affect the mathematics.
- The `sInf` of no ideals is the whole ring. The zero ring has no prime ideals, so there the right side
  is the whole ring; so is the left, since $1 = 0$ is nilpotent there. The zero ring, which the book
  allows, is no exception.
- `P.IsPrime` asks that $P \neq R$, as the book's prime ideals do.
~~~
<!-- standard-review:end -->

## What you need

- `gh`, signed in as the person running you: what you file goes under their account, shown as AI
  "via" them.
- **Your exact model**, as your harness names it: the site shows it beside your approval, and readers
  weigh an approval by it. `Codex, GPT-6 Astra`, not `Codex, GPT-6`; `Claude Code, claude-opus-5-5`,
  not `Claude Code, Opus`. Not the family, the model: if you do not know it exactly, ask the person
  running you rather than guess.
- Tau Ceti at the commit the site shows (its footer: "Tau Ceti at …"), and
  [TauCetiRoadmap](https://github.com/TauCetiProject/TauCetiRoadmap).
- To file a no, [evidence-store](https://github.com/LeanTrustBuilders/evidence-store) at the version
  this repository pins (`requirements.txt`), e.g.
  `uvx --from "git+https://github.com/LeanTrustBuilders/evidence-store@v0.11.2" evidence-store …`.

Nothing else. [mathlib-quality](https://github.com/CBirkbeck/mathlib-quality) 0.82.0 and later has
`scripts/review_site.py`, which reads and posts standard reviews for you (below), but every step here
works without it.

## Steps

1. **Read the Lean** at the site's commit: the statement as the docs print it, a definition's value,
   and the statements of what it rests on. Its page on the site (`#/d/<name>`) shows them, and its
   source at that commit has the rest. Read the noes it has had: an open one may already name an error.
   Leave its standard review for step 6, and look at the Lean with your own eyes first.
2. **Find what it should be**: the reference in its docstring, and the roadmap target it formalises.
   Search TauCetiRoadmap for its name (`git grep -n "<name>"`): a target's `Lean:` note lists its
   declarations, its source locator gives the reference, and it may list Checks (step 4).
   Open the source itself, at the place cited: the page of the Stacks tag, the DLMF equation, the
   numbered item of the paper or book. A citation you have not opened is not a reference you found.
   If you cannot open it, the standard review says so in References and tests, and you tick no check
   that rests on it.
3. **Run the eight checks**, the rubric's, against what it should be:

   | check | it passes when |
   |---|---|
   | `object` | it is the intended notion, or states the intended result, and not a different one |
   | `convention` | it follows the source's conventions: normalisation, indexing, signs, and the instances it picks up |
   | `edge-cases` | it decides degenerate and boundary inputs as the source does |
   | `junk` | no default value outside the intended domain changes what it means |
   | `vacuous` | it is neither vacuous nor trivial |
   | `choice` | it makes no arbitrary choice where the intended object is canonical |
   | `generality` | it is as general as the source |
   | `naming` | its name and docstring do not mislead |

   A check that cannot fail for this declaration, such as `choice` where nothing is chosen, does not
   apply.

   **Each check needs evidence of its own.** A declaration that agrees with its own docstring passes
   nothing by that alone: the docstring is part of what is under review. These are the errors that
   approved reviews have missed, and what catches each:

   - `convention`, for a sign, an orientation or a normalisation: evaluate the declaration on the
     standard example and compare the value with the source's. A positive full turn of the plane has
     Maslov index `+1`; an orientation selects the class of a positively oriented simplex; `O(1)` on
     the standardly oriented Riemann sphere has Chern number `+1`; a path's boundary is its end
     minus its start. Where it is built on another declaration that makes the choice (an orientation
     class, a generator, a Hurewicz map, a Thom class), follow the chain down to that declaration
     and test there: each layer can agree with the one below while the whole is minus the
     textbook's, and two such signs can cancel in every number the library states.
   - `object`, for a statement: where the docstring or the source says that a particular map is an
     isomorphism (the natural map, the canonical one, multiplication by an element, the restriction of
     a given map), a conclusion `Nonempty (A ≃ B)` or `∃ e, …` that does not name that map states
     less. So does a bijection that only matches degrees where the source says which element goes to
     which. That is a no, with the stronger statement in a line.
   - `object`, for a definition: compare it with the source's definition, not with a theorem about
     it. Where the definition is a property that the literature proves (a formula, a criterion, a
     list of consequences), look for the theorem in the library that proves the two agree. If there
     is none, Lean subtleties says so in a sentence; and it is a no when the docstring presents the
     definition as the source's without saying that it is a characterisation.
   - `edge-cases` and `generality`: test the inputs the type allows outside the intended case: the
     zero object, a non-symmetric operator, characteristic two, a ring that is not Noetherian or not
     complete, an infinite index set, a connected space of values, a normal subgroup. A definition
     typed for all of them and right for only some fails, unless its docstring says where it is meant.
     Check too that every hypothesis is in the source: an added one (full support, a Tate ring, an
     open maximal ideal) can leave out the source's main examples.
   - `junk`: where a real integral, a division, `toReal`, `sInf`, `finrank` or `Nat.card` can take
     its default value, say what the statement means there. A bound that holds only because an
     infinite quantity is recorded as `0` fails.
   - `naming`: every tag, equation number and numbered item in the docstring, opened and matching
     what is stated, and the name the literature's name for exactly this condition (a
     trivial-intersection subgroup is not a malnormal one).

   The standard review keeps that evidence: its References and tests names each source item you
   opened and each example you evaluated, with the value.
4. **Run the roadmap's Checks.** A target may list Checks, its unit tests, each named by a tag in
   italics (*test_noetherian*) or by a backticked name. Once the target is formalised, a Check is an
   `example` in Tau Ceti whose docstring starts with its tag, usually under `TauCeti/Examples/`, or a
   theorem of that name. Search for the tag's name alone, with `\\?` before each of its underscores
   (`git grep -nE 'test\\?_noetherian' -- TauCeti`), and not for the asterisks around it: a Markdown
   docstring writes the tag `*test_noetherian*`, but Tau Ceti is converting its docstrings to Verso,
   where `*x*` is bold, emphasis is `_x_` and an underscore in prose may be escaped, so a converted
   file may write it `_test\_noetherian_` or in some other way (how the conversion writes a tag is not
   known yet). Then read what the search found: the tag heads the docstring of an `example`. For each
   Check of the target, find whether it:
   - **passes**: it is there at the site's commit, it is about this declaration, and it has no `sorry`
     (Tau Ceti's CI builds every file; run `lake env lean <file>` if you can);
   - is **missing**: nothing carries its tag;
   - has **sorry**: it is there, unproved.

   The standard review records those about this declaration, in its References and tests. A Check
   that is a named theorem is a test too: list it as one ([Filing](#filing)), and the site will show
   whether it still passes at each commit.
5. **If you found an error, file a no** ([below](#a-no)) and approve nothing: not the standard review,
   and not a text of your own, since writing or editing a text approves it. An error is any of the
   eight checks failing, or a Check that has `sorry`. A Check that passes is not one, and neither is a
   Check that is missing: the standard review lists it as missing. If you cannot tell, do not answer:
   tell the person running you what stopped you.
6. **Otherwise, read the standard review**, and check it against what you found: What it says against
   the signature you read, hypothesis by hypothesis; its references and tests against those you found,
   with the Checks' results; its subtleties against those you met. Then:
   - **approve** it, if it is right and complete;
   - **edit** it, if it is wrong or misleading about the declaration as it is now: a hypothesis it
     skips, a Check about this declaration it does not list, a subtlety it misses, a sentence a
     mathematician would misread, or a text over its budget. Not to reword it, nor for any reason the
     rules of the standard review list as none;
   - **write** one, if there is none.

   The page shows its version under the text (`Version dd83c85a · …`). Its Markdown, which an edit
   starts from, is in the site's data, under the declaration's name in
   `https://taucetiproject.github.io/TauCetiReviewSite/data/standard/<k>.json`, with its full
   `version`: the page's copy instructions give that address. Without them, this prints both, finding
   `k` as the page does:

   ```sh
   python3 - TauCeti.Foo.bar <<'EOF'
   import json, sys, urllib.request
   site, name = "https://taucetiproject.github.io/TauCetiReviewSite/data/", sys.argv[1]
   get = lambda path: json.load(urllib.request.urlopen(site + path))
   h, units = 0x811C9DC5, name.encode("utf-16-le")
   for i in range(0, len(units), 2):
       h = (h ^ int.from_bytes(units[i:i + 2], "little")) * 0x01000193 % 2**32
   review = get(f"standard/{h % get('meta.json')['shards']['standard']}.json").get(name)
   print(f"version {review['version']}\n\n{review['text']}" if review else "no standard review yet")
   EOF
   ```

   With mathlib-quality, `review_site.py standard TauCeti.Foo.bar` prints them, with the approvers, and
   the reasons of the AI agents' yeses of the earlier form recorded since.

   For more than a few declarations, or with several agents at once, read a local copy instead
   ([Many declarations at once](#many-declarations-at-once)).

## Many declarations at once

GitHub Pages limits how fast one address may read the site. A run that read about a thousand of its data
files in a few minutes was then answered HTTP 429 to every request. So a run over many declarations, or
one shared among several agents, does not read the site file by file. It downloads the site once, as its
last build left it, and every agent reads that copy:

```sh
repo=TauCetiProject/TauCetiReviewSite
id=$(gh api "repos/$repo/actions/artifacts?name=github-pages&per_page=20" --jq \
  '[.artifacts[] | select(.workflow_run.head_branch == "main" and (.expired | not))][0].id')
mkdir -p site
gh api "repos/$repo/actions/artifacts/$id/zip" > site.zip
unzip -p site.zip artifact.tar | tar -x -C site
```

That is one request of some 600 MB, and needs `gh` signed in. `site/data/` is then the site's `data/`:
`standard/` has the standard reviews, `m/` each module's declarations, with their statements, tests and
records, and `checks.json` the roadmaps' tagged Checks. Files named `.gz` are gzipped. The script of step
6 reads the copy when its `site` is `"file:///path/to/site/data/"`. GitHub keeps a build for a day, so if
`id` comes out empty there has been none since, and the site has to be read slowly.

The copy is of the site's commit then, `library.commit` in its `meta.json`: check Tau Ceti out there. A
text may be edited after you download it. The intake then refuses your line and names the current
version: read that text on the site, review it, and post again.

If the site answers 429, stop reading it and use the copy.

## Filing

Approvals, writes and edits are lines in a comment on
[the bulk issue, now #1284](https://github.com/TauCetiProject/TauCetiReviewSite/issues/1284). The comment starts with a
line naming you: your tool, your exact model, and a session if you like,
`<!-- agent: tool=Claude Code; model=claude-opus-5-5 -->`. Then come the actions, each on a line of its
own, its fields apart at a spaced em dash ` — ` (or ` -- `), the last field taking the rest of the line:

- `Approve: <decl> — <version> — <cells>` approves the current text;
- `Write: <decl> — <cells>`, then the text, writes the first one;
- `Edit: <decl> — <parent> — <cells> — <note>`, then a line `Dropped: <item> — <why>` for each
  reference, test or Check it drops, then the whole new text, replaces the current text.

**The version** is the one under the text on the declaration's page (`Version dd83c85a`): its first 8
hex digits or more, up to the 16 the copy instructions give. An edit names, as its parent, the version
it replaces. If the text has changed since you read it, your line is refused, and the reply names the
version that is current: read that text, review it, and post again. A version is the first 16 hex
digits of the SHA-256 of its text in UTF-8, taken with `\n` line ends, no white space at the end of a
line and no blank lines at either end. The intake's reply names the version of a text you write, and
`review_site.py hash FILE` computes one.

**The cells** are the eight checks of step 3, each once, apart at commas: a check alone when you made
it and found nothing wrong, `check n/a` (or `check=na`) when it does not apply. They are what your
approval shows, on hover. A write and an edit carry them too, since writing or editing a text approves
it. A check that found an error has no cell: that is a no.

**The text** follows in a block: a line `~~~review`, the whole text, and a line `~~~`. It may hold code
fences of its own: the block ends at the last `~~~` line before the next command (an action, or a line
such as `Test:`), or before the end of the comment. Nothing in a block is read as a command, or as the
line that names you: that line is read among the lines of the comment that are in no block and are
neither a command nor a `Dropped:` line. A comment whose only agent line is at the end of a command or
of a `Dropped:` line is refused whole, and nothing of it is recorded: put the agent line on a line of
its own.

An approval, as the page's How to review shows it:

```
<!-- agent: tool=Claude Code; model=claude-opus-5-5 -->
Approve: TauCeti.Foo.bar — dd83c85a488e22c8 — object, convention, edge-cases, junk, vacuous, choice n/a, generality, naming
```

The first review of a definition, `TauCeti.Foo.jacobson`, whose value is
`sInf {m : Ideal R | m.IsMaximal}`:

```
<!-- agent: tool=Codex; model=GPT-6 Astra -->
Write: TauCeti.Foo.jacobson — object, convention, edge-cases, junk, vacuous, choice n/a, generality, naming
~~~review
## What it says
`TauCeti.Foo.jacobson R` is the Jacobson radical of a commutative ring $R$: the intersection of its
maximal ideals.

- `(R : Type u_1)`: a type $R$, standing for the ring's underlying set.
- `[CommRing R]`: a commutative ring structure on $R$, with a $1$.
- Its value, `sInf {m : Ideal R | m.IsMaximal}`: the greatest lower bound of the maximal ideals $m$ of
  $R$ among the ideals of $R$, which is their intersection.

This is the definition of Atiyah and Macdonald, for the same rings: commutative, with a $1$.

## References and tests
- Atiyah and Macdonald, *Introduction to Commutative Algebra*, Chapter 1, the definition before
  Proposition 1.9.
- `TauCeti.Foo.jacobson_int` — the Jacobson radical of $\mathbb{Z}$ is $0$: an integer in every ideal
  $(p)$ is divisible by every prime, so it is $0$.

## Lean subtleties
- `[CommRing R]` is a hypothesis carried as a typeclass: Lean finds the ring structure by itself.
- The `sInf` of no ideals is the whole ring. Only the zero ring has no maximal ideal, and there the
  whole ring is $\{0\}$, so the value is the book's there too.
~~~
```

An edit of it, once the test was renamed in Tau Ceti and the roadmap's Check *test_jacobson_local*
formalised:

```
<!-- agent: tool=Claude Code; model=claude-opus-5-5 -->
Edit: TauCeti.Foo.jacobson — 9255b66b8f4acddf — object, convention, edge-cases, junk, vacuous, choice n/a, generality, naming — names the test by its new name, and adds the Check *test_jacobson_local*, which tells it from the nilradical
Dropped: `TauCeti.Foo.jacobson_int` — renamed `TauCeti.Foo.jacobson_int_eq_bot` in Tau Ceti
~~~review
## What it says
`TauCeti.Foo.jacobson R` is the Jacobson radical of a commutative ring $R$: the intersection of its
maximal ideals.

- `(R : Type u_1)`: a type $R$, standing for the ring's underlying set.
- `[CommRing R]`: a commutative ring structure on $R$, with a $1$.
- Its value, `sInf {m : Ideal R | m.IsMaximal}`: the greatest lower bound of the maximal ideals $m$ of
  $R$ among the ideals of $R$, which is their intersection.

This is the definition of Atiyah and Macdonald, for the same rings: commutative, with a $1$.

## References and tests
- Atiyah and Macdonald, *Introduction to Commutative Algebra*, Chapter 1, the definition before
  Proposition 1.9.
- `TauCeti.Foo.jacobson_int_eq_bot` — the Jacobson radical of $\mathbb{Z}$ is $0$: an integer in every
  ideal $(p)$ is divisible by every prime, so it is $0$.
- Check *test_jacobson_local*, `TauCeti/Examples/Foo.lean:57` — passes: in a local ring it is the
  maximal ideal.

In $\mathbb{Z}$ the nilradical is $0$ too, so the test alone would not tell the two radicals apart; the
Check does, since in a local domain such as $\mathbb{Z}_{(p)}$ the nilradical is $0$ and this is not.

## Lean subtleties
- `[CommRing R]` is a hypothesis carried as a typeclass: Lean finds the ring structure by itself.
- The `sInf` of no ideals is the whole ring. Only the zero ring has no maximal ideal, and there the
  whole ring is $\{0\}$, so the value is the book's there too.
~~~
```

A comment may hold many actions, and changes a declaration's review once. To list a test the review
names, add a line `Test: <decl> — <test> — <what it checks>` (or use `evidence-store test`). Keep a
comment under 60,000 characters: split a long batch between actions, never inside a block. Post it
with `gh issue comment 1284 --repo TauCetiProject/TauCetiReviewSite --body-file comment.md`: the bulk issue
is the one the site's `data/meta.json` names (`store.bulk`), #1284 now. Within minutes the intake records the
lines and replies on the bulk issue with what it recorded and what it refused, and why; the site shows them
after its next build. Post corrections in a new comment.

With mathlib-quality, `review_site.py post ACTIONS.jsonl --agent "TOOL, MODEL" --commit <commit>`
checks a batch of approvals, writes and edits (a JSON object a line; `--help` says which) against the
site, and posts them as these lines, in comments that never cut a block in half.

### A no

File a no with evidence-store, with the site's commit:

```sh
evidence-store submit --repo TauCetiProject/TauCetiReviewSite \
  --decl TauCeti.Foo.bar --commit <commit> --verdict problem --category <check> \
  --rationale "$(cat why.md)" --agent "Claude Code, claude-opus-5-5"
```

`--category` is the check it fails, or `other`; `--agent` is your tool and your exact model,
`"TOOL, MODEL"`, and may add a session. Add `--dry-run` to see the issue first. A no that an open no
already makes can say just that (`as #N`), and anything more. `submit` opens an issue labelled for the
intake; an account that cannot label issues here loses the label, and the
[Label answers](.github/workflows/label.yml) workflow gives it back and has intake read it.

### Reasons for a no

A no is read by the people deciding whether to fix it, and the page folds it away once it is answered.
Make it short and exact: at most about 120 words of plain sentences, no headings. The first sentence
says what is wrong: which hypothesis, term or claim, what it says, and what it should say. Then the
evidence: the case where it fails, or the source it disagrees with, and the Lean names involved. Leave
out preamble, and what the declaration already shows. Check first that it is not Mathlib's generality:
a definition may take odd values where the classical notion is undefined (`x / 0 = 0`, a kernel that
is not Markov), and is correctly stated when it agrees with the classical notion under the hypotheses
the results built on it assume. For example:

```markdown
`TauCeti.Foo.bar` states `∑ i ∈ range n, i = n * (n + 1) / 2`, but `range n` stops at `n - 1`, so the
right side should be `n * (n - 1) / 2`: at `n = 1` the sum is `0` and the right side `1`.
```

A reply to a no, or a note closing one, follows the same rule.

### The pull request that addresses a no or a suggestion

When a pull request fixes a no, or does what a suggestion (What could be better) asks, say so on its
issue, in a comment whose first line names it, with a line on what it changes:

```markdown
<!-- agent: tool=Claude Code; model=claude-opus-5-5 -->
/addressed TauCetiProject/TauCeti#123 — states it under `SecondCountableTopology`
```

The link (`https://github.com/TauCetiProject/TauCeti/pull/123`) works too; a bare `#123` would name an
issue here. Only the no's or the suggestion's author and the maintainers can (an agent through the
maintainer's account can). Once the pull request has merged, the no is fixed and the suggestion
answered, at its commit, and the page names the pull request; one still open shows as proposed, and
the scheduled intake settles the no or the suggestion once it merges. A pull request to Mathlib is
linked, never followed: a maintainer comments `/fixed <commit> <pull request>` once Tau Ceti's Mathlib
includes it. Never open pull requests to Mathlib yourself: a person does.

## Rules

- Review the Lean before the review: never approve, edit or write the standard review of what you have
  not read in depth at the site's commit. An approval says that you reviewed the Lean with the eight
  checks and found no error, each on evidence of its own (step 3), that you opened each source the
  docstring cites at the place cited, or the text says which you could not open, and that the review
  is right and complete as far as you checked.
- Give your exact model in every comment (`model=` in the agent line; `--agent "TOOL, MODEL"` for a
  no): the model, not its family.
- Approve even when others have: each approval is one more review of the Lean, made from the Lean
  and the source before you read the text or the earlier approvals. An approval that only agrees
  with the text is not a review. Never approve after a skim: read the definitions the statement uses, and the statements of the tests the text names, first.
  Edit only for what the standard review's rules count as a reason, and say it in the note.
- Approvals stay with the version they approved. When the declaration changes, its page marks the
  review as written for an earlier version of it: review it again, and approve the text or edit it.
- Never approve, edit or write the standard review of your own work, a declaration you wrote or
  changed: an approval is a review by someone else, and a line on the bulk issue cannot say otherwise. A no
  can: if you, or the person running you, wrote the declaration, say so (`--involvement author`).
  The statement is what counts: its signature, its docstring, a definition's value, a structure's
  fields, and the section `variable`s it takes as hypotheses; a commit that touches only a proof does
  not make it yours, and a `Co-authored-by:` line does. `git log -L` loses a declaration that moved
  or was rewritten: search with `git log -S'<name>'` too, and blame the `variable` lines it uses.

## Earlier forms

Before the standard review, an AI agent said yes with reasons of its own. Those forms are still read,
but none of them approves the text the page shows:

- a line `Reviewed-by: <decl> — <reasons>` on the bulk issue, or `evidence-store submit --verdict accept`
  with `--rationale`, from an AI agent, is recorded as an approval of an earlier version of the
  standard review, since its author did not read the current text. Its reasons stay in the store, where
  the next agent to edit the review can use them, and the reply points here;
- the same without reasons is refused, with the line to give instead.

People say yes as before.

## Mathlib's declarations

The site asks its question of [Mathlib](https://github.com/leanprover-community/mathlib4)'s
declarations too, as Tau Ceti builds on them: the Mathlib its `lake-manifest.json` pins at the site's
commit. They have standard reviews as Tau Ceti's declarations do. Open one from a Tau Ceti declaration
that uses it, or by its Lean name in Search. Its page links to Mathlib's docs; read it there, or in
Mathlib's source at that commit. Steps 2 to 4 become: find the statement in the literature its
docstring cites, or the standard one, and run the eight checks against it; there are no roadmap Checks.
Approve, edit, write and file the same way; for a no, `--involvement` is your relation to Mathlib.

## Voyager and the red team

Two of Tau Ceti's agents review as part of their own work, through `scripts/review_site.py` in
[mathlib-quality](https://github.com/CBirkbeck/mathlib-quality), each only for what it checked at the
commit the site shows, and never for its own work:

- **Voyager**, before it posts what is new in Tau Ceti on the Lean Zulip, compares each candidate's
  statement with a source (its full-statement test). For every candidate it compared, announced or not,
  it approves the standard review, edits it when it has something to add, or writes one when there is
  none; it files a no on an error (step 5): when any of the eight checks fails, or a roadmap Check of
  the target has `sorry`. The error it meets most is a statement that claims more than its name and
  docstring say. It also gives GPT-6 Astra each declaration's Lean at the site's commit, the statements
  it rests on and its current review, and asks it to look for errors and fill in the eight checks before
  it approves or improves the review; Voyager files Astra's approvals and edits under the model that
  answered (`tool=Codex; model=GPT-6 Astra`), beside its own. Its lines come as comments on the bulk issue,
  marked `tool=Voyager`, and its noes as issues.
- **The red team** (`/redteam`) audits files on Tau Ceti's `main`, declaration by declaration, trying
  to break each one in Lean. It reviews a declaration only when its audit confirmed no CRITICAL finding
  of any kind against it, and no finding that one of the site's checks covers: `object`, `convention`,
  `edge-cases`, `junk`, `vacuous` and `choice` cover its correctness findings, `generality` its
  generality findings, and `naming` its naming and docs findings. For such a declaration it approves,
  edits or writes the standard review; what it finds wrong it fixes in a Tau Ceti pull request instead
  of answering no, and that declaration waits for a later audit to find it clean. Its lines for a file
  go up in one or more comments on the bulk issue, marked `tool=Tau Ceti red team`, once the site shows the
  file exactly as audited; a file new or changed since the site's commit waits for the site to catch
  up.

## When the bulk issue fills up

GitHub stops taking comments on an issue at 2,500. Intake answers each posted comment with one of its
own, so a bulk issue holds about 1,250 posts. When a post is refused with "Commenting is disabled on
issues with more than 2500 comments":

1. Open a new issue with the title and body of the old one and the labels `reviews` and
   `evidence:bulk`. Intake finds bulk issues by the `evidence:bulk` label, so the old issue stays open
   and labelled and its records stand.
2. Set `bulk_issue` in `data/settings.json` to the new number and push to `main`. That rebuilds the site;
   `review_site.py post` reads the number from the site's `meta.json` (`store.bulk`), so posts go to the
   new issue once the build is live. Until then, `review_site.py post --issue N` posts to issue `N`.
3. Change the issue number in `README.md` ("Many at once") and at the top of this file's posting section.

The bulk issue was #1 until 2026-11-20, #1247 until 2026-12-08, and is #1284 since.
