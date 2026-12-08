"""Tests for snoozey-seo/scripts/local_rank.py with mocked Apify calls."""
import base64, contextlib, importlib.util, io, json, os, shutil, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("local_rank", ROOT / "snoozey-seo/scripts/local_rank.py")
lr = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lr)

MAPS_ITEMS = [
    {"title": "Northside Pipes", "website": "https://northside.example", "totalScore": 4.8, "reviewsCount": 210},
    {"title": "Acme Drain Pros", "website": "https://acme-drains.example", "totalScore": 4.6, "reviewsCount": 95},
    {"title": "Riverside Plumbing Company", "website": "http://www.riverside.example/", "totalScore": 4.9,
     "reviewsCount": 40},
]
GOOGLE_ITEMS = [{
    "searchQuery": {"term": "plumber springfield il", "page": 1},
    "organicResults": [
        {"title": "Top 10 plumbers in Springfield", "url": "https://directory.example/springfield"},
        {"title": "Emergency plumbing | Riverside", "url": "https://riverside.example/emergency"},
    ],
    "peopleAlsoAsk": [{"question": "How much does a plumber cost in Springfield?"}],
}]


class FakeResponse:
    def __init__(self, data):
        self.body = json.dumps(data).encode()

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Router:
    def __init__(self, maps=MAPS_ITEMS, google=GOOGLE_ITEMS):
        self.requests, self.maps, self.google = [], maps, google

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        return FakeResponse(self.maps if "crawler-google-places" in req.full_url else self.google)


BASE = ["--name", "Riverside Plumbing Co", "--domain", "riverside.example",
        "--location", "Springfield, Illinois, USA", "--maps-query", "plumber",
        "--google-query", "plumber springfield il"]


class Helpers(unittest.TestCase):
    def test_matching(self):
        self.assertTrue(lr.is_client("Riverside Plumbing Company", "", ["Riverside Plumbing Co"], []))
        self.assertTrue(lr.is_client("Anything", "https://shop.riverside.example/x", [], ["riverside.example"]))
        self.assertFalse(lr.is_client("Riverside Plumbing Supplies Wholesale", "", ["Riverside"], []))
        self.assertFalse(lr.is_client("Lakeside Plumbing", "https://lakeside.example", ["Riverside Plumbing"],
                                      ["riverside.example"]))

    def test_uule(self):
        code = lr.uule("Springfield, Illinois, USA")
        canonical = "Springfield,Illinois,United States"
        self.assertTrue(code.startswith("w+CAIQICI"))
        self.assertEqual(base64.b64decode(code[10:]).decode(), canonical)
        self.assertEqual(code[9], lr.UULE_KEYS[len(canonical)])

    def test_costs(self):
        self.assertAlmostEqual(lr.maps_cost(10), 0.05)
        self.assertAlmostEqual(lr.maps_cost(20), 0.09)
        self.assertEqual(lr.google_pages(20), 2)


class Runs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.env = mock.patch.dict(os.environ, {"APIFY_API_TOKEN": "test-token-123"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_main(self, args, router):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("urllib.request.urlopen", router), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = lr.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_spends_nothing(self):
        router = Router()
        code, out, _ = self.run_main(["run", *BASE, "--out", str(self.tmp), "--dry-run"], router)
        self.assertEqual(code, 0)
        self.assertEqual(router.requests, [])
        self.assertIn("estimate, check current pricing", out)
        self.assertIn("2 search(es)", out)

    def test_refuses_above_limit_without_yes(self):
        router = Router()
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(["run", *BASE, "--out", str(self.tmp), "--auto-approve-usd", "0.01"], router)
        self.assertEqual(ctx.exception.code, 2)
        self.assertEqual(router.requests, [])

    def test_run_summary_and_reuse(self):
        router = Router()
        code, out, _ = self.run_main(["run", *BASE, "--out", str(self.tmp)], router)
        self.assertEqual(code, 0)
        self.assertEqual(len(router.requests), 2)
        req = router.requests[0]
        self.assertEqual(req.get_header("Authorization"), "Bearer test-token-123")
        self.assertNotIn("token", req.full_url)
        body = json.loads(req.data)
        self.assertEqual(body["locationQuery"], "Springfield, Illinois, USA")
        summary = (self.tmp / "summary.md").read_text()
        self.assertIn("| maps | plumber | 3 |", summary)
        self.assertIn("| google | plumber springfield il | 2 |", summary)
        self.assertIn("4.8* 210 reviews", summary)
        self.assertIn("How much does a plumber cost in Springfield?", summary)
        for f in (self.tmp / "raw").iterdir():
            self.assertNotIn("test-token-123", f.read_text())
        self.assertNotIn("test-token-123", (self.tmp / "config.json").read_text())

        again = Router()
        code, out, _ = self.run_main(["run", *BASE, "--out", str(self.tmp)], again)
        self.assertEqual(again.requests, [])
        self.assertIn("reused for free", out)

        (self.tmp / "summary.md").unlink()
        code, _, _ = self.run_main(["summarize", "--out", str(self.tmp)], Router())
        self.assertEqual(code, 0)
        self.assertIn("| maps | plumber | 3 |", (self.tmp / "summary.md").read_text())

    def test_empty_response_is_failed_not_unranked(self):
        router = Router(maps=[], google=[])
        self.run_main(["run", *BASE, "--out", str(self.tmp)], router)
        summary = (self.tmp / "summary.md").read_text()
        self.assertIn("| maps | plumber | FAILED |", summary)
        self.assertIn("Failed fetches", summary)
        self.assertNotIn("not in top", summary)

    def test_not_in_top_n(self):
        router = Router(maps=MAPS_ITEMS[:2])
        self.run_main(["run", *BASE, "--out", str(self.tmp), "--only", "maps"], router)
        self.assertIn("not in top 10", (self.tmp / "summary.md").read_text())

    def test_config_file(self):
        cfg = self.tmp / "cfg.json"
        cfg.write_text(json.dumps({"name": "Riverside Plumbing Co", "location": "Springfield, Illinois, USA",
                                   "maps_queries": ["plumber", "drain cleaning"], "depth": 20}))
        code, out, _ = self.run_main(["run", "--config", str(cfg), "--out", str(self.tmp / "o"), "--dry-run"], Router())
        self.assertIn("2 search(es)", out)
        self.assertIn("US$0.18", out)

    def test_bad_input(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(["run", "--name", "X", "--maps-query", "plumber", "--out", str(self.tmp)], Router())
        self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
