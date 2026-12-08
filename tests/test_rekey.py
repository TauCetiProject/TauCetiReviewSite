"""scripts/rekey.py: re-keying the store's records under a new hasher, on two small datasets of one commit (one under
`ltb-meaning/1`, one under `ltb-meaning/2`) and a store with a record of each kind of outcome."""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import rekey  # noqa: E402
import site_data  # noqa: E402

from evidence_core import records as rec  # noqa: E402
from evidence_core.dataset import Dataset  # noqa: E402
from evidence_core.status import classify  # noqa: E402
from evidence_core.store import Store  # noqa: E402

OLD_H = {"meaning": "ltb-meaning/1", "local": "ltb-local/3", "content": "ltb-content/1"}
NEW_H = {"meaning": "ltb-meaning/2", "local": "ltb-local/4", "defaults": "ltb-defaults/1", "content": "ltb-content/1"}
#: name → (old meaning, old local, new meaning, new local, new defaults), at commit C.
NODES = {
    "L.same": ("a" * 16, "b" * 16, "1" * 16, "2" * 16, "d" * 16),      # current under the old rule
    "L.moved": ("c" * 16, "e" * 16, "3" * 16, "4" * 16, "d" * 16),     # what L.gone was renamed to
    "L.under": ("5" * 16, "6" * 16, "7" * 16, "8" * 16, "d" * 16),     # stale underneath for its record
    "L.other": ("9" * 16, "0" * 16, "ab" * 8, "cd" * 8, "d" * 16),
}
AT = "C" * 40
AGENT = {"kind": "agent", "identity": {"kind": "github", "id": "example"}, "agent": {"tool": "Claude Code", "model": "m"}}


def write_dataset(root: Path, hasher: dict, new: bool) -> Path:
    root.mkdir(parents=True)
    meta = {"spec": "ltb-dataset/2", "hasher": hasher, "toolchain": "leanprover/lean4:v4.37.0-rc1",
            "library": {"commit": AT, "root": "L", "package": "L", "repo": "x/l", "unavailable": []},
            "edges": [], "facets": []}
    (root / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    with (root / "decls.jsonl").open("w", encoding="utf-8") as f:
        for i, (name, (om, ol, nm, nl, nd)) in enumerate(NODES.items()):
            hashes = {"meaning": nm, "local": nl, "defaults": nd, "content": "f" * 16} if new else \
                     {"meaning": om, "local": ol, "content": "f" * 16}
            f.write(json.dumps({"id": i, "name": name, "module": "L.M", "package": "L", "scope": "project",
                                "kind": "theorem", "isProp": True, "hashes": hashes}) + "\n")
    return root


def subject(name: str, meaning: str, local: str, commit: str = "K" * 40) -> dict:
    return {"name": name, "module": "L.M", "package": "L", "commit": commit, "toolchain": "leanprover/lean4:v4.36.0",
            "hasher": {"meaning": "ltb-meaning/1", "local": "ltb-local/3"},
            "hashes": {"meaning": meaning, "local": local}, "aspect": "statement"}


def review(name, meaning, local, at, **more) -> dict:
    return rec.with_id({"schema": rec.SCHEMA, "kind": "review", "verdict": "accept", "text": "Fine.",
                        "subject": subject(name, meaning, local), "by": AGENT, "at": at,
                        "origin": {"kind": "issue", "ref": f"x/s#{at[-3:-1]}"}, **more})


class RekeyTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="rekey-test-"))
        self.old = write_dataset(self.dir / "old", OLD_H, new=False)
        self.new = write_dataset(self.dir / "new", NEW_H, new=True)
        self.current = review("L.same", "a" * 16, "b" * 16, "2026-11-01T00:00:01Z")
        self.renamed = review("L.gone", "c" * 16, "1" * 16, "2026-11-01T00:00:02Z")
        self.stale = review("L.under", "7" * 16, "6" * 16, "2026-11-01T00:00:03Z")  # local same, meaning not
        self.later = review("L.same", "a" * 16, "b" * 16, "2026-11-02T00:00:04Z",
                            links={"supersedes": self.current["id"]})
        self.status = rec.with_id({"schema": rec.SCHEMA, "kind": "status", "target": self.renamed["id"],
                                   "state": "withdrawn", "by": AGENT, "at": "2026-11-03T00:00:05Z"})
        self.migrated = review("L.other", "9" * 16, "0" * 16, "2026-11-03T00:00:06Z",
                               migration={"from": "reviewed-by/v1", "hashes_from": "K" * 40})
        self.store = self.dir / "evidence"
        (self.store / "records").mkdir(parents=True)
        (self.store / "store.json").write_text(json.dumps({"spec": "ltb-evidence-store/1", "name": "Test",
                                                            "library": {"repo": "x/l", "root": "L"},
                                                            "datasets": {"repo": "x/s", "tag": "dataset-{commit12}",
                                                                         "asset": "dataset.tar.gz"}}), encoding="utf-8")
        self.lines = [json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                      for r in (self.current, self.renamed, self.stale)]
        (self.store / "records" / "2026-11.jsonl").write_text("".join(self.lines), encoding="utf-8")
        (self.store / "records" / "late.jsonl").write_text(
            "".join(json.dumps(r, sort_keys=True) + "\n" for r in (self.later, self.status, self.migrated)), encoding="utf-8")
        self.settings = self.dir / "settings.json"
        self.settings.write_text(json.dumps({"hasher": {"meaning": "ltb-meaning/1", "local": "ltb-local/3"}}))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_rekey(self, *extra, pairs=None):
        argv = ["--store", str(self.store), "--settings", str(self.settings), "--ids-out", str(self.dir / "ids.json")]
        for o, n in pairs or [(self.old, self.new)]:
            argv += ["--pair", str(o), str(n)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rekey.main(argv + list(extra))
        return code, out.getvalue(), err.getvalue()

    def records(self) -> dict[str, dict]:
        return {r["subject"]["name"] + ("+" if r.get("links") else ""): r
                for r in Store.load(self.store).records if r.get("subject")}

    def test_a_dry_run_writes_nothing_and_says_what_it_would_do(self):
        before = {p: p.read_bytes() for p in self.store.rglob("*") if p.is_file()}
        code, out, _ = self.run_rekey("--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(before, {p: p.read_bytes() for p in self.store.rglob("*") if p.is_file()})
        self.assertFalse((self.dir / "ids.json").exists())
        self.assertIn("review     re-keyed: current at CCCCCCCCCCCC: 3", out)  # two of L.same, one of L.other
        self.assertIn("review     re-keyed: renamed at CCCCCCCCCCCC: 1", out)
        self.assertIn("review     kept: stale-underneath at CCCCCCCCCCCC: 1", out)
        self.assertIn("Dry run: nothing written.", out)
        self.assertEqual(json.loads(self.settings.read_text())["hasher"]["meaning"], "ltb-meaning/1")

    def test_records_current_or_renamed_take_the_new_hashes_of_the_same_node(self):
        self.assertEqual(self.run_rekey()[0], 0)
        r = self.records()
        same = r["L.same"]["subject"]
        self.assertEqual(same["hasher"], {"meaning": "ltb-meaning/2", "local": "ltb-local/4", "defaults": "ltb-defaults/1"})
        self.assertEqual(same["hashes"], {"meaning": "1" * 16, "local": "2" * 16, "defaults": "d" * 16})
        self.assertEqual((same["name"], same["commit"], same["toolchain"]), ("L.same", "K" * 40, "leanprover/lean4:v4.36.0"))
        self.assertEqual(r["L.same"]["migration"], {"from": "ltb-meaning/1", "hashes_from": AT, "rekeyed": {
            "hasher": {"meaning": "ltb-meaning/1", "local": "ltb-local/3"}, "hashes": {"meaning": "a" * 16, "local": "b" * 16}}})
        self.assertEqual(r["L.gone"]["subject"]["hashes"]["meaning"], "3" * 16)  # L.moved's, under its old name
        new = Dataset.load(self.new)
        self.assertEqual(classify(r["L.same"]["subject"], new).state, "current")
        self.assertEqual(classify(r["L.gone"]["subject"], new).state, "renamed")
        # an earlier migration keeps its `from`, and its hashes_from goes with the key it replaced
        m = r["L.other"]["migration"]
        self.assertEqual((m["from"], m["hashes_from"], m["rekeyed"]["hashes_from"]), ("reviewed-by/v1", AT, "K" * 40))

    def test_a_record_no_pair_rekeys_keeps_its_key_and_its_line(self):
        self.run_rekey()
        self.assertEqual(self.records()["L.under"], self.stale)
        self.assertEqual((self.store / "records" / "2026-11.jsonl").read_text(encoding="utf-8").splitlines(True)[2],
                         self.lines[2])
        self.assertEqual(classify(self.stale["subject"], Dataset.load(self.new)).state, "incomparable")

    def test_ids_follow_the_content_and_links_follow_the_ids(self):
        self.run_rekey()
        ids = json.loads((self.dir / "ids.json").read_text())
        r = self.records()
        for old in (self.current, self.renamed, self.later, self.migrated):
            self.assertIn(old["id"], ids)
        self.assertNotIn(self.stale["id"], ids)
        self.assertEqual(r["L.same+"]["links"]["supersedes"], ids[self.current["id"]])
        status = next(x for x in Store.load(self.store).records if x["kind"] == "status")
        self.assertEqual(status["target"], ids[self.renamed["id"]])  # changed only for its link
        self.assertEqual(status["id"], ids[self.status["id"]])
        for x in Store.load(self.store).records:
            self.assertEqual(rec.validate(x), [], x["id"])
            self.assertEqual(x["id"], rec.record_id(x))

    def test_a_second_run_changes_nothing(self):
        self.run_rekey()
        before = {p: p.read_bytes() for p in self.store.rglob("*.jsonl")}
        code, out, _ = self.run_rekey()
        self.assertEqual(code, 0)
        self.assertIn("Ids changed: 0", out)
        self.assertEqual(before, {p: p.read_bytes() for p in self.store.rglob("*.jsonl")})

    def test_a_run_that_writes_moves_the_settings_hasher(self):
        self.run_rekey()
        self.assertEqual(json.loads(self.settings.read_text())["hasher"], {"meaning": "ltb-meaning/2", "local": "ltb-local/4"})

    def test_pairs_are_refused_across_commits_or_under_one_hasher(self):
        other = write_dataset(self.dir / "other", NEW_H, new=True)
        meta = json.loads((other / "meta.json").read_text())
        meta["library"]["commit"] = "D" * 40
        (other / "meta.json").write_text(json.dumps(meta))
        self.assertEqual(self.run_rekey(pairs=[(self.old, other)])[0], 1)
        code, _, err = self.run_rekey(pairs=[(self.new, self.new)])
        self.assertEqual(code, 1)
        self.assertIn("nothing to re-key", err)

    def test_translate_rewrites_ids_in_other_files_and_back(self):
        self.run_rekey()
        ids = json.loads((self.dir / "ids.json").read_text())
        state = self.dir / "state.json"
        state.write_text(json.dumps({"items": {self.current["id"]: 1, self.stale["id"]: 2}}))
        with redirect_stdout(io.StringIO()):
            rekey.main(["translate", "--ids", str(self.dir / "ids.json"), str(state)])
        self.assertEqual(json.loads(state.read_text())["items"], {ids[self.current["id"]]: 1, self.stale["id"]: 2})
        with redirect_stdout(io.StringIO()):
            rekey.main(["translate", "--reverse", "--ids", str(self.dir / "ids.json"), str(state)])
        self.assertEqual(json.loads(state.read_text())["items"], {self.current["id"]: 1, self.stale["id"]: 2})


class HasherGuardTests(unittest.TestCase):
    def test_the_build_refuses_a_dataset_of_another_hasher(self):
        d = Path(tempfile.mkdtemp(prefix="rekey-guard-"))
        try:
            new = Dataset.load(write_dataset(d / "new", NEW_H, new=True))
            with self.assertRaises(site_data.HasherMismatch):
                site_data.check_hasher(new, {"hasher": {"meaning": "ltb-meaning/1", "local": "ltb-local/3"}})
            site_data.check_hasher(new, {"hasher": {"meaning": "ltb-meaning/2", "local": "ltb-local/4"}})
            site_data.check_hasher(new, {})  # settings without `hasher` check nothing
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
