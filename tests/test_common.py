import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import common  # noqa: E402


class FnvTests(unittest.TestCase):
    def test_shards_match_the_page(self):
        # web/data.js computes the same (the browser check compares them).
        self.assertEqual(common.fnv_shard("TauCeti.Place", 64), 47)
        self.assertEqual(common.fnv_shard("Fixture.triple", 64), 60)
        self.assertEqual(common.fnv_shard("Fixture.«term𝟚_»", 64), 38)
        self.assertEqual(common.fnv_shard("ℝ", 64), 8)


class SettingsTests(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "settings.json"
            common.save_settings({"tauceti": "abc", "library": {"name": "Tau Ceti"}}, p)
            self.assertEqual(common.load_settings(p), {"tauceti": "abc", "library": {"name": "Tau Ceti"}})
            self.assertTrue(p.read_text().endswith("\n"))

    def test_the_repository_settings(self):
        s = common.load_settings()
        self.assertEqual(s["repo"], "TauCetiProject/TauCetiReviewSite")
        self.assertEqual(s["formerly"], ["CBirkbeck/tauceti-reviewed-by-test"])  # its name before the move
        self.assertEqual(s["bulk_issue"], 1284)  # #1247 until 2026-12-08, when it was full
        self.assertEqual(s["site"]["url"], "https://taucetiproject.github.io/TauCetiReviewSite/")
        self.assertEqual(s["library"]["repo"], "TauCetiProject/TauCeti")
        # LeanTrustBuilders/extractor's 0.20 series (ltb-meaning/2, ltb-local/4: the hashes of the fork CBirkbeck/extractor
        # 0.18.3 it replaced, so the store's hasher stays), whose bridges datasets give each carry its relation.
        self.assertEqual(s["extractor"], {"repo": "LeanTrustBuilders/extractor", "series": "0.20"})
        self.assertEqual(s["hasher"], {"meaning": "ltb-meaning/2", "local": "ltb-local/4"})
        # A carry through a structure's bridge (up-to) is neither written nor counted until the owner decides.
        self.assertEqual(s["carries"], {"up_to": "skip"})
        # The hasher the store's records are keyed by, which the build asks of its dataset (scripts/rekey.py moves it).
        self.assertIn(s["hasher"]["meaning"], ("ltb-meaning/1", "ltb-meaning/2"))
        self.assertEqual(s["voyager"]["topic"], "new results")
        self.assertEqual(s["site"]["title"], "Tau Ceti Review")


if __name__ == "__main__":
    unittest.main()
