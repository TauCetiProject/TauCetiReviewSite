"""The head of a module docstring's list item, read in linear time (scripts/site_data.py replaces evidence-core's
`docs.ITEM_HEAD`, whose time is exponential in the number of backquoted spans of an item that has no head)."""
import re
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import site_data  # noqa: E402,F401  - replaces docs.ITEM_HEAD

from evidence_core import docs  # noqa: E402

#: evidence-core's own pattern, as 0.17.0 to 0.20.0 have it.
ORIGINAL = re.compile(r"^((?:`[^`]+`[\s,]*(?:and|or|;)?[\s,]*)+)(?::|—|–|\s-)\s")


def names(pattern, text):
    m = pattern.match(text.strip())
    if m:
        return [span.split()[0] for span in re.findall(r"`([^`]+)`", m.group(1)) if span.split()]
    return docs.BACKTICKED.findall(text)


class ItemHeadTests(unittest.TestCase):
    def test_an_item_of_many_spans_and_no_head_is_read_at_once(self):
        # 40 spans: evidence-core's pattern takes hours on this (twice as long for each span more).
        item = " ".join(f"`x{i}`" for i in range(40)) + "  and so on"
        started = time.time()
        self.assertEqual(docs.item_names(item), [f"x{i}" for i in range(40)])
        self.assertLess(time.time() - started, 1)

    def test_the_same_names_as_evidence_cores_pattern(self):
        for item in ("`ucb K c`, `ucb'`: the upper confidence bound", "`a` and `b`: two", "`a`; `b` — both",
                     "`f x` - its value", "`a`, `b`", "no spans here", "`a` is `b`: not a head", "`a`:x",
                     "`a` or `b`, `c`: three", "`α β`,  `γ`– Greek"):
            self.assertEqual(docs.item_names(item), names(ORIGINAL, item), item)


if __name__ == "__main__":
    unittest.main()
