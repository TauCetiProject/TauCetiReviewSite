"""Carries (S3): a review made on an earlier version, of a declaration that reads the same but rests on definitions
Mathlib rewrote, given a key at the current version by bridges (theorems that each rewritten definition equals its
old version). The store takes them from its carrier (evidence/store.json), which runs evidence-carries.yml; the
evidence check refuses any carry its cited bridges dataset does not justify. These tests read the conformance
vectors of LeanTrustBuilders/specs (tests/fixtures/carries, see NOTICE): version B of the fixture, its bridges
module, version B extracted with `--restored`, a version C whose class `Doubler` repackages its law, with a structure
bridge to version A's (`up-to`), and records made on version A with four carries."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import carries as carries_mod  # noqa: E402
import site_data  # noqa: E402

from evidence_core import bridges as br  # noqa: E402
from evidence_core import records as rec  # noqa: E402
from evidence_core.dataset import Dataset  # noqa: E402
from evidence_core.status import CURRENT, STALE_UNDERNEATH, classify  # noqa: E402
from evidence_core.store import Store, bridges_errors, check, default_config  # noqa: E402

ROOT = HERE.parent
VECTORS = HERE / "fixtures" / "carries"
CARRIER = "tauceti-carrier[bot]"


def vectors() -> list[dict]:
    return rec.load(VECTORS / "records.jsonl")


class StoreConfigTests(unittest.TestCase):
    def test_the_store_takes_carries_from_its_carrier_by_the_bridges_of_tau_ceti(self):
        config = json.loads((ROOT / "evidence" / "store.json").read_text(encoding="utf-8"))
        self.assertEqual(bridges_errors(config), [])
        self.assertEqual(config["bridges"], [{"repo": "TauCetiProject/TauCetiBridges",
                                              "datasets": {"tag": "dataset-{commit12}", "asset": "dataset.tar.gz"}}])
        # The bot account of the GitHub App tauceti-carrier, whose token evidence-carries.yml commits and pushes with.
        self.assertEqual(config["carrier"], {"kind": "github", "id": CARRIER})
        self.assertEqual(Store.load(ROOT / "evidence").carrier, CARRIER)


class CarryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = Dataset.load(VECTORS / "fixture-b")
        cls.bridges = Dataset.load(VECTORS / "fixture-bridges")
        cls.restored = Dataset.load(VECTORS / "fixture-restored")
        cls.records = vectors()
        cls.expected = json.loads((VECTORS / "expected-carries.json").read_text())

        cls.structure = Dataset.load(VECTORS / "fixture-restored-structure")

    def test_only_the_carries_the_cited_dataset_justifies_are_valid(self):
        # What the evidence check runs (evidence-core's verify_carry) on each new carry, against the dataset of the
        # bridges repository at the commit the carry cites.
        by_id = {r["id"]: r for r in self.records}
        restored = {"test/fixture": self.restored, "test/fixture-structure": self.structure}
        for cid, want in self.expected.items():
            c = by_id[cid]
            carried = by_id[c["target"]]["subject"]
            ds = restored[c["via"]["repo"]] if "bridges" in c["via"] else self.bridges
            self.assertEqual(br.verify_carry(c, carried, ds) == [], want["valid"], cid)

    def test_a_carry_through_a_structure_bridge_is_up_to(self):
        # bridge.restored/2 (trust-extract 0.20) gives each row the weakest relation of its roots: `up-to` through a
        # structure's bridge (Doubler: the same data, equivalent Prop fields). evidence-core 0.22 plans it as such.
        self.assertEqual(self.structure.facet("bridge.restored")["Fixture.dblTwice"][0]["relation"], "up-to")
        plain = [r for r in self.records if r["kind"] != "carry"]
        by = {"kind": "bot", "identity": {"kind": "github", "id": CARRIER}}
        planned = br.plan(plain, self.structure, self.structure, "test/fixture-structure", by, "2026-12-14T00:00:00Z")
        up_to = [c for c in planned if c["relation"] == "up-to"]
        self.assertEqual([c["subject"]["name"] for c in up_to], ["Fixture.dblTwice"])
        self.assertEqual(up_to[0]["via"]["bridges"], ["Fixture.Bridges.FromA2.bridge.Fixture.Doubler"])
        # scripts/carries.py, which the carries workflow runs: up-to carries are taken only past `skip`
        self.assertEqual(carries_mod.taken(planned, "skip"), [c for c in planned if c["relation"] != "up-to"])
        self.assertEqual(carries_mod.taken(planned, "show"), planned)
        self.assertEqual(carries_mod.taken(planned, "count"), planned)

    def test_the_restored_dataset_plans_the_restored_carry(self):
        # What `evidence-store carries` adds: for the records not current, those whose declaration's hash with the
        # bridged definitions keeping their old hashes is the record's own.
        plain = [r for r in self.records if r["kind"] != "carry"]
        by = {"kind": "bot", "identity": {"kind": "github", "id": CARRIER}}
        planned = br.plan(plain, self.b, self.restored, "test/fixture", by, "2026-12-08T00:00:00Z")
        restored = {c["subject"]["name"]: c for c in planned if "bridges" in c["via"]}
        # The vectors carry `double_triple`; `double_zero`, which also rests on `double` and reads the same, is carried too.
        self.assertEqual(sorted(restored), ["Fixture.double_triple", "Fixture.double_zero"])
        for c in restored.values():
            self.assertEqual(c["relation"], "eq")
            self.assertEqual(c["via"]["bridges"], ["Fixture.Bridges.FromA.bridge.Fixture.double"])
        for c in planned:
            self.assertEqual(br.verify_carry(c, next(r for r in plain if r["id"] == c["target"])["subject"],
                                             self.restored), [])

    def test_the_check_refuses_a_carry_by_anyone_but_the_carrier(self):
        tmp = Path(tempfile.mkdtemp(prefix="carries-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        plain = [r for r in self.records if r["kind"] != "carry"]
        valid = [r for r in self.records if r["kind"] == "carry" and self.expected[r["id"]]["valid"]]
        datasets = {("test/fixture", "C"): self.restored, ("test/fixture-structure", "C"): self.structure}
        restored = [c for c in valid if "bridges" in c["via"]]
        ours = [rec.with_id({**c, "by": {"kind": "bot", "identity": {"kind": "github", "id": CARRIER}}}) for c in restored]
        self.assertEqual(check(plain, plain + ours, carrier=CARRIER, bridges=datasets), [])
        errors = check(plain, plain + ours, carrier="someone-else[bot]", bridges=datasets)
        self.assertTrue(errors and all("carrier" in e for e in errors), errors)


class SiteTests(unittest.TestCase):
    """What the site shows of a carried review: current, and that it was carried, by which bridges and how."""

    @classmethod
    def setUpClass(cls):
        tmp = Path(tempfile.mkdtemp(prefix="carries-site-"))
        cls.tmp = tmp
        store = Store.init(tmp / "evidence", default_config("example/fixture-store", "Fixture", "Fixture"))
        expected = json.loads((VECTORS / "expected-carries.json").read_text())
        # The store holds only valid carries: the evidence check refuses the others.
        store.add([r for r in vectors() if r["kind"] != "carry" or expected[r["id"]]["valid"]])
        settings = {"hasher": {"meaning": "ltb-meaning/2", "local": "ltb-local/4"}}
        cls.inp = site_data.load(VECTORS / "fixture-b", tmp / "evidence", None, None, settings)
        cls.site = site_data.Site(cls.inp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def view(self, name: str) -> dict:
        return next(v for v in self.site.views_on(name, "review"))

    def test_a_carried_review_is_current_and_says_how_it_was_carried(self):
        v = self.view("Fixture.double_triple")
        self.assertEqual(v["status"], CURRENT)
        self.assertTrue(v["applies"])
        self.assertEqual(v["carried"]["relation"], "eq")
        self.assertEqual(v["carried"]["via"]["bridges"], ["Fixture.Bridges.FromA.bridge.Fixture.double"])
        # Without its carry, the same review is stale underneath: `double`, which it rests on, was rewritten.
        review = next(r for r in vectors() if r["kind"] == "review" and r["subject"]["name"] == "Fixture.double_triple")
        self.assertEqual(classify(review["subject"], self.inp.ds).state, STALE_UNDERNEATH)

    def test_a_review_of_the_rewritten_definition_is_carried_by_its_own_bridge(self):
        v = self.view("Fixture.double")
        self.assertEqual(v["status"], CURRENT)
        self.assertEqual(v["carried"]["via"]["theorem"], "Fixture.Bridges.FromA.bridge.Fixture.double")

    def test_a_review_no_bridge_justifies_is_not_carried(self):
        # `triple_one`'s statement was rewritten: stale, which no bridge of what it rests on changes.
        v = self.view("Fixture.triple_one")
        self.assertIsNone(v["carried"])
        self.assertEqual(v["status"], "stale")

    def test_the_site_counts_carried_reviews(self):
        # Both of the site's policies count a carried review as a review in force (evidence-core's default).
        for policy in site_data.POLICIES:
            self.assertTrue(policy.carried)


class UpToTests(unittest.TestCase):
    """A review carried through a structure's bridge (`up-to`), as each setting of `carries.up_to` shows it: version
    C of the fixture is the current version, where `dblTwice` reads as on version A but rests on `Doubler`, which C
    repackages."""

    def site(self, mode: str | None):
        tmp = Path(tempfile.mkdtemp(prefix="carries-up-to-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        store = Store.init(tmp / "evidence", default_config("example/fixture-store", "Fixture", "Fixture"))
        expected = json.loads((VECTORS / "expected-carries.json").read_text())
        store.add([r for r in vectors() if r["kind"] != "carry" or expected[r["id"]]["valid"]])
        settings = {"hasher": {"meaning": "ltb-meaning/2", "local": "ltb-local/4"}}
        if mode is not None:
            settings["carries"] = {"up_to": mode}
        inp = site_data.load(VECTORS / "fixture-restored-structure", tmp / "evidence", None, None, settings)
        return site_data.Site(inp)

    def review(self, site) -> dict:
        return next(v for v in site.views_on("Fixture.dblTwice", "review"))

    def test_not_counted_unless_the_settings_say_so(self):
        for mode in (None, "skip", "show"):
            site = self.site(mode)
            v = self.review(site)
            self.assertEqual(v["status"], STALE_UNDERNEATH, mode)
            self.assertIsNone(v["carried"], mode)
            # what the page says of it: a carry that would make it current, not counted
            self.assertEqual(v["upTo"]["relation"], "up-to")
            self.assertFalse(v["upTo"]["counted"])
            self.assertEqual(v["upTo"]["via"]["bridges"], ["Fixture.Bridges.FromA2.bridge.Fixture.Doubler"])
            self.assertNotEqual(site.ev.decl_state("Fixture.dblTwice", site_data.POLICIES[1]), "covered", mode)

    def test_counted_with_count(self):
        site = self.site("count")
        v = self.review(site)
        self.assertEqual(v["status"], CURRENT)
        self.assertEqual(v["carried"]["relation"], "up-to")
        self.assertNotIn("upTo", v)

    def test_a_setting_the_site_does_not_know_is_refused(self):
        with self.assertRaises(ValueError):
            site_data.up_to_mode({"carries": {"up_to": "always"}})


if __name__ == "__main__":
    unittest.main()
