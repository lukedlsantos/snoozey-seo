"""Tests for snoozey-seo/scripts/ai_answers.py with mocked Gemini calls."""
import contextlib, importlib.util, io, json, os, shutil, tempfile, unittest, urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ai_answers", ROOT / "snoozey-seo/scripts/ai_answers.py")
ai = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ai)


def gemini(text, sources=()):
    cand = {"content": {"role": "model", "parts": [{"text": text}]}}
    if sources:
        cand["groundingMetadata"] = {"groundingChunks": [{"web": {"uri": u, "title": t}} for u, t in sources]}
    return {"candidates": [cand]}


NAMED = gemini("Riverside Plumbing Co is a popular pick in Springfield. Others include Northside Pipes and more "
               "options that people mention often in local reviews across the area.",
               [("https://vertexaisearch.example/redirect/abc", "riverside.example"),
                ("https://directory.example/springfield", "directory.example")])
LATE = gemini("Many plumbers serve Springfield, and reviews are a good guide when you compare them. "
              "You could also look at Riverside Plumbing.")
NOT_NAMED = gemini("Try Northside Pipes or Acme Drain Pros.")


class FakeResponse:
    def __init__(self, data):
        self.body = json.dumps(data).encode()

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Grading(unittest.TestCase):
    names = ["Riverside Plumbing Co", "Riverside Plumbing"]

    def test_named_first_with_domain_source(self):
        g = ai.grade(NAMED, self.names, ["riverside.example"])
        self.assertTrue(g["named"])
        self.assertEqual(g["where"], "first")
        self.assertTrue(g["domain_cited"])
        self.assertEqual(len(g["sources"]), 2)

    def test_late_and_not_named(self):
        self.assertEqual(ai.grade(LATE, self.names, [])["where"], "late")
        g = ai.grade(NOT_NAMED, self.names, ["riverside.example"])
        self.assertFalse(g["named"])
        self.assertFalse(g["domain_cited"])

    def test_empty_response(self):
        self.assertEqual(ai.answer_text({}), "")


class Runs(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GEMINI_API_KEY": "fake-gemini-key"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_main(self, args, urlopen):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("urllib.request.urlopen", urlopen), mock.patch.object(ai.time, "sleep") as sleep, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ai.main(args)
        return code, out.getvalue(), err.getvalue(), sleep

    def base(self):
        return ["--question", "Best plumber in Springfield, Illinois?", "--question", "Who fixes drains fast?",
                "--name", "Riverside Plumbing Co", "--domain", "riverside.example", "--out", str(self.tmp)]

    def test_dry_run(self):
        calls = []
        code, out, _, _ = self.run_main([*self.base(), "--dry-run"], lambda *a, **k: calls.append(a))
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertIn("4 Gemini call(s)", out)
        self.assertIn("estimate, check current pricing", out)

    def test_full_run_with_search(self):
        seen = []

        def urlopen(req, timeout=None):
            seen.append(req)
            return FakeResponse(NAMED if len(seen) % 2 else NOT_NAMED)

        code, out, _, sleep = self.run_main([*self.base(), "--search", "--pause", "6"], urlopen)
        self.assertEqual(code, 0)
        self.assertEqual(len(seen), 4)
        self.assertEqual(sleep.call_count, 3)
        req = seen[0]
        self.assertIn("/models/gemini-2.0-flash:generateContent", req.full_url)
        self.assertNotIn("fake-gemini-key", req.full_url)
        self.assertEqual(req.get_header("X-goog-api-key"), "fake-gemini-key")
        self.assertEqual(json.loads(req.data)["tools"], [{"google_search": {}}])
        summary = (self.tmp / "summary.md").read_text()
        self.assertIn("Named in 2 of 4 answer(s).", summary)
        self.assertIn("| first | yes |", summary)
        answers = (self.tmp / "answers.md").read_text()
        self.assertIn("Others include Northside Pipes", answers)
        self.assertIn("Sources:", answers)
        for f in (self.tmp / "raw").iterdir():
            self.assertNotIn("fake-gemini-key", f.read_text())

    def test_rate_limit_stops_cleanly_and_resumes(self):
        seen = []

        def urlopen(req, timeout=None):
            seen.append(req)
            if len(seen) == 2:
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"{}"))
            return FakeResponse(NAMED)

        code, _, err, _ = self.run_main(self.base(), urlopen)
        self.assertEqual(code, 3)
        self.assertIn("rate limit", err)
        self.assertEqual(len(list((self.tmp / "raw").iterdir())), 1)
        self.assertIn("not asked", (self.tmp / "summary.md").read_text())

        again = []
        code, out, _, _ = self.run_main(self.base(), lambda req, timeout=None: again.append(req) or FakeResponse(LATE))
        self.assertEqual(code, 0)
        self.assertEqual(len(again), 3)
        self.assertIn("1 answer(s) already saved", out)

    def test_needs_a_question(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(["--name", "X", "--out", str(self.tmp)], None)
        self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
