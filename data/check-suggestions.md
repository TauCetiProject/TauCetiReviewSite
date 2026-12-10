# Suggested roadmap Checks: what `check-suggestions.jsonl` is, and how far to trust it

`check-suggestions.jsonl` holds the answers of an AI model to one question, asked of each `example` of Tau Ceti
that no tag ties to a roadmap Check: *which of these Checks, if any, does this example prove?* The site shows a
confident answer, accepted by a second model of another maker, as a **suggestion** for a reviewer to confirm
("possibly roadmap check: …", "possibly covered by …"). It is never shown as a tie, never changes a Check from
"missing" to "passes", and is not evidence: a reviewer who agrees records the Check in the review, as before
(AI-REVIEWS.md).

Nothing in a workflow asks a model. `scripts/check_suggestions.py refresh` is run by hand, on a machine that has
the `claude` and `codex` command-line tools, and this file is committed.

## How an answer is made

1. **Candidates.** For an example, the Checks of the roadmaps its tested declarations belong to (the dataset's
   facet `roadmap`): those under the headings whose sections name one of those declarations, or the whole README
   where no such section has Checks. Never another roadmap's. An example whose declarations have no roadmap is
   not asked about.
2. **Shortlist.** The eight candidates nearest in words.
3. **First model** (`claude-haiku-5-5`, headless, no tools, five examples a question): one of the eight or none,
   with a confidence from 0 to 100 and a reason in a line.
4. **Second model** (`gpt-6-astra`, through `codex exec`, twenty a question): accept or reject each answer whose
   confidence is at least the threshold.
5. **Shown**: confidence at least **70** and accepted. The build shows it only while the example's statement
   and the Check's text still read as they did (their hashes are in the file), so a stale answer drops out by
   itself.

## The first pass (2026-12-09)

Tau Ceti `70d971189362`, TauCetiRoadmap `29845f93da88`.

| | |
|---|---|
| Examples | 9,850 |
| tied to a Check by a tag (not asked about) | 65 |
| with a tested declaration that has a roadmap, and candidates | 6,275 (6,263 distinct statements) |
| the first model chose a Check | 1,474 |
| with confidence at least 70 | 978 |
| accepted by the second model, and shown | 586 |
| Cost of the first model | US$2.43 (1,195 questions, 18 minutes) |
| Second model | 49 questions; under 1% of the week's allowance of the login used |

## How accurate

Two test sets, neither labelled by a person.

**The 65 examples that tags tie** (the tags taken out of both texts before asking). The truth is the tag's. The
candidates held the true Check for 46 of them and the shortlist for 40, which bounds what can be found.

**A harder set: 100 examples drawn at random from roadmaps other than AdicEtaleGeometry** (60 roadmaps). Each
was labelled twice, by Claude Opus and by GPT-6 Astra, each blind to the other, with the example and the thirty
nearest candidates in front of it. *These labels are made by models, not by people.* They agree on 97 of the 100
(the same Check for 25, none for 72); the truth below is those 97.

Precision is: of the suggestions made, how many name the true Check.

| threshold | tag-tied: first model | tag-tied: with the second vote | harder: first model | harder: with the second vote |
|---|---|---|---|---|
| 0 | 34/39 = 87% | 30/32 = 94% | 18/22 = 82% | 9/9 = 100% |
| 50 | 34/37 = 92% | 30/31 = 97% | 16/18 = 89% | 9/9 = 100% |
| 60 | 33/34 = 97% | 29/29 = 100% | 15/16 = 94% | 9/9 = 100% |
| **70** | 32/32 = 100% | 29/29 = 100% | 13/13 = 100% | 8/8 = 100% |
| 80 | 27/27 = 100% | 26/26 = 100% | 8/8 = 100% | 5/5 = 100% |
| 90 | 21/21 = 100% | 20/20 = 100% | 6/6 = 100% | 5/5 = 100% |

At the threshold of 70 with the second vote no suggestion in either set was wrong (37 of 37), and it finds 8 of
the harder set's 25 true ties and 29 of the 65 tagged ones. The samples are small: 8 of 8 does not show 90%, and
37 of 37 over both sets puts the precision above about 92% with 95% confidence, if the labels are right. The
second model rejects about four in ten of the first's confident answers, some of them right.

## Refreshing

```
python3 scripts/check_suggestions.py refresh --dataset DIR --source TAUCETI_CHECKOUT --roadmaps ROADMAP_CHECKOUT
python3 scripts/check_suggestions.py stats
```

It asks only about examples the file has no answer for (new ones, and ones whose statement changed), has the second
model vote on confident answers not yet voted on, and drops answers about examples that are gone. The library gains
about 85 examples a day, so a weekly refresh is about 600 examples: about US$0.25 and two or three questions to the
second model. An answer whose Check was rewritten stays in the file, hidden, and is not asked again; removing the
file and running the whole pass anew (about US$2.50 and fifty questions to the second model) brings those back, and
is worth doing every month or two, or when the roadmaps' Checks have been reworked. To change the threshold, change
`THRESHOLD` in the script and measure again.
