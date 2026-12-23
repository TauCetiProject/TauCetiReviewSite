"""The store's record files by parts (scripts/store_parts.py): none grows past the limit, and every reader has every
record, in the order they were added."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from evidence_core import records as rec
from evidence_core.store import Store, StoreError, check, default_config, records_at

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import check_signatures  # noqa: E402
import evidence_intake  # noqa: E402
import rekey  # noqa: E402
import standard_intake  # noqa: E402
import store_parts  # noqa: E402
import voyager  # noqa: E402

RECORD = json.loads((HERE / "fixtures" / "intake" / "recorded.json").read_text(encoding="utf-8"))["agent-accept"]["record"]


def record(n: int, month: str = "2026-12") -> dict:
    return {k: v for k, v in RECORD.items() if k != "id"} | {
        "at": f"{month}-01T00:{n // 60:02d}:{n % 60:02d}Z", "origin": {"kind": "issue", "ref": f"o/r#{n}"}}


SIZE = len(json.dumps(rec.with_id(record(10)), ensure_ascii=False, sort_keys=True).encode()) + 1


class StorePartsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.store = Store.init(self.dir / "evidence", default_config("o/lib", "Lib", "Test"))
        self.records = self.dir / "evidence" / "records"
        # evidence-core's `add` to start with: another test's run of the intake may have put ours in its place
        for p in (mock.patch.object(Store, "add", store_parts._add), mock.patch.object(store_parts, "LIMIT", 3 * SIZE + 20)):
            p.start()
            self.addCleanup(p.stop)

    def files(self) -> list[str]:
        return sorted(p.name for p in self.records.glob("*.jsonl"))

    def origins(self, records) -> list[int]:
        return [int(r["origin"]["ref"].split("#")[1]) for r in records]

    def test_below_the_limit_it_writes_what_evidence_core_writes(self):
        some = [record(n) for n in (10, 11, 12)] + [record(13, "2026-11")]
        other = Store.init(self.dir / "other", self.store.config)
        store_parts._add(other, some)
        store_parts.install()
        self.assertEqual(self.store.add(some), other.records)
        self.assertEqual(self.files(), ["2026-11.jsonl", "2026-12.jsonl"])
        for name in self.files():
            self.assertEqual((self.records / name).read_bytes(), (self.dir / "other" / "records" / name).read_bytes())

    def test_a_file_over_the_limit_is_left_as_it_is_and_the_next_records_go_to_parts(self):
        """As main was on 2026-12-23: a month's file already past the limit, and more records waiting."""
        self.store.add([record(n) for n in range(10, 20)])
        first = (self.records / "2026-12.jsonl").read_bytes()
        self.assertGreater(len(first), store_parts.LIMIT)
        store_parts.install()
        for n in range(20, 27):
            self.store.add([record(n)])
        self.assertEqual((self.records / "2026-12.jsonl").read_bytes(), first)
        self.assertEqual(self.files(), ["2026-12.jsonl"] + [f"2026-12.part00{k}.jsonl" for k in (2, 3, 4)])
        for name in self.files()[1:]:
            self.assertLessEqual((self.records / name).stat().st_size, store_parts.LIMIT)

    def test_every_reader_has_every_record_in_order(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.dir), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                           check=True, capture_output=True)
        self.store.add([record(n) for n in range(10, 15)])
        git("init", "-q")
        git("add", "evidence")
        git("commit", "-qm", "before")
        store_parts.install()
        self.store.add([record(n) for n in range(15, 50)])  # to part 012: past the parts of one digit
        self.assertIn("2026-12.part012.jsonl", self.files())
        git("add", "evidence")
        git("commit", "-qm", "after")
        everything = list(range(10, 50))
        root = self.dir / "evidence"
        self.assertEqual(self.origins(Store.load(root).records), everything)
        before, after = records_at(self.dir, "HEAD~1"), records_at(self.dir, "HEAD")
        self.assertEqual(self.origins(after), everything)
        self.assertEqual(check(before, after), [])  # the Evidence check: nothing changed or removed
        self.assertEqual(self.origins(r for _, _, rs in rekey.read_store(root) for r in rs), everything)
        self.assertEqual(check_signatures.recorded(root), {RECORD["subject"]["name"]})

    def test_a_record_the_store_has_is_not_added_again(self):
        store_parts.install()
        self.store.add([record(n) for n in range(10, 20)])
        before = {p: p.read_bytes() for p in self.records.glob("*.jsonl")}
        again = Store.load(self.dir / "evidence")
        self.assertEqual(again.add([record(n) for n in range(10, 20)]), [])
        self.assertEqual({p: p.read_bytes() for p in self.records.glob("*.jsonl")}, before)

    def test_the_intakes_store_shares_its_records(self):
        store_parts.install()
        keyed = standard_intake.keyed(self.store, "o/r")
        keyed.add([record(10)])
        self.assertEqual(self.origins(self.store.records), [10])
        self.assertEqual(self.origins(keyed.from_origin("o/r#10")), [10])

    def test_a_refused_record_keeps_those_before_it(self):
        store_parts.install()
        with self.assertRaises(StoreError):
            self.store.add([record(10), {"kind": "nonsense"}, record(11)])
        self.assertEqual(self.origins(self.store.records), [10])
        self.assertEqual(self.origins(Store.load(self.dir / "evidence").records), [10])

    def test_what_writes_to_the_store_writes_by_parts(self):
        more = self.dir / "more.jsonl"
        more.write_text("".join(json.dumps(rec.with_id(record(n))) + "\n" for n in range(10, 15)), encoding="utf-8")
        self.assertEqual(evidence_intake.main(["add", str(more), "--store", str(self.dir / "evidence")]), 0)
        self.assertEqual(self.files(), ["2026-12.jsonl", "2026-12.part002.jsonl"])
        Store.add = store_parts._add
        with mock.patch.object(voyager, "keep", lambda new: (0, 0)):
            messages = self.dir / "messages.json"
            messages.write_text("[]", encoding="utf-8")
            voyager.main(["import", str(messages)])
        self.assertIs(Store.add, store_parts.add)


if __name__ == "__main__":
    unittest.main()
