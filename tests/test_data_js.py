"""The page's data layer, web/data.js, in Node (tests/data_js.test.mjs), against the fixture's site as the build
writes it (the packed families gzipped, meta.json listing them), as a build from before 2026-12-08 wrote it (the
module files alone packed, and no list), and with every file plain while meta.json lists the packed ones. The browser
check (tests/validate_site.py) reads the same files through the pages."""
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))
import fixture_site  # noqa: E402


def unpack(site: Path, keep=("m/", "u/")) -> None:
    """Every packed file of ``site`` but those under ``keep`` written plain, as `<path>`, and its `.gz` removed."""
    data = site / "data"
    for gz in data.rglob("*.gz"):
        if not gz.relative_to(data).as_posix().startswith(keep):
            gz.with_suffix("").write_bytes(gzip.decompress(gz.read_bytes()))
            gz.unlink()


class DataJsTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "no Node here")
    def test_the_data_layer_reads_the_site_packed_before_or_plain(self):
        out = Path(tempfile.mkdtemp(prefix="data-js-"))
        try:
            fixture_site.build(out / "site")
            shutil.copytree(out / "site", out / "before")
            unpack(out / "before")
            meta = out / "before" / "data" / "meta.json"
            m = json.loads(meta.read_text(encoding="utf-8"))
            self.assertEqual(m.pop("packed"), ["m/", "u/", "nodes/", "names/", "search.json", "titles.json", "examples/"])
            # A build from before the library's examples were read (2026-12-09) wrote none, and named no shards of them.
            shutil.rmtree(out / "before" / "data" / "examples")
            self.assertEqual(m["shards"].pop("examples"), 2048)
            # nor did it know the roadmaps' Checks (2026-12-09)
            (out / "before" / "data" / "checks.json").unlink()
            self.assertEqual(m.pop("roadmaps")["tagged"], 5)
            meta.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            shutil.copytree(out / "site", out / "plain")
            unpack(out / "plain", keep=())
            env = {**os.environ, "TAU_SITE": str(out / "site"), "TAU_SITE_BEFORE": str(out / "before"),
                   "TAU_SITE_PLAIN": str(out / "plain")}
            r = subprocess.run(["node", "--test", str(HERE / "data_js.test.mjs")], env=env, capture_output=True,
                               text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stdout[-4000:] + r.stderr[-2000:])
            self.assertIn("# fail 0", r.stdout)
        finally:
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
