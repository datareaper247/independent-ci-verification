import unittest
from unittest.mock import Mock

from check_pr import Blocked, inspect_pr

HEAD = "a" * 40
PR = {"state": "open", "draft": False, "base": {"ref": "main", "sha": "b" * 40},
      "head": {"sha": HEAD}}
OK = {"name": "verify", "app": {"id": 42}, "head_sha": HEAD,
      "status": "completed", "conclusion": "success"}


class CheckTests(unittest.TestCase):
    def probe(self, *runs, before=PR, after=PR, count=None):
        page = {"check_runs": runs, "total_count": len(runs) if count is None else count}
        read = Mock(side_effect=[before, page, after])
        inspect_pr("example/site", 7, "main", HEAD, {"verify": 42}, read)
        return [call.args[0] for call in read.call_args_list]

    def test_reads_same_pr_around_sha_specific_checks(self):
        paths = self.probe(OK, dict(OK, name="optional", conclusion="failure"))
        self.assertEqual(len(paths), 3)
        self.assertEqual(paths[0], "repos/example/site/pulls/7")
        self.assertIn(f"/commits/{HEAD}/check-runs?", paths[1])
        self.assertEqual(paths[0], paths[2])

    def test_unusable_results(self):
        for change in ({"conclusion": "skipped"}, {"conclusion": "neutral"},
                       {"conclusion": "failure"}, {"app": {"id": 99}},
                       {"status": "queued", "conclusion": None}, {"head_sha": "d" * 40}):
            with self.subTest(change=change), self.assertRaises(Blocked):
                self.probe(dict(OK, **change))

    def test_missing_duplicate_or_truncated(self):
        for rows, count in [([], 0), ([OK, OK], 2), ([OK], 101)]:
            with self.subTest(count=count), self.assertRaises(Blocked):
                self.probe(*rows, count=count)

    def test_state_changes_during_lookup(self):
        for change in ({"head": {"sha": "c" * 40}}, {"draft": True},
                       {"base": {"ref": "main", "sha": "f" * 40}},
                       {"base": {"ref": "other"}}, {"state": "closed"}):
            with self.subTest(change=change), self.assertRaises(Blocked):
                self.probe(OK, after=dict(PR, **change))

    def test_rejects_stale_request_before_reading_checks(self):
        with self.assertRaisesRegex(Blocked, "unexpected"):
            self.probe(OK, before=dict(PR, head={"sha": "d" * 40}))

    def test_no_empty_policy(self):
        with self.assertRaises(Blocked):
            inspect_pr("example/site", 7, "main", HEAD, {}, self.fail)
