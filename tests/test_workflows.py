import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
TEMPLATES = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE"


def load(name: str) -> dict:
    wf = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    wf["on"] = wf.get("on", wf.get(True))  # YAML 1.1 reads the key `on` as True
    return wf


def steps(job: dict) -> list[dict]:
    return job.get("steps", [])


def runs(job: dict) -> str:
    return "\n".join(s.get("run", "") for s in steps(job))


LEVELS = {"none": 0, "read": 1, "write": 2}


def asked(wf: dict) -> dict[str, int]:
    """The most a workflow asks of its token for each scope, at the top or in any of its jobs."""
    out: dict[str, int] = {}
    for block in [wf.get("permissions")] + [job.get("permissions") for job in wf["jobs"].values()]:
        for scope, level in (block or {}).items():
            out[scope] = max(out.get(scope, 0), LEVELS[level])
    return out


class DatasetWorkflowTests(unittest.TestCase):
    """dataset.yml: plan, cache, the parts (each on a runner of its own, .github/actions/extract-part), the merge; or, when
    a repository variable names our server's runner, the server and the publishing."""

    def part_action(self) -> dict:
        return yaml.safe_load((WORKFLOWS.parent / "actions" / "extract-part" / "action.yml").read_text(encoding="utf-8"))

    def part_runs(self) -> str:
        return "\n".join(s.get("run", "") for s in self.part_action()["runs"]["steps"])

    def test_dataset_extracts_with_the_pinned_series_and_publishes(self):
        wf = load("dataset.yml")
        self.assertIn("workflow_call", wf["on"])
        self.assertIn("workflow_dispatch", wf["on"])
        self.assertTrue(any(s.get("uses", "").startswith("astral-sh/setup-uv@") for s in self.part_action()["runs"]["steps"]),
                        "Tau Ceti's lake-cache-get.sh runs uvx")
        self.assertIn("scripts/extractor.py tag", runs(wf["jobs"]["plan"]))  # the release, chosen once
        self.assertIn('scripts/extractor.py install "$EXTRACTOR_TAG"', self.part_runs())  # and installed by its tag
        self.assertIn('scripts/extractor.py install "$EXTRACTOR_TAG"', runs(wf["jobs"]["merge"]))
        for arg in ("--parts 12", "--no-statements", "--no-upstream-docs"):
            self.assertIn(arg, wf["env"]["EXTRACT"])
        # The signature, as the docs show it (section variables included), is what a declaration's page shows.
        self.assertNotIn("--no-signatures", wf["env"]["EXTRACT"])
        for arg in ("$EXTRACT", "--skip-modules-file", '--only-part "$PART"', "--parts-out"):
            self.assertIn(arg, self.part_runs())
        merge = runs(wf["jobs"]["merge"])
        for arg in ("$EXTRACT", "--skip-modules-file", "--merge-parts"):
            self.assertIn(arg, merge)
        self.assertIn('scripts/publish_dataset.sh release "$RUNNER_TEMP/dataset.tar.gz"', merge)
        publish = (SCRIPTS / "publish_dataset.sh").read_text(encoding="utf-8")
        self.assertIn('gh release create "$TAG"', publish)
        self.assertIn('gh release upload "$TAG"', publish)  # replacing the dataset of a commit
        self.assertEqual(wf["on"]["workflow_dispatch"]["inputs"]["replace"]["type"], "boolean")

    def test_one_part_a_runner_then_one_merge_of_them_all(self):
        wf = load("dataset.yml")
        jobs = wf["jobs"]
        words = wf["env"]["EXTRACT"].split()
        self.assertEqual(jobs["part"]["strategy"]["matrix"]["part"], list(range(int(words[words.index("--parts") + 1]))))
        self.assertFalse(jobs["part"]["strategy"]["fail-fast"])  # the others go on; a failed one is tried again
        # A part that failed fails no run by itself: a run whose part was extracted again succeeds, and follow.yml's
        # jobs after the dataset wait for its success (the stub run 49380649835 of 2026-12-14 failed without this).
        self.assertTrue(jobs["part"]["continue-on-error"])
        self.assertNotIn("continue-on-error", jobs["again"])  # tried again and failed: no dataset, a failed run
        self.assertNotIn("needs.part.result", jobs["missing"]["if"])  # always asked: part's result is success
        self.assertIn("needs.missing.outputs.parts == '[]' || needs.again.result == 'success'", jobs["merge"]["if"])
        for name in ("part", "again"):  # the same steps, whether first or again
            action = next(s for s in steps(jobs[name]) if s.get("uses", "").startswith("./"))
            self.assertEqual((action["uses"], action["with"]), ("./.github/actions/extract-part",
                                                                 {"part": "${{ matrix.part }}"}))
        self.assertEqual(jobs["again"]["strategy"]["matrix"]["part"], "${{ fromJSON(needs.missing.outputs.parts) }}")
        self.assertEqual(jobs["merge"]["needs"], ["plan", "part", "missing", "again", "roadmaps"])
        # a part under lake env, the merge without it (it imports nothing); both kept below the runner's memory
        self.assertIn('$timed bash "$GITHUB_WORKSPACE/scripts/guard.sh" -- \\\n  lake env "$EXTRACTOR_BIN" extract $EXTRACT',
                      self.part_runs())
        merge = runs(jobs["merge"])
        self.assertIn('scripts/guard.sh" -- "$EXTRACTOR_BIN" extract', merge)
        self.assertFalse([line for line in merge.splitlines() if "lake " in line.split("#")[0]])
        # but Lean's toolchain, which the merge asks for its prefix (dry run 49380442944 stopped at once without it)
        names = [s.get("name", "") for s in steps(jobs["merge"])]
        self.assertLess(names.index("Lean"), names.index("Extract, the parts merged"))
        # Tau Ceti's cache fetched once for every part, which fetches itself only what it was not given
        self.assertIn("scripts/tauceti_cache.sh", runs(jobs["cache"]))
        self.assertIn('SEED="$RUNNER_TEMP/shared-cache" bash "$GITHUB_WORKSPACE/scripts/tauceti_cache.sh"', self.part_runs())
        self.assertEqual(jobs["missing"]["permissions"], {"actions": "read"})

    def test_a_dry_run_publishes_nothing(self):
        wf = load("dataset.yml")
        self.assertEqual(wf["on"]["workflow_dispatch"]["inputs"]["dry_run"]["type"], "boolean")
        self.assertIn('[ "$GITHUB_REF" != "refs/heads/main" ]', runs(wf["jobs"]["plan"]))  # off main, always
        for job in ("merge", "publish"):
            named = {s.get("name"): s for s in steps(wf["jobs"][job])}
            self.assertEqual(named["Publish"]["if"], "needs.plan.outputs.dry_run != 'true'")
            self.assertIn("scripts/publish_dataset.sh check", named["The signatures say what the docs say"]["run"])
            self.assertEqual(wf["jobs"][job]["env"]["DRY_RUN"], "${{ needs.plan.outputs.dry_run }}")
            self.assertEqual(named["The dataset, as an artifact of the run (a dry run)"]["if"], "needs.plan.outputs.dry_run == 'true'")

    def publish(self, *args: str, checks: bool = True, exists: str = "false", released: bool = False, dry_run: str = "false"):
        """scripts/publish_dataset.sh with stand-ins for `gh` and for the check of the signatures: its exit code, and what
        `gh` was asked."""
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "bin").mkdir()
            (d / "report.md").write_text("Signatures checked: 3\nAgainst the docs: 2 compared\n", encoding="utf-8")
            (d / "bin" / "gh").write_text(f'#!/bin/bash\necho "$1 $2" >> {d}/asked\n[ "$2" != view ] || exit {0 if released else 1}\n')
            (d / "bin" / "python3").write_text(f'#!/bin/bash\n[ "$1" = -c ] && echo o/r && exit 0\nexit {0 if checks else 1}\n')
            for f in (d / "bin").iterdir():
                f.chmod(0o755)
            env = {"PATH": f"{d}/bin:{os.environ['PATH']}", "COMMIT": "a" * 40, "TAG": "dataset-" + "a" * 12, "EXISTS": exists,
                   "DRY_RUN": dry_run, "EXTRACTOR_TAG": "v0.18.5-lean-v4.38.0-rc2", "GITHUB_REPOSITORY": "o/site",
                   "GITHUB_STEP_SUMMARY": str(d / "summary")}
            r = subprocess.run(["bash", str(SCRIPTS / "publish_dataset.sh"), *(a.replace("REPORT", str(d / "report.md")) for a in args)],
                               env=env, capture_output=True, text=True, cwd=SCRIPTS.parent)
            asked = (d / "asked").read_text(encoding="utf-8").splitlines() if (d / "asked").exists() else []
            return r.returncode, asked

    def test_a_dataset_the_check_stops_opens_an_issue_but_in_a_dry_run(self):
        check = ("check", "dataset", "TauCeti", "REPORT")
        self.assertEqual(self.publish(*check), (0, []))
        self.assertEqual(self.publish(*check, checks=False), (1, ["issue create"]))
        self.assertEqual(self.publish(*check, checks=False, dry_run="true"), (1, []))

    def test_the_release_is_made_replaced_or_left(self):
        release = ("release", "dataset.tar.gz", "REPORT")
        self.assertEqual(self.publish(*release), (0, ["release view", "release create"]))
        self.assertEqual(self.publish(*release, released=True), (0, ["release view"]))  # another run's stands
        self.assertEqual(self.publish(*release, exists="true"), (0, ["release upload", "release edit"]))
        self.assertEqual(self.publish(*release, dry_run="true"), (1, []))

    def test_the_server_only_when_a_variable_names_it_and_only_for_main(self):
        jobs = load("dataset.yml")["jobs"]
        plan = next(s for s in steps(jobs["plan"]) if s.get("id") == "server")
        self.assertEqual(plan["env"], {"LABEL": "${{ vars.DATASET_RUNNER }}"})
        for label, ref, want in (("", "refs/heads/main", ""), ("box", "refs/heads/main", "box"),
                                 ("box", "refs/heads/other", ""), ("box", "refs/pull/1/merge", "")):
            with tempfile.NamedTemporaryFile("r", encoding="utf-8") as out:
                subprocess.run(["bash", "-e", "-c", plan["run"]], check=True, capture_output=True,
                               env={"PATH": os.environ["PATH"], "LABEL": label, "GITHUB_REF": ref, "GITHUB_OUTPUT": out.name})
                self.assertEqual(out.read(), f"label={want}\n", (label, ref))
        server = jobs["server"]
        self.assertEqual(server["if"], "needs.plan.outputs.done != 'true' && needs.plan.outputs.server != ''")
        self.assertEqual(server["runs-on"], ["self-hosted", "${{ needs.plan.outputs.server }}"])
        # Every other job, in every workflow, runs on GitHub's runners.
        for wf in sorted(WORKFLOWS.glob("*.yml")):
            for name, job in load(wf.name)["jobs"].items():
                if (wf.name, name) != ("dataset.yml", "server") and "uses" not in job:
                    self.assertRegex(job["runs-on"], r"^ubuntu-", (wf.name, name))

    def test_the_runners_guard_takes_only_the_datasets_jobs_of_main(self):
        repo = "TauCetiProject/TauCetiReviewSite"
        follow = {"GITHUB_REPOSITORY": repo, "GITHUB_REF": "refs/heads/main", "GITHUB_EVENT_NAME": "schedule",
                  "GITHUB_WORKFLOW_REF": f"{repo}/.github/workflows/follow.yml@refs/heads/main"}
        guard = lambda **env: subprocess.run(["bash", str(SCRIPTS / "runner_guard.sh")], capture_output=True, env={  # noqa: E731
            "PATH": os.environ["PATH"], "RUNNER_GUARD_KILL": "0", **follow, **env}).returncode
        self.assertEqual(guard(), 0)
        self.assertEqual(guard(GITHUB_EVENT_NAME="workflow_dispatch",
                               GITHUB_WORKFLOW_REF=f"{repo}/.github/workflows/dataset.yml@refs/heads/main"), 0)
        for env in ({"GITHUB_EVENT_NAME": "pull_request"}, {"GITHUB_EVENT_NAME": "pull_request_target"},
                    {"GITHUB_REF": "refs/pull/7/merge"}, {"GITHUB_REPOSITORY": "someone/TauCetiReviewSite"},
                    {"GITHUB_WORKFLOW_REF": f"{repo}/.github/workflows/tests.yml@refs/heads/main"},
                    {"GITHUB_WORKFLOW_REF": f"{repo}/.github/workflows/follow.yml@refs/pull/7/merge"}):
            self.assertEqual(guard(**env), 1, env)

    def test_the_server_can_only_read_and_what_it_made_is_checked_elsewhere(self):
        jobs = load("dataset.yml")["jobs"]
        self.assertEqual(jobs["server"]["permissions"], {"contents": "read"})
        checkout = next(s for s in steps(jobs["server"]) if s.get("uses", "").startswith("actions/checkout@"))
        self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertNotIn("secrets", json.dumps(jobs["server"]))
        script = (SCRIPTS / "dataset_server.sh").read_text(encoding="utf-8")
        for word in ("gh release", "gh issue", "git push", "sudo "):
            self.assertNotIn(word, script)
        names = [s.get("name", "") for s in steps(jobs["publish"])]
        self.assertLess(names.index("The signatures say what the docs say"), names.index("Publish"))

    def test_without_the_servers_dataset_the_parts_run_as_they_do_without_a_server(self):
        jobs = load("dataset.yml")["jobs"]
        self.assertTrue(jobs["server"]["continue-on-error"])  # its failure fails no run, and leaves `done` empty
        self.assertEqual([s.get("id") for s in steps(jobs["server"])][-2:], ["done", None])
        for name in ("roadmaps", "cache", "part", "missing"):
            self.assertIn("server", jobs[name]["needs"])
            self.assertIn("!cancelled()", jobs[name]["if"])  # a server skipped skips nothing
            self.assertIn("needs.server.outputs.done != 'true'", jobs[name]["if"])
        self.assertIn("needs.missing.result == 'success'", jobs["merge"]["if"])  # so skipped when `missing` is
        self.assertEqual(jobs["publish"]["if"], "${{ !cancelled() && needs.server.outputs.done == 'true' }}")

    def test_the_server_extracts_as_the_parts_and_the_merge_do(self):
        script = (SCRIPTS / "dataset_server.sh").read_text(encoding="utf-8")
        for arg in ("extract $EXTRACT", '--only-part "$1"', "--merge-parts", "--skip-modules-file", "scripts/tauceti_cache.sh",
                    'scripts/extractor.py install "$EXTRACTOR_TAG"', "scripts/docs_signatures.py", "scripts/roadmaps.py",
                    "scripts/example_references.py", "attributes.py"):
            self.assertIn(arg, script)
        at = script.index
        self.assertLess(at("a part failed: no dataset"), at("--merge-parts \"$parts_dir\""))  # every part, or nothing

    def test_the_statements_come_from_the_docs_before_the_check_and_the_publishing(self):
        job = load("dataset.yml")["jobs"]["merge"]
        names, text = [s.get("name", "") for s in steps(job)], [s.get("run", "") for s in steps(job)]
        at = lambda command: next(i for i, t in enumerate(text) if command in t)  # noqa: E731
        self.assertIn('python3 scripts/docs_signatures.py --dataset "$RUNNER_TEMP/dataset" --source "$RUNNER_TEMP/TauCeti"',
                      text[at("scripts/docs_signatures.py")])
        self.assertLess(at('"$EXTRACTOR_BIN" extract'), at("scripts/docs_signatures.py"))
        self.assertLess(at("scripts/docs_signatures.py"), at("scripts/publish_dataset.sh check"))
        self.assertLess(at("scripts/docs_signatures.py"), names.index("Publish"))

    def test_each_declarations_roadmap_before_the_publishing(self):
        job = load("dataset.yml")["jobs"]["merge"]
        names, text = [s.get("name", "") for s in steps(job)], [s.get("run", "") for s in steps(job)]
        at = lambda command: next(i for i, t in enumerate(text) if command in t)  # noqa: E731
        step = text[at("scripts/roadmaps.py")]
        self.assertIn('python3 scripts/roadmaps.py --dataset "$RUNNER_TEMP/dataset" --source "$RUNNER_TEMP/TauCeti"', step)
        self.assertLess(at("scripts/publish_dataset.sh check"), at("scripts/roadmaps.py"))
        # From the lines credited while the parts were extracted, and without them all the same.
        credited = load("dataset.yml")["jobs"]["roadmaps"]
        self.assertIn('scripts/roadmaps.py --write-lines "$RUNNER_TEMP/roadmap-lines.jsonl"', runs(credited))
        self.assertTrue(credited["continue-on-error"])
        self.assertIn('--lines "$RUNNER_TEMP/roadmap-lines/roadmap-lines.jsonl"', step)
        self.assertTrue(next(s for s in steps(job) if (s.get("with") or {}).get("name") == "roadmap-lines")["continue-on-error"])
        self.assertLess(at("scripts/roadmaps.py"), names.index("Publish"))
        self.assertIn("|| echo \"::warning::", step)  # without its roadmaps, a dataset is published all the same
        # git blame reads the library's history: a whole clone, not a blobless or a shallow one.
        for clone in (text[at("git clone")], runs(credited)):
            self.assertNotIn("--filter", clone)
            self.assertNotIn("--depth", clone)

    def test_the_examples_references_come_from_part_0s_build(self):
        step = next(s for s in self.part_action()["runs"]["steps"] if "scripts/example_references.py" in s.get("run", ""))
        self.assertEqual(step["if"], "inputs.part == '0'")
        self.assertIn("|| echo \"::warning::", step["run"])  # it cannot stop a dataset
        merge = runs(load("dataset.yml")["jobs"]["merge"])
        self.assertIn('"$RUNNER_TEMP/dataset/example-references.jsonl"', merge)

    def test_follow_pins_extracts_and_prunes(self):
        wf = load("follow.yml")
        self.assertEqual(wf["on"]["schedule"], [{"cron": "*/20 * * * *"}])  # has docgen moved?
        jobs = wf["jobs"]
        self.assertIn("python3 scripts/pin.py", runs(jobs["pin"]))
        self.assertEqual(jobs["dataset"]["uses"], "./.github/workflows/dataset.yml")
        self.assertIn("python3 scripts/prune.py", runs(jobs["prune"]))

    def test_every_checkout_takes_the_tip_of_the_branch(self):
        for f in sorted(WORKFLOWS.glob("*.yml")):
            if f.name.startswith("evidence-"):
                continue  # evidence-store's, generated
            for name, job in load(f.name)["jobs"].items():
                if f.name == "dataset.yml" and name != "plan":
                    continue  # the revision its plan took (the test below)
                for s in steps(job):
                    if s.get("uses", "").startswith("actions/checkout@"):
                        self.assertEqual((s.get("with") or {}).get("ref"), "${{ github.ref }}", f"{f.name}: {name}")

    def test_every_job_of_a_dataset_runs_the_one_revision_its_plan_took(self):
        # main moves while a dataset is extracted: a branch checked out by each job gave them different scripts.
        jobs = load("dataset.yml")["jobs"]
        plan = steps(jobs["plan"])
        self.assertTrue(plan[0]["uses"].startswith("actions/checkout@"))
        self.assertEqual((plan[1]["id"], jobs["plan"]["outputs"]["revision"]), ("revision", "${{ steps.revision.outputs.revision }}"))
        self.assertNotIn("if", plan[1])
        with tempfile.TemporaryDirectory() as tmp:  # what is checked out, not what the branch or the event names
            git = ["git", "-C", tmp, "-c", "user.name=Test", "-c", "user.email=test@example.org"]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
            head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout
            out = Path(tmp) / "out"
            subprocess.run(["bash", "-e", "-c", plan[1]["run"]], check=True, cwd=tmp, capture_output=True,
                           env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(out), "GITHUB_SHA": "0" * 40})
            self.assertEqual(out.read_text(encoding="utf-8"), f"revision={head}")
        pinned = set()
        for name, job in jobs.items():
            if name == "plan":
                continue
            for s in steps(job):
                if s.get("uses", "").startswith("actions/checkout@"):
                    self.assertEqual(s["with"]["ref"], "${{ needs.plan.outputs.revision }}", name)
                    self.assertNotIn("repository", s["with"], name)
                    self.assertIn("plan", [job["needs"]] if isinstance(job["needs"], str) else job["needs"], name)  # or it is empty
                    pinned.add(name)
        # GitHub's runners, and our server's way; `missing` checks nothing out.
        self.assertEqual(pinned, {"roadmaps", "cache", "part", "again", "merge"} | {"server", "publish"})
        self.assertEqual(set(jobs) - pinned, {"plan", "missing"})
        # Nothing takes this repository again by another way: the parts' action, or a script.
        self.assertFalse([s for s in self.part_action()["runs"]["steps"] if s.get("uses", "").startswith("actions/checkout@")])
        for text in (self.part_runs(), *map(runs, jobs.values()), *((SCRIPTS / f"{x}.sh").read_text(encoding="utf-8")
                                                                    for x in ("dataset_server", "publish_dataset", "tauceti_cache"))):
            self.assertNotRegex(text, r"git (pull|fetch)|git clone .*TauCetiReviewSite")

    def test_follow_leaves_the_revision_to_the_datasets_plan(self):
        # `pin` pushes the new pin: the commit that started the run does not have it, the branch's tip the plan takes does.
        jobs = load("follow.yml")["jobs"]
        self.assertEqual((jobs["dataset"]["needs"], jobs["dataset"].get("with")), ("pin", None))
        self.assertIn("git push", runs(jobs["pin"]))


class VoyagerWorkflowTests(unittest.TestCase):
    def test_reads_twice_a_day_and_records(self):
        wf = load("voyager.yml")
        self.assertEqual(wf["on"]["schedule"], [{"cron": "15 4,16 * * *"}])
        self.assertEqual(wf["on"]["workflow_call"]["inputs"]["site"]["default"], True)
        self.assertEqual(wf["on"]["workflow_call"]["outputs"]["recorded"]["value"], "${{ jobs.named.outputs.recorded }}")
        job = wf["jobs"]["named"]
        text = runs(job)
        self.assertIn("python3 scripts/voyager.py fetch", text)
        self.assertIn('python3 scripts/voyager.py record --dataset "$RUNNER_TEMP/dataset"', text)
        env = next(s for s in steps(job) if s.get("id") == "record")["env"]
        self.assertEqual(env["ZULIP_API_KEY"], "${{ secrets.ZULIP_API_KEY }}")

    def test_follow_records_after_a_new_dataset(self):
        named = load("follow.yml")["jobs"]["named"]
        self.assertEqual(named["uses"], "./.github/workflows/voyager.yml")
        self.assertIn("needs.pin.outputs.moved == 'true'", named["if"])  # not every hour: only after a new dataset
        jobs = load("follow.yml")["jobs"]
        for name in ("named", "prune", "site"):  # a cancelled run stops: no site without its dataset
            self.assertTrue(jobs[name]["if"].startswith("!cancelled()"), name)
        # by what the dataset workflow says it published, not by its result: a part that ran out of time and was
        # extracted again leaves the result `cancelled` although the merge published (Follow run 53086150761)
        self.assertIn("needs.dataset.outputs.published == 'true' || needs.dataset.result == 'skipped'", jobs["site"]["if"])
        for name in ("named", "prune", "carries"):
            self.assertIn("needs.dataset.outputs.published == 'true'", jobs[name]["if"], name)
            self.assertNotIn("needs.dataset.result == 'success'", jobs[name]["if"], name)
        published = load("dataset.yml")["on"]["workflow_call"]["outputs"]["published"]["value"]
        for term in ("jobs.plan.outputs.done == 'true'", "jobs.merge.result == 'success'", "jobs.publish.result == 'success'"):
            self.assertIn(term, published)
        self.assertEqual(named["with"], {"site": False})
        self.assertEqual(named["secrets"], "inherit")


class CarriesWorkflowTests(unittest.TestCase):
    def test_carries_on_a_schedule_on_a_new_bridges_dataset_and_after_a_new_dataset(self):
        wf = load("evidence-carries.yml")
        for trigger in ("schedule", "workflow_dispatch", "workflow_call"):
            self.assertIn(trigger, wf["on"])
        self.assertEqual(wf["on"]["repository_dispatch"], {"types": ["bridges"]})
        jobs = load("follow.yml")["jobs"]
        self.assertEqual(jobs["carries"]["uses"], "./.github/workflows/evidence-carries.yml")
        self.assertEqual(jobs["carries"]["needs"], ["pin", "dataset"])
        self.assertIn("carries", jobs["site"]["needs"])  # the site is rebuilt with the carries
        self.assertEqual(jobs["carries"]["secrets"], "inherit")  # a called workflow sees no secret it is not passed

    def test_carries_against_the_dataset_the_site_shows_checks_them_then_pushes(self):
        wf = load("evidence-carries.yml")
        text = runs(wf["jobs"]["carry"])
        self.assertIn("pip install -q -r requirements.txt", text)  # the evidence-store the rest of the site pins
        self.assertIn("python3 scripts/dataset_commit.py", text)
        order = [text.index(s) for s in ("python3 scripts/evidence_intake.py carries --store evidence --dataset", "--write",
                                         'evidence-store check --store evidence --base HEAD --author "$login" "${given[@]}"',
                                         'git push -q origin "HEAD:$BRANCH"')]
        self.assertEqual(order, sorted(order))
        self.assertIn("['carrier']['id']", text)  # commits as the store's carrier
        # each bridges repository's latest dataset, fetched once, given to both the carrier and the check
        self.assertIn("--repo \"$repo\" --tag 'dataset-{commit12}'", text)
        self.assertIn('"${given[@]}" --write', text)
        rebuild = wf["jobs"]["carry"]["steps"][-1]
        self.assertEqual(rebuild["run"], 'gh workflow run pages.yml --ref "$BRANCH"')
        self.assertEqual(rebuild["if"], "steps.carry.outputs.added == 'true' && inputs.called != true")
        # The workflow's own token only reads and runs Pages: the store is written with the carrier App's token.
        self.assertEqual(asked(wf), {"contents": 1, "actions": 2})

    def test_the_carrier_is_the_app_and_writes_with_its_token(self):
        wf = load("evidence-carries.yml")
        app, checkout = wf["jobs"]["carry"]["steps"][:2]
        # pinned by commit (v3.4.0), and asked for Contents only, which is all the App has
        self.assertRegex(app["uses"], r"^actions/create-github-app-token@[0-9a-f]{40}$")
        self.assertEqual(app["with"], {"app-id": "${{ vars.CARRIER_APP_ID }}",
                                       "private-key": "${{ secrets.CARRIER_APP_PRIVATE_KEY }}",
                                       "permission-contents": "write"})
        self.assertEqual(checkout["with"]["token"], "${{ steps.app.outputs.token }}")  # git pushes as the App
        text = runs(wf["jobs"]["carry"])
        self.assertIn('if [ "$login" != "$APP[bot]" ]', text)  # store.json's carrier is the App's bot account
        self.assertNotIn("github-actions[bot]", (WORKFLOWS / "evidence-carries.yml").read_text())


class PermissionTests(unittest.TestCase):
    def test_a_called_workflow_is_granted_what_it_asks_for(self):
        # GitHub refuses to start a run whose called workflow asks for more than the calling job grants
        # (`startup_failure`, no job runs): on 2026-10-25 dataset.yml asked for issues: write while
        # follow.yml's dataset job granted only contents, and the site stopped following Tau Ceti.
        for f in sorted(WORKFLOWS.glob("*.yml")):
            wf = load(f.name)
            for name, job in wf["jobs"].items():
                called = job.get("uses", "")
                if not called.startswith("./.github/workflows/"):
                    continue
                granted = job.get("permissions", wf.get("permissions"))
                if granted is None:
                    continue  # the repository's default token, which the files do not say
                for scope, level in asked(load(Path(called).name)).items():
                    self.assertGreaterEqual(LEVELS[granted.get(scope, "none")], level,
                                            f"{f.name}: {name} calls {called}, which asks for {scope}")


class ConditionTests(unittest.TestCase):
    def test_no_input_is_compared_with_false(self):
        # GitHub compares loosely: an input a trigger does not give is null, and null == false (both
        # become 0), so `inputs.x != false` is false on a push or a schedule. Compare strings instead.
        for f in sorted(WORKFLOWS.glob("*.yml")):
            for name, job in load(f.name)["jobs"].items():
                cond = str(job.get("if", ""))
                self.assertNotRegex(cond, r"inputs\.\w+\s*[!=]=\s*false", f"{f.name}: {name}")


class PagesWorkflowTests(unittest.TestCase):
    def test_builds_checks_and_publishes_from_main_only(self):
        wf = load("pages.yml")
        for trigger in ("push", "workflow_dispatch", "workflow_call"):
            self.assertIn(trigger, wf["on"])
        text = runs(wf["jobs"]["build"])
        for command in ("python -m unittest discover -s tests", "python tests/validate_site.py",
                        "python scripts/build_site.py", "python tests/validate_site.py --site _site --smoke"):
            self.assertIn(command, text)
        self.assertEqual(wf["jobs"]["deploy"]["if"], "github.ref == 'refs/heads/main' && format('{0}', inputs.deploy) != 'false'")

    def test_follow_and_voyager_rebuild_the_site(self):
        self.assertEqual(load("follow.yml")["jobs"]["site"]["uses"], "./.github/workflows/pages.yml")
        self.assertEqual(load("voyager.yml")["jobs"]["site"]["uses"], "./.github/workflows/pages.yml")

    def test_the_site_and_the_reader_keep_to_a_published_dataset(self):
        # 2026-11-09: the checks stopped a dataset after the pin had moved to it, and until the next one
        # passed neither the site nor the reader of Voyager's announcements could be built.
        for name, job in (("pages.yml", "build"), ("voyager.yml", "named")):
            text = runs(load(name)["jobs"][job])
            self.assertIn('commit=$(python3 scripts/dataset_commit.py)', text)
            self.assertIn('evidence-store dataset --store evidence --commit "$commit"', text)

    def test_intake_rebuilds_the_site(self):
        intake = load("evidence-intake.yml")["jobs"]["intake"]
        self.assertEqual(intake_step(intake)["with"]["pages-workflow"], "pages.yml")


ACTIONS = WORKFLOWS.parent / "actions"


def intake_step(job: dict) -> dict:
    return next(s for s in steps(job) if s.get("uses") == "./.github/actions/intake")


class IntakeTests(unittest.TestCase):
    def test_an_event_reads_the_open_issues_and_the_schedule_the_last_14_days(self):
        wf = load("evidence-intake.yml")
        self.assertEqual(wf["on"]["schedule"], [{"cron": "23 */6 * * *"}])
        self.assertIn("workflow_dispatch", wf["on"])  # a run by hand reads what is open, as an event's does
        self.assertEqual(intake_step(wf["jobs"]["intake"])["with"]["sweep"],
                         "${{ github.event_name == 'schedule' && '--sweep-days 14 --follow-pulls' || '--sweep-open' }}")

    def test_the_action_is_evidence_stores_with_that_sweep(self):
        action = yaml.safe_load((ACTIONS / "intake" / "action.yml").read_text(encoding="utf-8"))
        self.assertEqual(action["runs"]["using"], "composite")
        self.assertEqual(action["inputs"]["sweep"]["default"], "--sweep-days 14")
        self.assertEqual(intake_step(load("evidence-intake.yml")["jobs"]["intake"])["with"]["ref"], "v0.11.2")
        named = {s.get("name"): s for s in action["runs"]["steps"]}
        self.assertEqual(named["evidence-store"]["run"],
                         'pip install -q "git+https://github.com/LeanTrustBuilders/evidence-store@${{ inputs.ref }}"')
        push = named["Read issues and comments, and commit the records"]
        self.assertEqual(push["env"]["SWEEP"], "${{ inputs.sweep }}")
        self.assertIn("python scripts/evidence_intake.py intake", push["run"])
        self.assertIn("$SWEEP --outcome", push["run"])
        self.assertIn("python scripts/evidence_intake.py apply", named["Reply on the issues"]["run"])
        self.assertIn('gh workflow run "${{ inputs.pages-workflow }}"', named["Rebuild the page"]["run"])


class LabelWorkflowTests(unittest.TestCase):
    def test_labels_what_lost_its_label_then_reads_it_as_intake_does(self):
        wf = load("label.yml")
        self.assertEqual(wf["on"], {"issues": {"types": ["opened"]}})
        self.assertEqual(wf["permissions"], {"contents": "write", "issues": "write", "actions": "write"})
        job = wf["jobs"]["label"]
        self.assertIn("github.event.sender.type != 'Bot'", job["if"])  # as intake: not the bot's own
        label = next(s for s in steps(job) if s.get("id") == "label")
        self.assertIn("pip install -q -r requirements.txt", label["run"])  # evidence-store's own titles too
        self.assertIn('python scripts/label_issue.py --event "$GITHUB_EVENT_PATH" --repo "$GITHUB_REPOSITORY"', label["run"])
        mine, theirs = intake_step(job), intake_step(load("evidence-intake.yml")["jobs"]["intake"])
        self.assertEqual(mine["if"], "steps.label.outputs.labelled == 'true'")
        self.assertEqual((mine["uses"], mine["with"]), (theirs["uses"], theirs["with"]), "the same intake, pinned alike")



class FormTests(unittest.TestCase):
    """The forms are evidence-store's, less what only an AI agent would answer: what is left must still
    read as intake reads it, by label, and a form says nothing of who wrote it, so intake records a person."""

    def templates(self):
        for f in sorted(TEMPLATES.glob("evidence-*.yml")):
            yield f.name, yaml.safe_load(f.read_text(encoding="utf-8"))

    def test_each_field_is_one_intake_knows(self):
        from evidence_store import forms
        for name, t in self.templates():
            kind = forms.kind_of(t["labels"])
            self.assertIsNotNone(kind, name)
            known = {f["label"]: f for f in forms.forms()[kind]["fields"]}
            for f in (f for f in t["body"] if f["type"] != "markdown"):
                label = f["attributes"]["label"]
                self.assertIn(label, known, name)
                self.assertEqual(f["id"], known[label]["id"], name)
                if f["type"] == "dropdown":
                    self.assertEqual(f["attributes"]["options"], [text for _, text in known[label]["options"]], name)

    def test_no_form_asks_who_wrote_it(self):
        for name, t in self.templates():
            ids = {f.get("id") for f in t["body"]}
            self.assertFalse(ids & {"involvement", "who", "agent"}, name)
            self.assertNotIn("AI agent", yaml.safe_dump(t["body"], allow_unicode=True), name)

    def test_one_question_yes_or_no(self):
        # The yes asks nothing more; the no asks why, and will not go without it.
        forms = dict(self.templates())
        fields = lambda name: [(f["id"], bool(f.get("validations", {}).get("required")))
                               for f in forms[name]["body"] if f["type"] != "markdown"]
        self.assertEqual(fields("evidence-review.yml"), [("decl", True), ("commit", False), ("rationale", False)])
        self.assertEqual(fields("evidence-problem.yml"), [("decl", True), ("commit", False), ("rationale", True)])
        self.assertEqual((forms["evidence-review.yml"]["labels"], forms["evidence-problem.yml"]["labels"]),
                         (["evidence:review"], ["evidence:problem"]))
        # What could be better: a suggestion, on the question form, required.
        self.assertEqual(fields("evidence-question.yml"), [("decl", True), ("commit", False), ("question", True)])
        self.assertEqual(forms["evidence-question.yml"]["name"], "What could be better")
        # Suggest a test: the property it should have, required; the rest optional.
        self.assertEqual(fields("evidence-challenge.yml"), [("decl", True), ("commit", False), ("property", True),
                                                            ("statement", False), ("catches", False)])
        self.assertEqual(forms["evidence-challenge.yml"]["name"], "Suggest a test")

    def test_a_no_from_the_form_says_why(self):
        from evidence_store import forms
        t = dict(self.templates())["evidence-problem.yml"]
        answers = {"decl": "Fixture.triple_comm", "commit": "B", "rationale": "It states the definition, unfolded."}
        body = "\n\n".join(f"### {f['attributes']['label']}\n\n{answers[f['id']]}" for f in t["body"] if f["type"] != "markdown")
        self.assertEqual(forms.parse("problem", body), answers)  # no category: intake records "other"

    def test_a_review_from_the_form_is_a_persons(self):
        from evidence_store import forms, intake
        t = dict(self.templates())["evidence-review.yml"]
        answers = {"decl": "Fixture.triple", "rationale": "Compared with its definition."}
        body = "\n\n".join(f"### {f['attributes']['label']}\n\n{answers.get(f['id'], '_No response_')}"
                           for f in t["body"] if f["type"] != "markdown")
        read = forms.parse("review", body)
        self.assertEqual(read, answers)  # the yes, and why: nothing else to tick or choose
        self.assertEqual(intake.author_of({"login": "someone"}, None, read.get("involvement") or "unknown")["kind"], "person")


if __name__ == "__main__":
    unittest.main()
