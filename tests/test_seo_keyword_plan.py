"""Tests for snoozey-seo/scripts/keyword_plan.py (offline, DataForSEO mocked)."""
import contextlib, csv, importlib.util, io, json, os, shutil, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("keyword_plan", ROOT / "snoozey-seo/scripts/keyword_plan.py")
kp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kp)

PLANNER = ("Keyword Stats 2026-11-01 at 10_00_00\n"
           "November 1, 2025 - October 31, 2026\n"
           "Keyword\tCurrency\tAvg. monthly searches\tCompetition\n"
           "drain cleaning springfield\tUSD\t100 – 1K\tLow\n"
           "emergency plumber springfield\tUSD\t1K – 10K\tMedium\n"
           "how to unclog a drain\tUSD\t10K – 100K\tLow\n"
           "best plumber springfield\tUSD\t10 – 100\tLow\n"
           "plumber jobs springfield\tUSD\t100 – 1K\tLow\n"
           "riverside plumbing springfield\tUSD\t10 – 100\tLow\n"
           "water heater repair springfield\tUSD\t0\tLow\n"
           "roof repair springfield\tUSD\t100 – 1K\tLow\n"
           "drain cleaning shelbyville\tUSD\t\tLow\n")


class FakeResponse:
    def __init__(self, data):
        self.body = json.dumps(data).encode()

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Parts(unittest.TestCase):
    def test_volume_parsing(self):
        self.assertEqual(kp.parse_volume("100 – 1K"), (100, "100 – 1K"))
        self.assertEqual(kp.parse_volume("1K – 10K"), (1000, "1K – 10K"))
        self.assertEqual(kp.parse_volume("1,200"), (1200, "1,200"))
        self.assertEqual(kp.parse_volume(""), (None, ""))

    def test_search_jobs(self):
        self.assertEqual(kp.search_job("how to unclog a drain"), "learn")
        self.assertEqual(kp.search_job("what is a sump pump"), "learn")
        self.assertEqual(kp.search_job("best plumber springfield"), "choose")
        self.assertEqual(kp.search_job("top 10 plumbers springfield"), "choose")
        self.assertEqual(kp.search_job("water heater replacement cost"), "price")
        self.assertEqual(kp.search_job("emergency plumber springfield"), "book")

    def test_points(self):
        row = {"job": "book", "volume": 1000, "volume_text": "1K – 10K"}
        self.assertEqual(kp.volume_band(row), 4)
        self.assertEqual(kp.points(row), 32)
        self.assertEqual(kp.points({"job": "learn", "volume": None, "volume_text": ""}), 1)
        self.assertEqual(kp.volume_band({"volume": 10, "volume_text": "10 – 100"}), 2)
        self.assertEqual(kp.volume_band({"volume": 10, "volume_text": "10"}), 1)

    def test_labels(self):
        self.assertEqual(kp.volume_label({"volume": None, "volume_text": ""}), "no data")
        self.assertEqual(kp.volume_label({"volume": 10, "volume_text": "10"}), "unmeasured")
        self.assertEqual(kp.volume_label({"volume": 0, "volume_text": "0"}), "unmeasured")
        self.assertEqual(kp.volume_label({"volume": 10, "volume_text": "10 – 100"}), "10 – 100")


class Runs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.csv = self.tmp / "planner.csv"
        self.csv.write_bytes(PLANNER.encode("utf-16"))

    def run_main(self, args, urlopen=None):
        out, err = io.StringIO(), io.StringIO()
        patch = mock.patch("urllib.request.urlopen", urlopen or mock.Mock(side_effect=AssertionError("network")))
        with patch, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = kp.main(args)
        return code, out.getvalue(), err.getvalue()

    def base(self):
        return ["--csv", str(self.csv), "--out", str(self.tmp / "out"), "--brand-term", "riverside",
                "--exclude-term", "jobs", "--service", "drain cleaning", "--service", "plumber",
                "--service", "water heater repair", "--service", "unclog a drain", "--town", "Springfield"]

    def test_plan(self):
        ranked = self.tmp / "ranked.csv"
        ranked.write_text("keyword,position\nemergency plumber springfield,4\ndrain cleaning springfield,\n"
                          "water heater repair springfield,35\n")
        code, out, _ = self.run_main([*self.base(), "--town-optional", "--ranked-csv", str(ranked)])
        self.assertEqual(code, 0)
        rows = list(csv.DictReader(io.StringIO((self.tmp / "out" / "keyword_plan.csv").read_text())))
        order = [r["keyword"] for r in rows]
        self.assertEqual(order, ["emergency plumber springfield", "drain cleaning springfield",
                                 "best plumber springfield", "water heater repair springfield",
                                 "drain cleaning shelbyville", "how to unclog a drain"])
        by_job = {r["keyword"]: r["job"] for r in rows}
        self.assertEqual(by_job["best plumber springfield"], "choose")
        self.assertEqual(rows[0]["points"], "32")
        self.assertNotIn("plumber jobs springfield", order)
        self.assertNotIn("riverside plumbing springfield", order)
        self.assertNotIn("roof repair springfield", order)
        by = {r["keyword"]: r for r in rows}
        self.assertEqual(by["emergency plumber springfield"]["volume"], "1K – 10K")
        self.assertEqual(by["water heater repair springfield"]["volume"], "unmeasured")
        self.assertEqual(by["drain cleaning shelbyville"]["volume"], "no data")
        md = (self.tmp / "out" / "keyword_plan.md").read_text()
        self.assertIn("4 of them are booking searches", md)
        self.assertIn("Booking reach: 1 of 4 booking searches (25%)", md)
        self.assertIn("Open the live results", md)
        self.assertNotIn("no demand", md)

    def test_strict_town_filter(self):
        code, _, _ = self.run_main(self.base())
        md = (self.tmp / "out" / "keyword_plan.md").read_text()
        self.assertIn("drain cleaning shelbyville: not a listed town", md)

    def test_max_searches(self):
        code, _, err = self.run_main([*self.base(), "--max-searches", "2"])
        self.assertEqual(code, 1)
        self.assertIn("--force", err)
        code, _, _ = self.run_main([*self.base(), "--max-searches", "2", "--force"])
        self.assertEqual(code, 0)

    def test_dataforseo_dry_run_and_fetch(self):
        args = [*self.base(), "--town-optional", "--dataforseo"]
        code, out, _ = self.run_main([*args, "--dry-run"])
        self.assertEqual(code, 0)
        self.assertIn("1 DataForSEO request(s)", out)
        self.assertIn("estimate, check current pricing", out)

        seen = []

        def urlopen(req, timeout=None):
            seen.append(req)
            body = json.loads(req.data)
            return FakeResponse({"tasks": [{"status_code": 20000, "result": [
                {"keyword": k, "search_volume": 90} for k in body[0]["keywords"]]}]})

        env = {"DATAFORSEO_LOGIN": "user@example.com", "DATAFORSEO_PASSWORD": "pw"}
        with mock.patch.dict(os.environ, env):
            code, _, _ = self.run_main(args, urlopen)
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 1)
        self.assertEqual(json.loads(seen[0].data)[0]["keywords"], ["drain cleaning shelbyville"])
        self.assertTrue(seen[0].get_header("Authorization").startswith("Basic "))
        rows = {r["keyword"]: r for r in csv.DictReader(io.StringIO((self.tmp / "out" / "keyword_plan.csv").read_text()))}
        self.assertEqual(rows["drain cleaning shelbyville"]["volume"], "90")
        self.assertEqual(rows["drain cleaning shelbyville"]["volume_source"], "dataforseo")

    def test_dataforseo_needs_approval_above_limit(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_main([*self.base(), "--town-optional", "--dataforseo", "--auto-approve-usd", "0"])
        self.assertEqual(ctx.exception.code, 2)

    def test_batches_of_1000(self):
        plain = self.tmp / "big.csv"
        plain.write_text("keyword\n" + "\n".join(f"plumber {i}" for i in range(1500)))
        seen = []

        def urlopen(req, timeout=None):
            seen.append(len(json.loads(req.data)[0]["keywords"]))
            return FakeResponse({"tasks": [{"status_code": 20000, "result": []}]})

        with mock.patch.dict(os.environ, {"DATAFORSEO_LOGIN": "a", "DATAFORSEO_PASSWORD": "b"}):
            code, _, _ = self.run_main(["--csv", str(plain), "--out", str(self.tmp / "big"), "--force",
                                        "--dataforseo", "--yes"], urlopen)
        self.assertEqual(code, 0)
        self.assertEqual(seen, [1000, 500])

    def test_missing_file(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(["--csv", str(self.tmp / "nope.csv")])
        self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
