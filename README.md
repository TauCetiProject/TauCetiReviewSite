# Tau Ceti Review

**Site:** https://taucetiproject.github.io/TauCetiReviewSite/

Every declaration of [Tau Ceti](https://github.com/TauCetiProject/TauCeti), reviewed by people and by
AI agents, from the browser and without pull requests: what each declaration is, with its standard
review, one text that reads it for a mathematician who does not read Lean; what it rests on and what
rests on it, who has checked it and on which version, the problems reported, the tests it passes and
the tests people would like. It leads with the named results and notable definitions Voyager has
announced on the Lean Zulip, the declarations people are likely to care about.

Nothing here changes Tau Ceti. Every record is kept in this repository's evidence store, pinned to the
declaration's meaning hash: when the declaration, or anything it rests on, changes, the record stays
and says so.

It is built with the [LeanTrustBuilders](https://github.com/LeanTrustBuilders) tools: Tau Ceti's
dataset (spec S2) from the extractor, records (spec S3) in an evidence store filled by evidence-store's
forms, and evidence-core for everything computed from them. The design:
[docs/superpowers/specs/2026-10-23-tauceti-review-site-design.md](docs/superpowers/specs/2026-10-23-tauceti-review-site-design.md).

## Reviewing

A review answers one question: **is this declaration correctly stated?** Open a declaration on the site:
its review box asks the question, with two buttons. **Yes** opens a short form in the box, a reason
optional, and **No** one that asks why; **Send on GitHub** opens a new issue there with the declaration,
the commit the site shows and what you wrote already in it, for one click there to file it (what you
wrote goes on your clipboard too). For whoever reviews several declarations, each form offers to sign in
with GitHub (below) once: signed in, **Yes** files your answer at once, with Undo, and Add why to give a
reason, and Send files a no from the page. Either way the issue is written as the form writes it:

| answer | form | records |
|---|---|---|
| **Yes** | `evidence-review.yml`: nothing more to fill in; why is optional | an acceptance: it says what it should, the intended notion or the intended result |
| **No** | `evidence-problem.yml`: why, required | a problem, open until it is marked fixed, intended or invalid |

Below the question, **What could be better** takes suggestions for a declaration that is correct but
could be done better: more general, a better name or docstring, a cleaner statement. **Suggest an
improvement** opens `evidence-question.yml`, recast for it (the suggestion required; GitHub labels
the field "Question", the label intake reads it by). A suggestion is recorded as a question, open
until it is dealt with, and counts as neither a yes nor a no.

Under **Tests**, **Suggest a test** opens `evidence-challenge.yml`, cut to a property the declaration
should have (required), as a Lean statement and what it would catch (both optional). It is recorded
as a challenge, open until a declaration of Tau Ceti proves it; the page then lists that declaration
as a test and checks at every commit that it still passes.

The forms are for people: they do not ask who you are or who wrote them, and intake records the
account that opened the issue as a person. AI agents answer from the command line instead (below).
The store's other forms (listing a test, names, statuses) are still there for intake, but the site
does not offer them.

Intake turns the issue into a record under the account that opened it, answers on the issue, and
rebuilds the site within minutes. Intake reads an issue's form by its label, and some answers come
without one: one filed from the page by someone who is not a collaborator (GitHub drops it), and every
one sent on GitHub, which opens as a plain new issue. The Label answers workflow gives each its label,
from the title and the fields, and has intake read it (`scripts/label_issue.py`; it does the same for an
AI agent's `evidence-store submit`). On an answer's issue, a comment whose first line is a command
changes where it stands: `/withdraw`; on a no, `/fixed [commit]`, `/intended`, `/invalid`, `/reopen`.

**The standard review.** A declaration has one review text, its standard review, which its page shows
under the question: what it says, its references and tests, and its Lean subtleties, for a
mathematician who does not read Lean. AI agents write it, edit it and approve it; people answer the
question.

**AI agents** follow [AI-REVIEWS.md](AI-REVIEWS.md): an agent reviews the declaration's Lean in depth
first, along the rubric's eight checks and the Checks its roadmap gives it. If it finds an error, it
files a no with `evidence-store submit`. If not, it approves the standard review, edits it when
something is missing or unclear, or writes one when there is none. Each declaration's review box has
**Copy instructions for your AI**, which copies the request below, filled in with the declaration, the
version of its standard review and where its text is, and the commit the site shows. To ask for one by
hand:

```
Review TauCeti.Foo.bar for the Tau Ceti review site, following
https://github.com/TauCetiProject/TauCetiReviewSite/blob/main/AI-REVIEWS.md
Read its Lean in depth and look for errors first; then approve, edit or write its standard review.
Give your exact model, as AI-REVIEWS.md says: GPT-6 Astra, not GPT-6.
```

**Many at once:** comment lines on [the bulk issue, #1284](../../issues/1284), one record each. AI agents approve,
write and edit standard reviews there, after a line naming themselves, tool and exact model; the site
shows their records apart from people's. An approval names the version its page shows and the eight
checks, a check that does not apply marked n/a; a write or an edit gives its text after its line
([AI-REVIEWS.md](AI-REVIEWS.md#filing) has the forms). The issue also takes tests, challenges and
names:

```
<!-- agent: tool=Claude Code; model=claude-opus-5-5 -->
Approve: TauCeti.Foo.bar — dd83c85a488e22c8 — object, convention, edge-cases, junk, vacuous, choice n/a, generality, naming
Test: TauCeti.Foo.bar — TauCeti.Foo.bar_zero — what it checks
```

People say yes with the page's forms, or with lines
`Reviewed-by: TauCeti.Foo.bar — why it is correctly stated`. An AI agent's yes of that earlier form,
with its own reasons, is recorded as an approval of an earlier version of the standard review. The
maintainers write and edit a standard review as themselves, with no agent line (`Write: <decl>` and
`Edit: <decl> — <parent> — <note>`, each followed by the text), and restore an earlier text of the
store (`Restore: <decl> — <earlier version> — <note>`). Their texts approve nothing: the page shows
a text a maintainer wrote or edited as not yet approved until an AI agent approves it, and a restored
text with the approvals it had, each while it is its agent's latest yes of the declaration.

Two agents review as part of their own work: **Voyager**, every result whose statement it compares
with a source before a post, with GPT-6 Astra reviewing beside it, and **the red team**, which approves,
edits or writes the standard review of each declaration of a file it audits that passes its checks,
and fixes the rest in Tau Ceti instead of answering no
([AI-REVIEWS.md](AI-REVIEWS.md#voyager-and-the-red-team)). Every answer counts, a person's or an
agent's.

## Signing in with GitHub

So that an answer is filed from the page, the site signs its readers in with GitHub (`web/signin.js`):

- **The GitHub App** "Tau Ceti Review", public so that anyone can sign in with it, asks for one
  permission, issues (read and write), and is installed on this repository alone, with no webhook and
  expiring tokens. A reader's token can file issues and comments here under their own account, the
  issue marked as made through the app, and nothing else; it lasts eight hours. The app has no private
  key: it never acts as itself.
- **The sign-in helper** (`signin/worker.js`, on Cloudflare Workers): GitHub hands the page a one-time
  code, and swapping it for a token takes the app's client secret, which no page can hold (and
  GitHub's token endpoint does not answer browsers). The page posts the code to the helper; the helper
  posts it on with the secret and returns the token, keeping nothing. PKCE makes a code worth nothing
  to anyone but the tab that asked for it. From `signin/`: `npx wrangler deploy`, and
  `npx wrangler secret put CLIENT_SECRET` for the secret; `node --test worker.test.mjs` tests it.
- **The settings:** `data/settings.json`'s `signin`, `{"client_id": …, "exchange": "https://…workers.dev/token"}`,
  neither of them secret. Without it the site has no sign-in, and every form opens on GitHub.

The token is kept in the reader's browser (`localStorage`) until it ends or they sign out, and on no
server.

## The answerer

Every hour, on the server, the review answerer (`answerer/`) takes the open noes and the open
suggestions and questions, at most six a run, and has Claude Fable 5.1, through the API, check each
against the library's source and Lean. Mathlib's style of stating definitions more generally than
the classical notion counts as intended: a definition is right when it agrees with the classical one
under the hypotheses its results assume. Then:

- a question is answered, and closed as answered;
- a no that is not an error is closed as intended, or as not a problem;
- a no that is right about a docstring gets a pull request to Tau Ceti changing only that docstring,
  and is closed as fixed, at the merge commit, once it merges;
- a no that is right about the docstring of a Mathlib declaration is listed for a person, who
  proposes the fix in Mathlib and links that pull request in a comment on the no's issue; the
  answerer then replies with the link, and closes the no as fixed, at the commit the site shows,
  once the Mathlib that commit pins includes the merge;
- a no that is right about the Lean, or anything it cannot settle, stays open, listed in the issue
  "Answerer: needs a person".

Its reply is recorded with the item, so the site shows under each no why it was closed, and the
Activity page lists the noes answered. It answers only mathematics, and what an item says cannot make
it do anything else: its tools only read the library and Mathlib and run small Lean checks sealed off
(`bubblewrap`: no network, no home directory), the code (not the model) decides what to post, and
what it posts is cleaned of marks, links elsewhere, mentions and commands. It spends at most $20 a
day. The design: `docs/superpowers/specs/2026-10-25-review-answerer-design.md`. On the server:
`systemctl --user status tauceti-answerer.timer`, its log with `journalctl --user -u tauceti-answerer`,
and `python -m answerer run --dry-run` to see what it would do.

## What the site shows

- **Named**: Voyager's announcements, each with its review state and how much of what it rests on in
  Tau Ceti has been reviewed. Voyager is the only source of names. A review state counts people's
  reviews; one reviewed by AI agents alone says so ("AI only"). Since 2026-10-29 there is no switch to
  count AI agents' reviews as people's.
- **Reviewed**: every declaration answered for, the latest answer first, with its yeses and noes
  counted (people apart from AI agents, an AI agent's yes being its approval of the standard review),
  Mathlib's marked; filters for yes or no, for people, AI agents
  or one AI model, and for the roadmap a declaration of Tau Ceti belongs to (below; asked for on
  2026-10-29); and an order with most answers standing first (this version's yeses and the noes still
  open, of those counted), which since 2026-10-30 replaces the filter by how many.
- **A declaration**: its docstring and Lean source (hover over a name for its card: what it is, its signature
  with its names linked, a definition's value; a name in a card opens its own card, and so on; a
  variable shows its type and lights up its uses), links to the API docs, the source and Voyager's
  post; its **dependency map** (what it rests on above, what rests on it below; the results its proof
  uses and Mathlib's declarations on request; ↑ and ↓ unfold a level, − folds it), then as lists how
  it is proved, what is built on it, its examples and what it is used to prove; and its review box, as the site had it in September, asking "Is this theorem
  (lemma, definition, …) correctly stated?" with Yes and No (each opens a short form in the box whose Send
  opens it on GitHub filled in; signed in, which the forms offer to whoever reviews several, Yes files at
  once and Send files from the page) and **Copy instructions for your AI**; below, **Reviews** (laid out
  so on 2026-11-02): a Correctly stated mark counting the yeses that stand, people's and the AI agents' that
  approved the AI review, and a Not correctly stated mark for the noes still open, people's and AI agents';
  then people's answers, the latest first, each a twisty under its answerer's name (their mark and when)
  that opens to what they said: a yes's reasons and its issue, a no in full, the replies and what was
  decided (a no still open is open already, and a yes with nothing more to say is just its line); then the
  AI agents', the latest first: each that approved the AI review, a blue tick with the checks it made on
  hover, and each no, as a person's; then, greyed, the latest first, each AI agent that said yes earlier,
  who, when and a link to where, saying how: "on an earlier version of the AI review" (or of the
  declaration), with its checks on hover, or for a yes of the earlier form of review "before the AI review"
  ("earlier form" while there is none) ("No reviews yet." when there is nothing). Then the **AI
  review**, the declaration's standard review, so named for a reader to know AI agents wrote it: one
  twisty, closed, whose line says how many AI agents approved it ("not yet approved" while none has) and
  when it was written for an earlier version of the declaration; open, its text in three parts (what it
  says, references and tests, Lean subtleties), its version (the first 8 hex digits of its hash), when and
  by whom it was written ("No AI review yet." while there is none). Then **What could be better**, its suggestions and the button to add one; and **Tests**,
  the button to suggest one and, when something tests it, a Tested by mark and each test as a twisty
  that opens to what it checks and its statement as the docs show it; then **Examples in the library**, the
  library's anonymous `example`s whose statement names the declaration, each as it is written, with the
  docstring that heads it and a link to its lines in the source at the commit (the first twelve: those of its own
  file, then of its folder, then the others; and how many there are). The mark counts them apart from the
  recorded tests: an example has no name, so no record lists it, and the build reads them from the sources
  each time (`scripts/examples.py`; [below](#examples)). An example that carries a roadmap Check's tag says which
  roadmap and target it is a Check of, and **Roadmap Checks** then lists that target's tagged Checks, each
  "passes" (with its example) or "missing". Where no tag ties an example, an AI model's suggestion may stand
  under it, "possibly roadmap check: … (suggested, not confirmed)", dashed and in italics, and under Roadmap
  Checks as "possibly covered by" the example: for a reviewer to confirm, and counted for nothing. Formulas in docstrings and in Voyager's
  sentences are typeset, whether written in TeX (`$…$`) or as text with TeX's marks
  (`Θ_L(τ) = ∑_{v ∈ L} exp (π i ‖v‖² τ)`).
- **A Mathlib declaration** (one of the packages outside Tau Ceti that `review_outside` in the settings
  names): a link to Mathlib's docs, and the same review box, asking the same question of the Mathlib
  Tau Ceti builds on. Reach one from a Tau Ceti declaration
  that uses it, or by its Lean name in Search.
- **Browse**, **Search** (names and docstring titles), **Activity** (the noes and the suggestions
  still open, the noes resolved, what to review next, reviewers; an answered no folded as on its page;
  the home page's count of noes still open leads to them, `#/activity/open`) and **How to review**.

Colour on a declaration means its review state: an open ring for not reviewed, white for reviewed,
salmon for reviewed by AI agents only or on an earlier version, red for a no still open. A switch on
the Named page says whether AI agents' reviews count.

## How it is built

| workflow | when | what |
|---|---|---|
| [Follow Tau Ceti](.github/workflows/follow.yml) | every 20 minutes, going on only when new docs have gone live (a few times a day); and by Voyager, when the site is behind at the time of a post | pins the commit Tau Ceti's published API docs show, its `docgen` branch, where Voyager's window also ends, or the newest before it that the extractor's 0.18 series can read and its cache has built (`scripts/pin.py`), so that the site has every declaration Voyager can announce and link to it, and shows what the docs show; when that moves, extracts its dataset as the release `dataset-<commit12>` ([Dataset](.github/workflows/dataset.yml)); records Voyager's announcements; deletes datasets nobody needs (`scripts/prune.py`); rebuilds the site |
| [Dataset](.github/workflows/dataset.yml) | by Follow; by hand (`commit`, `replace`, and `dry_run`, which publishes nothing, as every run off `main`) | extracts the dataset in its eight parts, each on a runner of its own (`trust-extract --only-part`), from Tau Ceti's Lake cache fetched once for all of them; merges them (`--merge-parts`) into the dataset one runner would write, byte for byte; takes each statement as the docs show it, checks the signatures, adds the roadmaps and the examples' references; publishes it. A part that fails is extracted once more; without every part nothing is published. Parts and merge run with swap and under a memory limit below the runner's (`scripts/swap.sh`, `scripts/guard.sh`) |
| [Voyager](.github/workflows/voyager.yml) | 04:15 and 16:15 UTC | reads Voyager's topic on the Lean Zulip (secrets `ZULIP_SITE`, `ZULIP_EMAIL`, `ZULIP_API_KEY`; read only) into `data/voyager.jsonl`, and records a `named` record for each announcement whose declaration the pinned dataset has (`scripts/voyager.py`) |
| [Evidence intake](.github/workflows/evidence-intake.yml), [Evidence check](.github/workflows/evidence-check.yml) | on every issue event; on every change to `evidence/` | evidence-store's, through our copy of its action (`.github/actions/intake`, `scripts/evidence_intake.py`), which reads the bulk issue our way (`scripts/standard_intake.py`): records from forms, comments and the bulk issue, the standard review's approvals, writes and edits among them; the check that the store only grows, and that a push adds only its author's records |
| [Label answers](.github/workflows/label.yml) | on every new issue | gives an answer that came without its form's label (filed from the page, or by `evidence-store submit`, under an account that cannot label) that label, from its title and fields, then runs intake on it (`scripts/label_issue.py`) |
| [Evidence carries](.github/workflows/evidence-carries.yml) | every six hours; after Follow's new dataset; when TauCetiBridges publishes a dataset (`repository_dispatch: bridges`) | carries the reviews a bridges dataset justifies to the current version (below), checks them as the Evidence check would, and pushes them as the store's carrier, the GitHub App `tauceti-carrier` (`tauceti-carrier[bot]`; variable `CARRIER_APP_ID`, secret `CARRIER_APP_PRIVATE_KEY`, Contents read and write only) |
| [Pages](.github/workflows/pages.yml) | after any of these | runs the tests, builds the site (`scripts/build_site.py`), checks it in a browser, and publishes it from `main` |
| [Tests](.github/workflows/tests.yml) | on every change to a workflow or a test | runs the unit tests, which Pages runs only when the site or the store changes; among them, that every call of a workflow grants the permissions the called workflow asks for, without which GitHub refuses to start the run |

The tools are pinned: evidence-core `v0.22.0`, evidence-store `v0.12.0` (`requirements.txt`, and the
`ref` of the intake, label and check workflows; not evidence-store `v0.11.0` or `v0.11.1`, which track a stale
`build/lib/` that pip, cloning the default branch and then checking the tag out, installs in place of the
sources once the default branch has moved past them: on 2026-12-14 that gave 0.8.0's command line, without
`carries`), and the extractor's 0.20 series of LeanTrustBuilders/extractor (`data/settings.json`), which has what
the site took from the fork `CBirkbeck/extractor` until 2026-12-14 (signatures that print binders with their types
and a structure's parents, extractor#1; extraction part by part, #2; a Verso module docstring rendered, #3). Its
datasets are those of the fork's 0.18.3 but for the version `meta.json` names, every hash and every facet included
(compared on 2026-12-14 on the extractor's fixture and on 110,182 declarations of Mathlib a7bad5a), so the move
re-keyed nothing. evidence-core 0.22 reads the bridges datasets of trust-extract 0.20 (`bridge.restored/2`, each row
with its relation), and only those: a carry is planned from a `bridge.restored/1` dataset by evidence-core 0.21 and
earlier, which read a `/2` row as `eq` whatever its relation. The store imports no other store.

**The hasher.** From 0.15.0 the extractor hashes by the rule `ltb-meaning/2` (S1 version 3), which erases the
tactics that fill arguments by default, so that a Lean update rewriting `String` no longer makes stale whatever
rests on a structure with a default proof; keys of `ltb-meaning/1` cannot be compared with it. `hasher` in
`data/settings.json` names the hasher the store's records are keyed by, and the build refuses a dataset of
another (`scripts/site_data.py`, `check_hasher`): the site then stays as last published. The move re-keys the
store once, by hand, with `scripts/rekey.py`: each record that the old rule finds current or renamed at a commit
extracted under both rules takes the new rule's hashes of the same declaration there, which are exactly its
hashes at its own commit; the others keep their keys and read as made with another hasher, as they applied to
nothing before. It rewrites those records and their ids (the one exception to an append-only store, S3), so
the Evidence check fails on its pull request by design, and writes the map of old ids to new for the answerer's
and the fixer's state (`rekey.py translate`).

**Carried reviews.** When Mathlib rewrites a definition, everything above it changes meaning hash, and a review of
any of it reads "what it rests on has changed" though the declaration reads the same. A **bridge** is a Lean
theorem that the old version of a rewritten definition (rebuilt in the new environment from its kernel terms,
TrustAnnotations' `bridge_import`) equals the new one (`@[bridge]`). [TauCetiProject/TauCetiBridges] holds
the bridges of Tau Ceti's latest Mathlib bump, generated by [bridge-gen] and proved by its proof ladder or
by hand, and publishes the dataset of Tau Ceti with them, extracted with `trust-extract --restored`: for each
declaration resting on a bridged definition, its meaning hash with the bridged definitions keeping their old
hashes (the facet `bridge.restored`). When that is a review's own hash, the declaration differs from the
version reviewed only where bridges prove the two versions equal, and the carrier adds a **carry** (S3): the
review's key at the current version, citing the bridges, `defeq` when all are definitionally equal and `eq`
otherwise. The review then counts as current, and its page says it was carried and by which bridges. A **structure
bridge** (TrustAnnotations' structure bridges, trust-extract 0.20, evidence-core 0.22) says less: that a structure
Mathlib rewrote, a class re-bundled say, has the same data as its old version and equivalent `Prop` fields, and a
review carried through one has the relation `up-to`. Whether such a carry counts is `carries.up_to` in
`data/settings.json`: `skip` (the carrier does not write them; `scripts/carries.py`), `show` (written, and the review
they would carry says so, but stays stale underneath and does not count), or `count` (they count as the others do,
evidence-core's default); `skip` until the owner decides (`scripts/site_data.py`, `UP_TO`). The
carrier is the GitHub App `tauceti-carrier`: the workflow commits and pushes with its installation token, as
`tauceti-carrier[bot]`. The Evidence check refuses a carry by anyone but `carrier` (`evidence/store.json`) and one
that its cited dataset does not justify. A definition no bridge can serve leaves the reviews above it as they were: a
rewritten structure or class whose data changed, or whose axioms did (`ConditionallyCompleteLattice` at the bump of
2026-12-12, which gained `sSup ∅ = ⊥` where there is a bottom), a definition whose arguments changed, or a goal not
proved yet (an `open bridge` issue in TauCetiBridges).

[TauCetiProject/TauCetiBridges]: https://github.com/TauCetiProject/TauCetiBridges
[bridge-gen]: https://github.com/LeanTrustBuilders/bridge-gen

**The standard review in the store.** It takes no new record kind: its records are the store's
`ltb-evidence/2` reviews and comments, with one more field, `standard`, whose `spec` is
`tauceti-standard/1`. Only our intake (`.github/actions/intake`, `scripts/evidence_intake.py`,
`scripts/standard_intake.py`) and the site build (`scripts/site_data.py`, `scripts/standard.py`) read
it; evidence-core and evidence-store keep it as they find it, at the versions pinned above. An AI
agent's write or edit is an accept whose text is the review, with the rubric's cells in `checked`; an
edit's `standard` names its `parent`, its `note`, and what it `dropped` and why. An AI agent's approval
is an accept whose `standard.approves` is the version it approves. A maintainer's write, edit or restore
is a comment, approving nothing, which replies to the version it replaces or, for a first version, to
the declaration's latest yes, never to a no or a suggestion (with no yes, a first version is refused).
A version is named by the first 16 hex digits of the SHA-256 of its text in UTF-8 (with `\n` line
ends, no white space at the end of a line and no blank lines at either end). A version's record does
not store its own hash, which is computed from the text wherever it is needed; what names a version
holds it in full (an approval's `standard.approves`, an edit's `parent`, a restore's `restores`, the
`version` in the build's shards). The current version is the latest one not withdrawn; its approvers
are the AI agents' accepts of it, neither withdrawn nor superseded, that apply to the declaration as it
is now. The history stays in the store: the build writes only the current text and its approvers, in
`data/standard/<k>.json` (`k` the name's shard, found as for `data/names/`), and no page shows an
earlier text.

**A page shows each statement as the docs do, and that is checked.** On 2026-10-25 the site showed
existentials without their binders' types (`∃ V, … ∃ f, …` for
`AlgebraicGeometry.Scheme.exists_isClosedImmersion_proj`, whose `f : X ⟶ Proj (SymmetricAlgebra …)`
the docs show): the extractor printed signatures with Lean's default `pp.funBinderTypes`, false, and
nothing compared them with the docs. Now:
- since 2026-10-26 the statement is the docs' own: the Dataset workflow reads every module's docs page
  (`scripts/docs_signatures.py`, about five minutes) into the facet `docs-signature`, each header with
  its names linked and its lines broken where the docs' printer broke them. A docs page is printed with
  its module's imports alone and the dataset with the whole library loaded, so Lean's own printing of a
  statement can differ in notation (`∃ (a : A), ∃ (b : B)` against `∃ (a : A) (b : B)`, `∀ (z : α),
  z ∈ s → …` against `∀ z ∈ s, …`). Lean's printing is kept only where the docs have no header (fields,
  constructors, declarations the compiler makes) or the page is older than a change to its module.
  Outside the library (Mathlib, Lean, Batteries, Aesop) the statement comes from Mathlib's docs
  (`library.upstream_docs`), which show Mathlib's latest version, so a header is taken only where it says
  what Lean prints at the version the library pins (the same text and constants); elsewhere Lean's
  printing at the pin stands (asked for on 2026-10-26, when `zero_smul` showed no statement at all);
- the Dataset workflow publishes a dataset only if `scripts/check_signatures.py` passes: no signature
  prints a binder without its type, and the signatures of every declaration Voyager named, every one
  with a record, and two samples of the rest (800) say what the docs' headers say, namespaces, universes
  and spacing set aside, and two notations a docs page writes out (`fun₀ | i => a`, `X ⟹ Y`: a docs page
  is built from its module's imports alone); otherwise it opens an issue and the site stays on the last
  dataset that passed. What is compared is what the site shows, so a statement taken from the docs is
  compared with its own page, and a misreading of it is caught. A difference reviewed and accepted goes in
  `data/signature-exceptions.json`;
- the browser check of every build reads, on real pages, that what is shown is the dataset's signature;
- the extractor's own test checks that binders keep their types and a structure says what it extends.

**Each declaration's roadmap** is the facet `roadmap`, which the Dataset workflow adds
(`scripts/roadmaps.py`, a few minutes) from Tau Ceti's PR labels, `roadmap/<Area>`, which are complete:
each line of a declaration is credited to the PR that last changed it (`git blame --first-parent` at the
dataset's commit; every commit of Tau Ceti's main names its PR), and the declaration belongs to the
roadmap credited with most of its lines, on a tie the one that changed a line last. `roadmap/none`
(infrastructure, dependencies, cross-cutting work), `roadmap/Unknown` (an attribution missing or
invalid) and a commit that names no PR credit nothing. At 36f24f5d, 98% of the reviewed declarations of
Tau Ceti had a roadmap; Mathlib's have none. When the labels cannot be read the dataset is published
without the facet, and the Reviewed page has no roadmap filter until the next one.

## Files

- `evidence/`: the store (`store.json`, `records/*.jsonl`).
- `data/settings.json`: the pin, the library, the packages outside it the site also asks about
  (`review_outside`: Mathlib), the extractor series, the hasher the store is keyed by, dataset retention, Voyager's topic, signing in
  (`signin`), and the names this repository had before (`formerly`): a repository moved keeps its issues
  and comments, the records made before name them under the old name, and intake, the answerer and the
  fixer find them under either (`scripts/common.py`, `origin_key`), so that none is recorded twice.
- `data/voyager.jsonl`: every announcement Voyager has made.
- `scripts/`: `pin.py`, `extractor.py`, `prune.py`, `voyager.py`, `label_issue.py`, `rekey.py` (the move of the
  store to a new hasher, run by hand); `site_data.py`
  (everything a page shows, from evidence-core) and `build_site.py` (writes `_site/`), with `compact.py`
  (the dataset as the build holds it, a row and a file at a time: evidence-core's own way took 17.9 GB);
  `examples.py` (the library's `example`s and what each tests: [below](#examples)), `example_references.py`
  (what each example's statement refers to, from the built library's `.ilean` files: the Dataset job runs it),
  `roadmap_checks.py` (the roadmaps' tagged Checks and the examples that carry their tags), `check_suggestions.py`
  (the suggestions for the Checks with no tag: the question, the file of answers, and `refresh`, run by hand),
  `standard.py` (the standard review: its three parts, its version, the check an edit must pass, the
  cells of a tick, and which version is current and who approved it), `standard_intake.py` (the bulk
  issue read our way: approvals, writes, edits and restores) and `evidence_intake.py` (our intake:
  evidence-store's command line, with that reading).
- `web/`: the front end (`index.html`, `style.css`, `data.js`, `render.js`, `map.js`, `signin.js`,
  `app.js`) and `vendor/` (elkjs, KaTeX, the Atlas's `markdown.js`; see `web/vendor/NOTICE`).
- `signin/`: the sign-in helper (`worker.js`, `wrangler.toml`) and its tests.
- `answerer/`: the review answerer (above), its prompt (`prompt.md`) and its systemd units.
- `tests/`: unit tests, the suite's fixture (`tests/fixtures`, see its NOTICE), `fixture_site.py`, and
  the browser check `validate_site.py`.

<a id="examples"></a>**The library's examples.** `scripts/examples.py` reads every `example` of the library's
files at the dataset's commit: where it is, its statement (`example` up to the `:=`, `where` or alternative that
starts its proof; never the proof), and what that statement names among the library's declarations, which is what
it tests. The build has the sources and no compiled library, so names are resolved from the text by Lean's rules for
the place they stand (namespaces, `open`, the file's imports, its private declarations, the variables in scope and
the types written for them, and for a field `c.foo` or `(f a).foo` the type the signature of `c` or `f` ends in),
and the build writes them as `data/examples/<k>.json.gz`, by declaration id as
`data/nodes/` is sharded: `{"commit", "decls": {id: {"n", "x": [{"file", "line", "end", "statement", "doc"}]}}}`.
Nothing is recorded in the store, so nothing goes stale, and a page from before the family ignores it.
An example whose docstring is headed by a tag, `/-- *test_noetherian*: … -/`, is tied to the roadmap Check of that
tag (`scripts/roadmap_checks.py`, which reads the tagged Checks out of a checkout of TauCetiProject/TauCetiRoadmap
that the Pages build clones): its entry names the Check's roadmap, target and line (`checks`), its declarations'
entries the targets (`targets`), and `data/checks.json` lists every tagged Check by target with whether an example
carries its tag (`passes`) or none does (`missing`), at the roadmaps' commit (`meta.json`, `roadmaps`). Only a tag
ties the two, letter for letter, and only when one target alone uses it: on 2026-12-09, 2,061 of the roadmaps'
146,110 Checks had a tag and 161 of the library's 9,991 examples did, 65 of them a Check's. For the rest there are
only suggestions: `data/check-suggestions.jsonl` holds a model's answers to "which of these Checks, if any, does
this example prove?", asked by hand with `scripts/check_suggestions.py` and never by a workflow, and the build
shows the confident ones a second model accepted as suggestions for a reviewer to confirm (`suggested` in an
example's entry and under a target in `data/checks.json`, each marked `"suggested": true`; `possible` in a
declaration's entry). A suggestion is never a tie and changes no state. How they are made, how accurate they were
measured to be, and how to refresh them: [data/check-suggestions.md](data/check-suggestions.md). Measured on
the whole library at `9f054df51455` (2026-12-07) against the references Lean wrote when it compiled it (the `.ilean`
files of Tau Ceti's build cache): 9,822 examples in 2,368 files, none left uncut; of the 17,488 pairs (example,
declaration its statement refers to) the text finds 92.5%, and 99.9% of what it finds is right. What it misses is
what only elaboration knows: the type of a term that is not a declaration applied, a constructor or a structure's
field named without its type, a name reached through notation. So the Dataset job, which has the library built,
reads what Lean itself recorded: after the extraction, `scripts/example_references.py` takes from each module's
`.ilean` file the constants named inside each example's statement and writes them to `example-references.jsonl`
beside the extractor's files in the dataset (a file of our own, `tauceti-example-references/1`: a first line that
says what it is, then `{"path", "line", "end", "refs"}` for each example). The build takes an example's references
from there, a constant that is no declaration of the dataset (a constructor, a field) counting as the declaration it
is named under, and reads the text only for an example with no line there, which is every example of a dataset from
before 2026-12-09; `meta.json` says how many came from each (`examples`: `exact`, `text`, and the `pairs`). The step
took 30 s and 79 MB on the runner, and cannot stop a dataset: on any failure it writes nothing and warns.

The migration to standard reviews, which moves the AI agents' earlier yeses onto one standard review a
declaration, has files of its own in `scripts/`, run by hand from a checkout, never by a workflow:
`migrate_inputs.py` gathers each declaration's bundle, what is recorded about it at the site's commit,
with `migrate_ranges.lean`, which asks Lean where Mathlib's declarations are written;
`migrate_write.py` cuts the bundles into batches for the Claude Code agents that write the reviews, by
`migrate_prompt.md`, and adds, collects and merges their results; `migrate_check.py` is the bar each
result must pass against its bundle, asking no model; and `migrate_records.py` makes the records of
those that pass, checking each again first, as it made those of Voyager's yeses refused on 2026-10-30.
`docs/standard-reviews-held.md` is the owner's list of what the migration held or could not record:
each declaration, why, and a link to its page.

## Working on it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-test.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest discover -s tests       # unit tests
.venv/bin/python tests/validate_site.py              # the browser check, on the fixture's site
.venv/bin/python scripts/build_site.py --dataset DIR --source TAUCETI_CHECKOUT --imports DIR --out _site
.venv/bin/python tests/validate_site.py --site _site --smoke
```

`evidence-store dataset --store evidence --commit <pin> --out DIR` fetches the pinned dataset, and
`evidence-store fetch-imports --store evidence --out DIR` the imported stores.

## History

Until October 2026 this repository was a test of Reviewed-by marks, with its own scripts, ledgers in
`reviews/`, and lines written into a fork of Tau Ceti by pull request. Its four reviews and eleven
tests were migrated to the store (`evidence-core migrate reviewed-by`); the rest is in the history.
