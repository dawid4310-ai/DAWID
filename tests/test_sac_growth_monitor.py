import json
from datetime import date
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "actions"))
import sac_growth_monitor as monitor
from run_cycle import persist_state, restore_state, state_path_allowed
from state_git import prepare, persist

FIRST_DUE = date(2026, 12, 12)
FIRST = date(2026, 12, 5)
LAST = date(2026, 12, 11)
STATE = Path(".evar-state") / monitor.SAC_MONITOR_STATE
INITIAL = {"schema_version": 1, "next_window_start_utc": FIRST.isoformat(),
           "next_eligible_utc": FIRST_DUE.isoformat(), "windows": []}


def response(rows, count=None):
    return {"hitCount": len(rows) if count is None else count, "resultList": {"result": rows}}


def article(i):
    return {"source": "MED", "id": str(i), "firstIndexDate": "2026-12-10", "abstractText": "excluded",
            "title": f"Candidate {i}", "pmid": str(i), "doi": f"10.1000/{i}"}


class MonitorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.repo = self.temp / "repo"
        self.path = self.repo / STATE
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps(INITIAL))
        self.context = self.temp / "git-context.json"

    def state(self):
        return json.loads(self.path.read_bytes())

    def test_weekly_gate_and_no_network_make_no_changes(self):
        initial = self.path.read_bytes()
        checkpoint, fetch = Mock(), Mock()
        for day in (FIRST, LAST):
            self.assertEqual(monitor.run(self.repo, self.context, day, checkpoint=checkpoint, fetch=fetch), "not_due")
        self.assertEqual(monitor.run(self.repo, self.context, FIRST_DUE, no_network=True,
                                     checkpoint=checkpoint, fetch=fetch), "network_disabled")
        checkpoint.assert_not_called()
        fetch.assert_not_called()
        self.assertEqual(initial, self.path.read_bytes())

    def test_reservation_must_reach_git_before_fetch(self):
        fetch = Mock()
        with self.assertRaises(RuntimeError):
            monitor.run(self.repo, self.context, FIRST_DUE, fetch=fetch,
                        checkpoint=Mock(side_effect=RuntimeError("push failed")))
        fetch.assert_not_called()
        self.assertEqual(self.state()["windows"][0]["status"], "reserved_outcome_unknown")

    def test_failed_network_attempt_and_no_replay(self):
        def fail(start, end):
            self.assertEqual((FIRST, LAST), (start, end))
            self.assertEqual(self.state()["windows"][0]["status"], "reserved_outcome_unknown")
            raise TimeoutError("fixture contains a private diagnostic")

        fetch, checkpoint = Mock(side_effect=fail), Mock()
        self.assertEqual(monitor.run(self.repo, self.context, FIRST_DUE, fetch=fetch, checkpoint=checkpoint),
                         "failed_coverage_unknown")
        window = self.state()["windows"][0]
        self.assertEqual(window["error_kind"], "TimeoutError")
        self.assertNotIn("private diagnostic", self.path.read_text())
        self.assertEqual(monitor.run(self.repo, self.context, FIRST_DUE, fetch=fetch, checkpoint=checkpoint), "not_due")
        self.assertEqual(self.state()["next_eligible_utc"], "2026-12-19")
        fetch.assert_called_once()
        checkpoint.assert_called_once()

    def test_unknown_or_unreturned_records_show_coverage_gaps(self):
        rows = [article(i) for i in range(30)]
        rows[0] = rows[1]
        rows[2]["firstIndexDate"] = "2026-12-12"
        page = monitor.public_page(response(rows, 45), FIRST, LAST)
        self.assertEqual((page["status"], page["rows_skipped"], page["unreturned_hits"]), ("partial", 2, 15))
        self.assertTrue(page["truncated_by_page_limit"])
        self.assertEqual(len(page["records"]), 28)
        self.assertNotIn("abstractText", page["records"][0])
        self.assertEqual(monitor.public_page(response([], 0), FIRST, LAST)["status"], "complete")
        with self.assertRaises(ValueError):
            monitor.public_page(response(rows + [article(30)], 45), FIRST, LAST)

    def test_fetch_page_uses_one_bounded_request(self):
        opener, http_response = Mock(), MagicMock()
        http_response.read.return_value = b'{"test": true}'
        opener.open.return_value.__enter__ = Mock(return_value=http_response)
        opener.open.return_value.__exit__ = Mock(return_value=False)
        with patch.object(monitor, "build_opener", return_value=opener):
            self.assertEqual(monitor.fetch_page(FIRST, LAST), {"test": True})
        opener.open.assert_called_once()
        url = urlsplit(opener.open.call_args.args[0])
        self.assertEqual((url.hostname, url.path), ("www.ebi.ac.uk", "/europepmc/webservices/rest/search"))
        params = parse_qs(url.query)
        self.assertEqual(params["pageSize"], ["30"])
        self.assertEqual(params["resultType"], ["lite"])
        self.assertIn("FIRST_IDATE:[2026-12-05 TO 2026-12-11]", params["query"][0])
        self.assertNotIn("cursorMark", params)
        http_response.read.assert_called_once_with(monitor.MAX_RESPONSE_BYTES + 1)

    def test_due_uses_last_complete_day_and_bounded_history(self):
        fetch, checkpoint = Mock(return_value=response([])), Mock()
        day = date(2026, 12, 15)
        for _ in range(monitor.RETAIN_WINDOWS + 1):
            self.assertEqual(monitor.run(self.repo, self.context, day, fetch=fetch, checkpoint=checkpoint), "complete")
            day += monitor.PERIOD
        self.assertEqual(fetch.call_args_list[0].args, (FIRST, date(2026, 12, 14)))
        self.assertEqual(len(self.state()["windows"]), monitor.RETAIN_WINDOWS)
        self.assertEqual(self.state()["windows"][0]["start_utc"], "2026-12-15")

    def test_independent_public_state_is_not_worker_input_or_output(self):
        self.assertTrue(state_path_allowed(monitor.SAC_MONITOR_STATE))
        self.assertFalse(state_path_allowed("state/" + monitor.SAC_MONITOR_STATE))
        data_dir = self.temp / "worker"
        data_dir.mkdir()
        restore_state(self.path.parent, data_dir)
        self.assertFalse((data_dir / monitor.SAC_MONITOR_STATE).exists())
        (data_dir / monitor.SAC_MONITOR_STATE).write_text("{}")
        self.assertEqual(persist_state(data_dir, self.path.parent), [])
        self.assertEqual(self.state(), INITIAL)

    def test_real_local_git_persists_reservation_and_result(self):
        # No external remote or bibliographic request in this integration test.
        def git(*args):
            return subprocess.run(["git", *args], cwd=self.repo, capture_output=True,
                                  check=True, text=True).stdout.strip()

        remote = self.temp / "public.git"
        git("init", "--bare", str(remote))
        git("init", "-b", "main")
        git("add", ".evar-state")
        git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "Seed")
        git("remote", "add", "origin", str(remote))
        git("push", "origin", "main")
        prepare(self.repo, self.context)

        def committed_window():
            return json.loads(git("--git-dir", str(remote), "show", f"main:{STATE.as_posix()}"))["windows"][0]

        def fixture_fetch(start, end):
            self.assertEqual(committed_window()["status"], "reserved_outcome_unknown")
            return response([article(101)])

        self.assertEqual(monitor.run(self.repo, self.context, FIRST_DUE, fetch=fixture_fetch), "complete")
        persist(self.repo, self.context)
        self.assertEqual(committed_window()["records"][0]["id"], "101")
        self.assertEqual(git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
